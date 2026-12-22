"""End-to-end API, shock, replanning, scenario, and privacy tests."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient


FORBIDDEN_PUBLIC_KEYS = {
    "reservation_price",
    "aspiration_price",
    "buy_reservation_price",
    "sell_reservation_price",
    "production_cost",
    "manufacturing_cost",
    "min_margin",
    "acceptance_threshold",
    "concession_power",
    "private_state_json",
    "config_json",
}


def _assert_no_private_keys(payload, path="root"):
    """Recursively verify that no private agent field leaks in a JSON payload."""
    if isinstance(payload, dict):
        for k, v in payload.items():
            assert k not in FORBIDDEN_PUBLIC_KEYS, f"Leaked private key '{k}' at {path}"
            _assert_no_private_keys(v, f"{path}.{k}")
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            _assert_no_private_keys(item, f"{path}[{idx}]")


def test_health_and_scenarios(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    rs = client.get("/api/scenarios")
    assert rs.status_code == 200
    scenarios = rs.json()["scenarios"]
    assert len(scenarios) == 3
    _assert_no_private_keys(scenarios)


def test_scenario_1_normal_supply_end_to_end(client: TestClient):
    create = client.post("/api/simulations", json={"scenario_key": "normal_supply"})
    assert create.status_code == 201
    sim_id = create.json()["simulation_id"]
    _assert_no_private_keys(create.json())

    start = client.post(f"/api/simulations/{sim_id}/start")
    assert start.status_code == 200
    state = start.json()
    _assert_no_private_keys(state)
    assert state["status"] in ("COMPLETED", "COMPLETED_WITH_FALLBACK")
    assert len(state["original_agreements"]) == 2

    hist = client.get(f"/api/simulations/{sim_id}/history")
    assert hist.status_code == 200
    hist_json = hist.json()
    _assert_no_private_keys(hist_json)
    assert len(hist_json["negotiations"]) == 2
    assert sum(n["offer_count"] for n in hist_json["negotiations"]) >= 2

    metrics = client.get(f"/api/simulations/{sim_id}/metrics").json()
    assert metrics["latest"]["total_requested_demand"] == 80
    assert metrics["latest"]["total_fulfilled_demand"] > 0
    assert metrics["latest"]["total_operating_cost"] > 0
    assert 0.0 <= metrics["latest"]["fairness_percentage"] <= 100.0

    comp = client.get(f"/api/simulations/{sim_id}/compare").json()
    assert comp["centralized_latest"]["solver_status"] == "OPTIMAL"
    assert comp["centralized_latest"]["total_fulfilled"] == 80.0


def test_scenario_2_sudden_shortage_renegotiation_chain(client: TestClient):
    # Create & start Scenario 2
    sim_id = client.post(
        "/api/simulations", json={"scenario_key": "sudden_shortage"}
    ).json()["simulation_id"]

    initial_state = client.post(f"/api/simulations/{sim_id}/start").json()
    assert initial_state["overview"]["current_supplier_stock"] == 100
    orig_up = next(a for a in initial_state["original_agreements"] if a["stage"] == "UPSTREAM")
    orig_down = next(a for a in initial_state["original_agreements"] if a["stage"] == "DOWNSTREAM")
    assert orig_up["agreed_quantity"] == 80
    assert orig_down["agreed_quantity"] == 80

    # Invalid shock (negative or higher than current stock) rejected
    bad_shock = client.post(f"/api/simulations/{sim_id}/shock", json={"new_stock": -5})
    assert bad_shock.status_code in (400, 422)
    bad_shock_high = client.post(f"/api/simulations/{sim_id}/shock", json={"new_stock": 120})
    assert bad_shock_high.status_code == 400

    # Valid shock: 100 -> 50
    shock_res = client.post(
        f"/api/simulations/{sim_id}/shock",
        json={"new_stock": 50, "reason": "Raw material factory outage"},
    )
    assert shock_res.status_code == 200
    shock_state = shock_res.json()
    _assert_no_private_keys(shock_state)
    assert shock_state["status"] == "SHOCK_APPLIED"
    assert shock_state["overview"]["current_supplier_stock"] == 50
    assert len(shock_state["shock_events"]) == 1
    assert any(a["status"] == "AFFECTED" for a in shock_state["original_agreements"])

    # Trigger dynamic multi-agent replanning
    replan_res = client.post(f"/api/simulations/{sim_id}/replan")
    assert replan_res.status_code == 200
    replanned = replan_res.json()
    _assert_no_private_keys(replanned)
    assert replanned["status"] in ("REPLANNED", "REPLANNED_WITH_FALLBACK")

    # Original agreements preserved and marked SUPERSEDED
    assert len(replanned["original_agreements"]) == 2
    assert all(a["status"] == "SUPERSEDED" for a in replanned["original_agreements"])

    # Revised agreements strictly obey new stock invariant (<= 50)
    assert len(replanned["revised_agreements"]) == 2
    rev_up = next(a for a in replanned["revised_agreements"] if a["stage"] == "UPSTREAM")
    rev_down = next(a for a in replanned["revised_agreements"] if a["stage"] == "DOWNSTREAM")
    assert rev_up["agreed_quantity"] <= 50
    assert rev_down["agreed_quantity"] <= rev_up["agreed_quantity"]

    # History contains initial (2) + renegotiated (2) = 4 negotiations
    hist = client.get(f"/api/simulations/{sim_id}/history").json()
    _assert_no_private_keys(hist)
    assert len(hist["negotiations"]) == 4

    # Comparison runs LP on post-shock stock = 50
    comp = client.get(f"/api/simulations/{sim_id}/compare").json()
    assert comp["centralized_initial"]["total_fulfilled"] == 80.0
    assert comp["centralized_revised"]["total_fulfilled"] == 50.0
    assert comp["negotiated_revised"]["unmet_demand"] >= 30

    # Reset safely restores CREATED state
    reset_res = client.post(f"/api/simulations/{sim_id}/reset")
    assert reset_res.status_code == 200
    reset_state = reset_res.json()
    assert reset_state["status"] == "CREATED"
    assert reset_state["current_version"] == 0
    assert reset_state["overview"]["current_supplier_stock"] == 100
    assert reset_state["original_agreements"] == []


def test_scenario_3_cost_demand_disruption_no_trade_fallback(client: TestClient):
    sim_id = client.post(
        "/api/simulations", json={"scenario_key": "cost_demand_disruption"}
    ).json()["simulation_id"]

    state = client.post(f"/api/simulations/{sim_id}/start").json()
    _assert_no_private_keys(state)
    assert state["status"] == "NO_TRADE"

    metrics = client.get(f"/api/simulations/{sim_id}/metrics").json()
    assert metrics["latest"]["failed_negotiations"] >= 1
    assert metrics["latest"]["fallback_allocations"] >= 1
    assert metrics["latest"]["unmet_demand"] == 120
    assert metrics["latest"]["fulfillment_percentage"] == 0.0

    # Raw JSON text check for secret reservation values of Scenario 3
    text = json.dumps(state) + json.dumps(client.get(f"/api/simulations/{sim_id}/history").json())
    assert "reservation_price" not in text
    assert "private_state" not in text
