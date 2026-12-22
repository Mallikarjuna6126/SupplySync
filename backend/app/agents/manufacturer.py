"""Manufacturer Agent with separate purchasing and selling decision policies."""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.agents.base_agent import BaseSupplyChainAgent
from app.negotiation.models import AgentAction, AgentDecision, Offer, OfferStatus
from app.negotiation.utility import (
    UtilityWeights,
    buyer_delivery_utility,
    buyer_price_utility,
    concession_fraction,
    quantity_utility,
    seller_delivery_utility,
    seller_price_utility,
    total_utility,
)


class ManufacturerBuyingPolicy:
    """Purchasing policy used by Manufacturer in Stage A (Supplier <-> Manufacturer)."""

    def __init__(
        self,
        target_raw_material_qty: int,
        buy_reservation_price: float,
        buy_aspiration_price: float,
        buy_preferred_delivery: int = 2,
        buy_max_delivery: int = 6,
        weights: Optional[UtilityWeights] = None,
        acceptance_threshold: float = 0.60,
        concession_power: float = 1.10,
    ) -> None:
        self.target_raw_material_qty = max(0, int(target_raw_material_qty))
        self.buy_reservation_price = float(buy_reservation_price)
        self.buy_aspiration_price = min(
            float(buy_aspiration_price), float(buy_reservation_price)
        )
        self.buy_preferred_delivery = max(1, int(buy_preferred_delivery))
        self.buy_max_delivery = max(self.buy_preferred_delivery, int(buy_max_delivery))
        self.weights = weights or UtilityWeights(price=0.50, quantity=0.35, delivery=0.15)
        self.acceptance_threshold = float(acceptance_threshold)
        self.concession_power = max(0.2, float(concession_power))

    def compute_utility(self, quantity: int, unit_price: float, delivery_period: int) -> float:
        u_p = buyer_price_utility(
            unit_price, self.buy_reservation_price, self.buy_aspiration_price
        )
        u_q = quantity_utility(
            quantity, self.target_raw_material_qty, self.target_raw_material_qty
        )
        u_d = buyer_delivery_utility(
            delivery_period, self.buy_preferred_delivery, self.buy_max_delivery
        )
        score, _ = total_utility(u_p, u_q, u_d, self.weights)
        return score

    def target_price(self, round_number: int, max_rounds: int) -> float:
        frac = concession_fraction(round_number, max_rounds, self.concession_power)
        raw = self.buy_aspiration_price + frac * (
            self.buy_reservation_price - self.buy_aspiration_price
        )
        return round(min(self.buy_reservation_price, raw), 2)

    def target_delivery(self, round_number: int, max_rounds: int) -> int:
        frac = concession_fraction(round_number, max_rounds, self.concession_power)
        span = self.buy_max_delivery - self.buy_preferred_delivery
        return int(min(self.buy_max_delivery, self.buy_preferred_delivery + round(frac * span)))


class ManufacturerSellingPolicy:
    """Selling policy used by Manufacturer in Stage B (Manufacturer <-> Retailer)."""

    def __init__(
        self,
        manufacturing_cost: float,
        min_margin: float,
        base_sell_reservation_price: float,
        base_sell_aspiration_price: float,
        sell_min_delivery: int = 3,
        sell_preferred_delivery: int = 6,
        weights: Optional[UtilityWeights] = None,
        acceptance_threshold: float = 0.60,
        concession_power: float = 1.20,
    ) -> None:
        self.manufacturing_cost = max(0.0, float(manufacturing_cost))
        self.min_margin = max(0.0, float(min_margin))
        self.base_sell_reservation_price = float(base_sell_reservation_price)
        self.base_sell_aspiration_price = max(
            float(base_sell_aspiration_price), float(base_sell_reservation_price)
        )
        self.effective_sell_reservation_price = float(base_sell_reservation_price)
        self.effective_sell_aspiration_price = float(base_sell_aspiration_price)
        self.sell_min_delivery = max(1, int(sell_min_delivery))
        self.sell_preferred_delivery = max(
            self.sell_min_delivery, int(sell_preferred_delivery)
        )
        self.weights = weights or UtilityWeights(price=0.55, quantity=0.25, delivery=0.20)
        self.acceptance_threshold = float(acceptance_threshold)
        self.concession_power = max(0.2, float(concession_power))

    def update_cost_basis(self, raw_unit_price: Optional[float], production_yield: float) -> None:
        """Recalculate effective selling bounds from actual upstream procurement cost."""
        if raw_unit_price is None or production_yield <= 0:
            self.effective_sell_reservation_price = self.base_sell_reservation_price
            self.effective_sell_aspiration_price = max(
                self.base_sell_aspiration_price,
                self.effective_sell_reservation_price + 12.0,
            )
            return
        raw_cost_per_finished = raw_unit_price / float(production_yield)
        cost_plus_floor = round(
            raw_cost_per_finished + self.manufacturing_cost + self.min_margin, 2
        )
        self.effective_sell_reservation_price = max(
            self.base_sell_reservation_price, cost_plus_floor
        )
        self.effective_sell_aspiration_price = max(
            self.base_sell_aspiration_price,
            round(self.effective_sell_reservation_price + 16.0, 2),
        )

    def compute_utility(
        self,
        quantity: int,
        unit_price: float,
        delivery_period: int,
        max_producible_qty: int,
    ) -> float:
        u_p = seller_price_utility(
            unit_price,
            self.effective_sell_reservation_price,
            self.effective_sell_aspiration_price,
        )
        u_q = quantity_utility(quantity, max_producible_qty, max_producible_qty)
        u_d = seller_delivery_utility(
            delivery_period, self.sell_min_delivery, self.sell_preferred_delivery
        )
        score, _ = total_utility(u_p, u_q, u_d, self.weights)
        return score

    def target_price(self, round_number: int, max_rounds: int) -> float:
        frac = concession_fraction(round_number, max_rounds, self.concession_power)
        raw = self.effective_sell_aspiration_price - frac * (
            self.effective_sell_aspiration_price - self.effective_sell_reservation_price
        )
        return round(max(self.effective_sell_reservation_price, raw), 2)

    def target_delivery(self, round_number: int, max_rounds: int) -> int:
        frac = concession_fraction(round_number, max_rounds, self.concession_power)
        span = self.sell_preferred_delivery - self.sell_min_delivery
        return int(max(self.sell_min_delivery, self.sell_preferred_delivery - round(frac * span)))


class ManufacturerAgent(BaseSupplyChainAgent):
    """Autonomous Manufacturer bridging upstream raw materials and downstream sales."""

    def __init__(
        self,
        agent_id: str,
        production_capacity: int,
        target_raw_material_qty: int,
        manufacturing_cost: float,
        buy_reservation_price: float,
        buy_aspiration_price: float,
        sell_reservation_price: float,
        sell_aspiration_price: float,
        min_margin: float = 8.0,
        production_yield: float = 1.0,
        buy_preferred_delivery: int = 2,
        buy_max_delivery: int = 6,
        sell_min_delivery: int = 3,
        sell_preferred_delivery: int = 6,
        buy_weights: Optional[UtilityWeights] = None,
        sell_weights: Optional[UtilityWeights] = None,
        buy_acceptance_threshold: float = 0.60,
        sell_acceptance_threshold: float = 0.60,
        buy_concession_power: float = 1.10,
        sell_concession_power: float = 1.20,
    ) -> None:
        super().__init__(
            agent_id=agent_id,
            role="MANUFACTURER",
            public_objectives=[
                "Minimize raw-material procurement cost",
                "Maintain production feasibility within capacity",
                "Maximize customer order fulfillment at sustainable margins",
            ],
        )
        self._private_production_capacity: int = max(0, int(production_capacity))
        self._private_production_yield: float = max(0.01, float(production_yield))
        self._private_manufacturing_cost: float = max(0.0, float(manufacturing_cost))

        # Updated after Stage A agreement completes
        self._private_raw_materials_secured: int = 0
        self._private_raw_unit_price: Optional[float] = None
        self._private_upstream_delivery: int = 0

        self._buy_policy = ManufacturerBuyingPolicy(
            target_raw_material_qty=target_raw_material_qty,
            buy_reservation_price=buy_reservation_price,
            buy_aspiration_price=buy_aspiration_price,
            buy_preferred_delivery=buy_preferred_delivery,
            buy_max_delivery=buy_max_delivery,
            weights=buy_weights,
            acceptance_threshold=buy_acceptance_threshold,
            concession_power=buy_concession_power,
        )
        self._sell_policy = ManufacturerSellingPolicy(
            manufacturing_cost=manufacturing_cost,
            min_margin=min_margin,
            base_sell_reservation_price=sell_reservation_price,
            base_sell_aspiration_price=sell_aspiration_price,
            sell_min_delivery=sell_min_delivery,
            sell_preferred_delivery=sell_preferred_delivery,
            weights=sell_weights,
            acceptance_threshold=sell_acceptance_threshold,
            concession_power=sell_concession_power,
        )

    # --- Engine-only private accessors ---

    def get_production_capacity(self) -> int:
        return self._private_production_capacity

    def get_production_yield(self) -> float:
        return self._private_production_yield

    def get_manufacturing_cost(self) -> float:
        return self._private_manufacturing_cost

    def get_target_raw_material_qty(self) -> int:
        return self._buy_policy.target_raw_material_qty

    def get_buy_reservation_price(self) -> float:
        return self._buy_policy.buy_reservation_price

    def get_buy_max_delivery(self) -> int:
        return self._buy_policy.buy_max_delivery

    def get_sell_reservation_price(self) -> float:
        return self._sell_policy.effective_sell_reservation_price

    def get_sell_min_delivery(self) -> int:
        return self._sell_policy.sell_min_delivery

    def update_from_upstream_agreement(
        self,
        raw_qty_secured: int,
        raw_unit_price: Optional[float],
        upstream_delivery_period: int = 0,
    ) -> int:
        """Update production feasibility and downstream pricing from Stage A result."""
        self._private_raw_materials_secured = max(0, int(raw_qty_secured))
        self._private_raw_unit_price = raw_unit_price
        self._private_upstream_delivery = max(0, int(upstream_delivery_period))
        self._sell_policy.update_cost_basis(
            raw_unit_price, self._private_production_yield
        )
        # Ensure downstream delivery respects upstream lead time feasibility
        if upstream_delivery_period > 0:
            min_down = max(self._sell_policy.sell_min_delivery, upstream_delivery_period)
            self._sell_policy.sell_min_delivery = min_down
            self._sell_policy.sell_preferred_delivery = max(
                self._sell_policy.sell_preferred_delivery, min_down + 1
            )
        return self.get_max_producible_qty()

    def get_max_producible_qty(self) -> int:
        """Return max finished units producible from secured raw materials & capacity."""
        from_materials = int(
            self._private_raw_materials_secured * self._private_production_yield
        )
        return max(0, min(self._private_production_capacity, from_materials))

    def get_private_snapshot(self) -> Dict[str, Any]:
        bp = self._buy_policy
        sp = self._sell_policy
        return {
            "production_capacity": self._private_production_capacity,
            "production_yield": self._private_production_yield,
            "manufacturing_cost": self._private_manufacturing_cost,
            "raw_materials_secured": self._private_raw_materials_secured,
            "raw_unit_price": self._private_raw_unit_price,
            "max_producible_qty": self.get_max_producible_qty(),
            "buy_policy": {
                "target_raw_material_qty": bp.target_raw_material_qty,
                "reservation_price": bp.buy_reservation_price,
                "aspiration_price": bp.buy_aspiration_price,
                "preferred_delivery": bp.buy_preferred_delivery,
                "max_delivery": bp.buy_max_delivery,
                "acceptance_threshold": bp.acceptance_threshold,
                "concession_power": bp.concession_power,
            },
            "sell_policy": {
                "min_margin": sp.min_margin,
                "base_reservation_price": sp.base_sell_reservation_price,
                "effective_reservation_price": sp.effective_sell_reservation_price,
                "effective_aspiration_price": sp.effective_sell_aspiration_price,
                "min_delivery": sp.sell_min_delivery,
                "preferred_delivery": sp.sell_preferred_delivery,
                "acceptance_threshold": sp.acceptance_threshold,
                "concession_power": sp.concession_power,
            },
        }

    # --- Stage A: Buying from Supplier ---

    def evaluate_supplier_offer(
        self,
        offer: Offer,
        round_number: int,
        max_rounds: int,
    ) -> AgentDecision:
        """Evaluate an upstream raw-material offer using the buying policy."""
        self.current_negotiation_id = offer.negotiation_id
        self.status = "NEGOTIATING"
        bp = self._buy_policy

        price_too_high = offer.unit_price > bp.buy_reservation_price + 1e-9
        delivery_too_slow = offer.delivery_period > bp.buy_max_delivery
        qty_invalid = offer.quantity <= 0

        if qty_invalid:
            self.record_reject()
            return AgentDecision(
                action=AgentAction.REJECT,
                public_reason="Manufacturer rejected proposal: raw-material quantity must be positive.",
                internal_utility=0.0,
                hard_constraint_violated=True,
            )

        # Manufacturer will not buy more raw material than needed or capacity-justified
        max_useful_raw = int(
            self._private_production_capacity / self._private_production_yield
        )
        effective_cap = min(bp.target_raw_material_qty, max_useful_raw)
        qty_excess = offer.quantity > effective_cap

        u_score = bp.compute_utility(
            min(offer.quantity, effective_cap),
            offer.unit_price,
            offer.delivery_period,
        )

        progress = min(1.0, round_number / float(max(max_rounds, 1)))
        effective_threshold = max(
            0.35, bp.acceptance_threshold - 0.14 * (progress ** 1.5)
        )

        all_hard_ok = not price_too_high and not delivery_too_slow and not qty_excess

        if all_hard_ok and u_score >= effective_threshold:
            self.record_accept()
            return AgentDecision(
                action=AgentAction.ACCEPT,
                public_reason=(
                    "Manufacturer accepted raw-material proposal: price, quantity, and lead time "
                    "meet production requirements."
                ),
                internal_utility=u_score,
            )

        if round_number >= max_rounds:
            self.record_reject()
            if price_too_high:
                reason = "Manufacturer rejected final offer: unit price exceeds purchasing budget limits."
            elif delivery_too_slow:
                reason = "Manufacturer rejected final offer: delivery lead time exceeds production schedule."
            elif qty_excess:
                reason = "Manufacturer rejected final offer: quantity exceeds manufacturing demand."
            else:
                reason = "Manufacturer rejected final offer: terms did not meet procurement criteria."
            return AgentDecision(
                action=AgentAction.REJECT,
                public_reason=reason,
                internal_utility=u_score,
                hard_constraint_violated=not all_hard_ok,
            )

        target_price = bp.target_price(round_number, max_rounds)
        blended_price = min(
            bp.buy_reservation_price,
            round(0.65 * target_price + 0.35 * min(offer.unit_price, bp.buy_reservation_price), 2),
        )
        counter_price = max(bp.buy_aspiration_price, blended_price)
        counter_qty = max(1, min(offer.quantity, effective_cap)) if effective_cap > 0 else 0
        target_delivery = bp.target_delivery(round_number, max_rounds)
        counter_delivery = min(bp.buy_max_delivery, min(offer.delivery_period, target_delivery))
        counter_delivery = max(1, counter_delivery)

        issues = []
        if price_too_high or u_score < effective_threshold:
            issues.append("unit price lowered toward procurement target")
        if qty_excess:
            issues.append("quantity aligned to production requirement")
        if delivery_too_slow:
            issues.append("delivery window shortened to fit production schedule")
        if not issues:
            issues.append("terms refined to balance procurement cost and supply")

        counter_reason = f"Manufacturer counteroffered: {', '.join(issues)}."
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

    # --- Stage B: Selling to Retailer ---

    def generate_opening_sell_offer(
        self,
        negotiation_id: str,
        receiver_role: str,
        max_rounds: int,
    ) -> Offer:
        """Generate opening finished-product offer constrained by producible output."""
        self.current_negotiation_id = negotiation_id
        self.status = "NEGOTIATING"
        max_qty = self.get_max_producible_qty()
        sp = self._sell_policy
        price = sp.target_price(0, max_rounds)
        delivery = sp.target_delivery(0, max_rounds)
        self.record_proposal_sent()
        return Offer(
            negotiation_id=negotiation_id,
            sender=self.role,
            receiver=receiver_role,
            round_number=1,
            quantity=int(max_qty),
            unit_price=price,
            delivery_period=delivery,
            status=OfferStatus.PROPOSED,
            reason="Manufacturer submitted finished-product offer based on available production output.",
        )

    def evaluate_retailer_offer(
        self,
        offer: Offer,
        round_number: int,
        max_rounds: int,
    ) -> AgentDecision:
        """Evaluate a downstream retailer offer using the selling policy."""
        self.current_negotiation_id = offer.negotiation_id
        self.status = "NEGOTIATING"
        sp = self._sell_policy
        max_qty = self.get_max_producible_qty()

        if offer.quantity <= 0 or max_qty <= 0:
            self.record_reject()
            return AgentDecision(
                action=AgentAction.REJECT,
                public_reason="Manufacturer rejected proposal: no finished-product capacity available.",
                internal_utility=0.0,
                hard_constraint_violated=True,
            )

        qty_exceeds_cap = offer.quantity > max_qty
        price_below_floor = offer.unit_price < sp.effective_sell_reservation_price - 1e-9
        delivery_impossible = offer.delivery_period < sp.sell_min_delivery

        u_score = sp.compute_utility(
            offer.quantity, offer.unit_price, offer.delivery_period, max_qty
        )

        progress = min(1.0, round_number / float(max(max_rounds, 1)))
        effective_threshold = max(
            0.35, sp.acceptance_threshold - 0.14 * (progress ** 1.5)
        )

        all_hard_ok = not qty_exceeds_cap and not price_below_floor and not delivery_impossible

        if all_hard_ok and u_score >= effective_threshold:
            self.record_accept()
            return AgentDecision(
                action=AgentAction.ACCEPT,
                public_reason=(
                    "Manufacturer accepted finished-product order: terms maintain production "
                    "feasibility and sustainable margin."
                ),
                internal_utility=u_score,
            )

        if round_number >= max_rounds:
            self.record_reject()
            if qty_exceeds_cap:
                reason = "Manufacturer rejected final offer: requested volume exceeds producible inventory."
            elif price_below_floor:
                reason = "Manufacturer rejected final offer: unit price does not cover sustainable margin."
            elif delivery_impossible:
                reason = "Manufacturer rejected final offer: requested delivery lead time is infeasible."
            else:
                reason = "Manufacturer rejected final offer: terms did not meet sales criteria."
            return AgentDecision(
                action=AgentAction.REJECT,
                public_reason=reason,
                internal_utility=u_score,
                hard_constraint_violated=not all_hard_ok,
            )

        counter_qty = min(offer.quantity, max_qty)
        target_price = sp.target_price(round_number, max_rounds)
        blended_price = max(
            sp.effective_sell_reservation_price,
            round(
                0.65 * target_price
                + 0.35 * max(offer.unit_price, sp.effective_sell_reservation_price),
                2,
            ),
        )
        counter_price = min(sp.effective_sell_aspiration_price, blended_price)
        target_delivery = sp.target_delivery(round_number, max_rounds)
        counter_delivery = max(sp.sell_min_delivery, max(offer.delivery_period, target_delivery))

        issues = []
        if qty_exceeds_cap:
            issues.append("quantity capped to producible finished inventory")
        if price_below_floor or u_score < effective_threshold:
            issues.append("unit price adjusted to maintain feasible production margin")
        if delivery_impossible:
            issues.append("delivery commitment aligned to manufacturing schedule")
        if not issues:
            issues.append("proposal adjusted for balanced settlement")

        counter_reason = f"Manufacturer counteroffered: {', '.join(issues)}."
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
