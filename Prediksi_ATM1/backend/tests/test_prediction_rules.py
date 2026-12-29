import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import date, timedelta

from scripts.predict_realtime import (
    apply_business_rule_fallback,
    apply_spike_integration,
    assign_threshold,
    business_rule_days,
    status_from_hari,
)


def test_business_rule_days_zero_when_remaining_balance_below_daily_average():
    assert business_rule_days(748, 2989) == 0


def test_business_rule_days_casts_to_int_without_double_decrement():
    assert business_rule_days(250, 100) == 2
    assert business_rule_days(3952, 1376) == 2


def test_assign_threshold_uses_three_status_levels():
    df = pd.DataFrame({"prediksi_hari": [0, 1, 2, 3, 4]})

    result = assign_threshold(df)

    assert result["threshold"].tolist() == [
        "🔴 Kritis",
        "🔴 Kritis",
        "🟠 Waspada",
        "🟠 Waspada",
        "🟢 Aman",
    ]


def test_status_from_hari_has_single_source_of_truth():
    assert status_from_hari(0) == "🔴 Kritis"
    assert status_from_hari(1) == "🔴 Kritis"
    assert status_from_hari(2) == "🟠 Waspada"
    assert status_from_hari(3) == "🟠 Waspada"
    assert status_from_hari(4) == "🟢 Aman"
    assert status_from_hari(None) == "🟢 Aman"


def test_apply_business_rule_fallback_keeps_model_prediction_without_override():
    df = pd.DataFrame(
        {
            "prediksi_hari": [10],
            "sisa_pagu": [5000],
            "ratas_harian": [1000],
            "updated": [pd.Timestamp("2026-09-10")],
        }
    )

    result = apply_business_rule_fallback(df)

    assert result["prediksi_hari"].iloc[0] == 10
    assert result["threshold"].iloc[0] == "🟢 Aman"


def test_apply_business_rule_fallback_keeps_model_if_rule_differs_significantly():
    df = pd.DataFrame(
        {
            "prediksi_hari": [3],
            "sisa_pagu": [4000],
            "ratas_harian": [1000],
            "updated": [pd.Timestamp("2026-09-10")],
        }
    )

    result = apply_business_rule_fallback(df)

    assert result["prediksi_hari"].iloc[0] == 3
    assert result["threshold"].iloc[0] == "🟠 Waspada"


def test_apply_spike_integration_updates_days_date_and_status():
    history_rows = []
    start = date(2026, 1, 1)
    for offset in range(20):
        d = start + timedelta(days=offset)
        if d.weekday() < 5:
            history_rows.append(
                {
                    "tid": "ATM-01",
                    "tanggal": d,
                    "selisih_lmb": 1000,
                    "is_weekend": 0,
                }
            )
    for weekend_day in [
        date(2026, 1, 3),
        date(2026, 1, 10),
        date(2026, 1, 17),
        date(2026, 1, 24),
        date(2026, 1, 31),
        date(2026, 2, 7),
    ]:
        history_rows.append(
            {
                "tid": "ATM-01",
                "tanggal": weekend_day,
                "selisih_lmb": 2200,
                "is_weekend": 1,
            }
        )

    # Jumat 2026-10-23 -> besok Sabtu 2026-10-24 (akhir pekan dengan uplift 2.2x)
    df_pred = pd.DataFrame(
        [
            {
                "tid": "ATM-01",
                "updated": pd.Timestamp("2026-10-23 12:00:00"),
                "sisa_pagu": 3000,
                "ratas_harian": 1000,
                "prediksi_hari": 3,
            }
        ]
    )

    result = apply_spike_integration(
        df_pred,
        spike_history=pd.DataFrame(history_rows),
        holidays=set(),
    )

    assert result["prediksi_hari_model"].iloc[0] == 3
    assert result["prediksi_hari"].iloc[0] == 1
    assert result["tanggal_habis"].iloc[0] == "24-10-2026"
    assert result["threshold"].iloc[0] == "🔴 Kritis"
    assert result["spike_risk_level"].iloc[0] == "Tinggi"
    assert result["spike_uplift_ratio"].iloc[0] == 2.2
    assert result["spike_event_label"].iloc[0] == "Akhir pekan"
    assert result["spike_date"].iloc[0] == "2026-10-24"
