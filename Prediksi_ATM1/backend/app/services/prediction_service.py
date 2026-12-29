import os
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.services.spike_service import (
    build_forecast_calendar,
    compute_spike_stats,
    group_spike_stats_by_tid,
    load_holidays_for_years,
    load_spike_history,
    simulate_30d_refill_projection,
)
from config.config import PAYDAY_DATE, get_db_engine

PREDICTION_TABLE = "hasil_prediksi"
PREPROCESS_TABLE = os.getenv("PREPROCESS_TABLE") or "preprocessing"
JAKARTA = ZoneInfo("Asia/Jakarta")

# Kolom datetime yang perlu dikonversi ke string agar JSON-serializable
_DATETIME_COLS = ["updated", "prediksi_at"]
_DATETIME_FMT  = "%Y-%m-%d %H:%M:%S"


def _serialize_row(row: dict) -> dict:
    """Konversi Timestamp, NaT, NaN dan tipe non-serializable ke tipe Python native."""
    import math
    result = {}
    for k, v in row.items():
        # NaT (Not a Time) — pandas sentinel untuk datetime kosong
        if v is pd.NaT:
            result[k] = None
        elif isinstance(v, pd.Timestamp):
            date_format = "%Y-%m-%d" if k == "tanggal" else _DATETIME_FMT
            result[k] = v.strftime(date_format) if not pd.isnull(v) else None
        elif isinstance(v, datetime):
            date_format = "%Y-%m-%d" if k == "tanggal" else _DATETIME_FMT
            result[k] = v.strftime(date_format)
        elif isinstance(v, date):
            result[k] = v.isoformat()
        elif hasattr(v, "item"):
            # numpy int/float → Python native
            native = v.item()
            # float NaN → None
            result[k] = None if isinstance(native, float) and math.isnan(native) else native
        elif isinstance(v, float) and math.isnan(v):
            result[k] = None
        else:
            result[k] = v
    return result


def _parse_snapshot_date(value) -> date:
    if value:
        parsed = pd.to_datetime(value, errors="coerce")
        if not pd.isna(parsed):
            return parsed.date()
    return datetime.now(JAKARTA).date()


def _load_projection_context(
    engine,
    snapshot_dates: list[date],
    days: int = 30,
) -> tuple[dict[str, dict[str, dict]], set[date]]:
    """Muat statistik lonjakan historis dan daftar libur untuk simulasi proyeksi."""
    years: set[int] = set()
    for snap_date in snapshot_dates:
        years.add(snap_date.year)
        years.add((snap_date + timedelta(days=days)).year)
    if not years:
        today = datetime.now(JAKARTA).date()
        years = {today.year, (today + timedelta(days=days)).year}

    try:
        holidays = load_holidays_for_years(engine, years)
    except Exception:
        holidays = set()

    try:
        history = load_spike_history(engine)
        if not history.empty and "tanggal" in history.columns:
            hist_years = (
                pd.to_datetime(history["tanggal"], errors="coerce")
                .dropna()
                .dt.year
                .unique()
            )
            extra_years = {int(y) for y in hist_years} - years
            if extra_years:
                holidays |= load_holidays_for_years(engine, extra_years)
        stats, _, _ = compute_spike_stats(
            history=history,
            payday_config=PAYDAY_DATE,
            holidays=holidays,
            min_uplift_ratio=None,
        )
        return group_spike_stats_by_tid(stats), holidays
    except Exception:
        return {}, holidays


def load_predictions() -> list[dict]:
    """Membaca seluruh hasil prediksi dari tabel MySQL beserta ringkasan proyeksi 30 hari."""
    try:
        engine = get_db_engine()
        df = pd.read_sql(f"SELECT * FROM {PREDICTION_TABLE}", con=engine)
        rows = [_serialize_row(row) for row in df.to_dict(orient="records")]
    except Exception as exc:
        raise FileNotFoundError(
            f"Tabel '{PREDICTION_TABLE}' tidak ditemukan atau belum dibuat. "
            "Jalankan predict_realtime.py atau train_model.py terlebih dahulu."
        ) from exc

    if not rows:
        return rows

    snapshot_dates = [_parse_snapshot_date(r.get("updated")) for r in rows]
    stats_by_tid, holidays = _load_projection_context(engine, snapshot_dates, days=30)
    calendar_cache: dict[date, list[dict]] = {}

    for row, snap_date in zip(rows, snapshot_dates):
        if snap_date not in calendar_cache:
            calendar_cache[snap_date] = build_forecast_calendar(
                start_date=snap_date,
                days=30,
                holidays=holidays,
                payday_config=PAYDAY_DATE,
            )
        tid_key = str(row.get("tid") or "").strip()
        proj = simulate_30d_refill_projection(
            sisa_pagu=row.get("sisa_pagu") or 0,
            pagu_existing=row.get("pagu_existing") or 0,
            ratas_harian=row.get("ratas_harian") or 0,
            start_date=snap_date,
            tid_stats=stats_by_tid.get(tid_key),
            holidays=holidays,
            payday_config=PAYDAY_DATE,
            days=30,
            forecast_calendar=calendar_cache[snap_date],
        )
        row["proj_30d_refill_count"] = proj["refill_count"]
        row["proj_30d_next_refill_date"] = proj["next_refill_date"]
        row["proj_30d_total_lmb"] = proj["total_projected_withdrawal"]

    return rows


def load_tid_projection(tid: str, days: int = 30) -> dict | None:
    """Menghasilkan proyeksi pengisian kas harian 30 hari untuk satu TID."""
    record = get_prediction_by_tid(tid)
    if record is None:
        return None

    engine = get_db_engine()
    snap_date = _parse_snapshot_date(record.get("updated"))
    stats_by_tid, holidays = _load_projection_context(engine, [snap_date], days=days)
    tid_key = str(record.get("tid") or tid).strip()

    projection = simulate_30d_refill_projection(
        sisa_pagu=record.get("sisa_pagu") or 0,
        pagu_existing=record.get("pagu_existing") or 0,
        ratas_harian=record.get("ratas_harian") or 0,
        start_date=snap_date,
        tid_stats=stats_by_tid.get(tid_key),
        holidays=holidays,
        payday_config=PAYDAY_DATE,
        days=days,
    )
    return {
        "tid": tid_key,
        "snapshot_date": snap_date.isoformat(),
        **projection,
    }


def get_prediction_by_tid(tid: str) -> dict | None:
    """Mengambil satu record prediksi berdasarkan TID."""
    try:
        engine = get_db_engine()
        df = pd.read_sql(
            f"SELECT * FROM {PREDICTION_TABLE} WHERE tid = %(tid)s",
            con=engine,
            params={"tid": tid},
        )
        if df.empty:
            return None
        return _serialize_row(df.iloc[0].to_dict())
    except Exception as exc:
        raise FileNotFoundError(
            f"Tabel '{PREDICTION_TABLE}' tidak ditemukan atau belum dibuat. "
            "Jalankan predict_realtime.py atau train_model.py terlebih dahulu."
        ) from exc


def load_balance_history(tid: str, days: int = 7) -> list[dict]:
    """Membaca saldo harian aktual per TID dari tabel preprocessing."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", PREPROCESS_TABLE):
        raise ValueError("Nama tabel preprocessing tidak valid.")

    start_date = date.today() - timedelta(days=days - 1)
    query = text(
        f"""
        SELECT tanggal, updated, total_lmb, selisih_lmb
        FROM {PREPROCESS_TABLE}
        WHERE tid = :tid AND tanggal >= :start_date
        ORDER BY tanggal
        """
    )

    try:
        engine = get_db_engine()
        df = pd.read_sql(
            query,
            con=engine,
            params={"tid": tid, "start_date": start_date},
        )
        return [_serialize_row(row) for row in df.to_dict(orient="records")]
    except SQLAlchemyError as exc:
        raise FileNotFoundError(
            f"Riwayat saldo tidak dapat dibaca dari tabel '{PREPROCESS_TABLE}'. "
            "Pastikan preprocessing sudah dijalankan."
        ) from exc
