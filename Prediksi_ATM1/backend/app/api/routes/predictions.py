import logging

from fastapi import APIRouter, HTTPException, Query

from app.services.prediction_service import (
    get_prediction_by_tid,
    load_balance_history,
    load_predictions,
    load_tid_projection,
)
from app.services.spike_service import load_spike_alerts

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["prediction"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/predictions")
def list_predictions() -> dict:
    try:
        data = load_predictions()
        return {
            "count": len(data),
            "last_updated": max(
                (row["prediksi_at"] for row in data if row.get("prediksi_at")),
                default=None,
            ),
            "data": data,
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/spike-alerts")
def list_spike_alerts(
    days: int = Query(default=3, ge=1, le=7),
) -> dict:
    try:
        return load_spike_alerts(days)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/predictions/{tid}")
def prediction_by_tid(tid: str) -> dict:
    try:
        result = get_prediction_by_tid(tid)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"Prediksi untuk TID {tid} tidak ditemukan",
        )

    return result


@router.get("/predictions/{tid}/history")
def prediction_history(
    tid: str,
    days: int = Query(default=7, ge=1, le=30),
) -> dict:
    try:
        data = load_balance_history(tid, days)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "tid": tid,
        "days": days,
        "count": len(data),
        "data": data,
    }


@router.get("/predictions/{tid}/projection")
def prediction_projection(
    tid: str,
    days: int = Query(default=30, ge=1, le=90),
) -> dict:
    try:
        result = load_tid_projection(tid, days)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"Prediksi untuk TID {tid} tidak ditemukan",
        )

    return result
