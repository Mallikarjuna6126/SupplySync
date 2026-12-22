"""Dynamic shock handler that modifies persistent supplier state and checks contracts."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple
import uuid

from sqlalchemy.orm import Session

from app.agents.supplier import SupplierAgent
from app.database.models import (
    AgentStateRecord,
    AgreementRecord,
    ShockEventRecord,
    SimulationEventRecord,
    SimulationRecord,
)
from app.negotiation.models import AgreementStatus


def apply_supplier_stock_shock(
    db: Session,
    sim: SimulationRecord,
    supplier_record: AgentStateRecord,
    supplier_agent: SupplierAgent,
    new_stock: int,
    reason: str = "Judge-triggered sudden inventory shortage",
) -> Tuple[ShockEventRecord, List[str]]:
    """Apply a real state-changing inventory shock to the supplier agent.

    Steps:
    1. Validate requested new stock against hard bounds.
    2. Update supplier's private inventory state and persist to SQLite.
    3. Check all current active/fallback agreements for feasibility.
    4. Mark infeasible agreements as AFFECTED (preserving originals!).
    5. Record a persistent ShockEventRecord and SimulationEventRecord.
    """
    if new_stock < 0:
        raise ValueError("New supplier stock cannot be negative.")
    initial_stock = int(supplier_agent.get_private_snapshot().get("initial_stock", 0))
    if initial_stock > 0 and new_stock > initial_stock:
        raise ValueError(
            f"Shock stock reduction must be <= initial stock ({initial_stock})."
        )

    previous_stock = supplier_agent.get_available_stock()
    if new_stock >= previous_stock:
        raise ValueError(
            f"New stock ({new_stock}) must be lower than current stock ({previous_stock}) to apply a shortage shock."
        )

    # 1. Update supplier's real private state
    updated_stock = supplier_agent.apply_inventory_shock(new_stock)
    supplier_record.private_state_json = supplier_agent.get_private_snapshot()
    supplier_record.status = supplier_agent.status

    # 2. Check existing active/fallback agreements for feasibility
    latest_agreements: List[AgreementRecord] = (
        db.query(AgreementRecord)
        .filter(
            AgreementRecord.simulation_id == sim.id,
            AgreementRecord.status.in_(
                [AgreementStatus.ACTIVE.value, AgreementStatus.FALLBACK.value]
            ),
        )
        .order_by(AgreementRecord.version.desc())
        .all()
    )

    affected_ids: List[str] = []
    upstream_affected = False

    # Check upstream first
    for agr in latest_agreements:
        if agr.stage == "UPSTREAM":
            if agr.agreed_quantity > updated_stock:
                agr.status = AgreementStatus.AFFECTED.value
                agr.notes = (
                    f"Affected by supplier stock reduction ({previous_stock} -> {updated_stock} units); "
                    f"agreed quantity ({agr.agreed_quantity}) is no longer feasible."
                )
                affected_ids.append(agr.id)
                upstream_affected = True

    # Propagate feasibility impact downstream
    mfg_yield = float(
        sim.config_json.get("manufacturer", {}).get("production_yield", 1.0)
    )
    max_possible_finished = int(updated_stock * max(0.01, mfg_yield))

    for agr in latest_agreements:
        if agr.stage == "DOWNSTREAM":
            if upstream_affected or agr.agreed_quantity > max_possible_finished:
                agr.status = AgreementStatus.AFFECTED.value
                agr.notes = (
                    f"Downstream agreement affected by upstream supply shortage "
                    f"(supplier stock reduced to {updated_stock} units)."
                )
                affected_ids.append(agr.id)

    shock = ShockEventRecord(
        id=str(uuid.uuid4()),
        simulation_id=sim.id,
        event_type="SUPPLIER_STOCK_REDUCTION",
        previous_stock=previous_stock,
        new_stock=updated_stock,
        affected_agreement_ids_json=affected_ids,
        reason=reason.strip() if reason else "Supplier inventory shock",
        replanned=False,
    )
    db.add(shock)

    sim.shock_applied = True
    sim.status = "SHOCK_APPLIED"

    event = SimulationEventRecord(
        id=str(uuid.uuid4()),
        simulation_id=sim.id,
        event_type="SHOCK_APPLIED",
        actor="JUDGE",
        summary=(
            f"Supplier inventory reduced from {previous_stock} to {updated_stock} units. "
            f"{len(affected_ids)} agreement(s) marked AFFECTED and queued for replanning."
        ),
        payload_json={
            "shock_id": shock.id,
            "previous_stock": previous_stock,
            "new_stock": updated_stock,
            "affected_agreement_ids": affected_ids,
            "reason": shock.reason,
        },
    )
    db.add(event)

    return shock, affected_ids
