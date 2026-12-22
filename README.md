# SupplySync AI

**IGNITE 2026 | PS5 — Real-Time Multi-Agent Supply Chain Negotiation and Dynamic Replanning Engine**

SupplySync AI is a full-stack, executable multi-agent supply chain negotiation platform. Three autonomous Python software agents (**Supplier**, **Manufacturer**, and **Retailer**) negotiate real quantities, unit prices, and delivery commitments using normalized multi-attribute utility functions and an alternating-offer protocol. When the judge reduces supplier inventory mid-simulation, SupplySync AI persists the disruption, marks affected agreements without deleting originals, renegotiates upstream and downstream contracts, recalculates production feasibility, applies priority-aware customer allocation, computes Jain's fairness index, and benchmarks the outcome against an independent `scipy.optimize.linprog` centralized planner.

No LLMs, mock datasets, or hardcoded offer sequences are used anywhere in the decision engine.

---

## 1. Key Features

- **Three Autonomous Agents** with distinct objectives, private constraints, utility weights, acceptance thresholds, and concession curves.
- **Separate Manufacturer Policies**: distinct purchasing policy (Stage A) and cost-aware selling policy (Stage B).
- **Alternating-Offer Utility Bargaining**: real offers, counteroffers, acceptances, and rejections generated dynamically per round.
- **Simulated Information Privacy**: private reservation prices, production costs, and internal decision thresholds are strictly excluded from public API responses and counterparty agent views.
- **Judge-Controlled Dynamic Stock Shock**: reduces persistent supplier inventory in SQLite and triggers the full multi-agent renegotiation chain while preserving original (`SUPERSEDED`) agreements.
- **Round Limits & Deterministic Fallback**: enforces configurable max rounds (default `8`), logs explicit failures, executes midpoint constraint-feasible fallback when intervals overlap, or records `NO_TRADE` when they do not.
- **Priority-Aware Allocation & Jain's Fairness**: allocates received goods across `essential`, `standard`, and `discretionary` customer segments via weighted max-min allocation with largest-remainder integer rounding.
- **Independent Centralized Optimization Baseline**: solves a linear program with `scipy.optimize.linprog` (HiGHS) on identical scenario inputs without copying negotiated outcomes.
- **Persistent SQLite Database**: stores simulations, private agent snapshots, negotiations, offers, agreements (original & revised), shock events, audit events, metrics, and planner results.
- **Interactive React Dashboard**: dark industrial-tech UI with live flow diagram, Recharts comparisons, scenario presets, custom overrides, and refresh-safe persistence.

---

## 2. System Architecture

```mermaid
flowchart LR
    UI["React + Vite + Tailwind\n(Recharts + Axios)"] <-->|"REST API (JSON)"| API["FastAPI Backend"]
    API --> SIM["Simulation Manager\n& Dynamic Replanner"]
    SIM --> NEG["Alternating-Offer\nNegotiation Engine"]
    NEG --> S["Supplier Agent\n(Private State)"]
    NEG --> M["Manufacturer Agent\n(Buy & Sell Policies)"]
    NEG --> R["Retailer Agent\n(Weighted Max-Min)"]
    SIM --> LP["Centralized Planner\n(scipy.optimize.linprog)"]
    SIM --> MET["Metrics Calculator\n(Operating Cost & Fairness)"]
    SIM --> DB[("SQLite Database\n(SQLAlchemy ORM)")]
```

### Supply Chain & Two-Stage Negotiation Flow

```mermaid
sequenceDiagram
    participant J as Judge / User
    participant S as Supplier Agent
    participant M as Manufacturer Agent
    participant R as Retailer Agent
    participant LP as SciPy LP Planner

    J->>S: Create & Start Simulation
    S->>M: Stage A Opening Offer (qty, price, delivery)
    loop Alternating Offers (max 8 rounds)
        M-->>S: Evaluate Utility -> Counteroffer / Accept / Reject
        S-->>M: Evaluate Utility -> Counteroffer / Accept / Reject
    end
    Note over M: Recalculate max producible qty & cost-plus floor
    M->>R: Stage B Opening Offer
    loop Alternating Offers (max 8 rounds)
        R-->>M: Evaluate Utility -> Counteroffer / Accept / Reject
        M-->>R: Evaluate Utility -> Counteroffer / Accept / Reject
    end
    Note over R: Weighted max-min allocation & Jain's Fairness
    J->>LP: Independent LP Benchmark
    J->>S: Apply Shock (e.g. Stock 100 -> 50)
    J->>S: Trigger Replanning (Preserves Original v1 Agreements)
    S->>M: Stage A Renegotiation (v2)
    M->>R: Stage B Renegotiation (v2)
```

---

## 3. Agents & Utility Model

| Agent | Role | Private Information | Core Constraints |
|---|---|---|---|
| **Supplier** | Sells raw materials to Manufacturer | Available stock, production cost, reservation price, aspiration price, min/preferred delivery | `qty <= available_stock`, `price >= reservation_price`, `delivery >= min_delivery` |
| **Manufacturer** | Buys raw materials (Stage A); sells finished goods (Stage B) | Capacity, yield, mfg cost, buy & sell reservation/aspiration prices, min margin | `finished_qty <= min(capacity, raw_qty * yield)`, `buy_price <= buy_res`, `sell_price >= cost_plus_floor` |
| **Retailer** | Buys finished goods; fulfills 3 customer segments | Segment demands, priority weights, unmet penalties, buy reservation/aspiration prices, distribution cost | `qty <= total_demand`, `price <= buy_res`, `delivery <= max_delivery` |

### Normalized Utility Formulas

All utilities are clamped into `[0, 1]` with safe division-by-zero handling:

- **Seller price utility**: `U_price = clamp((P - reservation) / (aspiration - reservation), 0, 1)`
- **Buyer price utility**: `U_price = clamp((reservation - P) / (reservation - aspiration), 0, 1)`
- **Quantity utility**: scales linearly toward target quantity; infeasible quantities yield `0.0`.
- **Delivery utility**: sellers prefer longer lead times (`>= min_delivery`); buyers prefer shorter lead times (`<= max_delivery`).
- **Total utility**: `U_total = w1 * U_price + w2 * U_quantity + w3 * U_delivery` (weights normalized so `w1 + w2 + w3 = 1`).
- **Time-dependent concession schedule**: `concession_fraction = (current_round / max_rounds) ** concession_power`.

---

## 4. Private Information Design

SupplySync AI enforces **simulated information privacy** inside the application (note: this is logical/architectural isolation within the Python backend, not cryptographic isolation):

- Sensitive agent fields (`_private_*`) are persisted in `agent_states.private_state_json` strictly server-side.
- Counterparty agents only exchange `Offer` objects (`quantity`, `unit_price`, `delivery_period`, `status`, and sanitized `reason`).
- Public API routes (`/state`, `/history`, `/metrics`, `/compare`, `/scenarios`) omit reservation prices, aspiration prices, unit costs, margins, acceptance thresholds, concession powers, and internal utilities.
- Automated privacy tests in `backend/tests/test_api_and_scenarios.py` recursively verify no forbidden keys leak in any public JSON response.

---

## 5. Dynamic Shock, Replanning & Fallback

1. **Shock (`/api/simulations/{id}/shock`)**: Validates `0 <= new_stock < current_stock`, updates Supplier's persisted private stock, checks feasibility of active agreements, marks affected contracts as `AFFECTED`, and logs a `ShockEventRecord`.
2. **Replanning (`/api/simulations/{id}/replan`)**:
   - Marks old agreements `SUPERSEDED` (never deleted or overwritten) and links `superseded_by_id`.
   - Renegotiates Stage A (`Supplier ↔ Manufacturer`) with updated private stock.
   - Recalculates Manufacturer's producible capacity and cost-plus floor.
   - Renegotiates Stage B (`Manufacturer ↔ Retailer`).
   - Re-runs weighted max-min customer allocation.
   - Recomputes `REVISED` metrics and re-runs the independent SciPy LP baseline on post-shock inputs.
3. **Fallback Allocation** (when max rounds reached or offer rejected):
   - Computes `max_qty = min(seller_max_qty, buyer_max_qty)`.
   - Checks delivery window overlap and reservation-price overlap (`seller_res <= buyer_res`).
   - If feasible: settles deterministically at the midpoint price inside `[seller_res, buyer_res]` (`FALLBACK_AGREED`, `fallback_used=True`).
   - If infeasible: records `NO_TRADE` (`agreed_quantity=0`, `fallback_used=True`, explicit reason logged).

---

## 6. Centralized Optimization Baseline (`scipy.optimize.linprog`)

Located in `backend/app/optimization/centralized_planner.py`, using the HiGHS LP solver:

- **Variables**: segment allocations `a_i >= 0` and segment unmet demands `u_i >= 0`.
- **Objective**: minimize `sum(unit_operating_cost * a_i + unmet_penalty_i * u_i)` where `unit_operating_cost = (supplier_cost / yield) + mfg_cost + retailer_dist_cost`.
- **Constraints**:
  - `sum(a_i) <= supplier_stock * production_yield`
  - `sum(a_i) <= manufacturer_capacity`
  - `a_i + u_i == demand_i` for each segment `i`

### Metric Formulas

- **Fulfillment %**: `(fulfilled_demand / total_requested_demand) * 100`
- **Jain's Fairness Index**: `(sum(r_i))^2 / (n * sum(r_i^2))` expressed as `%` (0% if all allocations are 0 with positive demand; 100% if demand is 0).
- **Economic Operating Cost**: `supplier_production_cost + manufacturer_conversion_cost + retailer_distribution_cost` (excludes internal transfer payments to prevent double counting).
- **Transfer Payments** (reported separately): `Supplier -> Mfg` (`up_qty * up_price`) and `Mfg -> Retailer` (`down_qty * down_price`).

---

## 7. Three Demonstration Scenarios

All presets store **inputs only** — every outcome is generated dynamically by the Python engine:

1. **Scenario 1 — Normal Supply**: Supplier stock `100`, Manufacturer req `80`, Retailer demand `80` (`30/30/20`).
2. **Scenario 2 — Sudden Supply Shortage**: Starts identically (`100` stock, `80` demand), then judge reduces stock to `50` and triggers replanning. Preserves original v1 agreements (`SUPERSEDED`), produces revised v2 agreements (`<= 50`), highlights fairness vs. LP penalty minimization.
3. **Scenario 3 — Cost & Demand Disruption**: Surging demand (`120` units), elevated supplier cost and reservation price creating non-overlapping constraints. Demonstrates round limits, negotiation failure, `NO_TRADE` fallback, and quantifies the gap against the LP baseline.

---

## 8. Technology Stack

- **Backend**: Python, FastAPI, Pydantic, SQLAlchemy, SQLite, SciPy (`linprog`/HiGHS), Uvicorn, Pytest
- **Frontend**: React 18, Vite, JavaScript, Tailwind CSS, Recharts, Axios, Lucide React
- **Deployment Configs**: Render (`render.yaml`) + Vercel (`frontend/vercel.json`)

---

## 9. Project Structure

```text
supplysync-ai/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── agents/          # base_agent.py, supplier.py, manufacturer.py, retailer.py
│   │   ├── negotiation/     # models.py, utility.py, protocol.py, engine.py
│   │   ├── simulation/      # scenarios.py, shock_handler.py, replanner.py, manager.py
│   │   ├── optimization/    # centralized_planner.py
│   │   ├── metrics/         # calculator.py
│   │   ├── database/        # db.py, models.py
│   │   └── api/             # schemas.py, routes.py
│   ├── tests/               # test_agents.py, test_negotiation.py, test_optimization.py, test_api_and_scenarios.py
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/      # JudgeControls, OverviewCards, SupplyChainFlow, AgentsPanel, MetricsCharts, NegotiationHistory, StatusBadge
│   │   ├── hooks/           # useSimulation.js
│   │   ├── services/        # api.js
│   │   ├── utils/           # format.js
│   │   ├── App.jsx
│   │   ├── main.jsx
│   │   └── index.css
│   ├── package.json
│   ├── vite.config.js
│   ├── vercel.json
│   └── .env.example
├── render.yaml
├── PS5_REQUIREMENT_AUDIT.md
└── README.md
```

---

## 10. Local Setup & Startup

### Backend (FastAPI)

```bash
cd supplysync-ai/backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Health check: `http://localhost:8000/api/health`
- Interactive Swagger docs: `http://localhost:8000/docs`
- SQLite database is automatically initialized on startup at `supplysync.db` (configurable via `DATABASE_URL`).

### Frontend (React + Vite)

```bash
cd supplysync-ai/frontend
npm install
npm run dev
```

- Dashboard: `http://localhost:5173` (Vite proxies `/api` to `http://localhost:8000` during local dev; set `VITE_API_BASE_URL` for production).

### Automated Tests

```bash
cd supplysync-ai/backend
python -m pytest -v
```

### Frontend Production Build

```bash
cd supplysync-ai/frontend
npm run build
```

---

## 11. REST API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Backend health status |
| `GET` | `/api/scenarios` | Public input metadata for the 3 preset scenarios |
| `GET` | `/api/simulations` | List recent persisted simulations |
| `POST` | `/api/simulations` | Create a new simulation (`scenario_key`, optional `overrides`) |
| `POST` | `/api/simulations/{id}/start` | Run Stage A + Stage B initial negotiations + allocation + LP |
| `GET` | `/api/simulations/{id}/state` | Public simulation state (no private agent data) |
| `GET` | `/api/simulations/{id}/history` | Chronological offers and audit events |
| `POST` | `/api/simulations/{id}/shock` | Reduce persistent supplier stock & mark affected agreements |
| `POST` | `/api/simulations/{id}/replan` | Execute full upstream + downstream renegotiation chain |
| `GET` | `/api/simulations/{id}/metrics` | Initial and revised evaluation metrics |
| `GET` | `/api/simulations/{id}/compare` | Negotiated outcome vs. SciPy centralized planner |
| `POST` | `/api/simulations/{id}/reset` | Safely reset simulation back to `CREATED` |

---

## 12. Deployment Preparation (Render + Vercel)

> **Status**: Deployment configurations are prepared locally; no public deployment has been claimed or performed yet.

- **Backend (Render)**: `render.yaml` configures `uvicorn app.main:app --host 0.0.0.0 --port $PORT` with health check `/api/health`. Set `CORS_ORIGINS` to your deployed Vercel URL. **Database persistence note**: attach a persistent disk mounted at `/var/data` (available on paid Render plans) so `sqlite:////var/data/supplysync.db` survives container restarts and redeploys. On ephemeral free-tier filesystems, SQLite resets on restart.
- **Frontend (Vercel)**: Deploy `frontend/` with `npm run build` (`dist/`). Set `VITE_API_BASE_URL` to the deployed Render backend URL. `frontend/vercel.json` handles SPA rewrites.

---

## 13. Assumptions & Limitations

1. **Single product, linear 3-tier chain** (`Supplier -> Manufacturer -> Retailer -> 3 Customer Segments`).
2. **Simulated information privacy**: agent state isolation is enforced by application architecture and API serialization, not cryptographic enclave or multi-process IPC.
3. **Deterministic policies**: no LLM calls or stochastic reinforcement learning; identical inputs produce reproducible outcomes.
4. **Judge overview stock visibility**: while individual agent objects and offers never expose private inventory thresholds or reservation prices, the top-level dashboard overview displays initial/current supplier stock so the judge can apply and verify shock events.
