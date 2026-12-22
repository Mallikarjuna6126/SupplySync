"""Negotiation protocol helpers and deterministic constraint-based fallback."""

from __future__ import annotations

from typing import Optional

from app.negotiation.models import FeasibilityInterval


def compute_fallback_interval(
    seller_max_qty: int,
    buyer_max_qty: int,
    seller_reservation_price: float,
    buyer_reservation_price: float,
    seller_min_delivery: int,
    buyer_max_delivery: int,
) -> FeasibilityInterval:
    """Calculate the deterministic constraint-feasible settlement interval.

    Called only when bilateral negotiation fails to reach agreement within the
    maximum round limit. Strictly respects inventory, capacity, demand,
    delivery, and reservation-price constraints.

    NOTE: This function executes inside the trusted server-side engine after
    negotiation termination; neither agent sees the other's reservation price.
    """
    max_qty = max(0, min(int(seller_max_qty), int(buyer_max_qty)))
    if max_qty <= 0:
        return FeasibilityInterval(
            is_feasible=False,
            max_quantity=0,
            min_price=None,
            max_price=None,
            settlement_price=None,
            delivery_period=None,
            reason="Zero feasible quantity available under current supply and capacity limits.",
        )

    if buyer_max_delivery < seller_min_delivery:
        return FeasibilityInterval(
            is_feasible=False,
            max_quantity=max_qty,
            min_price=round(seller_reservation_price, 2),
            max_price=round(buyer_reservation_price, 2),
            settlement_price=None,
            delivery_period=None,
            reason="Delivery commitment windows do not overlap between seller and buyer.",
        )

    if seller_reservation_price > buyer_reservation_price + 1e-9:
        return FeasibilityInterval(
            is_feasible=False,
            max_quantity=max_qty,
            min_price=None,
            max_price=None,
            settlement_price=None,
            delivery_period=None,
            reason="No mutually feasible price interval exists between parties (NO_TRADE).",
        )

    # Midpoint of the feasible price interval guarantees both parties satisfy
    # their reservation constraints equally.
    settlement_price = round((seller_reservation_price + buyer_reservation_price) / 2.0, 2)
    delivery_period = int(round((seller_min_delivery + buyer_max_delivery) / 2.0))
    delivery_period = max(seller_min_delivery, min(buyer_max_delivery, delivery_period))

    return FeasibilityInterval(
        is_feasible=True,
        max_quantity=max_qty,
        min_price=round(seller_reservation_price, 2),
        max_price=round(buyer_reservation_price, 2),
        settlement_price=settlement_price,
        delivery_period=delivery_period,
        reason=(
            f"Deterministic midpoint fallback allocation executed for {max_qty} units "
            f"within feasible price and delivery bounds."
        ),
    )
