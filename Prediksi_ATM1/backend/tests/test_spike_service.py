from datetime import date, timedelta

import pandas as pd

from app.services.spike_service import (
    analyze_spike_risk,
    build_forecast_calendar,
    compute_spike_stats,
    group_spike_stats_by_tid,
    simulate_30d_refill_projection,
    simulate_spike_adjusted_days,
)


def _weekend_history(event_dates, event_usage=200, baseline_usage=100):
    rows = []
    start = date(2026, 1, 1)
    for offset in range(24):
        current_date = start + timedelta(days=offset)
        if current_date.weekday() < 5:
            rows.append(
                {
                    "tid": "ATM-01",
                    "tanggal": current_date,
                    "selisih_lmb": baseline_usage,
                    "is_weekend": 0,
                }
            )
    for event_date in event_dates:
        rows.append(
            {
                "tid": "ATM-01",
                "tanggal": event_date,
                "selisih_lmb": event_usage,
                "is_weekend": 1,
            }
        )
    return pd.DataFrame(rows)


def test_forecast_calendar_marks_weekend_payday_and_payday_window():
    forecast = build_forecast_calendar(
        start_date=date(2026, 10, 22),
        days=3,
        holidays=set(),
    )

    assert forecast[0]["date"] == "2026-10-23"
    assert forecast[0]["events"] == ["payday"]
    assert forecast[1]["events"] == ["payday_window", "weekend"]
    assert forecast[2]["events"] == ["payday_window", "weekend"]


def test_forecast_calendar_marks_national_holiday_and_near_holiday():
    forecast = build_forecast_calendar(
        start_date=date(2026, 5, 26),
        days=3,
        holidays={date(2026, 5, 27)},
    )

    assert "holiday" in forecast[0]["events"]
    assert "holiday_window" in forecast[1]["events"]
    assert "holiday_window" in forecast[2]["events"]


def test_spike_alert_requires_uplift_and_four_independent_event_periods():
    event_dates = [
        date(2026, 1, 3),
        date(2026, 1, 10),
        date(2026, 1, 17),
        date(2026, 1, 24),
    ]
    result = analyze_spike_risk(
        history=_weekend_history(event_dates),
        forecast_calendar=[
            {
                "date": "2026-02-01",
                "events": ["weekend"],
                "event_labels": ["Akhir pekan"],
            }
        ],
        as_of_date=date(2026, 1, 31),
    )

    assert result["alert_count"] == 1
    alert = result["alerts"][0]
    assert alert["tid"] == "ATM-01"
    assert alert["uplift_ratio"] == 2.0
    assert alert["historical_event_periods"] == 4
    assert alert["risk_level"] == "Sedang"
    assert alert["evidence_strength"] == "Rendah"
    assert result["source_data_age_days"] == 7
    assert result["source_data_stale"] is True


def test_weekend_days_from_same_week_count_as_one_event_period():
    event_dates = [
        date(2026, 1, 3),
        date(2026, 1, 4),
        date(2026, 1, 10),
        date(2026, 1, 11),
        date(2026, 1, 17),
        date(2026, 1, 18),
    ]
    result = analyze_spike_risk(
        history=_weekend_history(event_dates),
        forecast_calendar=[
            {
                "date": "2026-02-01",
                "events": ["weekend"],
                "event_labels": ["Akhir pekan"],
            }
        ],
        as_of_date=date(2026, 1, 31),
    )

    weekend_coverage = next(
        item
        for item in result["historical_event_coverage"]
        if item["event_type"] == "weekend"
    )
    assert weekend_coverage["historical_event_periods"] == 3
    assert result["alert_count"] == 0


def test_spike_alert_is_not_created_without_historical_uplift():
    event_dates = [
        date(2026, 1, 3),
        date(2026, 1, 10),
        date(2026, 1, 17),
        date(2026, 1, 24),
    ]
    result = analyze_spike_risk(
        history=_weekend_history(event_dates, event_usage=120),
        forecast_calendar=[
            {
                "date": "2026-02-01",
                "events": ["weekend"],
                "event_labels": ["Akhir pekan"],
            }
        ],
        as_of_date=date(2026, 1, 31),
    )

    assert result["alert_count"] == 0
    assert result["alerts"] == []


def test_simulate_spike_adjusted_days_reduces_remaining_days_on_payday_spike():
    tid_stats = {
        "payday": {
            "event_type": "payday",
            "risk_level": "Tinggi",
            "uplift_ratio": 2.2,
            "historical_event_periods": 6,
        }
    }
    # 2026-10-22 -> besok 2026-10-23 adalah payday (tgl 25 jatuh Minggu, geser ke Jumat 23)
    sim = simulate_spike_adjusted_days(
        base_days=3,
        sisa_pagu=3000,
        ratas_harian=1000,
        start_date=date(2026, 10, 22),
        tid_stats=tid_stats,
        holidays=set(),
        payday_config="25",
    )

    assert sim["adjusted_days"] == 1
    assert sim["spike_risk_level"] == "Tinggi"
    assert sim["spike_uplift_ratio"] == 2.2
    assert sim["spike_event_label"] == "Tanggal gajian"
    assert sim["spike_date"] == "2026-10-23"


def test_simulate_spike_adjusted_days_keeps_base_days_when_no_spike_in_horizon():
    tid_stats = {
        "payday": {
            "event_type": "payday",
            "risk_level": "Tinggi",
            "uplift_ratio": 2.2,
            "historical_event_periods": 6,
        }
    }
    sim = simulate_spike_adjusted_days(
        base_days=3,
        sisa_pagu=3000,
        ratas_harian=1000,
        start_date=date(2026, 10, 10),
        tid_stats=tid_stats,
        holidays=set(),
        payday_config="25",
    )

    assert sim["adjusted_days"] == 3
    assert sim["spike_risk_level"] is None
    assert sim["spike_uplift_ratio"] is None


def test_compute_spike_stats_groups_by_tid():
    event_dates = [
        date(2026, 1, 3),
        date(2026, 1, 10),
        date(2026, 1, 17),
        date(2026, 1, 24),
    ]
    stats, _, latest = compute_spike_stats(_weekend_history(event_dates))
    grouped = group_spike_stats_by_tid(stats)

    assert latest == date(2026, 1, 24)
    assert "ATM-01" in grouped
    assert grouped["ATM-01"]["weekend"]["uplift_ratio"] == 2.0


def test_simulate_30d_refill_projection_triggers_below_30_percent_and_resets_to_pagu():
    result = simulate_30d_refill_projection(
        sisa_pagu=900,
        pagu_existing=4000,
        ratas_harian=1000,
        start_date=date(2026, 12, 2),
        tid_stats=None,
        days=10,
    )

    assert result["refill_threshold_lmb"] == 1200
    assert result["schedule"][0]["is_refill"] is True
    assert result["schedule"][0]["refill_amount"] == 3100
    assert result["schedule"][0]["end_balance"] == 3000
    assert result["refill_count"] >= 3
    assert result["next_refill_date"] == "2026-12-03"
    assert result["total_projected_withdrawal"] == 10000


def test_simulate_30d_refill_projection_applies_spike_uplift_on_event_day():
    tid_stats = {
        "payday": {
            "event_type": "payday",
            "risk_level": "Sedang",
            "uplift_ratio": 2.0,
            "historical_event_periods": 5,
        }
    }
    result = simulate_30d_refill_projection(
        sisa_pagu=4000,
        pagu_existing=4000,
        ratas_harian=500,
        start_date=date(2026, 11, 24),
        tid_stats=tid_stats,
        days=3,
    )

    assert result["schedule"][0]["date"] == "2026-11-25"
    assert result["schedule"][0]["projected_withdrawal"] == 1000
    assert result["schedule"][0]["uplift_ratio"] == 2.0
    assert result["schedule"][1]["projected_withdrawal"] == 500


def test_compute_spike_stats_without_min_ratio_keeps_small_increases_and_decreases():
    event_dates = [
        date(2026, 1, 3),
        date(2026, 1, 10),
        date(2026, 1, 17),
        date(2026, 1, 24),
    ]
    history = _weekend_history(event_dates, event_usage=80, baseline_usage=100)

    default_stats, _, _ = compute_spike_stats(history)
    all_stats, _, _ = compute_spike_stats(history, min_uplift_ratio=None)

    assert default_stats == {}
    assert ("ATM-01", "weekend") in all_stats
    assert all_stats[("ATM-01", "weekend")]["uplift_ratio"] == 0.8

    proj = simulate_30d_refill_projection(
        sisa_pagu=4000,
        pagu_existing=4000,
        ratas_harian=500,
        start_date=date(2026, 12, 4),  # 2026-12-05 adalah Sabtu
        tid_stats={"weekend": all_stats[("ATM-01", "weekend")]},
        days=2,
    )
    assert proj["schedule"][0]["projected_withdrawal"] == 400
    assert proj["schedule"][0]["uplift_ratio"] == 0.8
