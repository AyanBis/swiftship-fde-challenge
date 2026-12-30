"""FastAPI routes for Control Tower and Data Contract Drift diagnostics."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.diagnostics.control_tower import (
    build_control_tower_summary,
    detect_data_contract_drift,
)

router = APIRouter(prefix="/diagnostics", tags=["Diagnostics"])


@router.get(
    "/control-tower",
    summary="Logistics Operations Control Tower feed health and risk summary",
)
def get_control_tower(
    reference_time: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    return build_control_tower_summary(db, reference_time=reference_time)


@router.get(
    "/drift",
    summary="Data contract drift detection across batches and quarantined records",
)
def get_data_contract_drift(db: Session = Depends(get_db)) -> dict:
    return detect_data_contract_drift(db)
