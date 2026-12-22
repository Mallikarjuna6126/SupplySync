"""Dynamic multi-agent replanner triggered after a supply chain disruption."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy.orm import Session

from app.agents.manufacturer import ManufacturerAgent
from app.agents.retailer import RetailerAgent
from app.agents.supplier import SupplierAgent
from app.database.models import (
    AgreementRecord,
    NegotiationRecord,
    OfferRecord,
    ShockEventRecord,
    SimulationEventRecord,
    SimulationRecord,
)
from app.negotiation.engine import BilateralNegotiationEngine
from app.negotiation.models import AgreementStatus, BilateralResult, NegotiationStatus


def _persist_bilateral_result(
    db: Session,
    sim_id: str,
    result: BilateralResult,
    is_original: bool,
) -> Tuple[NegotiationRecord, AgreementRecord]:
    """Persist a negotiation session, all its offers, and resulting agreement."""
    neg_record = NegotiationRecord(
        id=result.negotiation_id,
        simulation_id=sim_id,
        stage=result.stage,
        seller_role=result.seller_role,
        buyer_role=result.buyer_role,
        status=result.status.value,
        max_rounds=result.max_rounds,
        rounds_completed=result.rounds_completed,
        agreed_quantity=result.agreed_quantity,
        agreed_unit_price=result.agreed_unit_price,
        agreed_delivery_period=result.agreed_delivery_period,
        fallback_used=result.fallback_used,
        fallback_method=result.fallback_method,
        failure_reason=result.failure_reason,
        is_renegotiation=result.is_renegotiation,
        version=result.version,
        started_at=result.started_at,
        completed_at=result.completed_at,
    )
    db.add(neg_record)

    for offer in result.offers:
        db.add(
            OfferRecord(
                id=offer.offer_id,
                simulation_id=sim_id,
                negotiation_id=result.negotiation_id,
                sender=offer.sender,
                receiver=offer.receiver,
                round_number=offer.round_number,
                quantity=offer.quantity,
                unit_price=offer.unit_price,
                delivery_period=offer.delivery_period,
                status=offer.status.value,
                reason=offer.reason,
                created_at=offer.created_at,
            )
        )

    if result.status == NegotiationStatus.AGREED:
        agr_status = AgreementStatus.ACTIVE.value
        notes = f"Negotiated agreement reached in {result.rounds_completed} round(s)."
    elif result.status == NegotiationStatus.FALLBACK_AGREED:
        agr_status = AgreementStatus.FALLBACK.value
        notes = (
            f"Negotiation failed ({result.failure_reason}); deterministic fallback "
            f"settled {result.agreed_quantity} units."
        )
    else:
        agr_status = AgreementStatus.NO_TRADE.value
        notes = f"No feasible trade agreement: {result.failure_reason}"

    agr_record = AgreementRecord(
        id=str(uuid.uuid4()),
        simulation_id=sim_id,
        negotiation_id=result.negotiation_id,
        stage=result.stage,
        seller_role=result.seller_role,
        buyer_role=result.buyer_role,
        agreed_quantity=result.agreed_quantity,
        agreed_unit_price=result.agreed_unit_price,
        delivery_period=result.agreed_delivery_period,
        status=agr_status,
        version=result.version,
        is_original=is_original,
        fallback_used=result.fallback_used,
        notes=notes,
    )
    db.add(agr_record)
    return neg_record, agr_record


def execute_replanning_chain(
    db: Session,
    sim: SimulationRecord,
    supplier: SupplierAgent,
    manufacturer: ManufacturerAgent,
    retailer: RetailerAgent,
    max_rounds: int,
) -> Dict[str, Any]:
    """Execute the full multi-agent renegotiation chain after a supply shock.

    1. Preserve previous agreements by marking them SUPERSEDED (never deleting).
    2. Re-run Stage A (Supplier <-> Manufacturer) using updated private stock.
    3. Recalculate Manufacturer's feasible production output & cost basis.
    4. Re-run Stage B (Manufacturer <-> Retailer) with the new production limit.
    5. Re-allocate received finished units across Retailer customer segments.
    6. Record the complete renegotiation audit chain.
    """
    new_version = int(sim.current_version) + 1
    engine = BilateralNegotiationEngine(max_rounds=max_rounds)

    # Fetch previous active/affected agreements to supersede cleanly
    prior_agreements: List[AgreementRecord] = (
        db.query(AgreementRecord)
        .filter(
            AgreementRecord.simulation_id == sim.id,
            AgreementRecord.status.in_(
                [
                    AgreementStatus.ACTIVE.value,
                    AgreementStatus.AFFECTED.value,
                    AgreementStatus.FALLBACK.value,
                ]
            ),
        )
        .all()
    )
    prior_by_stage: Dict[str, List[AgreementRecord]] = {"UPSTREAM": [], "DOWNSTREAM": []}
    for agr in prior_agreements:
        prior_by_stage.setdefault(agr.stage, []).append(agr)

    # Step 1: Stage A Renegotiation (Supplier <-> Manufacturer)
    upstream_result = engine.negotiate_upstream(
        supplier=supplier,
        manufacturer=manufacturer,
        is_renegotiation=True,
        version=new_version,
    )
    _, new_up_agr = _persist_bilateral_result(
        db=db, sim_id=sim.id, result=upstream_result, is_original=False
    )

    # Link previous upstream agreements -> SUPERSEDED
    for old in prior_by_stage.get("UPSTREAM", []):
        old.status = AgreementStatus.SUPERSEDED.value
        old.superseded_by_id = new_up_agr.id

    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            event_type="UPSTREAM_RENEGOTIATED",
            actor="SUPPLIER_MANUFACTURER",
            summary=(
                f"Upstream renegotiation (v{new_version}) finished with status "
                f"{upstream_result.status.value}: {upstream_result.agreed_quantity} units"
                + (
                    f" @ ${upstream_result.agreed_unit_price:.2f}"
                    if upstream_result.agreed_unit_price is not None
                    else ""
                )
                + f" ({upstream_result.rounds_completed} rounds)."
            ),
            payload_json={
                "negotiation_id": upstream_result.negotiation_id,
                "status": upstream_result.status.value,
                "agreed_quantity": upstream_result.agreed_quantity,
                "agreed_unit_price": upstream_result.agreed_unit_price,
                "delivery_period": upstream_result.agreed_delivery_period,
                "fallback_used": upstream_result.fallback_used,
            },
        )
    )

    # Step 2: Recalculate Manufacturer's production feasibility from Stage A
    max_producible = manufacturer.update_from_upstream_agreement(
        raw_qty_secured=upstream_result.agreed_quantity,
        raw_unit_price=upstream_result.agreed_unit_price,
        upstream_delivery_period=upstream_result.agreed_delivery_period or 0,
    )

    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            event_type="PRODUCTION_RECALCULATED",
            actor="MANUFACTURER",
            summary=(
                f"Manufacturer recalculated producible finished-product output: "
                f"{max_producible} units (constrained by secured raw materials and capacity)."
            ),
            payload_json={
                "raw_materials_secured": upstream_result.agreed_quantity,
                "max_producible_qty": max_producible,
            },
        )
    )

    # Step 3: Stage B Renegotiation (Manufacturer <-> Retailer)
    downstream_result = engine.negotiate_downstream(
        manufacturer=manufacturer,
        retailer=retailer,
        is_renegotiation=True,
        version=new_version,
    )
    _, new_down_agr = _persist_bilateral_result(
        db=db, sim_id=sim.id, result=downstream_result, is_original=False
    )

    for old in prior_by_stage.get("DOWNSTREAM", []):
        old.status = AgreementStatus.SUPERSEDED.value
        old.superseded_by_id = new_down_agr.id

    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            event_type="DOWNSTREAM_RENEGOTIATED",
            actor="MANUFACTURER_RETAILER",
            summary=(
                f"Downstream renegotiation (v{new_version}) finished with status "
                f"{downstream_result.status.value}: {downstream_result.agreed_quantity} units"
                + (
                    f" @ ${downstream_result.agreed_unit_price:.2f}"
                    if downstream_result.agreed_unit_price is not None
                    else ""
                )
                + f" ({downstream_result.rounds_completed} rounds)."
            ),
            payload_json={
                "negotiation_id": downstream_result.negotiation_id,
                "status": downstream_result.status.value,
                "agreed_quantity": downstream_result.agreed_quantity,
                "agreed_unit_price": downstream_result.agreed_unit_price,
                "delivery_period": downstream_result.agreed_delivery_period,
                "fallback_used": downstream_result.fallback_used,
            },
        )
    )

    # Step 4: Retailer priority-aware allocation
    customer_allocation = retailer.allocate_to_customers(
        downstream_result.agreed_quantity
    )

    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            event_type="CUSTOMER_ALLOCATION_UPDATED",
            actor="RETAILER",
            summary=(
                f"Retailer allocated {customer_allocation['total_allocated']} / "
                f"{customer_allocation['total_demand']} units across customer segments "
                f"(unmet: {customer_allocation['total_unmet']}, "
                f"Jain's fairness: {customer_allocation['fairness_percentage']}%)."
            ),
            payload_json=customer_allocation,
        )
    )

    # Mark pending shock events as replanned
    unreplanned_shocks = (
        db.query(ShockEventRecord)
        .filter(
            ShockEventRecord.simulation_id == sim.id,
            ShockEventRecord.replanned.is_(False),
        )
        .all()
    )
    for sh in unreplanned_shocks:
        sh.replanned = True

    sim.current_version = new_version
    if downstream_result.status == NegotiationStatus.NO_TRADE:
        sim.status = "NO_TRADE"
    elif upstream_result.fallback_used or downstream_result.fallback_used:
        sim.status = "REPLANNED_WITH_FALLBACK"
    else:
        sim.status = "REPLANNED"

    return {
        "version": new_version,
        "upstream_result": upstream_result,
        "downstream_result": downstream_result,
        "upstream_agreement": new_up_agr,
        "downstream_agreement": new_down_agr,
        "customer_allocation": customer_allocation,
        "max_producible_qty": max_producible,
    }
