"""Real metrics calculation for SupplySync AI simulations.

Explicitly separates internal transfer payments (Supplier->Manufacturer and
Manufacturer->Retailer) from true economic supply-chain operating cost so
internal payments are never double-counted.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def compute_simulation_metrics(
    negotiations: List[Dict[str, Any]],
    upstream_agreement: Optional[Dict[str, Any]],
    downstream_agreement: Optional[Dict[str, Any]],
    customer_allocation: Dict[str, Any],
    supplier_unit_cost: float,
    manufacturer_unit_cost: float,
    retailer_distribution_cost: float,
    production_yield: float,
    unmet_penalties: Optional[Dict[str, float]] = None,
    phase: str = "INITIAL",
    centralized_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Calculate all PS5 evaluation metrics from real execution artifacts."""
    prod_yield = max(0.01, float(production_yield))

    # --- Transfer payments (internal contracts, NOT economic operating cost) ---
    up_qty = int(upstream_agreement["agreed_quantity"]) if upstream_agreement else 0
    up_price = (
        float(upstream_agreement["agreed_unit_price"])
        if upstream_agreement and upstream_agreement.get("agreed_unit_price") is not None
        else 0.0
    )
    up_delivery = (
        upstream_agreement.get("delivery_period") if upstream_agreement else None
    )

    down_qty = int(downstream_agreement["agreed_quantity"]) if downstream_agreement else 0
    down_price = (
        float(downstream_agreement["agreed_unit_price"])
        if downstream_agreement and downstream_agreement.get("agreed_unit_price") is not None
        else 0.0
    )
    down_delivery = (
        downstream_agreement.get("delivery_period") if downstream_agreement else None
    )

    supplier_to_mfg_payment = round(up_qty * up_price, 2)
    mfg_to_retailer_contract_value = round(down_qty * down_price, 2)

    # --- Customer fulfillment ---
    total_demand = int(customer_allocation.get("total_demand", 0))
    fulfilled_demand = int(customer_allocation.get("total_allocated", 0))
    unmet_demand = int(customer_allocation.get("total_unmet", max(0, total_demand - fulfilled_demand)))
    fulfillment_pct = (
        round((fulfilled_demand / float(total_demand)) * 100.0, 2)
        if total_demand > 0
        else 100.0
    )
    fairness_index = float(customer_allocation.get("fairness_index", 0.0))
    fairness_pct = float(customer_allocation.get("fairness_percentage", 0.0))

    # --- True economic operating cost (no double counting of transfer prices) ---
    raw_materials_consumed = fulfilled_demand / prod_yield if fulfilled_demand > 0 else 0.0
    supplier_operating_cost = raw_materials_consumed * max(0.0, float(supplier_unit_cost))
    manufacturer_operating_cost = fulfilled_demand * max(0.0, float(manufacturer_unit_cost))
    retailer_operating_cost = fulfilled_demand * max(0.0, float(retailer_distribution_cost))
    total_operating_cost = round(
        supplier_operating_cost + manufacturer_operating_cost + retailer_operating_cost, 2
    )

    # Unmet penalty cost for fair objective comparison with LP baseline
    unmet_penalty_cost = 0.0
    if unmet_penalties:
        for seg in customer_allocation.get("segments", []):
            pen = float(unmet_penalties.get(seg["name"], 0.0))
            unmet_penalty_cost += int(seg.get("unmet", 0)) * pen
    unmet_penalty_cost = round(unmet_penalty_cost, 2)

    # --- Negotiation activity counters ---
    total_rounds = 0
    total_offers = 0
    accepted_offers = 0
    rejected_offers = 0
    counteroffers = 0
    failed_negotiations = 0
    fallback_allocations = 0

    for neg in negotiations:
        total_rounds += int(neg.get("rounds_completed", 0))
        if neg.get("status") in ("FAILED", "NO_TRADE") or neg.get("fallback_used"):
            if neg.get("status") in ("FAILED", "NO_TRADE", "FALLBACK_AGREED"):
                failed_negotiations += 1
        if neg.get("fallback_used"):
            fallback_allocations += 1

        for offer in neg.get("offers", []):
            total_offers += 1
            st = offer.get("status")
            if st == "ACCEPTED":
                accepted_offers += 1
            elif st == "REJECTED":
                rejected_offers += 1
            elif st == "COUNTEROFFERED":
                counteroffers += 1

    # Completion status summary
    if not negotiations:
        completion_status = "NOT_STARTED"
    elif downstream_agreement and downstream_agreement.get("status") == "NO_TRADE":
        completion_status = "NO_TRADE"
    elif upstream_agreement and upstream_agreement.get("status") == "NO_TRADE":
        completion_status = "NO_TRADE"
    elif fallback_allocations > 0:
        completion_status = "COMPLETED_WITH_FALLBACK"
    else:
        completion_status = "COMPLETED"

    # Optional comparison delta vs centralized baseline
    comparison_delta = None
    if centralized_result:
        comparison_delta = {
            "fulfillment_diff_pct": round(
                fulfillment_pct - float(centralized_result.get("fulfillment_percentage", 0.0)), 2
            ),
            "fulfilled_qty_diff": round(
                fulfilled_demand - float(centralized_result.get("total_fulfilled", 0.0)), 2
            ),
            "operating_cost_diff": round(
                total_operating_cost - float(centralized_result.get("operating_cost", 0.0)), 2
            ),
            "objective_cost_diff": round(
                (total_operating_cost + unmet_penalty_cost)
                - float(centralized_result.get("total_objective_cost", 0.0)),
                2,
            ),
            "fairness_diff_pct": round(
                fairness_pct - float(centralized_result.get("fairness_percentage", 0.0)), 2
            ),
        }

    return {
        "phase": phase,
        "completion_status": completion_status,
        "supplier_to_manufacturer_payment": supplier_to_mfg_payment,
        "manufacturer_to_retailer_contract_value": mfg_to_retailer_contract_value,
        "total_operating_cost": total_operating_cost,
        "operating_cost_breakdown": {
            "supplier_production_cost": round(supplier_operating_cost, 2),
            "manufacturer_conversion_cost": round(manufacturer_operating_cost, 2),
            "retailer_distribution_cost": round(retailer_operating_cost, 2),
        },
        "unmet_penalty_cost": unmet_penalty_cost,
        "total_objective_cost": round(total_operating_cost + unmet_penalty_cost, 2),
        "total_requested_demand": total_demand,
        "total_fulfilled_demand": fulfilled_demand,
        "unmet_demand": unmet_demand,
        "fulfillment_percentage": fulfillment_pct,
        "fairness_index": round(fairness_index, 4),
        "fairness_percentage": round(fairness_pct, 2),
        "segment_allocations": customer_allocation.get("segments", []),
        "negotiation_rounds": total_rounds,
        "total_offers": total_offers,
        "accepted_offers": accepted_offers,
        "rejected_offers": rejected_offers,
        "counteroffers": counteroffers,
        "failed_negotiations": failed_negotiations,
        "fallback_allocations": fallback_allocations,
        "delivery_commitments": {
            "upstream_days": up_delivery,
            "downstream_days": down_delivery,
            "total_lead_time_days": (
                down_delivery
                if down_delivery is not None
                else up_delivery
            ),
        },
        "centralized_result": centralized_result,
        "comparison_delta": comparison_delta,
        "formula_notes": {
            "fulfillment_percentage": "(fulfilled_demand / total_requested_demand) * 100",
            "jains_fairness_index": "(sum(r_i))^2 / (n * sum(r_i^2)) expressed as %",
            "operating_cost": "supplier_prod_cost + manufacturer_conv_cost + retailer_dist_cost (excludes internal transfer payments)",
        },
    }
