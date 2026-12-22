"""Unit tests for Supplier, Manufacturer, and Retailer autonomous agents."""

from __future__ import annotations

from app.agents.manufacturer import ManufacturerAgent
from app.agents.retailer import (
    DemandSegment,
    RetailerAgent,
    allocate_weighted_max_min,
    compute_jains_fairness_index,
)
from app.agents.supplier import SupplierAgent
from app.negotiation.models import AgentAction, Offer, OfferStatus


def test_supplier_rejects_impossible_quantity_and_below_reservation_price():
    supplier = SupplierAgent(
        agent_id="s1",
        available_stock=50,
        production_cost=20.0,
        reservation_price=28.0,
        aspiration_price=42.0,
        min_delivery_period=2,
        preferred_delivery_period=5,
    )

    # Zero quantity must be rejected
    zero_offer = Offer(
        negotiation_id="n1",
        sender="MANUFACTURER",
        receiver="SUPPLIER",
        round_number=1,
        quantity=0,
        unit_price=40.0,
        delivery_period=5,
        status=OfferStatus.PROPOSED,
    )
    d0 = supplier.evaluate_offer(zero_offer, round_number=1, max_rounds=8)
    assert d0.action == AgentAction.REJECT

    # Excess quantity cannot be accepted
    excess_offer = Offer(
        negotiation_id="n1",
        sender="MANUFACTURER",
        receiver="SUPPLIER",
        round_number=8,
        quantity=80,
        unit_price=45.0,
        delivery_period=5,
        status=OfferStatus.PROPOSED,
    )
    d1 = supplier.evaluate_offer(excess_offer, round_number=8, max_rounds=8)
    assert d1.action == AgentAction.REJECT
    assert d1.hard_constraint_violated is True

    # Below-reservation price must never be accepted even at final round
    low_price = Offer(
        negotiation_id="n1",
        sender="MANUFACTURER",
        receiver="SUPPLIER",
        round_number=8,
        quantity=40,
        unit_price=22.0,
        delivery_period=5,
        status=OfferStatus.PROPOSED,
    )
    d2 = supplier.evaluate_offer(low_price, round_number=8, max_rounds=8)
    assert d2.action == AgentAction.REJECT
    # Public reason must NOT expose the exact reservation number "28"
    assert "28" not in d2.public_reason


def test_manufacturer_respects_buy_limit_and_production_capacity():
    mfg = ManufacturerAgent(
        agent_id="m1",
        production_capacity=60,
        target_raw_material_qty=80,
        manufacturing_cost=15.0,
        buy_reservation_price=35.0,
        buy_aspiration_price=22.0,
        sell_reservation_price=50.0,
        sell_aspiration_price=72.0,
        min_margin=8.0,
    )

    # Buy price above reservation must never be accepted
    expensive = Offer(
        negotiation_id="n2",
        sender="SUPPLIER",
        receiver="MANUFACTURER",
        round_number=8,
        quantity=50,
        unit_price=45.0,
        delivery_period=3,
    )
    d_buy = mfg.evaluate_supplier_offer(expensive, round_number=8, max_rounds=8)
    assert d_buy.action == AgentAction.REJECT
    assert "35" not in d_buy.public_reason

    # Production capacity caps finished output even with 100 raw materials
    max_out = mfg.update_from_upstream_agreement(
        raw_qty_secured=100, raw_unit_price=30.0, upstream_delivery_period=3
    )
    assert max_out == 60
    assert mfg.get_max_producible_qty() == 60

    # Selling floor updates dynamically: 30 + 15 + 8 = 53.0
    assert mfg.get_sell_reservation_price() == 53.0

    # Retailer offering > producible qty cannot be accepted
    over_order = Offer(
        negotiation_id="n3",
        sender="RETAILER",
        receiver="MANUFACTURER",
        round_number=8,
        quantity=80,
        unit_price=75.0,
        delivery_period=6,
    )
    d_sell = mfg.evaluate_retailer_offer(over_order, round_number=8, max_rounds=8)
    assert d_sell.action == AgentAction.REJECT


def test_retailer_respects_purchasing_limit_and_allocates_fairly():
    segments = [
        DemandSegment("essential", demand=30, priority_weight=3.0, unmet_penalty=140.0),
        DemandSegment("standard", demand=30, priority_weight=2.0, unmet_penalty=85.0),
        DemandSegment("discretionary", demand=20, priority_weight=1.0, unmet_penalty=45.0),
    ]
    retailer = RetailerAgent(
        agent_id="r1",
        segments=segments,
        buy_reservation_price=75.0,
        buy_aspiration_price=55.0,
    )

    too_expensive = Offer(
        negotiation_id="n4",
        sender="MANUFACTURER",
        receiver="RETAILER",
        round_number=8,
        quantity=80,
        unit_price=90.0,
        delivery_period=4,
    )
    d = retailer.evaluate_offer(too_expensive, round_number=8, max_rounds=8)
    assert d.action == AgentAction.REJECT
    assert "75" not in d.public_reason

    alloc = allocate_weighted_max_min(segments, available_units=50)
    assert alloc["total_allocated"] == 50
    assert alloc["total_unmet"] == 30
    by_name = {s["name"]: s for s in alloc["segments"]}
    # Priority order respected in fulfillment percentage
    assert by_name["essential"]["fulfillment_rate"] > by_name["standard"]["fulfillment_rate"]
    assert by_name["standard"]["fulfillment_rate"] > by_name["discretionary"]["fulfillment_rate"]
    assert 0.0 < alloc["fairness_index"] <= 1.0

    # Zero-demand and zero-allocation edge cases
    assert compute_jains_fairness_index([]) == 1.0
    assert compute_jains_fairness_index([0.0, 0.0, 0.0]) == 0.0
    assert compute_jains_fairness_index([1.0, 1.0, 1.0]) == 1.0
