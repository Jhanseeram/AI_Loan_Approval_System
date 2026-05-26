# Agentic AI Intelligent Loan Approval System

A multi-agent AI system that evaluates loan applications and classifies them as
**Approved**, **Rejected**, or **Requires Manual Review**. Built as a
distributed microservices architecture with LangGraph orchestration, MCP
(Model Context Protocol) servers for inter-agent communication, and
Claude Sonnet 4.6 (via the Anthropic Agent SDK) driving the underwriting
decision.

---

## Architecture

```
┌────────────────────────┐
│  Streamlit UI  (8501)  │   New Application + Application History tabs
└───────────┬────────────┘
            │ HTTP
┌───────────▼────────────┐
│ FastAPI Microservice   │   /api/v1/loan-application
│        (8000)          │   /api/v1/history , /api/v1/history/{id}
│                        │   /api/v1/status/{case_id}
└───────────┬────────────┘
            │ ainvoke()
┌───────────▼────────────┐
│   LangGraph Workflow   │   profile → risk → decision → compliance
└───────────┬────────────┘
            │ FastMCP client (streamable HTTP)
   ┌────────┼──────────────┬────────────────┬────────────────────┐
   ▼        ▼              ▼                ▼                    ▼
┌──────────┐ ┌─────────────┐ ┌──────────────────┐ ┌──────────────────────┐
│ApplicantDB│ │RiskRulesDB  │ │DecisionSynthesis │ │ NotificationSystem   │
│ MCP (8001)│ │MCP   (8002) │ │MCP    (8003)     │ │ MCP        (8004)    │
│           │ │             │ │ ↳ Claude 4.6 via │ │                      │
│           │ │             │ │   Agent SDK      │ │                      │
└───────────┘ └─────────────┘ └──────────────────┘ └──────────────────────┘
   Profile       Risk            Decision               Compliance
   Agent         Agent           Agent                  Agent
```

Each agent process runs **both** a FastAPI app (for `/health`, REST fallback)
and a mounted FastMCP server at `/mcp/`. The orchestrator's LangGraph nodes
talk to agents exclusively via the MCP protocol.

---

## Tech Stack

| Layer | Tech |
|---|---|
| UI | Streamlit |
| Microservice | FastAPI + Uvicorn |
| Orchestration | LangGraph (StateGraph) |
| Agent-to-agent communication | MCP (FastMCP, streamable HTTP) |
| Agent runtime | FastAPI (per-agent) |
| LLM | Anthropic Claude Sonnet 4.6 (`claude-sonnet-4-6`) |
| LLM client | `claude-agent-sdk` (Anthropic Agent SDK) |
| Validation / models | Pydantic v2 |
| Storage (history) | JSON file at [data/application_history.json](data/application_history.json) |

---

## Prerequisites

- Python 3.12+
- Node.js + the Claude Code CLI on `PATH` (required by `claude-agent-sdk` —
  it spawns the CLI as a subprocess)
- An `ANTHROPIC_API_KEY`

---

## Setup

```bash
# 1. Create virtualenv
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Configure
cp .env.example .env   # if you have one; otherwise edit .env directly
#   ANTHROPIC_API_KEY=sk-ant-...
#   MICROSERVICE_PORT=8000
#   APPLICANT_AGENT_PORT=8001
#   RISK_AGENT_PORT=8002
#   DECISION_AGENT_PORT=8003
#   COMPLIANCE_AGENT_PORT=8004
#   STREAMLIT_PORT=8501
```

---

## Running

### One-shot via `run.sh`

```bash
./run.sh start      # boots all 6 services in the right order
./run.sh status     # quick health check of every port
./run.sh logs       # tail combined logs at /tmp/visa_case_study/*.log
./run.sh stop       # graceful shutdown
./run.sh restart    # stop + start
```

After `./run.sh start`, open **http://localhost:8501**.

### Manual start (if you'd rather)

```bash
# Agents first — orchestrator depends on them
.venv/bin/python agents/applicant_profile_agent.py &     # 8001 ApplicantDB
.venv/bin/python agents/financial_risk_agaent.py &       # 8002 RiskRulesDB
.venv/bin/python agents/loan_decision_agent.py &         # 8003 DecisionSynthesis
.venv/bin/python agents/compliance_action_agent.py &     # 8004 NotificationSystem

# Then the gateway + UI
.venv/bin/python microservice/api.py &                   # 8000
.venv/bin/streamlit run ui/app.py                        # 8501
```

> ⚠️ **After editing `shared/`, `microservice/`, or `orchestration/`**, restart
> the microservice (`./run.sh restart`) — stale Python processes will keep
> serving the old code.

---

## API

### Submit a loan application

```bash
curl -X POST http://localhost:8000/api/v1/loan-application \
  -H "Content-Type: application/json" \
  -d '{
    "applicant_id": "APP001",
    "age": 35,
    "income": 85000,
    "employment_type": "salaried",
    "credit_score": 740,
    "loan_amount": 25000,
    "loan_tenure_months": 60,
    "existing_liabilities": 5000,
    "location": "New York, NY"
  }'
```

Response shape:

```json
{
  "applicant_id": "APP001",
  "classification": "Approved",          // | "Rejected" | "Requires Manual Review"
  "risk_score": 20.0,                    // 0-100, lower is better
  "confidence_level": 95.0,              // 0-100
  "key_decision_factors": [ ... ],
  "explanation": "...",                  // Claude Sonnet 4.6
  "case_id": "LOAN-20260526-E139F509",
  "timestamp": "2026-05-26T08:36:24",
  "profile_analysis": { ... },
  "risk_analysis": { ... },
  "compliance_action": { ... }
}
```

### Other endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET`  | `/health` | Microservice health |
| `GET`  | `/api/v1/status/{case_id}` | Look up a single application by case ID |
| `GET`  | `/api/v1/history?limit=50` | Recent applications (most recent first) |
| `GET`  | `/api/v1/history/{applicant_id}` | All applications for one applicant |
| `GET`  | `/docs` | Swagger UI |

Per-agent MCP endpoints are exposed at `http://localhost:<port>/mcp/` and can
be enumerated with `fastmcp.Client(...).list_tools()`.

---

## Project Layout

```
.
├── agents/                          # 4 FastAPI + FastMCP agent processes
│   ├── applicant_profile_agent.py   # ApplicantDB MCP (port 8001)
│   ├── financial_risk_agaent.py     # RiskRulesDB MCP (port 8002)
│   ├── loan_decision_agent.py       # DecisionSynthesis MCP + Sonnet 4.6 (8003)
│   └── compliance_action_agent.py   # NotificationSystem MCP (port 8004)
├── microservice/
│   └── api.py                       # FastAPI gateway, port 8000
├── orchestration/
│   ├── graph.py                     # LangGraph StateGraph + MCP-client nodes
│   └── orchestrator.py              # Workflow runner
├── shared/
│   ├── models.py                    # Pydantic schemas
│   ├── storage.py                   # JSON-backed history store
│   └── utils.py                     # DTI, credit-risk, logging, case-id helpers
├── ui/
│   └── app.py                       # Streamlit UI (2 tabs)
├── config/
│   └── settings.py                  # pydantic-settings, .env loader
├── data/
│   └── application_history.json     # Persisted history (auto-created)
├── run.sh                           # start / stop / status / logs
├── requirements.txt
└── .env
```

---

## Agents & their MCP servers

| Agent | MCP server | Tools exposed |
|---|---|---|
| Applicant Profile Agent | `ApplicantDB` | `get_applicant_history`, `analyze_profile` |
| Financial Risk Agent | `RiskRulesDB` | `get_risk_rules`, `compute_dti`, `analyze_risk` |
| Loan Decision Agent | `DecisionSynthesis` | `get_decision_guidelines`, `compute_risk_score`, `make_decision` |
| Compliance Agent | `NotificationSystem` | `send_notification`, `get_notifications`, `execute_action` |

The decision agent's `make_decision` tool is the only one that calls the LLM —
it builds a structured prompt from the upstream profile & risk analyses and
asks Claude Sonnet 4.6 (via `claude_agent_sdk.query()`) for a JSON-formatted
classification. A deterministic rule-based fallback kicks in if the model
output can't be parsed.

---

## Decision rubric

The decision agent uses both a deterministic risk score (credit-score points +
DTI band + employment risk + loan-to-income + anomaly penalty) and the LLM's
judgement. Approximate thresholds the LLM is guided toward:

| Outcome | Conditions |
|---|---|
| **Approved** | risk ≤ 35, credit ≥ 650, DTI < 45 %, no major anomalies |
| **Rejected** | risk > 60, OR credit < 600, OR DTI ≥ 50 %, OR significant red flags |
| **Manual Review** | borderline / anomalies present / unclear profile |

---

## Troubleshooting

- **`/api/v1/history` returns 404** — the microservice was started before
  [shared/storage.py](shared/storage.py) was added. Run `./run.sh restart`.
- **`history file shows []` after submitting** — same root cause as above.
- **Decision agent errors with "Claude CLI not found"** — install Node and the
  Claude Code CLI; `claude-agent-sdk` shells out to it.
- **"connection refused" from a LangGraph node** — one of the 4 agents isn't
  up. Check `./run.sh status` and the per-service log under
  `/tmp/visa_case_study/`.
- **Port already in use** — `./run.sh stop` won't always reach processes
  started outside `run.sh`. Find them with
  `ss -tlnp | grep -E ':(8000|8001|8002|8003|8004|8501)'` and `kill` by PID.

---

## Notes

- `agents/financial_risk_agaent.py` is misspelled (`agaent`). Kept as-is to
  avoid breaking any external references; only matters for the filename.
- History storage is a single JSON file capped at 100 most-recent entries.
  For real workloads, swap [shared/storage.py](shared/storage.py) for a
  proper database — the interface (`save_application`,
  `get_all_applications`, `get_applicant_history`,
  `get_application_by_case_id`) is small.
- The microservice runs without auth. Don't expose it directly to the
  public internet without adding an auth layer.
