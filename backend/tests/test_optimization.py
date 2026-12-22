"""Tests for the independent SciPy centralized optimization planner."""

from __future__ import annotations

from app.optimization.centralized_planner import solve_centralized_plan


def test_centralized_planner_normal_supply():
    segments = [
        {"name": "essential", "demand": 30, "priority_weight": 3.0, "unmet_penalty": 140.0},
        {"name": "standard", "demand": 30, "priority_weight": 2.0, "unmet_penalty": 85.0},
        {"name": "discretionary", "demand": 20, "priority_weight": 1.0, "unmet_penalty": 45.0},
    ]
    res = solve_centralized_plan(
        supplier_available_stock=100,
        supplier_unit_cost=20.0,
        manufacturer_capacity=90,
        manufacturer_unit_cost=18.0,
        production_yield=1.0,
        retailer_distribution_cost=5.0,
        segments=segments,
    )
    assert res["solver_status"] == "OPTIMAL"
    assert res["total_fulfilled"] == 80.0
    assert res["unmet_demand"] == 0.0
    assert res["fulfillment_percentage"] == 100.0
    assert res["fairness_percentage"] == 100.0
    # 80 * (20 + 18 + 5) = 3440.0
    assert res["operating_cost"] == 3440.0


def test_centralized_planner_shortage_respects_supply_and_prioritizes_penalties():
    segments = [
        {"name": "essential", "demand": 30, "priority_weight": 3.0, "unmet_penalty": 140.0},
        {"name": "standard", "demand": 30, "priority_weight": 2.0, "unmet_penalty": 85.0},
        {"name": "discretionary", "demand": 20, "priority_weight": 1.0, "unmet_penalty": 45.0},
    ]
    res = solve_centralized_plan(
        supplier_available_stock=50,
        supplier_unit_cost=20.0,
        manufacturer_capacity=90,
        manufacturer_unit_cost=18.0,
        production_yield=1.0,
        retailer_distribution_cost=5.0,
        segments=segments,
    )
    assert res["solver_status"] == "OPTIMAL"
    assert res["total_fulfilled"] == 50.0
    assert res["unmet_demand"] == 30.0
    assert res["operating_cost"] == 2150.0  # 50 * 43
    by_name = {s["name"]: s for s in res["segment_allocations"]}
    # LP minimizes penalty cost: fulfills essential (30) then standard (20)
    assert by_name["essential"]["allocated"] == 30.0
    assert by_name["standard"]["allocated"] == 20.0
    assert by_name["discretionary"]["allocated"] == 0.0
    assert res["computation_time_ms"] >= 0.0
