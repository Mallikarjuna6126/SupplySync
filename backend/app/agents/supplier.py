"""Supplier Agent: sells raw materials to the Manufacturer."""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.agents.base_agent import BaseSupplyChainAgent
from app.negotiation.models import AgentAction, AgentDecision, Offer, OfferStatus
from app.negotiation.utility import (
    UtilityWeights,
    concession_fraction,
    quantity_utility,
    seller_delivery_utility,
    seller_price_utility,
    total_utility,
)


class SupplierAgent(BaseSupplyChainAgent):
    """Autonomous Supplier Agent managing limited raw-material inventory.

    Objectives:
    - Maximize selling profit while avoiding below-reservation sales.
    - Respect limited inventory and delivery lead-time constraints.
    """

    def __init__(
        self,
        agent_id: str,
        available_stock: int,
        production_cost: float,
        reservation_price: float,
        aspiration_price: float,
        min_delivery_period: int = 2,
        preferred_delivery_period: int = 5,
        weights: Optional[UtilityWeights] = None,
        acceptance_threshold: float = 0.62,
        concession_power: float = 1.25,
    ) -> None:
        super().__init__(
            agent_id=agent_id,
            role="SUPPLIER",
            public_objectives=[
                "Maximize raw-material supply margin",
                "Ensure feasible inventory allocation",
                "Maintain reliable delivery commitments",
            ],
        )
        # Private operational and economic parameters (never exposed in public APIs)
        self._private_initial_stock: int = max(0, int(available_stock))
        self._private_available_stock: int = max(0, int(available_stock))
        self._private_production_cost: float = max(0.0, float(production_cost))
        self._private_reservation_price: float = float(reservation_price)
        self._private_aspiration_price: float = max(
            float(aspiration_price), float(reservation_price)
        )
        self._private_min_delivery: int = max(1, int(min_delivery_period))
        self._private_preferred_delivery: int = max(
            self._private_min_delivery, int(preferred_delivery_period)
        )
        self._private_weights: UtilityWeights = weights or UtilityWeights(
            price=0.55, quantity=0.25, delivery=0.20
        )
        self._private_acceptance_threshold: float = float(acceptance_threshold)
        self._private_concession_power: float = max(0.2, float(concession_power))

    # --- Internal engine-only accessors (never called by other agents) ---

    def apply_inventory_shock(self, new_stock: int) -> int:
        """Update supplier's private inventory state due to a disruption event."""
        if new_stock < 0:
            raise ValueError("Supplier stock cannot be negative.")
        if new_stock > self._private_initial_stock * 2 and self._private_initial_stock > 0:
            raise ValueError("Shock stock update exceeds realistic bounds.")
        self._private_available_stock = int(new_stock)
        self.status = "SHOCK_AFFECTED"
        return self._private_available_stock

    def get_available_stock(self) -> int:
        return self._private_available_stock

    def get_production_cost(self) -> float:
        return self._private_production_cost

    def get_reservation_price(self) -> float:
        return self._private_reservation_price

    def get_min_delivery(self) -> int:
        return self._private_min_delivery

    def get_private_snapshot(self) -> Dict[str, Any]:
        w_p, w_q, w_d = self._private_weights.normalized()
        return {
            "initial_stock": self._private_initial_stock,
            "available_stock": self._private_available_stock,
            "production_cost": self._private_production_cost,
            "reservation_price": self._private_reservation_price,
            "aspiration_price": self._private_aspiration_price,
            "min_delivery_period": self._private_min_delivery,
            "preferred_delivery_period": self._private_preferred_delivery,
            "weights": {"price": w_p, "quantity": w_q, "delivery": w_d},
            "acceptance_threshold": self._private_acceptance_threshold,
            "concession_power": self._private_concession_power,
        }

    # --- Decision policy ---

    def compute_utility(self, quantity: int, unit_price: float, delivery_period: int) -> float:
        """Evaluate normalized utility of a proposed raw-material contract."""
        # Target quantity is up to available inventory
        target_qty = self._private_available_stock
        u_p = seller_price_utility(
            unit_price, self._private_reservation_price, self._private_aspiration_price
        )
        u_q = quantity_utility(quantity, target_qty, self._private_available_stock)
        u_d = seller_delivery_utility(
            delivery_period, self._private_min_delivery, self._private_preferred_delivery
        )
        score, _ = total_utility(u_p, u_q, u_d, self._private_weights)
        return score

    def _calculate_target_price(self, round_number: int, max_rounds: int) -> float:
        """Gradually concede from aspiration price toward reservation price."""
        frac = concession_fraction(
            round_number, max_rounds, self._private_concession_power
        )
        raw_target = self._private_aspiration_price - frac * (
            self._private_aspiration_price - self._private_reservation_price
        )
        # Never offer below reservation price
        return round(max(self._private_reservation_price, raw_target), 2)

    def _calculate_target_delivery(self, round_number: int, max_rounds: int) -> int:
        """Concede delivery lead time slightly toward minimum feasible lead time."""
        frac = concession_fraction(
            round_number, max_rounds, self._private_concession_power
        )
        span = self._private_preferred_delivery - self._private_min_delivery
        period = self._private_preferred_delivery - round(frac * span)
        return int(max(self._private_min_delivery, period))

    def generate_opening_offer(
        self,
        negotiation_id: str,
        receiver_role: str,
        max_rounds: int,
        requested_hint_qty: Optional[int] = None,
    ) -> Offer:
        """Generate an initial selling offer based strictly on private constraints."""
        self.current_negotiation_id = negotiation_id
        self.status = "NEGOTIATING"
        base_qty = (
            min(self._private_available_stock, max(0, requested_hint_qty))
            if requested_hint_qty is not None
            else self._private_available_stock
        )
        price = self._calculate_target_price(0, max_rounds)
        delivery = self._calculate_target_delivery(0, max_rounds)
        self.record_proposal_sent()
        return Offer(
            negotiation_id=negotiation_id,
            sender=self.role,
            receiver=receiver_role,
            round_number=1,
            quantity=int(base_qty),
            unit_price=price,
            delivery_period=delivery,
            status=OfferStatus.PROPOSED,
            reason="Supplier submitted opening raw-material proposal aligned with supply goals.",
        )

    def evaluate_offer(
        self,
        offer: Offer,
        round_number: int,
        max_rounds: int,
    ) -> AgentDecision:
        """Evaluate an incoming buyer offer and accept, reject, or counteroffer."""
        self.current_negotiation_id = offer.negotiation_id
        self.status = "NEGOTIATING"

        # 1. Hard constraint checks (do not leak private numbers in public_reason)
        qty_exceeds_stock = offer.quantity > self._private_available_stock
        qty_invalid = offer.quantity <= 0
        delivery_impossible = offer.delivery_period < self._private_min_delivery
        price_below_floor = offer.unit_price < self._private_reservation_price - 1e-9

        if qty_invalid or self._private_available_stock <= 0:
            self.record_reject()
            return AgentDecision(
                action=AgentAction.REJECT,
                public_reason="Supplier rejected proposal because requested quantity cannot be fulfilled.",
                internal_utility=0.0,
                hard_constraint_violated=True,
            )

        u_score = self.compute_utility(
            offer.quantity, offer.unit_price, offer.delivery_period
        )

        # Slightly relax acceptance threshold only near the deadline while respecting hard constraints
        progress = min(1.0, round_number / float(max(max_rounds, 1)))
        effective_threshold = max(
            0.35, self._private_acceptance_threshold - 0.14 * (progress ** 1.5)
        )

        all_hard_constraints_ok = (
            not qty_exceeds_stock
            and not delivery_impossible
            and not price_below_floor
        )

        if all_hard_constraints_ok and u_score >= effective_threshold:
            self.record_accept()
            return AgentDecision(
                action=AgentAction.ACCEPT,
                public_reason=(
                    "Supplier accepted the proposal: quantity, unit price, and delivery terms "
                    "satisfy operational feasibility and commercial objectives."
                ),
                internal_utility=u_score,
            )

        # If final round reached and still unacceptable, reject explicitly
        if round_number >= max_rounds:
            self.record_reject()
            if qty_exceeds_stock:
                reason = "Supplier rejected final offer: requested quantity exceeds supply capacity."
            elif price_below_floor:
                reason = "Supplier rejected final offer: unit price falls below minimum commercial viability."
            elif delivery_impossible:
                reason = "Supplier rejected final offer: proposed delivery period is infeasible."
            else:
                reason = "Supplier rejected final offer: overall terms did not meet acceptance criteria."
            return AgentDecision(
                action=AgentAction.REJECT,
                public_reason=reason,
                internal_utility=u_score,
                hard_constraint_violated=not all_hard_constraints_ok,
            )

        # 2. Construct dynamic counteroffer adapting to incoming proposal and round progress
        counter_qty = min(offer.quantity, self._private_available_stock)
        target_price = self._calculate_target_price(round_number, max_rounds)
        # Move partially toward buyer's price if buyer is above floor, otherwise hold >= floor
        blended_price = max(
            self._private_reservation_price,
            round(0.65 * target_price + 0.35 * max(offer.unit_price, self._private_reservation_price), 2),
        )
        # Ensure supplier does not offer a worse price than its own previous concession floor
        counter_price = max(self._private_reservation_price, min(self._private_aspiration_price, blended_price))

        target_delivery = self._calculate_target_delivery(round_number, max_rounds)
        counter_delivery = max(self._private_min_delivery, max(offer.delivery_period, target_delivery))

        # Explain publicly without leaking private values
        issues = []
        if qty_exceeds_stock:
            issues.append("quantity adjusted to feasible supply limit")
        if price_below_floor or u_score < effective_threshold:
            issues.append("unit price revised to better reflect commercial objectives")
        if delivery_impossible:
            issues.append("delivery period extended to achievable lead time")
        if not issues:
            issues.append("terms adjusted to improve mutual agreement balance")

        counter_reason = f"Supplier counteroffered: {', '.join(issues)}."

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
            hard_constraint_violated=not all_hard_constraints_ok,
        )
