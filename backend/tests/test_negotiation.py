"""Tests for alternating-offer negotiation engine, utility math, and fallback."""

from __future__ import annotations

from app.agents.manufacturer import ManufacturerAgent
from app.agents.supplier import SupplierAgent
from app.negotiation.engine import BilateralNegotiationEngine
from app.negotiation.models import NegotiationStatus
from app.negotiation.utility import (
    UtilityWeights,
    buyer_price_utility,
    concession_fraction,
    seller_price_utility,
    total_utility,
)


def test_utility_functions_normalized_and_safe():
    assert seller_price_utility(20, 25, 40) == 0.0
    assert seller_price_utility(40, 25, 40) == 1.0
    assert seller_price_utility(32.5, 25, 40) == 0.5
    # Division by zero safety
    assert seller_price_utility(30, 30, 30) == 1.0

    assert buyer_price_utility(45, 40, 25) == 0.0
    assert buyer_price_utility(25, 40, 25) == 1.0
    assert buyer_price_utility(32.5, 40, 25) == 0.5
    assert buyer_price_utility(25, 25, 25) == 1.0

    w = UtilityWeights(price=2.0, quantity=1.0, delivery=1.0)
    score, breakdown = total_utility(0.8, 0.6, 0.4, w)
    assert 0.0 <= score <= 1.0
    assert breakdown["u_total"] == round(score, 4)

    assert concession_fraction(0, 8, 1.2) == 0.0
    assert concession_fraction(8, 8, 1.2) == 1.0
    assert concession_fraction(4, 8, 1.0) == 0.5


def test_bilateral_negotiation_generates_dynamic_counteroffers_and_agrees():
    supplier = SupplierAgent(
        agent_id="s1",
        available_stock=100,
        production_cost=20.0,
        reservation_price=25.0,
        aspiration_price=42.0,
        min_delivery_period=2,
        preferred_delivery_period=5,
        acceptance_threshold=0.62,
        concession_power=1.25,
    )
    mfg = ManufacturerAgent(
        agent_id="m1",
        production_capacity=90,
        target_raw_material_qty=80,
        manufacturing_cost=18.0,
        buy_reservation_price=38.0,
        buy_aspiration_price=24.0,
        sell_reservation_price=52.0,
        sell_aspiration_price=76.0,
        buy_acceptance_threshold=0.60,
        buy_concession_power=1.10,
    )

    engine = BilateralNegotiationEngine(max_rounds=8)
    result = engine.negotiate_upstream(supplier, mfg)

    assert result.status in (NegotiationStatus.AGREED, NegotiationStatus.FALLBACK_AGREED)
    assert len(result.offers) >= 2
    assert result.rounds_completed <= 8
    assert 0 < result.agreed_quantity <= 80
    assert result.agreed_unit_price is not None
    # Hard constraints honored by both parties
    assert 25.0 <= result.agreed_unit_price <= 38.0
    assert result.agreed_quantity <= supplier.get_available_stock()
    # Dynamic offers: price should change between consecutive rounds
    prices = [o.unit_price for o in result.offers]
    assert len(set(prices)) >= 2


def test_non_overlapping_reservations_trigger_failed_round_limit_and_no_trade():
    supplier = SupplierAgent(
        agent_id="s1",
        available_stock=70,
        production_cost=34.0,
        reservation_price=44.0,
        aspiration_price=56.0,
        acceptance_threshold=0.70,
    )
    mfg = ManufacturerAgent(
        agent_id="m1",
        production_capacity=90,
        target_raw_material_qty=80,
        manufacturing_cost=22.0,
        buy_reservation_price=36.0,
        buy_aspiration_price=24.0,
        sell_reservation_price=68.0,
        sell_aspiration_price=84.0,
        buy_acceptance_threshold=0.70,
    )

    engine = BilateralNegotiationEngine(max_rounds=6)
    result = engine.negotiate_upstream(supplier, mfg)

    assert result.status == NegotiationStatus.NO_TRADE
    assert result.fallback_used is True
    assert result.rounds_completed == 6
    assert result.agreed_quantity == 0
    assert result.agreed_unit_price is None
    assert result.failure_reason is not None


def test_overlapping_strict_agents_trigger_deterministic_fallback_allocation():
    supplier = SupplierAgent(
        agent_id="s1",
        available_stock=60,
        production_cost=20.0,
        reservation_price=30.0,
        aspiration_price=50.0,
        acceptance_threshold=0.98,  # impossibly strict threshold forces round-limit fallback
        concession_power=3.0,
    )
    mfg = ManufacturerAgent(
        agent_id="m1",
        production_capacity=90,
        target_raw_material_qty=80,
        manufacturing_cost=15.0,
        buy_reservation_price=34.0,
        buy_aspiration_price=18.0,
        sell_reservation_price=55.0,
        sell_aspiration_price=75.0,
        buy_acceptance_threshold=0.98,
        buy_concession_power=3.0,
    )

    engine = BilateralNegotiationEngine(max_rounds=4)
    result = engine.negotiate_upstream(supplier, mfg)

    assert result.status == NegotiationStatus.FALLBACK_AGREED
    assert result.fallback_used is True
    assert result.rounds_completed == 4
    assert result.agreed_quantity == 60
    assert 30.0 <= result.agreed_unit_price <= 34.0
