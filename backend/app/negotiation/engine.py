"""Alternating-offer bilateral negotiation engine for SupplySync AI."""

from __future__ import annotations

from typing import Callable, List
import uuid

from app.agents.manufacturer import ManufacturerAgent
from app.agents.retailer import RetailerAgent
from app.agents.supplier import SupplierAgent
from app.negotiation.models import (
    AgentAction,
    AgentDecision,
    BilateralResult,
    NegotiationStatus,
    Offer,
    OfferStatus,
    utc_now_iso,
)
from app.negotiation.protocol import compute_fallback_interval


class BilateralNegotiationEngine:
    """Executes genuine alternating-offer negotiations between two supply chain agents.

    Neither agent is given direct access to the counterparty's private state.
    If the negotiation exceeds `max_rounds` or ends in explicit rejection without
    agreement, deterministic constraint-based fallback logic is executed.
    """

    def __init__(self, max_rounds: int = 8) -> None:
        self.max_rounds = max(1, int(max_rounds))

    def _run_bilateral_loop(
        self,
        negotiation_id: str,
        stage: str,
        seller_role: str,
        buyer_role: str,
        opening_offer: Offer,
        evaluate_by_buyer: Callable[[Offer, int, int], AgentDecision],
        evaluate_by_seller: Callable[[Offer, int, int], AgentDecision],
        seller_max_qty: int,
        buyer_max_qty: int,
        seller_reservation_price: float,
        buyer_reservation_price: float,
        seller_min_delivery: int,
        buyer_max_delivery: int,
        is_renegotiation: bool = False,
        version: int = 1,
    ) -> BilateralResult:
        started_at = utc_now_iso()
        offers: List[Offer] = []

        # Short-circuit if zero feasible quantity exists
        if seller_max_qty <= 0 or buyer_max_qty <= 0:
            reason = (
                "Negotiation skipped/closed as NO_TRADE: zero feasible quantity available "
                "from upstream capacity or demand."
            )
            return BilateralResult(
                negotiation_id=negotiation_id,
                stage=stage,
                seller_role=seller_role,
                buyer_role=buyer_role,
                status=NegotiationStatus.NO_TRADE,
                max_rounds=self.max_rounds,
                rounds_completed=0,
                offers=[],
                agreed_quantity=0,
                agreed_unit_price=None,
                agreed_delivery_period=None,
                fallback_used=True,
                failure_reason=reason,
                fallback_method="zero_quantity_check",
                started_at=started_at,
                completed_at=utc_now_iso(),
                is_renegotiation=is_renegotiation,
                version=version,
            )

        current_offer = opening_offer
        offers.append(current_offer)
        current_round = 1
        failure_reason = ""
        agreed = False

        while current_round <= self.max_rounds:
            # Determine which party evaluates the current offer
            if current_offer.receiver == buyer_role:
                decision = evaluate_by_buyer(
                    current_offer, current_round, self.max_rounds
                )
            else:
                decision = evaluate_by_seller(
                    current_offer, current_round, self.max_rounds
                )

            if decision.action == AgentAction.ACCEPT:
                current_offer.status = OfferStatus.ACCEPTED
                current_offer.reason = decision.public_reason
                agreed = True
                break

            if decision.action == AgentAction.REJECT:
                current_offer.status = OfferStatus.REJECTED
                current_offer.reason = decision.public_reason
                failure_reason = decision.public_reason
                break

            # COUNTEROFFER
            current_offer.status = OfferStatus.COUNTEROFFERED
            if decision.counteroffer is None:
                failure_reason = "Agent chose to counteroffer but produced no valid offer."
                current_offer.status = OfferStatus.EXPIRED
                break

            if current_round >= self.max_rounds:
                current_offer.status = OfferStatus.EXPIRED
                failure_reason = (
                    f"Maximum negotiation round limit ({self.max_rounds}) reached "
                    "without mutual agreement."
                )
                break

            current_round += 1
            next_offer = decision.counteroffer
            next_offer.round_number = current_round
            next_offer.status = OfferStatus.PROPOSED
            offers.append(next_offer)
            current_offer = next_offer

        if agreed:
            return BilateralResult(
                negotiation_id=negotiation_id,
                stage=stage,
                seller_role=seller_role,
                buyer_role=buyer_role,
                status=NegotiationStatus.AGREED,
                max_rounds=self.max_rounds,
                rounds_completed=current_round,
                offers=offers,
                agreed_quantity=int(current_offer.quantity),
                agreed_unit_price=round(float(current_offer.unit_price), 2),
                agreed_delivery_period=int(current_offer.delivery_period),
                fallback_used=False,
                failure_reason=None,
                fallback_method=None,
                started_at=started_at,
                completed_at=utc_now_iso(),
                is_renegotiation=is_renegotiation,
                version=version,
            )

        # Failed negotiation -> execute deterministic constraint-based fallback
        if not failure_reason:
            failure_reason = (
                f"Negotiation ended after {current_round} rounds without agreement."
            )

        interval = compute_fallback_interval(
            seller_max_qty=seller_max_qty,
            buyer_max_qty=buyer_max_qty,
            seller_reservation_price=seller_reservation_price,
            buyer_reservation_price=buyer_reservation_price,
            seller_min_delivery=seller_min_delivery,
            buyer_max_delivery=buyer_max_delivery,
        )

        if interval.is_feasible:
            return BilateralResult(
                negotiation_id=negotiation_id,
                stage=stage,
                seller_role=seller_role,
                buyer_role=buyer_role,
                status=NegotiationStatus.FALLBACK_AGREED,
                max_rounds=self.max_rounds,
                rounds_completed=current_round,
                offers=offers,
                agreed_quantity=int(interval.max_quantity),
                agreed_unit_price=interval.settlement_price,
                agreed_delivery_period=interval.delivery_period,
                fallback_used=True,
                failure_reason=failure_reason,
                fallback_method="midpoint_constraint_fallback",
                started_at=started_at,
                completed_at=utc_now_iso(),
                is_renegotiation=is_renegotiation,
                version=version,
            )

        return BilateralResult(
            negotiation_id=negotiation_id,
            stage=stage,
            seller_role=seller_role,
            buyer_role=buyer_role,
            status=NegotiationStatus.NO_TRADE,
            max_rounds=self.max_rounds,
            rounds_completed=current_round,
            offers=offers,
            agreed_quantity=0,
            agreed_unit_price=None,
            agreed_delivery_period=None,
            fallback_used=True,
            failure_reason=f"{failure_reason} Fallback check: {interval.reason}",
            fallback_method="no_feasible_interval",
            started_at=started_at,
            completed_at=utc_now_iso(),
            is_renegotiation=is_renegotiation,
            version=version,
        )

    def negotiate_upstream(
        self,
        supplier: SupplierAgent,
        manufacturer: ManufacturerAgent,
        is_renegotiation: bool = False,
        version: int = 1,
    ) -> BilateralResult:
        """Stage A: Supplier <-> Manufacturer raw-material negotiation."""
        negotiation_id = str(uuid.uuid4())
        # Hint only the public order quantity requested by the buyer (no private price/cost!)
        requested_qty = manufacturer.get_target_raw_material_qty()
        opening = supplier.generate_opening_offer(
            negotiation_id=negotiation_id,
            receiver_role=manufacturer.role,
            max_rounds=self.max_rounds,
            requested_hint_qty=requested_qty,
        )
        max_useful_raw = int(
            manufacturer.get_production_capacity() / manufacturer.get_production_yield()
        )
        buyer_max_qty = min(requested_qty, max_useful_raw)

        return self._run_bilateral_loop(
            negotiation_id=negotiation_id,
            stage="UPSTREAM",
            seller_role=supplier.role,
            buyer_role=manufacturer.role,
            opening_offer=opening,
            evaluate_by_buyer=manufacturer.evaluate_supplier_offer,
            evaluate_by_seller=supplier.evaluate_offer,
            seller_max_qty=supplier.get_available_stock(),
            buyer_max_qty=buyer_max_qty,
            seller_reservation_price=supplier.get_reservation_price(),
            buyer_reservation_price=manufacturer.get_buy_reservation_price(),
            seller_min_delivery=supplier.get_min_delivery(),
            buyer_max_delivery=manufacturer.get_buy_max_delivery(),
            is_renegotiation=is_renegotiation,
            version=version,
        )

    def negotiate_downstream(
        self,
        manufacturer: ManufacturerAgent,
        retailer: RetailerAgent,
        is_renegotiation: bool = False,
        version: int = 1,
    ) -> BilateralResult:
        """Stage B: Manufacturer <-> Retailer finished-product negotiation."""
        negotiation_id = str(uuid.uuid4())
        opening = manufacturer.generate_opening_sell_offer(
            negotiation_id=negotiation_id,
            receiver_role=retailer.role,
            max_rounds=self.max_rounds,
        )
        return self._run_bilateral_loop(
            negotiation_id=negotiation_id,
            stage="DOWNSTREAM",
            seller_role=manufacturer.role,
            buyer_role=retailer.role,
            opening_offer=opening,
            evaluate_by_buyer=retailer.evaluate_offer,
            evaluate_by_seller=manufacturer.evaluate_retailer_offer,
            seller_max_qty=manufacturer.get_max_producible_qty(),
            buyer_max_qty=retailer.get_total_demand(),
            seller_reservation_price=manufacturer.get_sell_reservation_price(),
            buyer_reservation_price=retailer.get_reservation_price(),
            seller_min_delivery=manufacturer.get_sell_min_delivery(),
            buyer_max_delivery=retailer.get_max_delivery(),
            is_renegotiation=is_renegotiation,
            version=version,
        )
