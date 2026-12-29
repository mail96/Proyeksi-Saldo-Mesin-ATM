from datetime import date, timedelta

import pandas as pd

from app.api.routes import predictions
from app.services import prediction_service


def test_load_balance_history_returns_daily_balance_and_filters_tid(monkeypatch):
    expected_rows = pd.DataFrame(
        [
            {
                "tanggal": pd.Timestamp("2026-10-25"),
                "updated": pd.Timestamp("2026-10-25 08:00:00"),
                "total_lmb": 125000,
                "selisih_lmb": 5000,
            }
        ]
    )
    captured = {}

    def fake_read_sql(query, con, params):
        captured["query"] = str(query)
        captured["params"] = params
        return expected_rows

    monkeypatch.setattr(prediction_service, "get_db_engine", lambda: object())
    monkeypatch.setattr(prediction_service.pd, "read_sql", fake_read_sql)

    result = prediction_service.load_balance_history("ATM-01", days=7)

    assert "FROM preprocessing" in captured["query"]
    assert "ORDER BY tanggal" in captured["query"]
    assert captured["params"]["tid"] == "ATM-01"
    assert captured["params"]["start_date"] == date.today() - timedelta(days=6)
    assert result == [
        {
            "tanggal": "2026-10-25",
            "updated": "2026-10-25 08:00:00",
            "total_lmb": 125000,
            "selisih_lmb": 5000,
        }
    ]


def test_predictions_response_includes_latest_prediction_timestamp(monkeypatch):
    monkeypatch.setattr(
        predictions,
        "load_predictions",
        lambda: [
            {"tid": "ATM-01", "prediksi_at": "2026-10-25 10:00:00"},
            {"tid": "ATM-02", "prediksi_at": "2026-10-25 11:00:00"},
        ],
    )

    result = predictions.list_predictions()

    assert result["count"] == 2
    assert result["last_updated"] == "2026-10-25 11:00:00"


def test_spike_alerts_endpoint_uses_requested_forecast_horizon(monkeypatch):
    monkeypatch.setattr(
        predictions,
        "load_spike_alerts",
        lambda days: {"forecast_days": days, "alerts": []},
    )

    result = predictions.list_spike_alerts(days=3)

    assert result == {"forecast_days": 3, "alerts": []}


def test_prediction_projection_endpoint_returns_30d_schedule(monkeypatch):
    monkeypatch.setattr(
        predictions,
        "load_tid_projection",
        lambda tid, days: {
            "tid": tid,
            "projection_days": days,
            "refill_count": 5,
            "schedule": [],
        },
    )

    result = predictions.prediction_projection("401", days=30)

    assert result["tid"] == "401"
    assert result["projection_days"] == 30
    assert result["refill_count"] == 5
