"""SQLAlchemy ORM models for persistent SupplySync AI simulation state."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)

from app.database.db import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SimulationRecord(Base):
    """Top-level simulation entity."""

    __tablename__ = "simulations"

    id = Column(String(64), primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    scenario_key = Column(String(64), nullable=False, default="normal_supply")
    status = Column(String(48), nullable=False, default="CREATED")
    max_rounds = Column(Integer, nullable=False, default=8)
    config_json = Column(JSON, nullable=False)
    current_version = Column(Integer, nullable=False, default=0)
    shock_applied = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AgentStateRecord(Base):
    """Persistent agent state separating public metadata from private constraints."""

    __tablename__ = "agent_states"

    id = Column(String(64), primary_key=True, index=True)
    simulation_id = Column(String(64), ForeignKey("simulations.id"), index=True, nullable=False)
    role = Column(String(32), nullable=False)  # SUPPLIER, MANUFACTURER, RETAILER
    status = Column(String(48), nullable=False, default="IDLE")
    public_objectives_json = Column(JSON, nullable=False)
    # STRICTLY SERVER-SIDE: never returned directly by public API endpoints
    private_state_json = Column(JSON, nullable=False)
    proposals_sent = Column(Integer, nullable=False, default=0)
    offers_accepted = Column(Integer, nullable=False, default=0)
    offers_rejected = Column(Integer, nullable=False, default=0)
    counteroffers_sent = Column(Integer, nullable=False, default=0)
    current_negotiation_id = Column(String(64), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class NegotiationRecord(Base):
    """Persistent bilateral negotiation session."""

    __tablename__ = "negotiations"

    id = Column(String(64), primary_key=True, index=True)
    simulation_id = Column(String(64), ForeignKey("simulations.id"), index=True, nullable=False)
    stage = Column(String(32), nullable=False)  # UPSTREAM / DOWNSTREAM
    seller_role = Column(String(32), nullable=False)
    buyer_role = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False)
    max_rounds = Column(Integer, nullable=False)
    rounds_completed = Column(Integer, nullable=False, default=0)
    agreed_quantity = Column(Integer, nullable=False, default=0)
    agreed_unit_price = Column(Float, nullable=True)
    agreed_delivery_period = Column(Integer, nullable=True)
    fallback_used = Column(Boolean, nullable=False, default=False)
    fallback_method = Column(String(64), nullable=True)
    failure_reason = Column(Text, nullable=True)
    is_renegotiation = Column(Boolean, nullable=False, default=False)
    version = Column(Integer, nullable=False, default=1)
    started_at = Column(String(64), nullable=False)
    completed_at = Column(String(64), nullable=False)


class OfferRecord(Base):
    """Persistent individual negotiation offer (public contract terms only)."""

    __tablename__ = "offers"

    id = Column(String(64), primary_key=True, index=True)
    simulation_id = Column(String(64), ForeignKey("simulations.id"), index=True, nullable=False)
    negotiation_id = Column(String(64), ForeignKey("negotiations.id"), index=True, nullable=False)
    sender = Column(String(32), nullable=False)
    receiver = Column(String(32), nullable=False)
    round_number = Column(Integer, nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    delivery_period = Column(Integer, nullable=False)
    status = Column(String(32), nullable=False)
    reason = Column(Text, nullable=False, default="")
    created_at = Column(String(64), nullable=False)


class AgreementRecord(Base):
    """Persistent contract agreements preserving original and revised versions."""

    __tablename__ = "agreements"

    id = Column(String(64), primary_key=True, index=True)
    simulation_id = Column(String(64), ForeignKey("simulations.id"), index=True, nullable=False)
    negotiation_id = Column(String(64), ForeignKey("negotiations.id"), nullable=False)
    stage = Column(String(32), nullable=False)  # UPSTREAM / DOWNSTREAM
    seller_role = Column(String(32), nullable=False)
    buyer_role = Column(String(32), nullable=False)
    agreed_quantity = Column(Integer, nullable=False, default=0)
    agreed_unit_price = Column(Float, nullable=True)
    delivery_period = Column(Integer, nullable=True)
    status = Column(String(32), nullable=False)  # ACTIVE, AFFECTED, SUPERSEDED, FALLBACK, NO_TRADE
    version = Column(Integer, nullable=False, default=1)
    is_original = Column(Boolean, nullable=False, default=True)
    fallback_used = Column(Boolean, nullable=False, default=False)
    superseded_by_id = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class ShockEventRecord(Base):
    """Persistent record of judge-triggered supply disruption events."""

    __tablename__ = "shock_events"

    id = Column(String(64), primary_key=True, index=True)
    simulation_id = Column(String(64), ForeignKey("simulations.id"), index=True, nullable=False)
    event_type = Column(String(48), nullable=False, default="SUPPLIER_STOCK_REDUCTION")
    previous_stock = Column(Integer, nullable=False)
    new_stock = Column(Integer, nullable=False)
    affected_agreement_ids_json = Column(JSON, nullable=False)
    reason = Column(Text, nullable=False, default="")
    replanned = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class SimulationEventRecord(Base):
    """Chronological audit log of simulation milestones."""

    __tablename__ = "simulation_events"

    id = Column(String(64), primary_key=True, index=True)
    simulation_id = Column(String(64), ForeignKey("simulations.id"), index=True, nullable=False)
    event_type = Column(String(64), nullable=False)
    actor = Column(String(48), nullable=False)
    summary = Column(Text, nullable=False)
    payload_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class MetricSnapshotRecord(Base):
    """Persistent evaluation metrics snapshot per simulation phase (INITIAL / REVISED)."""

    __tablename__ = "metrics"

    id = Column(String(64), primary_key=True, index=True)
    simulation_id = Column(String(64), ForeignKey("simulations.id"), index=True, nullable=False)
    phase = Column(String(32), nullable=False)  # INITIAL / REVISED
    version = Column(Integer, nullable=False, default=1)
    metrics_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class PlannerResultRecord(Base):
    """Persistent centralized optimization baseline result."""

    __tablename__ = "planner_results"

    id = Column(String(64), primary_key=True, index=True)
    simulation_id = Column(String(64), ForeignKey("simulations.id"), index=True, nullable=False)
    phase = Column(String(32), nullable=False)  # INITIAL / REVISED
    version = Column(Integer, nullable=False, default=1)
    result_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
