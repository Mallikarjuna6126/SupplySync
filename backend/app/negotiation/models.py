"""Negotiation data models, enums, and public contract representations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
import uuid


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class OfferStatus(str, Enum):
    """Lifecycle states of a bilateral negotiation offer."""

    PROPOSED = "PROPOSED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    COUNTEROFFERED = "COUNTEROFFERED"
    EXPIRED = "EXPIRED"


class NegotiationStatus(str, Enum):
    """Lifecycle states of a bilateral negotiation session."""

    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    AGREED = "AGREED"
    FAILED = "FAILED"
    FALLBACK_AGREED = "FALLBACK_AGREED"
    NO_TRADE = "NO_TRADE"


class AgreementStatus(str, Enum):
    """Lifecycle states of a negotiated or fallback agreement."""

    ACTIVE = "ACTIVE"
    AFFECTED = "AFFECTED"
    SUPERSEDED = "SUPERSEDED"
    FALLBACK = "FALLBACK"
    NO_TRADE = "NO_TRADE"


class AgentAction(str, Enum):
    """Decision action returned by an agent after evaluating an offer."""

    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    COUNTEROFFER = "COUNTEROFFER"


@dataclass
class Offer:
    """Represents a single concrete proposal exchanged between two agents.

    Contains only public contract terms—never private reservation prices or
    hidden internal thresholds.
    """

    negotiation_id: str
    sender: str
    receiver: str
    round_number: int
    quantity: int
    unit_price: float
    delivery_period: int
    status: OfferStatus = OfferStatus.PROPOSED
    reason: str = ""
    offer_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=utc_now_iso)

    def to_public_dict(self) -> Dict[str, Any]:
        """Serialize offer safely for public API responses and history logs."""
        return {
            "offer_id": self.offer_id,
            "negotiation_id": self.negotiation_id,
            "sender": self.sender,
            "receiver": self.receiver,
            "round_number": self.round_number,
            "quantity": int(self.quantity),
            "unit_price": round(float(self.unit_price), 2),
            "delivery_period": int(self.delivery_period),
            "status": self.status.value,
            "reason": self.reason,
            "created_at": self.created_at,
        }


@dataclass
class AgentDecision:
    """Result of an agent evaluating an incoming offer.

    `internal_utility` is strictly for server-side audit/logging and is never
    leaked to the counterparty agent. Public logs use `public_reason`.
    """

    action: AgentAction
    public_reason: str
    counteroffer: Optional[Offer] = None
    internal_utility: float = 0.0
    hard_constraint_violated: bool = False


@dataclass
class BilateralResult:
    """Outcome of executing a single bilateral negotiation session."""

    negotiation_id: str
    stage: str  # "UPSTREAM" or "DOWNSTREAM"
    seller_role: str
    buyer_role: str
    status: NegotiationStatus
    max_rounds: int
    rounds_completed: int
    offers: List[Offer]
    agreed_quantity: int = 0
    agreed_unit_price: Optional[float] = None
    agreed_delivery_period: Optional[int] = None
    fallback_used: bool = False
    failure_reason: Optional[str] = None
    fallback_method: Optional[str] = None
    started_at: str = field(default_factory=utc_now_iso)
    completed_at: str = field(default_factory=utc_now_iso)
    is_renegotiation: bool = False
    version: int = 1

    def to_public_dict(self) -> Dict[str, Any]:
        """Return public summary without leaking private agent parameters."""
        return {
            "negotiation_id": self.negotiation_id,
            "stage": self.stage,
            "seller_role": self.seller_role,
            "buyer_role": self.buyer_role,
            "status": self.status.value,
            "max_rounds": self.max_rounds,
            "rounds_completed": self.rounds_completed,
            "agreed_quantity": self.agreed_quantity,
            "agreed_unit_price": (
                round(self.agreed_unit_price, 2)
                if self.agreed_unit_price is not None
                else None
            ),
            "agreed_delivery_period": self.agreed_delivery_period,
            "fallback_used": self.fallback_used,
            "failure_reason": self.failure_reason,
            "fallback_method": self.fallback_method,
            "is_renegotiation": self.is_renegotiation,
            "version": self.version,
            "offer_count": len(self.offers),
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "offers": [o.to_public_dict() for o in self.offers],
        }


@dataclass
class FeasibilityInterval:
    """Result of deterministic constraint intersection during fallback logic."""

    is_feasible: bool
    max_quantity: int
    min_price: Optional[float]
    max_price: Optional[float]
    settlement_price: Optional[float]
    delivery_period: Optional[int]
    reason: str
