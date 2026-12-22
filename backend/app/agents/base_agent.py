"""Base agent abstraction enforcing private-state encapsulation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from app.negotiation.models import AgentDecision, Offer


class BaseSupplyChainAgent(ABC):
    """Abstract base class for autonomous supply chain agents.

    Strict separation between public identity/status and private internal state:
    - Subclasses store sensitive parameters (reservation prices, costs, exact
      stock limits, hidden thresholds) inside `_private_*` attributes.
    - `to_public_dict()` exposes only public objectives, status, and aggregate
      observable activity counters.
    """

    def __init__(self, agent_id: str, role: str, public_objectives: List[str]) -> None:
        self.agent_id = agent_id
        self.role = role
        self.public_objectives = public_objectives
        self.status: str = "IDLE"
        self.proposals_sent: int = 0
        self.offers_accepted: int = 0
        self.offers_rejected: int = 0
        self.counteroffers_sent: int = 0
        self.current_negotiation_id: Optional[str] = None

    def record_proposal_sent(self) -> None:
        self.proposals_sent += 1

    def record_accept(self) -> None:
        self.offers_accepted += 1

    def record_reject(self) -> None:
        self.offers_rejected += 1

    def record_counteroffer(self) -> None:
        self.counteroffers_sent += 1
        self.proposals_sent += 1

    def to_public_dict(self) -> Dict[str, Any]:
        """Return safe, non-private agent information for API responses."""
        return {
            "agent_id": self.agent_id,
            "role": self.role,
            "public_objectives": list(self.public_objectives),
            "status": self.status,
            "proposals_sent": self.proposals_sent,
            "offers_accepted": self.offers_accepted,
            "offers_rejected": self.offers_rejected,
            "counteroffers_sent": self.counteroffers_sent,
            "current_negotiation_id": self.current_negotiation_id,
        }

    @abstractmethod
    def get_private_snapshot(self) -> Dict[str, Any]:
        """Return private state strictly for database persistence / engine fallback."""
        raise NotImplementedError
