"""Simulation orchestration manager bridging agents, negotiation, optimizer, and DB."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy.orm import Session

from app.agents.manufacturer import ManufacturerAgent
from app.agents.retailer import DemandSegment, RetailerAgent
from app.agents.supplier import SupplierAgent
from app.database.models import (
    AgentStateRecord,
    AgreementRecord,
    MetricSnapshotRecord,
    NegotiationRecord,
    OfferRecord,
    PlannerResultRecord,
    ShockEventRecord,
    SimulationEventRecord,
    SimulationRecord,
)
from app.metrics.calculator import compute_simulation_metrics
from app.negotiation.engine import BilateralNegotiationEngine
from app.negotiation.models import AgreementStatus, NegotiationStatus
from app.negotiation.utility import UtilityWeights
from app.optimization.centralized_planner import solve_centralized_plan
from app.simulation.replanner import _persist_bilateral_result, execute_replanning_chain
from app.simulation.scenarios import get_scenario_preset
from app.simulation.shock_handler import apply_supplier_stock_shock


class SimulationNotFoundError(Exception):
    """Raised when a simulation UUID does not exist."""


class SimulationStateError(Exception):
    """Raised when an operation is invalid for the simulation's current state."""


def _build_agents_from_config(
    sim_id: str, config: Dict[str, Any]
) -> Tuple[SupplierAgent, ManufacturerAgent, RetailerAgent]:
    """Instantiate fresh autonomous agents from a scenario configuration dict."""
    s_cfg = config["supplier"]
    m_cfg = config["manufacturer"]
    r_cfg = config["retailer"]

    sw = s_cfg.get("weights", {})
    supplier = SupplierAgent(
        agent_id=f"{sim_id}:supplier",
        available_stock=int(s_cfg["available_stock"]),
        production_cost=float(s_cfg["production_cost"]),
        reservation_price=float(s_cfg["reservation_price"]),
        aspiration_price=float(s_cfg["aspiration_price"]),
        min_delivery_period=int(s_cfg.get("min_delivery_period", 2)),
        preferred_delivery_period=int(s_cfg.get("preferred_delivery_period", 5)),
        weights=UtilityWeights(
            price=float(sw.get("price", 0.55)),
            quantity=float(sw.get("quantity", 0.25)),
            delivery=float(sw.get("delivery", 0.20)),
        ),
        acceptance_threshold=float(s_cfg.get("acceptance_threshold", 0.62)),
        concession_power=float(s_cfg.get("concession_power", 1.25)),
    )

    mbw = m_cfg.get("buy_weights", {})
    msw = m_cfg.get("sell_weights", {})
    manufacturer = ManufacturerAgent(
        agent_id=f"{sim_id}:manufacturer",
        production_capacity=int(m_cfg["production_capacity"]),
        target_raw_material_qty=int(m_cfg["target_raw_material_qty"]),
        manufacturing_cost=float(m_cfg["manufacturing_cost"]),
        buy_reservation_price=float(m_cfg["buy_reservation_price"]),
        buy_aspiration_price=float(m_cfg["buy_aspiration_price"]),
        sell_reservation_price=float(m_cfg["sell_reservation_price"]),
        sell_aspiration_price=float(m_cfg["sell_aspiration_price"]),
        min_margin=float(m_cfg.get("min_margin", 8.0)),
        production_yield=float(m_cfg.get("production_yield", 1.0)),
        buy_preferred_delivery=int(m_cfg.get("buy_preferred_delivery", 2)),
        buy_max_delivery=int(m_cfg.get("buy_max_delivery", 6)),
        sell_min_delivery=int(m_cfg.get("sell_min_delivery", 3)),
        sell_preferred_delivery=int(m_cfg.get("sell_preferred_delivery", 6)),
        buy_weights=UtilityWeights(
            price=float(mbw.get("price", 0.50)),
            quantity=float(mbw.get("quantity", 0.35)),
            delivery=float(mbw.get("delivery", 0.15)),
        ),
        sell_weights=UtilityWeights(
            price=float(msw.get("price", 0.55)),
            quantity=float(msw.get("quantity", 0.25)),
            delivery=float(msw.get("delivery", 0.20)),
        ),
        buy_acceptance_threshold=float(m_cfg.get("buy_acceptance_threshold", 0.60)),
        sell_acceptance_threshold=float(m_cfg.get("sell_acceptance_threshold", 0.60)),
        buy_concession_power=float(m_cfg.get("buy_concession_power", 1.10)),
        sell_concession_power=float(m_cfg.get("sell_concession_power", 1.20)),
    )

    rw = r_cfg.get("weights", {})
    segments = [
        DemandSegment(
            name=str(seg["name"]),
            demand=int(seg["demand"]),
            priority_weight=float(seg.get("priority_weight", 1.0)),
            unmet_penalty=float(seg.get("unmet_penalty", 80.0)),
        )
        for seg in r_cfg["segments"]
    ]
    retailer = RetailerAgent(
        agent_id=f"{sim_id}:retailer",
        segments=segments,
        buy_reservation_price=float(r_cfg["buy_reservation_price"]),
        buy_aspiration_price=float(r_cfg["buy_aspiration_price"]),
        distribution_cost=float(r_cfg.get("distribution_cost", 5.0)),
        preferred_delivery_period=int(r_cfg.get("preferred_delivery_period", 3)),
        max_delivery_period=int(r_cfg.get("max_delivery_period", 7)),
        weights=UtilityWeights(
            price=float(rw.get("price", 0.45)),
            quantity=float(rw.get("quantity", 0.40)),
            delivery=float(rw.get("delivery", 0.15)),
        ),
        acceptance_threshold=float(r_cfg.get("acceptance_threshold", 0.58)),
        concession_power=float(r_cfg.get("concession_power", 1.0)),
    )

    return supplier, manufacturer, retailer


def _restore_agents_from_db(
    db: Session, sim: SimulationRecord
) -> Tuple[
    Dict[str, AgentStateRecord],
    SupplierAgent,
    ManufacturerAgent,
    RetailerAgent,
]:
    """Rehydrate autonomous agents using their persisted private state records."""
    records: List[AgentStateRecord] = (
        db.query(AgentStateRecord)
        .filter(AgentStateRecord.simulation_id == sim.id)
        .all()
    )
    by_role = {r.role: r for r in records}

    supplier, manufacturer, retailer = _build_agents_from_config(sim.id, sim.config_json)

    # Restore supplier private inventory and stats
    if "SUPPLIER" in by_role:
        rec = by_role["SUPPLIER"]
        ps = rec.private_state_json
        supplier._private_initial_stock = int(ps.get("initial_stock", supplier._private_initial_stock))
        supplier._private_available_stock = int(ps.get("available_stock", supplier._private_available_stock))
        supplier.status = rec.status
        supplier.proposals_sent = rec.proposals_sent
        supplier.offers_accepted = rec.offers_accepted
        supplier.offers_rejected = rec.offers_rejected
        supplier.counteroffers_sent = rec.counteroffers_sent
        supplier.current_negotiation_id = rec.current_negotiation_id

    if "MANUFACTURER" in by_role:
        rec = by_role["MANUFACTURER"]
        ps = rec.private_state_json
        manufacturer._private_raw_materials_secured = int(ps.get("raw_materials_secured", 0))
        manufacturer._private_raw_unit_price = ps.get("raw_unit_price")
        manufacturer.status = rec.status
        manufacturer.proposals_sent = rec.proposals_sent
        manufacturer.offers_accepted = rec.offers_accepted
        manufacturer.offers_rejected = rec.offers_rejected
        manufacturer.counteroffers_sent = rec.counteroffers_sent
        manufacturer.current_negotiation_id = rec.current_negotiation_id

    if "RETAILER" in by_role:
        rec = by_role["RETAILER"]
        retailer.status = rec.status
        retailer.proposals_sent = rec.proposals_sent
        retailer.offers_accepted = rec.offers_accepted
        retailer.offers_rejected = rec.offers_rejected
        retailer.counteroffers_sent = rec.counteroffers_sent
        retailer.current_negotiation_id = rec.current_negotiation_id

    return by_role, supplier, manufacturer, retailer


def _sync_agent_records(
    by_role: Dict[str, AgentStateRecord],
    supplier: SupplierAgent,
    manufacturer: ManufacturerAgent,
    retailer: RetailerAgent,
) -> None:
    """Persist updated agent counters and private snapshots back to SQLAlchemy records."""
    mapping = [
        ("SUPPLIER", supplier),
        ("MANUFACTURER", manufacturer),
        ("RETAILER", retailer),
    ]
    for role, agent in mapping:
        rec = by_role[role]
        rec.status = agent.status
        rec.private_state_json = agent.get_private_snapshot()
        rec.proposals_sent = agent.proposals_sent
        rec.offers_accepted = agent.offers_accepted
        rec.offers_rejected = agent.offers_rejected
        rec.counteroffers_sent = agent.counteroffers_sent
        rec.current_negotiation_id = agent.current_negotiation_id


def _get_simulation_or_raise(db: Session, sim_id: str) -> SimulationRecord:
    sim = db.query(SimulationRecord).filter(SimulationRecord.id == sim_id).first()
    if sim is None:
        raise SimulationNotFoundError(f"Simulation '{sim_id}' not found.")
    return sim


def _agreement_to_public_dict(agr: AgreementRecord) -> Dict[str, Any]:
    return {
        "agreement_id": agr.id,
        "negotiation_id": agr.negotiation_id,
        "stage": agr.stage,
        "seller_role": agr.seller_role,
        "buyer_role": agr.buyer_role,
        "agreed_quantity": int(agr.agreed_quantity),
        "agreed_unit_price": (
            round(float(agr.agreed_unit_price), 2)
            if agr.agreed_unit_price is not None
            else None
        ),
        "delivery_period": agr.delivery_period,
        "status": agr.status,
        "version": int(agr.version),
        "is_original": bool(agr.is_original),
        "fallback_used": bool(agr.fallback_used),
        "superseded_by_id": agr.superseded_by_id,
        "notes": agr.notes,
        "created_at": agr.created_at.isoformat() if agr.created_at else None,
    }


def _neg_to_public_dict(
    neg: NegotiationRecord, offers: List[OfferRecord]
) -> Dict[str, Any]:
    return {
        "negotiation_id": neg.id,
        "stage": neg.stage,
        "seller_role": neg.seller_role,
        "buyer_role": neg.buyer_role,
        "status": neg.status,
        "max_rounds": int(neg.max_rounds),
        "rounds_completed": int(neg.rounds_completed),
        "agreed_quantity": int(neg.agreed_quantity),
        "agreed_unit_price": (
            round(float(neg.agreed_unit_price), 2)
            if neg.agreed_unit_price is not None
            else None
        ),
        "agreed_delivery_period": neg.agreed_delivery_period,
        "fallback_used": bool(neg.fallback_used),
        "fallback_method": neg.fallback_method,
        "failure_reason": neg.failure_reason,
        "is_renegotiation": bool(neg.is_renegotiation),
        "version": int(neg.version),
        "offer_count": len(offers),
        "started_at": neg.started_at,
        "completed_at": neg.completed_at,
        "offers": [
            {
                "offer_id": o.id,
                "negotiation_id": o.negotiation_id,
                "sender": o.sender,
                "receiver": o.receiver,
                "round_number": int(o.round_number),
                "quantity": int(o.quantity),
                "unit_price": round(float(o.unit_price), 2),
                "delivery_period": int(o.delivery_period),
                "status": o.status,
                "reason": o.reason,
                "created_at": o.created_at,
            }
            for o in offers
        ],
    }


def _run_and_persist_planner(
    db: Session,
    sim: SimulationRecord,
    supplier_stock: int,
    phase: str,
    version: int,
) -> Dict[str, Any]:
    cfg = sim.config_json
    planner_result = solve_centralized_plan(
        supplier_available_stock=supplier_stock,
        supplier_unit_cost=float(cfg["supplier"]["production_cost"]),
        manufacturer_capacity=int(cfg["manufacturer"]["production_capacity"]),
        manufacturer_unit_cost=float(cfg["manufacturer"]["manufacturing_cost"]),
        production_yield=float(cfg["manufacturer"].get("production_yield", 1.0)),
        retailer_distribution_cost=float(cfg["retailer"].get("distribution_cost", 5.0)),
        segments=cfg["retailer"]["segments"],
    )
    db.add(
        PlannerResultRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            phase=phase,
            version=version,
            result_json=planner_result,
        )
    )
    return planner_result


def _apply_custom_overrides(
    base_cfg: Dict[str, Any], overrides: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """Safely merge judge-provided public scenario inputs into a preset config."""
    cfg = deepcopy(base_cfg)
    if not overrides:
        return cfg

    if overrides.get("max_rounds") is not None:
        cfg["max_rounds"] = max(1, min(30, int(overrides["max_rounds"])))
    if overrides.get("supplier_stock") is not None:
        cfg["supplier"]["available_stock"] = max(0, int(overrides["supplier_stock"]))
    if overrides.get("supplier_production_cost") is not None:
        cfg["supplier"]["production_cost"] = max(0.0, float(overrides["supplier_production_cost"]))
    if overrides.get("supplier_reservation_price") is not None:
        res = max(0.0, float(overrides["supplier_reservation_price"]))
        cfg["supplier"]["reservation_price"] = res
        cfg["supplier"]["aspiration_price"] = max(
            float(cfg["supplier"]["aspiration_price"]), res + 5.0
        )
    if overrides.get("manufacturer_requirement") is not None:
        cfg["manufacturer"]["target_raw_material_qty"] = max(
            1, int(overrides["manufacturer_requirement"])
        )
    if overrides.get("manufacturer_capacity") is not None:
        cfg["manufacturer"]["production_capacity"] = max(
            1, int(overrides["manufacturer_capacity"])
        )
    if overrides.get("manufacturer_cost") is not None:
        cfg["manufacturer"]["manufacturing_cost"] = max(
            0.0, float(overrides["manufacturer_cost"])
        )
    if overrides.get("essential_demand") is not None:
        for s in cfg["retailer"]["segments"]:
            if s["name"] == "essential":
                s["demand"] = max(0, int(overrides["essential_demand"]))
    if overrides.get("standard_demand") is not None:
        for s in cfg["retailer"]["segments"]:
            if s["name"] == "standard":
                s["demand"] = max(0, int(overrides["standard_demand"]))
    if overrides.get("discretionary_demand") is not None:
        for s in cfg["retailer"]["segments"]:
            if s["name"] == "discretionary":
                s["demand"] = max(0, int(overrides["discretionary_demand"]))

    return cfg


def create_simulation(
    db: Session,
    scenario_key: str = "sudden_shortage",
    name: Optional[str] = None,
    overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Create a new persisted simulation with isolated private agent states."""
    base_cfg = get_scenario_preset(scenario_key)
    cfg = _apply_custom_overrides(base_cfg, overrides)
    sim_id = str(uuid.uuid4())
    sim_name = name.strip() if name and name.strip() else cfg["name"]

    sim = SimulationRecord(
        id=sim_id,
        name=sim_name,
        scenario_key=scenario_key,
        status="CREATED",
        max_rounds=int(cfg.get("max_rounds", 8)),
        config_json=cfg,
        current_version=0,
        shock_applied=False,
    )
    db.add(sim)

    supplier, manufacturer, retailer = _build_agents_from_config(sim_id, cfg)
    for agent in (supplier, manufacturer, retailer):
        db.add(
            AgentStateRecord(
                id=str(uuid.uuid4()),
                simulation_id=sim_id,
                role=agent.role,
                status=agent.status,
                public_objectives_json=agent.public_objectives,
                private_state_json=agent.get_private_snapshot(),
                proposals_sent=0,
                offers_accepted=0,
                offers_rejected=0,
                counteroffers_sent=0,
                current_negotiation_id=None,
            )
        )

    total_demand = sum(int(s["demand"]) for s in cfg["retailer"]["segments"])
    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim_id,
            event_type="SIMULATION_CREATED",
            actor="SYSTEM",
            summary=(
                f"Created simulation '{sim_name}' ({scenario_key}) with "
                f"{cfg['supplier']['available_stock']} supplier units, "
                f"{cfg['manufacturer']['production_capacity']} mfg capacity, and "
                f"{total_demand} total customer demand."
            ),
            payload_json={
                "scenario_key": scenario_key,
                "initial_supplier_stock": cfg["supplier"]["available_stock"],
                "manufacturer_capacity": cfg["manufacturer"]["production_capacity"],
                "total_demand": total_demand,
            },
        )
    )

    db.commit()
    return get_simulation_state(db, sim_id)


def start_simulation(db: Session, sim_id: str) -> Dict[str, Any]:
    """Execute Stage A (Supplier<->Mfg) and Stage B (Mfg<->Retailer) initial negotiations."""
    sim = _get_simulation_or_raise(db, sim_id)
    if sim.current_version > 0:
        raise SimulationStateError(
            "Simulation has already been started. Use reset or replan instead."
        )

    by_role, supplier, manufacturer, retailer = _restore_agents_from_db(db, sim)
    engine = BilateralNegotiationEngine(max_rounds=sim.max_rounds)

    # Stage A: Supplier <-> Manufacturer
    upstream_res = engine.negotiate_upstream(
        supplier=supplier,
        manufacturer=manufacturer,
        is_renegotiation=False,
        version=1,
    )
    _, up_agr = _persist_bilateral_result(
        db=db, sim_id=sim.id, result=upstream_res, is_original=True
    )

    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            event_type="UPSTREAM_NEGOTIATED",
            actor="SUPPLIER_MANUFACTURER",
            summary=(
                f"Initial upstream negotiation ended as {upstream_res.status.value}: "
                f"{upstream_res.agreed_quantity} units"
                + (
                    f" @ ${upstream_res.agreed_unit_price:.2f}"
                    if upstream_res.agreed_unit_price is not None
                    else ""
                )
                + f" ({upstream_res.rounds_completed} rounds)."
            ),
            payload_json={
                "negotiation_id": upstream_res.negotiation_id,
                "status": upstream_res.status.value,
                "agreed_quantity": upstream_res.agreed_quantity,
                "agreed_unit_price": upstream_res.agreed_unit_price,
                "delivery_period": upstream_res.agreed_delivery_period,
                "fallback_used": upstream_res.fallback_used,
            },
        )
    )

    # Update Manufacturer feasibility strictly from Stage A result
    max_producible = manufacturer.update_from_upstream_agreement(
        raw_qty_secured=upstream_res.agreed_quantity,
        raw_unit_price=upstream_res.agreed_unit_price,
        upstream_delivery_period=upstream_res.agreed_delivery_period or 0,
    )

    # Stage B: Manufacturer <-> Retailer
    downstream_res = engine.negotiate_downstream(
        manufacturer=manufacturer,
        retailer=retailer,
        is_renegotiation=False,
        version=1,
    )
    _, down_agr = _persist_bilateral_result(
        db=db, sim_id=sim.id, result=downstream_res, is_original=True
    )

    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            event_type="DOWNSTREAM_NEGOTIATED",
            actor="MANUFACTURER_RETAILER",
            summary=(
                f"Initial downstream negotiation ended as {downstream_res.status.value}: "
                f"{downstream_res.agreed_quantity} units"
                + (
                    f" @ ${downstream_res.agreed_unit_price:.2f}"
                    if downstream_res.agreed_unit_price is not None
                    else ""
                )
                + f" ({downstream_res.rounds_completed} rounds)."
            ),
            payload_json={
                "negotiation_id": downstream_res.negotiation_id,
                "status": downstream_res.status.value,
                "agreed_quantity": downstream_res.agreed_quantity,
                "agreed_unit_price": downstream_res.agreed_unit_price,
                "delivery_period": downstream_res.agreed_delivery_period,
                "fallback_used": downstream_res.fallback_used,
                "max_producible_qty": max_producible,
            },
        )
    )

    # Retailer weighted max-min customer allocation
    customer_allocation = retailer.allocate_to_customers(downstream_res.agreed_quantity)

    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            event_type="CUSTOMER_ALLOCATION_COMPLETED",
            actor="RETAILER",
            summary=(
                f"Retailer allocated {customer_allocation['total_allocated']} / "
                f"{customer_allocation['total_demand']} units across customer segments "
                f"(fairness: {customer_allocation['fairness_percentage']}%)."
            ),
            payload_json=customer_allocation,
        )
    )

    # Update agent statuses
    for agent in (supplier, manufacturer, retailer):
        agent.status = (
            "NO_TRADE"
            if downstream_res.status == NegotiationStatus.NO_TRADE
            else "AGREED"
        )
    _sync_agent_records(by_role, supplier, manufacturer, retailer)

    # Independent SciPy centralized baseline (INITIAL)
    planner_result = _run_and_persist_planner(
        db=db,
        sim=sim,
        supplier_stock=supplier.get_available_stock(),
        phase="INITIAL",
        version=1,
    )

    cfg = sim.config_json
    unmet_penalties = {
        s["name"]: float(s.get("unmet_penalty", 80.0))
        for s in cfg["retailer"]["segments"]
    }
    metrics = compute_simulation_metrics(
        negotiations=[upstream_res.to_public_dict(), downstream_res.to_public_dict()],
        upstream_agreement=_agreement_to_public_dict(up_agr),
        downstream_agreement=_agreement_to_public_dict(down_agr),
        customer_allocation=customer_allocation,
        supplier_unit_cost=float(cfg["supplier"]["production_cost"]),
        manufacturer_unit_cost=float(cfg["manufacturer"]["manufacturing_cost"]),
        retailer_distribution_cost=float(cfg["retailer"].get("distribution_cost", 5.0)),
        production_yield=float(cfg["manufacturer"].get("production_yield", 1.0)),
        unmet_penalties=unmet_penalties,
        phase="INITIAL",
        centralized_result=planner_result,
    )
    db.add(
        MetricSnapshotRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            phase="INITIAL",
            version=1,
            metrics_json=metrics,
        )
    )

    sim.current_version = 1
    if downstream_res.status == NegotiationStatus.NO_TRADE:
        sim.status = "NO_TRADE"
    elif upstream_res.fallback_used or downstream_res.fallback_used:
        sim.status = "COMPLETED_WITH_FALLBACK"
    else:
        sim.status = "COMPLETED"

    db.commit()
    return get_simulation_state(db, sim_id)


def apply_shock(
    db: Session, sim_id: str, new_stock: int, reason: str = ""
) -> Dict[str, Any]:
    """Trigger a real supplier stock reduction shock on an already started simulation."""
    sim = _get_simulation_or_raise(db, sim_id)
    if sim.current_version < 1:
        raise SimulationStateError(
            "Cannot apply a supply shock before initial negotiations have started."
        )

    by_role, supplier, _, _ = _restore_agents_from_db(db, sim)
    shock, affected_ids = apply_supplier_stock_shock(
        db=db,
        sim=sim,
        supplier_record=by_role["SUPPLIER"],
        supplier_agent=supplier,
        new_stock=int(new_stock),
        reason=reason,
    )
    db.commit()

    state = get_simulation_state(db, sim_id)
    state["last_shock"] = {
        "shock_id": shock.id,
        "previous_stock": shock.previous_stock,
        "new_stock": shock.new_stock,
        "affected_agreement_ids": affected_ids,
        "reason": shock.reason,
        "replanned": shock.replanned,
    }
    return state


def replan_simulation(db: Session, sim_id: str) -> Dict[str, Any]:
    """Execute multi-agent renegotiation chain after a supply disruption."""
    sim = _get_simulation_or_raise(db, sim_id)
    if sim.current_version < 1:
        raise SimulationStateError(
            "Start the simulation before running replanning."
        )
    if not sim.shock_applied:
        raise SimulationStateError(
            "Apply a supplier stock shock before triggering dynamic replanning."
        )

    by_role, supplier, manufacturer, retailer = _restore_agents_from_db(db, sim)
    chain = execute_replanning_chain(
        db=db,
        sim=sim,
        supplier=supplier,
        manufacturer=manufacturer,
        retailer=retailer,
        max_rounds=sim.max_rounds,
    )

    for agent in (supplier, manufacturer, retailer):
        agent.status = (
            "NO_TRADE"
            if chain["downstream_result"].status == NegotiationStatus.NO_TRADE
            else "REPLANNED"
        )
    _sync_agent_records(by_role, supplier, manufacturer, retailer)

    # Re-run independent centralized LP baseline on post-shock stock
    planner_result = _run_and_persist_planner(
        db=db,
        sim=sim,
        supplier_stock=supplier.get_available_stock(),
        phase="REVISED",
        version=chain["version"],
    )

    cfg = sim.config_json
    unmet_penalties = {
        s["name"]: float(s.get("unmet_penalty", 80.0))
        for s in cfg["retailer"]["segments"]
    }
    metrics = compute_simulation_metrics(
        negotiations=[
            chain["upstream_result"].to_public_dict(),
            chain["downstream_result"].to_public_dict(),
        ],
        upstream_agreement=_agreement_to_public_dict(chain["upstream_agreement"]),
        downstream_agreement=_agreement_to_public_dict(chain["downstream_agreement"]),
        customer_allocation=chain["customer_allocation"],
        supplier_unit_cost=float(cfg["supplier"]["production_cost"]),
        manufacturer_unit_cost=float(cfg["manufacturer"]["manufacturing_cost"]),
        retailer_distribution_cost=float(cfg["retailer"].get("distribution_cost", 5.0)),
        production_yield=float(cfg["manufacturer"].get("production_yield", 1.0)),
        unmet_penalties=unmet_penalties,
        phase="REVISED",
        centralized_result=planner_result,
    )
    db.add(
        MetricSnapshotRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            phase="REVISED",
            version=chain["version"],
            metrics_json=metrics,
        )
    )

    db.commit()
    return get_simulation_state(db, sim_id)


def reset_simulation(db: Session, sim_id: str) -> Dict[str, Any]:
    """Safely reset a simulation back to its initial CREATED state."""
    sim = _get_simulation_or_raise(db, sim_id)

    db.query(OfferRecord).filter(OfferRecord.simulation_id == sim.id).delete()
    db.query(AgreementRecord).filter(AgreementRecord.simulation_id == sim.id).delete()
    db.query(NegotiationRecord).filter(NegotiationRecord.simulation_id == sim.id).delete()
    db.query(ShockEventRecord).filter(ShockEventRecord.simulation_id == sim.id).delete()
    db.query(MetricSnapshotRecord).filter(MetricSnapshotRecord.simulation_id == sim.id).delete()
    db.query(PlannerResultRecord).filter(PlannerResultRecord.simulation_id == sim.id).delete()
    db.query(SimulationEventRecord).filter(SimulationEventRecord.simulation_id == sim.id).delete()
    db.query(AgentStateRecord).filter(AgentStateRecord.simulation_id == sim.id).delete()

    sim.status = "CREATED"
    sim.current_version = 0
    sim.shock_applied = False

    supplier, manufacturer, retailer = _build_agents_from_config(sim.id, sim.config_json)
    for agent in (supplier, manufacturer, retailer):
        db.add(
            AgentStateRecord(
                id=str(uuid.uuid4()),
                simulation_id=sim.id,
                role=agent.role,
                status="IDLE",
                public_objectives_json=agent.public_objectives,
                private_state_json=agent.get_private_snapshot(),
                proposals_sent=0,
                offers_accepted=0,
                offers_rejected=0,
                counteroffers_sent=0,
                current_negotiation_id=None,
            )
        )

    db.add(
        SimulationEventRecord(
            id=str(uuid.uuid4()),
            simulation_id=sim.id,
            event_type="SIMULATION_RESET",
            actor="JUDGE",
            summary="Simulation safely reset to initial pre-negotiation state.",
            payload_json={"scenario_key": sim.scenario_key},
        )
    )

    db.commit()
    return get_simulation_state(db, sim_id)


def get_simulation_state(db: Session, sim_id: str) -> Dict[str, Any]:
    """Return complete PUBLIC simulation state (zero private agent secrets leaked)."""
    sim = _get_simulation_or_raise(db, sim_id)
    cfg = sim.config_json

    agent_records: List[AgentStateRecord] = (
        db.query(AgentStateRecord)
        .filter(AgentStateRecord.simulation_id == sim.id)
        .all()
    )
    public_agents = []
    supplier_current_stock = int(cfg["supplier"]["available_stock"])
    supplier_initial_stock = int(cfg["supplier"]["available_stock"])

    order = {"SUPPLIER": 0, "MANUFACTURER": 1, "RETAILER": 2}
    for rec in sorted(agent_records, key=lambda r: order.get(r.role, 9)):
        if rec.role == "SUPPLIER":
            supplier_initial_stock = int(
                rec.private_state_json.get("initial_stock", supplier_initial_stock)
            )
            supplier_current_stock = int(
                rec.private_state_json.get("available_stock", supplier_current_stock)
            )
        # Strictly exclude private_state_json!
        public_agents.append(
            {
                "agent_id": rec.id,
                "role": rec.role,
                "public_objectives": list(rec.public_objectives_json or []),
                "status": rec.status,
                "proposals_sent": int(rec.proposals_sent),
                "offers_accepted": int(rec.offers_accepted),
                "offers_rejected": int(rec.offers_rejected),
                "counteroffers_sent": int(rec.counteroffers_sent),
                "current_negotiation_id": rec.current_negotiation_id,
            }
        )

    agreements: List[AgreementRecord] = (
        db.query(AgreementRecord)
        .filter(AgreementRecord.simulation_id == sim.id)
        .order_by(AgreementRecord.version.asc(), AgreementRecord.created_at.asc())
        .all()
    )
    original_agreements = [
        _agreement_to_public_dict(a) for a in agreements if a.is_original
    ]
    revised_agreements = [
        _agreement_to_public_dict(a) for a in agreements if not a.is_original
    ]
    current_agreements = []
    for stage in ("UPSTREAM", "DOWNSTREAM"):
        stage_agrs = [a for a in agreements if a.stage == stage]
        if stage_agrs:
            latest = max(stage_agrs, key=lambda a: a.version)
            current_agreements.append(_agreement_to_public_dict(latest))

    shocks: List[ShockEventRecord] = (
        db.query(ShockEventRecord)
        .filter(ShockEventRecord.simulation_id == sim.id)
        .order_by(ShockEventRecord.created_at.asc())
        .all()
    )
    shock_list = [
        {
            "shock_id": s.id,
            "event_type": s.event_type,
            "previous_stock": int(s.previous_stock),
            "new_stock": int(s.new_stock),
            "affected_agreement_ids": list(s.affected_agreement_ids_json or []),
            "reason": s.reason,
            "replanned": bool(s.replanned),
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in shocks
    ]

    # Latest metrics snapshot & initial snapshot
    metric_rows: List[MetricSnapshotRecord] = (
        db.query(MetricSnapshotRecord)
        .filter(MetricSnapshotRecord.simulation_id == sim.id)
        .order_by(MetricSnapshotRecord.version.asc())
        .all()
    )
    initial_metrics = None
    latest_metrics = None
    for row in metric_rows:
        if row.phase == "INITIAL":
            initial_metrics = row.metrics_json
        latest_metrics = row.metrics_json

    total_demand = sum(int(s["demand"]) for s in cfg["retailer"]["segments"])

    return {
        "simulation_id": sim.id,
        "name": sim.name,
        "scenario_key": sim.scenario_key,
        "status": sim.status,
        "max_rounds": int(sim.max_rounds),
        "current_version": int(sim.current_version),
        "shock_applied": bool(sim.shock_applied),
        "active_agents_count": len(public_agents),
        "overview": {
            "initial_supplier_stock": supplier_initial_stock,
            "current_supplier_stock": supplier_current_stock,
            "manufacturer_capacity": int(cfg["manufacturer"]["production_capacity"]),
            "manufacturer_requirement": int(cfg["manufacturer"]["target_raw_material_qty"]),
            "total_retailer_demand": total_demand,
            "segments": [
                {
                    "name": s["name"],
                    "demand": int(s["demand"]),
                    "priority_weight": float(s.get("priority_weight", 1.0)),
                }
                for s in cfg["retailer"]["segments"]
            ],
        },
        "agents": public_agents,
        "original_agreements": original_agreements,
        "revised_agreements": revised_agreements,
        "current_agreements": current_agreements,
        "shock_events": shock_list,
        "initial_metrics": initial_metrics,
        "latest_metrics": latest_metrics,
        "privacy_notice": (
            "Simulated information privacy: private reservation prices, unit costs, "
            "and internal acceptance thresholds are excluded from public API responses "
            "and counterparty agent views."
        ),
        "created_at": sim.created_at.isoformat() if sim.created_at else None,
        "updated_at": sim.updated_at.isoformat() if sim.updated_at else None,
    }


def get_simulation_history(db: Session, sim_id: str) -> Dict[str, Any]:
    """Return chronological public negotiation history and audit events."""
    sim = _get_simulation_or_raise(db, sim_id)

    negotiations: List[NegotiationRecord] = (
        db.query(NegotiationRecord)
        .filter(NegotiationRecord.simulation_id == sim.id)
        .order_by(NegotiationRecord.version.asc(), NegotiationRecord.started_at.asc())
        .all()
    )
    offers_all: List[OfferRecord] = (
        db.query(OfferRecord)
        .filter(OfferRecord.simulation_id == sim.id)
        .order_by(OfferRecord.round_number.asc(), OfferRecord.created_at.asc())
        .all()
    )
    offers_by_neg: Dict[str, List[OfferRecord]] = {}
    for o in offers_all:
        offers_by_neg.setdefault(o.negotiation_id, []).append(o)

    events: List[SimulationEventRecord] = (
        db.query(SimulationEventRecord)
        .filter(SimulationEventRecord.simulation_id == sim.id)
        .order_by(SimulationEventRecord.created_at.asc())
        .all()
    )

    return {
        "simulation_id": sim.id,
        "negotiations": [
            _neg_to_public_dict(n, offers_by_neg.get(n.id, [])) for n in negotiations
        ],
        "events": [
            {
                "event_id": e.id,
                "event_type": e.event_type,
                "actor": e.actor,
                "summary": e.summary,
                "payload": e.payload_json,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }


def get_simulation_metrics(db: Session, sim_id: str) -> Dict[str, Any]:
    """Return initial and revised (if replanned) evaluation metrics."""
    sim = _get_simulation_or_raise(db, sim_id)
    rows: List[MetricSnapshotRecord] = (
        db.query(MetricSnapshotRecord)
        .filter(MetricSnapshotRecord.simulation_id == sim.id)
        .order_by(MetricSnapshotRecord.version.asc())
        .all()
    )
    initial = None
    revised = None
    for row in rows:
        if row.phase == "INITIAL":
            initial = row.metrics_json
        elif row.phase == "REVISED":
            revised = row.metrics_json

    return {
        "simulation_id": sim.id,
        "status": sim.status,
        "initial": initial,
        "revised": revised,
        "latest": revised or initial,
    }


def get_simulation_comparison(db: Session, sim_id: str) -> Dict[str, Any]:
    """Return side-by-side comparison of negotiated outcome vs SciPy centralized planner."""
    sim = _get_simulation_or_raise(db, sim_id)
    metrics_data = get_simulation_metrics(db, sim_id)
    planner_rows: List[PlannerResultRecord] = (
        db.query(PlannerResultRecord)
        .filter(PlannerResultRecord.simulation_id == sim.id)
        .order_by(PlannerResultRecord.version.asc())
        .all()
    )

    initial_planner = None
    revised_planner = None
    for row in planner_rows:
        if row.phase == "INITIAL":
            initial_planner = row.result_json
        elif row.phase == "REVISED":
            revised_planner = row.result_json

    # If the user asks to compare before start, run a preview against current inputs
    latest_planner = revised_planner or initial_planner
    latest_metrics = metrics_data["latest"]

    delta = None
    if latest_metrics and latest_planner:
        delta = {
            "fulfillment_diff_pct": round(
                float(latest_metrics.get("fulfillment_percentage", 0.0))
                - float(latest_planner.get("fulfillment_percentage", 0.0)),
                2,
            ),
            "fulfilled_qty_diff": round(
                float(latest_metrics.get("total_fulfilled_demand", 0.0))
                - float(latest_planner.get("total_fulfilled", 0.0)),
                2,
            ),
            "operating_cost_diff": round(
                float(latest_metrics.get("total_operating_cost", 0.0))
                - float(latest_planner.get("operating_cost", 0.0)),
                2,
            ),
            "objective_cost_diff": round(
                float(latest_metrics.get("total_objective_cost", 0.0))
                - float(latest_planner.get("total_objective_cost", 0.0)),
                2,
            ),
            "fairness_diff_pct": round(
                float(latest_metrics.get("fairness_percentage", 0.0))
                - float(latest_planner.get("fairness_percentage", 0.0)),
                2,
            ),
        }

    return {
        "simulation_id": sim.id,
        "phase": "REVISED" if revised_planner else ("INITIAL" if initial_planner else "NOT_STARTED"),
        "negotiated_initial": metrics_data["initial"],
        "negotiated_revised": metrics_data["revised"],
        "negotiated_latest": latest_metrics,
        "centralized_initial": initial_planner,
        "centralized_revised": revised_planner,
        "centralized_latest": latest_planner,
        "comparison_delta": delta,
        "notes": (
            "The centralized planner solves scipy.optimize.linprog (HiGHS) independently "
            "using identical final supplier stock, manufacturing capacity, economic "
            "operating costs, and customer segment demands. Transfer payments between "
            "agents are excluded from operating cost to prevent double counting."
        ),
    }


def list_simulations(db: Session, limit: int = 20) -> List[Dict[str, Any]]:
    """List recent persisted simulations for browser refresh recovery."""
    rows = (
        db.query(SimulationRecord)
        .order_by(SimulationRecord.updated_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "simulation_id": r.id,
            "name": r.name,
            "scenario_key": r.scenario_key,
            "status": r.status,
            "shock_applied": bool(r.shock_applied),
            "current_version": int(r.current_version),
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        for r in rows
    ]
