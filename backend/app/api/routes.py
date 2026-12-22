"""FastAPI route handlers for SupplySync AI (thin HTTP layer delegating to services)."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas import ApplyShockRequest, CreateSimulationRequest
from app.database.db import get_db
from app.simulation import manager
from app.simulation.scenarios import list_public_scenarios

router = APIRouter(prefix="/api", tags=["SupplySync AI"])


@router.get("/health")
def health_check() -> Dict[str, str]:
    """Backend health check endpoint."""
    return {"status": "ok", "service": "SupplySync AI", "version": "1.0.0"}


@router.get("/scenarios")
def get_scenarios() -> Dict[str, List[Dict[str, Any]]]:
    """List the three public demonstration scenario presets (inputs only)."""
    return {"scenarios": list_public_scenarios()}


@router.get("/simulations")
def list_simulations(db: Session = Depends(get_db)) -> Dict[str, List[Dict[str, Any]]]:
    """List recent persisted simulations."""
    return {"simulations": manager.list_simulations(db)}


@router.post("/simulations", status_code=status.HTTP_201_CREATED)
def create_simulation(
    payload: CreateSimulationRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Create a new persistent simulation session."""
    try:
        overrides = payload.overrides.model_dump(exclude_none=True) if payload.overrides else None
        return manager.create_simulation(
            db=db,
            scenario_key=payload.scenario_key,
            name=payload.name,
            overrides=overrides,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/simulations/{sim_id}/start")
def start_simulation(
    sim_id: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Start initial bilateral negotiations (Stage A -> Stage B -> Allocation -> LP)."""
    try:
        return manager.start_simulation(db=db, sim_id=sim_id)
    except manager.SimulationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except manager.SimulationStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/simulations/{sim_id}/state")
def get_state(
    sim_id: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get public simulation state without exposing private agent thresholds or prices."""
    try:
        return manager.get_simulation_state(db=db, sim_id=sim_id)
    except manager.SimulationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/simulations/{sim_id}/history")
def get_history(
    sim_id: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get chronological negotiation offers and simulation events."""
    try:
        return manager.get_simulation_history(db=db, sim_id=sim_id)
    except manager.SimulationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/simulations/{sim_id}/shock")
def apply_shock(
    sim_id: str,
    payload: ApplyShockRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Apply a judge-controlled supplier inventory reduction shock."""
    try:
        return manager.apply_shock(
            db=db,
            sim_id=sim_id,
            new_stock=payload.new_stock,
            reason=payload.reason,
        )
    except manager.SimulationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except manager.SimulationStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/simulations/{sim_id}/replan")
def replan_simulation(
    sim_id: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Trigger upstream & downstream renegotiation chain after a supply shock."""
    try:
        return manager.replan_simulation(db=db, sim_id=sim_id)
    except manager.SimulationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except manager.SimulationStateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/simulations/{sim_id}/metrics")
def get_metrics(
    sim_id: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Return calculated initial and revised evaluation metrics."""
    try:
        return manager.get_simulation_metrics(db=db, sim_id=sim_id)
    except manager.SimulationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/simulations/{sim_id}/compare")
def get_comparison(
    sim_id: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Compare negotiated outcome against the independent SciPy centralized planner."""
    try:
        return manager.get_simulation_comparison(db=db, sim_id=sim_id)
    except manager.SimulationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/simulations/{sim_id}/reset")
def reset_simulation(
    sim_id: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Safely reset a simulation to its initial pre-negotiation state."""
    try:
        return manager.reset_simulation(db=db, sim_id=sim_id)
    except manager.SimulationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
