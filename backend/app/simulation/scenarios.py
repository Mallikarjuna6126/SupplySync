"""Simulation scenario presets containing input parameters only.

Presets never store predetermined negotiation results, offers, or final metrics.
Every outcome is produced by executing the real multi-agent engine and SciPy planner.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List


SCENARIO_PRESETS: Dict[str, Dict[str, Any]] = {
    "normal_supply": {
        "scenario_key": "normal_supply",
        "name": "Scenario 1 — Normal Supply",
        "description": (
            "Balanced supply chain with sufficient supplier inventory (100 units) "
            "to satisfy manufacturer component requirements (80 units) and retailer "
            "customer demand (80 units). Agents negotiate prices, quantities, and "
            "delivery commitments through alternating offers."
        ),
        "recommended_shock_stock": 50,
        "max_rounds": 8,
        "supplier": {
            "available_stock": 100,
            "production_cost": 20.0,
            "reservation_price": 25.0,
            "aspiration_price": 42.0,
            "min_delivery_period": 2,
            "preferred_delivery_period": 5,
            "acceptance_threshold": 0.62,
            "concession_power": 1.25,
            "weights": {"price": 0.55, "quantity": 0.25, "delivery": 0.20},
        },
        "manufacturer": {
            "production_capacity": 90,
            "target_raw_material_qty": 80,
            "manufacturing_cost": 18.0,
            "production_yield": 1.0,
            "buy_reservation_price": 38.0,
            "buy_aspiration_price": 24.0,
            "buy_preferred_delivery": 2,
            "buy_max_delivery": 6,
            "buy_acceptance_threshold": 0.60,
            "buy_concession_power": 1.10,
            "buy_weights": {"price": 0.50, "quantity": 0.35, "delivery": 0.15},
            "sell_reservation_price": 52.0,
            "sell_aspiration_price": 76.0,
            "min_margin": 8.0,
            "sell_min_delivery": 3,
            "sell_preferred_delivery": 6,
            "sell_acceptance_threshold": 0.60,
            "sell_concession_power": 1.20,
            "sell_weights": {"price": 0.55, "quantity": 0.25, "delivery": 0.20},
        },
        "retailer": {
            "buy_reservation_price": 78.0,
            "buy_aspiration_price": 54.0,
            "distribution_cost": 5.0,
            "preferred_delivery_period": 3,
            "max_delivery_period": 7,
            "acceptance_threshold": 0.58,
            "concession_power": 1.0,
            "weights": {"price": 0.45, "quantity": 0.40, "delivery": 0.15},
            "segments": [
                {
                    "name": "essential",
                    "demand": 30,
                    "priority_weight": 3.0,
                    "unmet_penalty": 140.0,
                },
                {
                    "name": "standard",
                    "demand": 30,
                    "priority_weight": 2.0,
                    "unmet_penalty": 85.0,
                },
                {
                    "name": "discretionary",
                    "demand": 20,
                    "priority_weight": 1.0,
                    "unmet_penalty": 45.0,
                },
            ],
        },
    },
    "sudden_shortage": {
        "scenario_key": "sudden_shortage",
        "name": "Scenario 2 — Sudden Supply Shortage",
        "description": (
            "Starts with 100 units of supplier stock and 80 units of demand. After "
            "initial agreements are reached, reduce supplier inventory to 50 units "
            "to trigger upstream renegotiation, production recalculation, downstream "
            "renegotiation, priority-aware allocation, and fairness analysis."
        ),
        "recommended_shock_stock": 50,
        "max_rounds": 8,
        "supplier": {
            "available_stock": 100,
            "production_cost": 20.0,
            "reservation_price": 25.0,
            "aspiration_price": 42.0,
            "min_delivery_period": 2,
            "preferred_delivery_period": 5,
            "acceptance_threshold": 0.62,
            "concession_power": 1.25,
            "weights": {"price": 0.55, "quantity": 0.25, "delivery": 0.20},
        },
        "manufacturer": {
            "production_capacity": 90,
            "target_raw_material_qty": 80,
            "manufacturing_cost": 18.0,
            "production_yield": 1.0,
            "buy_reservation_price": 38.0,
            "buy_aspiration_price": 24.0,
            "buy_preferred_delivery": 2,
            "buy_max_delivery": 6,
            "buy_acceptance_threshold": 0.60,
            "buy_concession_power": 1.10,
            "buy_weights": {"price": 0.50, "quantity": 0.35, "delivery": 0.15},
            "sell_reservation_price": 52.0,
            "sell_aspiration_price": 76.0,
            "min_margin": 8.0,
            "sell_min_delivery": 3,
            "sell_preferred_delivery": 6,
            "sell_acceptance_threshold": 0.60,
            "sell_concession_power": 1.20,
            "sell_weights": {"price": 0.55, "quantity": 0.25, "delivery": 0.20},
        },
        "retailer": {
            "buy_reservation_price": 78.0,
            "buy_aspiration_price": 54.0,
            "distribution_cost": 5.0,
            "preferred_delivery_period": 3,
            "max_delivery_period": 7,
            "acceptance_threshold": 0.58,
            "concession_power": 1.0,
            "weights": {"price": 0.45, "quantity": 0.40, "delivery": 0.15},
            "segments": [
                {
                    "name": "essential",
                    "demand": 30,
                    "priority_weight": 3.0,
                    "unmet_penalty": 140.0,
                },
                {
                    "name": "standard",
                    "demand": 30,
                    "priority_weight": 2.0,
                    "unmet_penalty": 85.0,
                },
                {
                    "name": "discretionary",
                    "demand": 20,
                    "priority_weight": 1.0,
                    "unmet_penalty": 45.0,
                },
            ],
        },
    },
    "cost_demand_disruption": {
        "scenario_key": "cost_demand_disruption",
        "name": "Scenario 3 — Cost & Demand Disruption",
        "description": (
            "Severe disruption with surging customer demand (120 units) and sharply "
            "higher supplier production cost and reservation price. Demonstrates "
            "negotiation round limits, non-overlapping reservation constraints, "
            "explicit failure recording, and deterministic fallback / NO_TRADE handling."
        ),
        "recommended_shock_stock": 35,
        "max_rounds": 8,
        "supplier": {
            "available_stock": 70,
            "production_cost": 34.0,
            "reservation_price": 42.0,
            "aspiration_price": 54.0,
            "min_delivery_period": 3,
            "preferred_delivery_period": 6,
            "acceptance_threshold": 0.65,
            "concession_power": 1.40,
            "weights": {"price": 0.60, "quantity": 0.20, "delivery": 0.20},
        },
        "manufacturer": {
            "production_capacity": 90,
            "target_raw_material_qty": 100,
            "manufacturing_cost": 22.0,
            "production_yield": 1.0,
            "buy_reservation_price": 38.0,
            "buy_aspiration_price": 26.0,
            "buy_preferred_delivery": 2,
            "buy_max_delivery": 5,
            "buy_acceptance_threshold": 0.65,
            "buy_concession_power": 1.30,
            "buy_weights": {"price": 0.55, "quantity": 0.30, "delivery": 0.15},
            "sell_reservation_price": 68.0,
            "sell_aspiration_price": 86.0,
            "min_margin": 10.0,
            "sell_min_delivery": 3,
            "sell_preferred_delivery": 6,
            "sell_acceptance_threshold": 0.62,
            "sell_concession_power": 1.30,
            "sell_weights": {"price": 0.55, "quantity": 0.25, "delivery": 0.20},
        },
        "retailer": {
            "buy_reservation_price": 76.0,
            "buy_aspiration_price": 58.0,
            "distribution_cost": 5.0,
            "preferred_delivery_period": 3,
            "max_delivery_period": 7,
            "acceptance_threshold": 0.60,
            "concession_power": 1.10,
            "weights": {"price": 0.45, "quantity": 0.40, "delivery": 0.15},
            "segments": [
                {
                    "name": "essential",
                    "demand": 45,
                    "priority_weight": 3.0,
                    "unmet_penalty": 140.0,
                },
                {
                    "name": "standard",
                    "demand": 45,
                    "priority_weight": 2.0,
                    "unmet_penalty": 85.0,
                },
                {
                    "name": "discretionary",
                    "demand": 30,
                    "priority_weight": 1.0,
                    "unmet_penalty": 45.0,
                },
            ],
        },
    },
}


def get_scenario_preset(scenario_key: str) -> Dict[str, Any]:
    """Return a deep copy of a named scenario preset."""
    if scenario_key not in SCENARIO_PRESETS:
        raise KeyError(
            f"Unknown scenario '{scenario_key}'. Valid options: {list(SCENARIO_PRESETS.keys())}"
        )
    return deepcopy(SCENARIO_PRESETS[scenario_key])


def list_public_scenarios() -> List[Dict[str, Any]]:
    """Return public scenario metadata suitable for the frontend selector.

    Private agent reservation prices and internal production costs are omitted
    from the public overview list while keeping public demand/capacity defaults.
    """
    output = []
    for key, cfg in SCENARIO_PRESETS.items():
        total_demand = sum(s["demand"] for s in cfg["retailer"]["segments"])
        output.append(
            {
                "scenario_key": key,
                "name": cfg["name"],
                "description": cfg["description"],
                "recommended_shock_stock": cfg["recommended_shock_stock"],
                "max_rounds": cfg["max_rounds"],
                "initial_supplier_stock": cfg["supplier"]["available_stock"],
                "manufacturer_requirement": cfg["manufacturer"]["target_raw_material_qty"],
                "manufacturer_capacity": cfg["manufacturer"]["production_capacity"],
                "total_retailer_demand": total_demand,
                "segments": [
                    {
                        "name": s["name"],
                        "demand": s["demand"],
                        "priority_weight": s["priority_weight"],
                    }
                    for s in cfg["retailer"]["segments"]
                ],
            }
        )
    return output
