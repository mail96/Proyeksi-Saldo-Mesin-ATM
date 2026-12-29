import os
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from config.config import (
    HOLIDAY_COUNTRY,
    PAYDAY_DATE,
    get_db_engine,
)
from scripts.calendar_features import get_holidays, get_payday_date

PREPROCESS_TABLE = os.getenv("PREPROCESS_TABLE") or "preprocessing"
MIN_EVENT_EPISODES = 4
MIN_BASELINE_DAYS = 7
MIN_UPLIFT_RATIO = 1.5
REFILL_THRESHOLD_RATIO = 0.30
STALE_DATA_AFTER_DAYS = 2
JAKARTA = ZoneInfo("Asia/Jakarta")

EVENTS = {
    "payday": {
        "column": "is_payday",
        "label": "Tanggal gajian",
    },
    "payday_window": {
        "column": "payday_cluster_flag",
        "label": "Periode sekitar gajian",
    },
    "weekend": {
        "column": "is_weekend",
        "label": "Akhir pekan",
    },
    "holiday": {
        "column": "is_holiday",
        "label": "Hari libur nasional",
    },
    "holiday_window": {
        "column": "is_near_holiday_3d",
        "label": "Periode sekitar libur",
    },
}


def _month_shift(year: int, month: int, shift: int) -> tuple[int, int]:
    month_index = year * 12 + month - 1 + shift
    return month_index // 12, month_index % 12 + 1


def _payday_anchors(
    value: date,
    payday_config: str,
    window_days: int = 3,
) -> list[date]:
    anchors = []
    for month_shift in (-1, 0, 1):
        year, month = _month_shift(value.year, value.month, month_shift)
        payday = get_payday_date(year, month, payday_config)
        if abs((value - payday).days) <= window_days:
            anchors.append(payday)
    return anchors


def _holiday_clusters(holidays: set[date]) -> list[set[date]]:
    clusters: list[set[date]] = []
    for holiday in sorted(holidays):
        if not clusters or (holiday - max(clusters[-1])).days > 7:
            clusters.append({holiday})
        else:
            clusters[-1].add(holiday)
    return clusters


def _event_episode_count(
    event_dates: set[date],
    event_type: str,
    payday_config: str,
    holidays: set[date],
) -> int:
    if event_type in {"payday", "payday_window"}:
        return len(
            {
                anchor
                for event_date in event_dates
                for anchor in _payday_anchors(event_date, payday_config)
            }
        )

    if event_type == "weekend":
        return len(
            {
                event_date - timedelta(days=event_date.weekday() - 5)
                for event_date in event_dates
            }
        )

    if event_type in {"holiday", "holiday_window"}:
        clusters = _holiday_clusters(holidays)
        return len(
            {
                index
                for event_date in event_dates
                for index, cluster in enumerate(clusters)
                if (
                    event_date in cluster
                    if event_type == "holiday"
                    else any(
                        abs((event_date - holiday).days) <= 3
                        for holiday in cluster
                    )
                )
            }
        )

    return len(event_dates)


def build_forecast_calendar(
    start_date: date,
    days: int,
    holidays: set[date],
    payday_config: str = "25",
) -> list[dict]:
    holiday_window = {
        holiday + timedelta(days=offset)
        for holiday in holidays
        for offset in range(-3, 4)
    }
    forecast = []

    for offset in range(1, days + 1):
        forecast_date = start_date + timedelta(days=offset)
        events = []
        paydays = _payday_anchors(forecast_date, payday_config)
        if forecast_date in paydays:
            events.append("payday")
        elif paydays:
            events.append("payday_window")

        if forecast_date.weekday() >= 5:
            events.append("weekend")

        if forecast_date in holidays:
            events.append("holiday")
        elif forecast_date in holiday_window:
            events.append("holiday_window")

        forecast.append(
            {
                "date": forecast_date.isoformat(),
                "events": events,
                "event_labels": [EVENTS[event]["label"] for event in events],
            }
        )

    return forecast


def _prepare_history(history: pd.DataFrame) -> pd.DataFrame:
    required = {"tid", "tanggal", "selisih_lmb"}
    missing = required.difference(history.columns)
    if missing:
        raise ValueError(f"Kolom historis tidak tersedia: {sorted(missing)}")

    result = history.copy()
    if not pd.api.types.is_object_dtype(result["tanggal"]) or (
        not result.empty and not isinstance(result["tanggal"].iloc[0], date)
    ):
        result["tanggal"] = pd.to_datetime(result["tanggal"], errors="coerce").dt.date
    result["tid"] = result["tid"].astype(str).str.strip()
    result["selisih_lmb"] = pd.to_numeric(result["selisih_lmb"], errors="coerce")
    result = result.dropna(subset=["tanggal", "selisih_lmb"])

    for definition in EVENTS.values():
        column = definition["column"]
        if column not in result.columns:
            result[column] = 0
        else:
            result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0)

    if not result.duplicated(subset=["tid", "tanggal"]).any():
        keep_cols = ["tid", "tanggal", "selisih_lmb", *(d["column"] for d in EVENTS.values())]
        return result[keep_cols].reset_index(drop=True)

    aggregation = {
        "selisih_lmb": "sum",
        **{definition["column"]: "max" for definition in EVENTS.values()},
    }
    return result.groupby(["tid", "tanggal"], as_index=False).agg(aggregation)


def _build_date_episode_maps(
    unique_dates: set[date],
    payday_config: str,
    holidays: set[date],
) -> dict[str, dict[date, list]]:
    """Precompute pemetaan tanggal -> episode ID sekali per tanggal unik."""
    clusters = _holiday_clusters(holidays)
    holiday_dates_by_cluster = [
        (idx, cluster) for idx, cluster in enumerate(clusters)
    ]

    payday_map: dict[date, list] = {}
    weekend_map: dict[date, list] = {}
    holiday_map: dict[date, list] = {}
    holiday_window_map: dict[date, list] = {}

    for d in unique_dates:
        payday_map[d] = _payday_anchors(d, payday_config)
        weekend_map[d] = [d - timedelta(days=d.weekday() - 5)]
        holiday_map[d] = [
            idx for idx, cluster in holiday_dates_by_cluster if d in cluster
        ]
        holiday_window_map[d] = [
            idx
            for idx, cluster in holiday_dates_by_cluster
            if any(abs((d - holiday).days) <= 3 for holiday in cluster)
        ]

    return {
        "payday": payday_map,
        "payday_window": payday_map,
        "weekend": weekend_map,
        "holiday": holiday_map,
        "holiday_window": holiday_window_map,
    }


def _evidence_strength_label(episode_count: int) -> str:
    if episode_count < 6:
        return "Rendah"
    if episode_count < 10:
        return "Sedang"
    return "Lebih kuat"


def compute_spike_stats(
    history: pd.DataFrame,
    payday_config: str = "25",
    holidays: set[date] | None = None,
    min_uplift_ratio: float | None = MIN_UPLIFT_RATIO,
) -> tuple[dict[tuple[str, str], dict], list[dict], date | None]:
    """Hitung statistik lonjakan historis per (tid, event_type) dan cakupan kejadian."""
    holidays = holidays or set()
    daily = _prepare_history(history)
    latest_date = daily["tanggal"].max() if not daily.empty else None

    unique_dates = set(daily["tanggal"].tolist()) if not daily.empty else set()
    date_episode_maps = _build_date_episode_maps(unique_dates, payday_config, holidays)

    stats: dict[tuple[str, str], dict] = {}
    coverage = []

    for event_type, definition in EVENTS.items():
        column = definition["column"]
        ep_map = date_episode_maps[event_type]
        event_mask = daily[column] > 0
        event_df = daily.loc[event_mask, ["tid", "tanggal", "selisih_lmb"]]
        baseline_df = daily.loc[~event_mask, ["tid", "tanggal", "selisih_lmb"]]

        all_episodes: set = set()
        tid_episodes: dict[str, set] = {}
        for tid_val, d_val in zip(event_df["tid"].tolist(), event_df["tanggal"].tolist()):
            eps = ep_map.get(d_val, ())
            if eps:
                all_episodes.update(eps)
                tid_episodes.setdefault(tid_val, set()).update(eps)

        coverage.append(
            {
                "event_type": event_type,
                "label": definition["label"],
                "historical_event_periods": len(all_episodes),
                "minimum_required_periods": MIN_EVENT_EPISODES,
            }
        )

        if event_df.empty or baseline_df.empty:
            continue

        event_medians = event_df.groupby("tid", sort=False)["selisih_lmb"].median().to_dict()
        baseline_medians = baseline_df.groupby("tid", sort=False)["selisih_lmb"].median().to_dict()
        baseline_counts = baseline_df.groupby("tid", sort=False)["tanggal"].nunique().to_dict()

        for tid_val, episodes in tid_episodes.items():
            episode_count = len(episodes)
            if (
                episode_count < MIN_EVENT_EPISODES
                or baseline_counts.get(tid_val, 0) < MIN_BASELINE_DAYS
            ):
                continue

            baseline_median = float(baseline_medians.get(tid_val, 0.0))
            if baseline_median <= 0:
                continue

            event_median = float(event_medians[tid_val])
            uplift_ratio = event_median / baseline_median
            if min_uplift_ratio is not None and uplift_ratio < min_uplift_ratio:
                continue
            if min_uplift_ratio is None and round(uplift_ratio, 2) == 1.0:
                continue

            if uplift_ratio >= 2.0 and episode_count >= 6:
                risk_level = "Tinggi"
            elif uplift_ratio >= MIN_UPLIFT_RATIO:
                risk_level = "Sedang"
            elif uplift_ratio < 1.0:
                risk_level = "Turun"
            else:
                risk_level = "Rendah"
            stats[(str(tid_val), event_type)] = {
                "event_type": event_type,
                "risk_level": risk_level,
                "event_median_lmb": round(event_median, 2),
                "baseline_median_lmb": round(baseline_median, 2),
                "uplift_ratio": round(uplift_ratio, 2),
                "uplift_percent": round((uplift_ratio - 1) * 100, 1),
                "historical_event_periods": episode_count,
                "evidence_strength": _evidence_strength_label(episode_count),
            }

    return stats, coverage, latest_date


def group_spike_stats_by_tid(
    stats: dict[tuple[str, str], dict],
) -> dict[str, dict[str, dict]]:
    """Kelompokkan statistik lonjakan per TID agar lookup O(1) saat simulasi."""
    grouped: dict[str, dict[str, dict]] = {}
    for (tid, event_type), event_stats in stats.items():
        grouped.setdefault(str(tid), {})[event_type] = event_stats
    return grouped


def simulate_spike_adjusted_days(
    base_days: int,
    sisa_pagu: float,
    ratas_harian: float,
    start_date: date,
    tid_stats: dict[str, dict] | None,
    holidays: set[date] | None = None,
    payday_config: str = "25",
    max_simulation_days: int = 30,
    metadata_window_days: int = 3,
) -> dict:
    """Simulasikan konsumsi kas harian dengan faktor lonjakan untuk menyesuaikan prediksi hari."""
    base_days = max(int(base_days), 0)
    if sisa_pagu <= 0 or ratas_harian <= 0 or sisa_pagu < ratas_harian:
        base_days = 0

    if not tid_stats:
        return {
            "adjusted_days": base_days,
            "spike_risk_level": None,
            "spike_uplift_ratio": None,
            "spike_event_label": None,
            "spike_date": None,
        }

    holidays = holidays or set()
    sim_days = min(base_days, max_simulation_days)
    meta_horizon = min(max(base_days, metadata_window_days), 7)
    horizon = max(sim_days, meta_horizon)

    forecast_calendar = build_forecast_calendar(
        start_date=start_date,
        days=horizon,
        holidays=holidays,
        payday_config=payday_config,
    )

    day_signals: dict[int, tuple[dict, dict] | None] = {}
    for offset, forecast_day in enumerate(forecast_calendar, start=1):
        matching = [
            tid_stats[event]
            for event in forecast_day["events"]
            if event in tid_stats
        ]
        if matching:
            strongest = max(
                matching,
                key=lambda s: (s["uplift_ratio"], s["historical_event_periods"]),
            )
            day_signals[offset] = (strongest, forecast_day)
        else:
            day_signals[offset] = None

    meta_candidates = [
        (offset, day_signals[offset])
        for offset in range(1, meta_horizon + 1)
        if day_signals.get(offset) is not None
    ]
    best_meta = None
    if meta_candidates:
        _, best_meta = max(
            meta_candidates,
            key=lambda item: (
                item[1][0]["uplift_ratio"],
                item[1][0]["historical_event_periods"],
                -item[0],
            ),
        )

    if base_days <= 0:
        adjusted_days = 0
    else:
        has_spike_in_horizon = any(
            day_signals.get(offset) is not None
            for offset in range(1, sim_days + 1)
        )
        if not has_spike_in_horizon:
            adjusted_days = base_days
        else:
            daily_base = float(sisa_pagu) / float(base_days)
            remaining = float(sisa_pagu)
            survived = 0
            for offset in range(1, sim_days + 1):
                sig_entry = day_signals.get(offset)
                multiplier = float(sig_entry[0]["uplift_ratio"]) if sig_entry else 1.0
                day_consumption = daily_base * multiplier
                if remaining + 1e-9 >= day_consumption:
                    remaining -= day_consumption
                    survived += 1
                else:
                    break

            if survived == sim_days and base_days > sim_days and daily_base > 0:
                extra_days = int((remaining + 1e-9) // daily_base)
                survived = min(base_days, survived + extra_days)

            adjusted_days = max(0, min(survived, base_days))

    if best_meta is not None:
        sig, forecast_day = best_meta
        return {
            "adjusted_days": adjusted_days,
            "spike_risk_level": sig["risk_level"],
            "spike_uplift_ratio": sig["uplift_ratio"],
            "spike_event_label": EVENTS[sig["event_type"]]["label"],
            "spike_date": forecast_day["date"],
        }

    return {
        "adjusted_days": adjusted_days,
        "spike_risk_level": None,
        "spike_uplift_ratio": None,
        "spike_event_label": None,
        "spike_date": None,
    }


def simulate_30d_refill_projection(
    sisa_pagu: float,
    pagu_existing: float,
    ratas_harian: float,
    start_date: date,
    tid_stats: dict[str, dict] | None,
    holidays: set[date] | None = None,
    payday_config: str = "25",
    days: int = 30,
    refill_threshold_ratio: float = REFILL_THRESHOLD_RATIO,
    forecast_calendar: list[dict] | None = None,
) -> dict:
    """Proyeksikan siklus pengisian kas 30 hari ke depan dengan ambang refill < 30% pagu."""
    days = max(1, min(int(days), 90))
    pagu_existing = max(float(pagu_existing or 0), 0.0)
    sisa_pagu = max(float(sisa_pagu or 0), 0.0)
    ratas_harian = max(float(ratas_harian or 0), 0.0)
    refill_threshold = pagu_existing * float(refill_threshold_ratio)

    if pagu_existing <= 0 or ratas_harian <= 0:
        return {
            "projection_days": days,
            "refill_threshold_ratio": refill_threshold_ratio,
            "refill_threshold_lmb": int(round(refill_threshold)),
            "pagu_existing": int(round(pagu_existing)),
            "initial_sisa_pagu": int(round(sisa_pagu)),
            "ratas_harian": int(round(ratas_harian)),
            "refill_count": 0,
            "refill_dates": [],
            "next_refill_date": None,
            "total_projected_withdrawal": 0,
            "schedule": [],
        }

    if forecast_calendar is None:
        forecast_calendar = build_forecast_calendar(
            start_date=start_date,
            days=days,
            holidays=holidays or set(),
            payday_config=payday_config,
        )

    tid_stats = tid_stats or {}
    current_balance = sisa_pagu
    refill_count = 0
    refill_dates: list[str] = []
    total_projected_withdrawal = 0
    schedule: list[dict] = []

    for offset, forecast_day in enumerate(forecast_calendar[:days], start=1):
        matching = [
            tid_stats[event]
            for event in forecast_day["events"]
            if event in tid_stats
        ]
        if matching:
            strongest = max(
                matching,
                key=lambda s: (
                    abs(s["uplift_ratio"] - 1.0),
                    s["uplift_ratio"],
                    s["historical_event_periods"],
                ),
            )
            multiplier = float(strongest["uplift_ratio"])
            primary_event = EVENTS[strongest["event_type"]]["label"]
            risk_level = strongest["risk_level"]
        else:
            multiplier = 1.0
            primary_event = None
            risk_level = None

        projected_withdrawal = max(int(round(ratas_harian * multiplier)), 0)
        start_balance = current_balance

        needs_refill = (
            start_balance < refill_threshold
            or start_balance < projected_withdrawal
        )
        if needs_refill:
            refill_amount = max(int(round(pagu_existing - start_balance)), 0)
            balance_after_refill = pagu_existing
            refill_count += 1
            refill_dates.append(forecast_day["date"])
        else:
            refill_amount = 0
            balance_after_refill = start_balance

        end_balance = max(int(round(balance_after_refill - projected_withdrawal)), 0)
        current_balance = float(end_balance)
        total_projected_withdrawal += projected_withdrawal

        schedule.append(
            {
                "day": offset,
                "date": forecast_day["date"],
                "event_labels": forecast_day["event_labels"],
                "primary_event": primary_event,
                "uplift_ratio": round(multiplier, 2) if round(multiplier, 2) != 1.0 else None,
                "risk_level": risk_level,
                "start_balance": int(round(start_balance)),
                "is_refill": needs_refill,
                "refill_amount": refill_amount,
                "projected_withdrawal": projected_withdrawal,
                "end_balance": end_balance,
            }
        )

    return {
        "projection_days": days,
        "refill_threshold_ratio": refill_threshold_ratio,
        "refill_threshold_lmb": int(round(refill_threshold)),
        "pagu_existing": int(round(pagu_existing)),
        "initial_sisa_pagu": int(round(sisa_pagu)),
        "ratas_harian": int(round(ratas_harian)),
        "refill_count": refill_count,
        "refill_dates": refill_dates,
        "next_refill_date": refill_dates[0] if refill_dates else None,
        "total_projected_withdrawal": total_projected_withdrawal,
        "schedule": schedule,
    }


def analyze_spike_risk(
    history: pd.DataFrame,
    forecast_calendar: list[dict],
    as_of_date: date,
    payday_config: str = "25",
    holidays: set[date] | None = None,
) -> dict:
    holidays = holidays or set()
    stats, coverage, latest_date = compute_spike_stats(
        history=history,
        payday_config=payday_config,
        holidays=holidays,
    )
    data_age_days = (
        max((as_of_date - latest_date).days, 0)
        if latest_date is not None
        else None
    )

    alerts_by_key: dict[tuple[str, str], dict] = {}
    for forecast_day in forecast_calendar:
        for event_type in forecast_day["events"]:
            for (tid, historical_event), event_stats in stats.items():
                if historical_event != event_type:
                    continue
                alert_key = (tid, forecast_day["date"])
                alert = alerts_by_key.setdefault(
                    alert_key,
                    {
                        "tid": tid,
                        "date": forecast_day["date"],
                        "event_labels": forecast_day["event_labels"],
                        "historical_signals": [],
                    },
                )
                alert["historical_signals"].append(event_stats)

    alerts = []
    for alert in alerts_by_key.values():
        strongest_signal = max(
            alert["historical_signals"],
            key=lambda signal: (signal["uplift_ratio"], signal["historical_event_periods"]),
        )
        alerts.append(
            {
                **alert,
                "risk_level": strongest_signal["risk_level"],
                "uplift_ratio": strongest_signal["uplift_ratio"],
                "uplift_percent": strongest_signal["uplift_percent"],
                "baseline_median_lmb": strongest_signal["baseline_median_lmb"],
                "event_median_lmb": strongest_signal["event_median_lmb"],
                "historical_event_periods": strongest_signal["historical_event_periods"],
                "evidence_strength": strongest_signal["evidence_strength"],
                "basis_event": EVENTS[strongest_signal["event_type"]]["label"],
                "minimum_required_periods": MIN_EVENT_EPISODES,
            }
        )

    alerts.sort(
        key=lambda alert: (
            0 if alert["risk_level"] == "Tinggi" else 1,
            -alert["uplift_ratio"],
            alert["date"],
            alert["tid"],
        )
    )

    return {
        "analysis_type": "historical_event_median",
        "generated_at": datetime.now(JAKARTA).isoformat(timespec="seconds"),
        "forecast_days": len(forecast_calendar),
        "minimum_uplift_ratio": MIN_UPLIFT_RATIO,
        "minimum_event_periods": MIN_EVENT_EPISODES,
        "source_last_updated": latest_date.isoformat() if latest_date else None,
        "source_data_age_days": data_age_days,
        "source_data_stale": (
            data_age_days is None or data_age_days > STALE_DATA_AFTER_DAYS
        ),
        "historical_event_coverage": coverage,
        "calendar": forecast_calendar,
        "alert_count": len(alerts),
        "alerts": alerts,
        "interpretation": (
            "Peringatan membandingkan median penarikan harian (selisih_lmb) pada hari "
            "kejadian dengan hari non-kejadian per ATM; pengisian ulang kas (refill) "
            "telah dipisahkan melalui reset counter LMB."
        ),
        "holiday_calendar_source": (
            "Cache database jika tersedia, selain itu FALLBACK_HOLIDAYS; "
            "permintaan API tidak dilakukan saat halaman dibuka."
        ),
    }


def load_spike_history(engine) -> pd.DataFrame:
    """Membaca riwayat harian untuk analisis lonjakan dari tabel preprocessing."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", PREPROCESS_TABLE):
        raise ValueError("Nama tabel preprocessing tidak valid.")

    query = text(
        f"""
        SELECT tid, tanggal, selisih_lmb, is_payday, payday_cluster_flag,
               is_weekend, is_holiday, is_near_holiday_3d
        FROM {PREPROCESS_TABLE}
        WHERE tanggal IS NOT NULL
        ORDER BY tid, tanggal
        """
    )
    return pd.read_sql(query, con=engine)


def load_holidays_for_years(engine, years: set[int] | list[int]) -> set[date]:
    """Memuat daftar hari libur nasional untuk sekumpulan tahun dari cache DB / fallback."""
    holidays: set[date] = set()
    for year in sorted({int(year) for year in years}):
        holidays.update(
            get_holidays(
                year,
                engine=engine,
                api_key="",
                country=HOLIDAY_COUNTRY,
            )
        )
    return holidays


def load_spike_alerts(days: int = 3) -> dict:
    if not 1 <= days <= 7:
        raise ValueError("Rentang peringatan harus antara 1 dan 7 hari.")

    engine = get_db_engine()
    try:
        history = load_spike_history(engine)
    except SQLAlchemyError as exc:
        raise RuntimeError(
            f"Riwayat untuk peringatan lonjakan tidak dapat dibaca dari "
            f"tabel '{PREPROCESS_TABLE}'. Pastikan preprocessing sudah dijalankan."
        ) from exc

    today = datetime.now(JAKARTA).date()
    forecast_end = today + timedelta(days=days)
    history_years = (
        pd.to_datetime(history["tanggal"], errors="coerce").dropna().dt.year.unique()
        if "tanggal" in history.columns
        else []
    )
    years = sorted(
        {int(year) for year in history_years}
        | set(range(today.year, forecast_end.year + 1))
    )
    holidays = load_holidays_for_years(engine, years)

    forecast_calendar = build_forecast_calendar(
        start_date=today,
        days=days,
        holidays=holidays,
        payday_config=PAYDAY_DATE,
    )
    return analyze_spike_risk(
        history=history,
        forecast_calendar=forecast_calendar,
        as_of_date=today,
        payday_config=PAYDAY_DATE,
        holidays=holidays,
    )
