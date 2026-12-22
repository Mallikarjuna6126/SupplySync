"""Centralized supply-chain optimization baseline using scipy.optimize.linprog.

Solves an independent linear program over the exact same scenario inputs
(available supplier stock, manufacturing capacity, production yield, economic
operating costs, customer segment demands, and unmet-demand penalties).

Does NOT copy or depend on negotiated outcomes or internal transfer prices.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List

import numpy as np
from scipy.optimize import linprog

from app.agents.retailer import compute_jains_fairness_index


def solve_centralized_plan(
    supplier_available_stock: int,
    supplier_unit_cost: float,
    manufacturer_capacity: int,
    manufacturer_unit_cost: float,
    production_yield: float,
    retailer_distribution_cost: float,
    segments: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute the optimal centralized allocation across customer demand segments.

    Decision variables (length 2 * n):
      x[0..n-1]     = units allocated to segment i (a_i >= 0)
      x[n..2*n-1]   = unmet demand for segment i   (u_i >= 0)

    Objective:
      minimize sum_i (unit_operating_cost * a_i + unmet_penalty_i * u_i)

    Subject to:
      sum_i a_i <= supplier_available_stock * production_yield
      sum_i a_i <= manufacturer_capacity
      a_i + u_i == demand_i   for all segments i
      a_i >= 0, u_i >= 0
    """
    t0 = time.perf_counter()

    stock = max(0, int(supplier_available_stock))
    capacity = max(0, int(manufacturer_capacity))
    prod_yield = max(0.01, float(production_yield))
    raw_cost_per_finished = max(0.0, float(supplier_unit_cost)) / prod_yield
    unit_operating_cost = (
        raw_cost_per_finished
        + max(0.0, float(manufacturer_unit_cost))
        + max(0.0, float(retailer_distribution_cost))
    )

    n = len(segments)
    total_demand = sum(max(0, int(s["demand"])) for s in segments)

    if n == 0 or total_demand == 0:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "solver": "scipy.optimize.linprog (HiGHS)",
            "solver_status": "OPTIMAL",
            "solver_message": "Trivial zero-demand problem.",
            "computation_time_ms": round(elapsed_ms, 3),
            "supply_limit_units": int(min(stock * prod_yield, capacity)),
            "unit_operating_cost": round(unit_operating_cost, 2),
            "total_demand": 0,
            "total_fulfilled": 0,
            "unmet_demand": 0,
            "fulfillment_percentage": 100.0,
            "operating_cost": 0.0,
            "unmet_penalty_cost": 0.0,
            "total_objective_cost": 0.0,
            "fairness_index": 1.0,
            "fairness_percentage": 100.0,
            "segment_allocations": [],
        }

    # Objective vector c: [unit_operating_cost for a_i, unmet_penalty_i for u_i]
    c = np.zeros(2 * n, dtype=float)
    demands = []
    penalties = []
    for i, s in enumerate(segments):
        d = max(0, int(s["demand"]))
        pen = max(0.0, float(s.get("unmet_penalty", 100.0)))
        demands.append(d)
        penalties.append(pen)
        c[i] = unit_operating_cost
        c[n + i] = pen

    # Inequality constraints: A_ub * x <= b_ub
    # 1) sum(a_i) <= supplier_available_stock * production_yield
    # 2) sum(a_i) <= manufacturer_capacity
    max_from_supply = float(int(stock * prod_yield))
    A_ub = np.zeros((2, 2 * n), dtype=float)
    A_ub[0, :n] = 1.0
    A_ub[1, :n] = 1.0
    b_ub = np.array([max_from_supply, float(capacity)], dtype=float)

    # Equality constraints: a_i + u_i == demand_i
    A_eq = np.zeros((n, 2 * n), dtype=float)
    b_eq = np.zeros(n, dtype=float)
    for i in range(n):
        A_eq[i, i] = 1.0
        A_eq[i, n + i] = 1.0
        b_eq[i] = float(demands[i])

    bounds = [(0.0, None) for _ in range(2 * n)]

    result = linprog(
        c=c,
        A_ub=A_ub,
        b_ub=b_ub,
        A_eq=A_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if not result.success or result.x is None:
        return {
            "solver": "scipy.optimize.linprog (HiGHS)",
            "solver_status": "FAILED",
            "solver_message": str(result.message),
            "computation_time_ms": round(elapsed_ms, 3),
            "supply_limit_units": int(min(max_from_supply, capacity)),
            "unit_operating_cost": round(unit_operating_cost, 2),
            "total_demand": total_demand,
            "total_fulfilled": 0,
            "unmet_demand": total_demand,
            "fulfillment_percentage": 0.0,
            "operating_cost": 0.0,
            "unmet_penalty_cost": round(sum(d * p for d, p in zip(demands, penalties)), 2),
            "total_objective_cost": round(sum(d * p for d, p in zip(demands, penalties)), 2),
            "fairness_index": 0.0,
            "fairness_percentage": 0.0,
            "segment_allocations": [],
        }

    alloc_values = result.x[:n]
    unmet_values = result.x[n:]

    segment_allocations = []
    rates = []
    total_fulfilled = 0.0
    total_unmet = 0.0
    unmet_penalty_cost = 0.0

    for i, s in enumerate(segments):
        d = demands[i]
        a = max(0.0, float(alloc_values[i]))
        u = max(0.0, float(unmet_values[i]))
        # Clean tiny floating point noise
        a = round(a, 4)
        u = round(u, 4)
        rate = (a / float(d)) if d > 0 else 1.0
        if d > 0:
            rates.append(rate)
        total_fulfilled += a
        total_unmet += u
        unmet_penalty_cost += u * penalties[i]
        segment_allocations.append(
            {
                "name": s["name"],
                "demand": d,
                "allocated": round(a, 2),
                "unmet": round(u, 2),
                "fulfillment_rate": round(rate, 4),
                "fulfillment_percentage": round(rate * 100.0, 2),
                "priority_weight": float(s.get("priority_weight", 1.0)),
                "unmet_penalty": penalties[i],
            }
        )

    operating_cost = total_fulfilled * unit_operating_cost
    fulfillment_pct = (total_fulfilled / float(total_demand)) * 100.0 if total_demand > 0 else 100.0
    fairness = compute_jains_fairness_index(rates)

    return {
        "solver": "scipy.optimize.linprog (HiGHS)",
        "solver_status": "OPTIMAL",
        "solver_message": str(result.message),
        "computation_time_ms": round(elapsed_ms, 3),
        "supply_limit_units": int(min(max_from_supply, capacity)),
        "unit_operating_cost": round(unit_operating_cost, 2),
        "total_demand": total_demand,
        "total_fulfilled": round(total_fulfilled, 2),
        "unmet_demand": round(total_unmet, 2),
        "fulfillment_percentage": round(fulfillment_pct, 2),
        "operating_cost": round(operating_cost, 2),
        "unmet_penalty_cost": round(unmet_penalty_cost, 2),
        "total_objective_cost": round(operating_cost + unmet_penalty_cost, 2),
        "fairness_index": round(fairness, 4),
        "fairness_percentage": round(fairness * 100.0, 2),
        "segment_allocations": segment_allocations,
    }
