"""Retailer Agent: purchases finished goods and fulfills segmented customer demand."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.agents.base_agent import BaseSupplyChainAgent
from app.negotiation.models import AgentAction, AgentDecision, Offer, OfferStatus
from app.negotiation.utility import (
    UtilityWeights,
    buyer_delivery_utility,
    buyer_price_utility,
    concession_fraction,
    quantity_utility,
    total_utility,
)


@dataclass
class DemandSegment:
    """Customer demand segment with priority weight and unmet penalty."""

    name: str  # "essential", "standard", "discretionary"
    demand: int
    priority_weight: float
    unmet_penalty: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "demand": int(self.demand),
            "priority_weight": float(self.priority_weight),
            "unmet_penalty": float(self.unmet_penalty),
        }


def allocate_weighted_max_min(
    segments: List[DemandSegment],
    available_units: int,
) -> Dict[str, Any]:
    """Priority-aware weighted max-min allocation across customer demand segments.

    Algorithm:
    Find the largest scalar water-level `t >= 0` such that assigning each segment
    a fulfillment rate `r_i = min(1.0, t * priority_weight_i)` allocates at most
    `available_units`: sum_i(demand_i * r_i) <= available_units.

    Fractional allocations are converted to exact integers using the largest
    remainder method while guaranteeing:
      - 0 <= alloc_i <= demand_i
      - sum(alloc_i) == min(available_units, sum(demand_i))

    Returns per-segment fulfillment, unmet demand, and Jain's fairness index.
    """
    available = max(0, int(available_units))
    total_demand = sum(max(0, s.demand) for s in segments)

    if not segments:
        return {
            "total_demand": 0,
            "available_units": available,
            "total_allocated": 0,
            "total_unmet": 0,
            "segments": [],
            "fairness_index": 1.0,
            "fairness_percentage": 100.0,
            "allocation_method": "weighted_max_min",
        }

    if total_demand == 0:
        return {
            "total_demand": 0,
            "available_units": available,
            "total_allocated": 0,
            "total_unmet": 0,
            "segments": [
                {
                    "name": s.name,
                    "demand": 0,
                    "allocated": 0,
                    "unmet": 0,
                    "fulfillment_rate": 1.0,
                    "fulfillment_percentage": 100.0,
                    "priority_weight": s.priority_weight,
                }
                for s in segments
            ],
            "fairness_index": 1.0,
            "fairness_percentage": 100.0,
            "allocation_method": "weighted_max_min",
        }

    target_total = min(available, total_demand)

    if target_total == 0:
        seg_results = [
            {
                "name": s.name,
                "demand": max(0, s.demand),
                "allocated": 0,
                "unmet": max(0, s.demand),
                "fulfillment_rate": 0.0,
                "fulfillment_percentage": 0.0,
                "priority_weight": s.priority_weight,
            }
            for s in segments
        ]
        return {
            "total_demand": total_demand,
            "available_units": available,
            "total_allocated": 0,
            "total_unmet": total_demand,
            "segments": seg_results,
            # Documented convention: zero allocation against positive demand => 0.0% fairness
            "fairness_index": 0.0,
            "fairness_percentage": 0.0,
            "allocation_method": "weighted_max_min",
        }

    # Binary search for exact continuous water-level t
    max_possible_t = max(
        (1.0 / max(s.priority_weight, 1e-6)) for s in segments if s.demand > 0
    )
    low, high = 0.0, max_possible_t * 1.01
    for _ in range(80):
        mid = (low + high) / 2.0
        allocated = sum(
            min(float(max(0, s.demand)), mid * max(s.priority_weight, 0.0) * max(0, s.demand))
            for s in segments
        )
        if allocated < target_total:
            low = mid
        else:
            high = mid

    water_level = (low + high) / 2.0
    raw_allocs = [
        min(
            float(max(0, s.demand)),
            water_level * max(s.priority_weight, 0.0) * max(0, s.demand),
        )
        for s in segments
    ]

    # Convert to exact integers via largest-remainder method while honoring caps
    int_allocs = [min(max(0, s.demand), int(r)) for s, r in zip(segments, raw_allocs)]
    remainder = target_total - sum(int_allocs)
    if remainder > 0:
        order = sorted(
            range(len(segments)),
            key=lambda i: (
                raw_allocs[i] - int_allocs[i],
                segments[i].priority_weight,
            ),
            reverse=True,
        )
        for idx in order:
            if remainder <= 0:
                break
            cap = max(0, segments[idx].demand) - int_allocs[idx]
            if cap > 0:
                give = min(cap, remainder)
                int_allocs[idx] += give
                remainder -= give

    seg_results = []
    rates = []
    for s, alloc in zip(segments, int_allocs):
        dem = max(0, s.demand)
        unmet = dem - alloc
        rate = (alloc / float(dem)) if dem > 0 else 1.0
        if dem > 0:
            rates.append(rate)
        seg_results.append(
            {
                "name": s.name,
                "demand": dem,
                "allocated": int(alloc),
                "unmet": int(unmet),
                "fulfillment_rate": round(rate, 4),
                "fulfillment_percentage": round(rate * 100.0, 2),
                "priority_weight": s.priority_weight,
            }
        )

    j_index = compute_jains_fairness_index(rates)
    total_allocated = sum(int_allocs)
    return {
        "total_demand": total_demand,
        "available_units": available,
        "total_allocated": total_allocated,
        "total_unmet": total_demand - total_allocated,
        "segments": seg_results,
        "fairness_index": round(j_index, 4),
        "fairness_percentage": round(j_index * 100.0, 2),
        "allocation_method": "weighted_max_min",
    }


def compute_jains_fairness_index(rates: List[float]) -> float:
    """Compute Jain's Fairness Index over a list of fulfillment rates.

    Formula:
        J = (sum(r_i))^2 / (n * sum(r_i^2))

    Conventions:
    - Empty list (no demand segments): returns 1.0.
    - All rates equal to 0.0 (zero fulfillment with positive demand): returns 0.0.
    """
    n = len(rates)
    if n == 0:
        return 1.0
    sum_r = sum(rates)
    sum_sq = sum(r * r for r in rates)
    if sum_sq <= 1e-12:
        return 0.0
    return (sum_r * sum_r) / (n * sum_sq)


class RetailerAgent(BaseSupplyChainAgent):
    """Autonomous Retailer fulfilling multi-segment customer demand."""

    def __init__(
        self,
        agent_id: str,
        segments: List[DemandSegment],
        buy_reservation_price: float,
        buy_aspiration_price: float,
        distribution_cost: float = 5.0,
        preferred_delivery_period: int = 3,
        max_delivery_period: int = 7,
        weights: Optional[UtilityWeights] = None,
        acceptance_threshold: float = 0.58,
        concession_power: float = 1.0,
    ) -> None:
        super().__init__(
            agent_id=agent_id,
            role="RETAILER",
            public_objectives=[
                "Maximize customer demand fulfillment across priority segments",
                "Minimize finished-product purchasing cost",
                "Avoid excessive delivery delays",
            ],
        )
        self._private_segments: List[DemandSegment] = list(segments)
        self._private_reservation_price: float = float(buy_reservation_price)
        self._private_aspiration_price: float = min(
            float(buy_aspiration_price), float(buy_reservation_price)
        )
        self._private_distribution_cost: float = max(0.0, float(distribution_cost))
        self._private_preferred_delivery: int = max(1, int(preferred_delivery_period))
        self._private_max_delivery: int = max(
            self._private_preferred_delivery, int(max_delivery_period)
        )
        self._private_weights: UtilityWeights = weights or UtilityWeights(
            price=0.45, quantity=0.40, delivery=0.15
        )
        self._private_acceptance_threshold: float = float(acceptance_threshold)
        self._private_concession_power: float = max(0.2, float(concession_power))

    # --- Engine-only accessors ---

    def get_total_demand(self) -> int:
        return sum(max(0, s.demand) for s in self._private_segments)

    def get_segments(self) -> List[DemandSegment]:
        return list(self._private_segments)

    def get_reservation_price(self) -> float:
        return self._private_reservation_price

    def get_max_delivery(self) -> int:
        return self._private_max_delivery

    def get_distribution_cost(self) -> float:
        return self._private_distribution_cost

    def allocate_to_customers(self, received_units: int) -> Dict[str, Any]:
        """Distribute received inventory across customer demand segments."""
        return allocate_weighted_max_min(self._private_segments, received_units)

    def get_private_snapshot(self) -> Dict[str, Any]:
        return {
            "total_demand": self.get_total_demand(),
            "segments": [s.to_dict() for s in self._private_segments],
            "reservation_price": self._private_reservation_price,
            "aspiration_price": self._private_aspiration_price,
            "distribution_cost": self._private_distribution_cost,
            "preferred_delivery_period": self._private_preferred_delivery,
            "max_delivery_period": self._private_max_delivery,
            "acceptance_threshold": self._private_acceptance_threshold,
            "concession_power": self._private_concession_power,
        }

    # --- Decision policy ---

    def compute_utility(self, quantity: int, unit_price: float, delivery_period: int) -> float:
        demand = self.get_total_demand()
        u_p = buyer_price_utility(
            unit_price, self._private_reservation_price, self._private_aspiration_price
        )
        u_q = quantity_utility(quantity, demand, demand)
        u_d = buyer_delivery_utility(
            delivery_period,
            self._private_preferred_delivery,
            self._private_max_delivery,
        )
        score, _ = total_utility(u_p, u_q, u_d, self._private_weights)
        return score

    def _target_price(self, round_number: int, max_rounds: int) -> float:
        frac = concession_fraction(
            round_number, max_rounds, self._private_concession_power
        )
        raw = self._private_aspiration_price + frac * (
            self._private_reservation_price - self._private_aspiration_price
        )
        return round(min(self._private_reservation_price, raw), 2)

    def _target_delivery(self, round_number: int, max_rounds: int) -> int:
        frac = concession_fraction(
            round_number, max_rounds, self._private_concession_power
        )
        span = self._private_max_delivery - self._private_preferred_delivery
        return int(
            min(
                self._private_max_delivery,
                self._private_preferred_delivery + round(frac * span),
            )
        )

    def evaluate_offer(
        self,
        offer: Offer,
        round_number: int,
        max_rounds: int,
    ) -> AgentDecision:
        """Evaluate an incoming finished-product offer from the Manufacturer."""
        self.current_negotiation_id = offer.negotiation_id
        self.status = "NEGOTIATING"
        demand = self.get_total_demand()

        if offer.quantity <= 0 or demand <= 0:
            self.record_reject()
            return AgentDecision(
                action=AgentAction.REJECT,
                public_reason="Retailer rejected proposal: zero quantity cannot serve customer demand.",
                internal_utility=0.0,
                hard_constraint_violated=True,
            )

        price_too_high = offer.unit_price > self._private_reservation_price + 1e-9
        delivery_too_slow = offer.delivery_period > self._private_max_delivery
        qty_excess = offer.quantity > demand

        u_score = self.compute_utility(
            min(offer.quantity, demand), offer.unit_price, offer.delivery_period
        )

        progress = min(1.0, round_number / float(max(max_rounds, 1)))
        # Under tight supply, retailer slightly relaxes quantity expectation in late rounds
        # so partial deliveries can still be accepted fairly.
        effective_threshold = max(
            0.30, self._private_acceptance_threshold - 0.18 * (progress ** 1.3)
        )

        all_hard_ok = not price_too_high and not delivery_too_slow and not qty_excess

        if all_hard_ok and u_score >= effective_threshold:
            self.record_accept()
            return AgentDecision(
                action=AgentAction.ACCEPT,
                public_reason=(
                    "Retailer accepted finished-product offer: terms satisfy customer service "
                    "objectives and purchasing limits."
                ),
                internal_utility=u_score,
            )

        if round_number >= max_rounds:
            self.record_reject()
            if price_too_high:
                reason = "Retailer rejected final offer: unit price exceeds purchasing limit."
            elif delivery_too_slow:
                reason = "Retailer rejected final offer: delivery period exceeds customer commitment limit."
            elif qty_excess:
                reason = "Retailer rejected final offer: quantity exceeds total customer demand."
            else:
                reason = "Retailer rejected final offer: terms did not satisfy acceptance threshold."
            return AgentDecision(
                action=AgentAction.REJECT,
                public_reason=reason,
                internal_utility=u_score,
                hard_constraint_violated=not all_hard_ok,
            )

        counter_qty = max(1, min(offer.quantity, demand))
        target_price = self._target_price(round_number, max_rounds)
        blended_price = min(
            self._private_reservation_price,
            round(
                0.65 * target_price
                + 0.35 * min(offer.unit_price, self._private_reservation_price),
                2,
            ),
        )
        counter_price = max(self._private_aspiration_price, blended_price)
        target_delivery = self._target_delivery(round_number, max_rounds)
        counter_delivery = min(
            self._private_max_delivery, min(offer.delivery_period, target_delivery)
        )
        counter_delivery = max(1, counter_delivery)

        issues = []
        if price_too_high or u_score < effective_threshold:
            issues.append("unit price revised toward retail target")
        if qty_excess:
            issues.append("quantity capped at customer demand")
        if delivery_too_slow:
            issues.append("delivery window shortened to protect customer fulfillment")
        if not issues:
            issues.append("terms adjusted to improve fulfillment balance")

        counter_reason = f"Retailer counteroffered: {', '.join(issues)}."
        counter = Offer(
            negotiation_id=offer.negotiation_id,
            sender=self.role,
            receiver=offer.sender,
            round_number=round_number + 1,
            quantity=int(counter_qty),
            unit_price=round(float(counter_price), 2),
            delivery_period=int(counter_delivery),
            status=OfferStatus.COUNTEROFFERED,
            reason=counter_reason,
        )
        self.record_counteroffer()
        return AgentDecision(
            action=AgentAction.COUNTEROFFER,
            public_reason=counter_reason,
            counteroffer=counter,
            internal_utility=u_score,
            hard_constraint_violated=not all_hard_ok,
        )
