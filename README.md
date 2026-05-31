# AutoTriage AI Agent

A production-style AI agent that triages backend incidents end-to-end — from raw logs to a human-approved GitHub issue — with deterministic safety guardrails and human-in-the-loop control.

---

## Overview

**AutoTriage AI Agent** accepts an incident description and logs, gathers supporting context (logs, recent deployments, endpoint metrics), and runs a multi-step LangGraph workflow to classify the incident, analyze probable root causes, recommend next actions, and draft a GitHub issue. A deterministic safety guard re-checks every recommended action, and any risky or side-effecting work is held for explicit human approval. A **real GitHub issue is only created after a human approves** — never directly by the LLM.

This repository is intended as a **showcase project for production-style AI agent development**. It is deliberately small enough to run locally, but structured the way a real agent service would be: graph-based workflow, structured LLM outputs, a tool-provider abstraction, persistent state, database migrations, structured logging, tests, and CI.

> **Honesty note:** This is a *production-oriented* reference, not a fully production-ready deployment. It ships with SQLite and a local/demo tool provider for easy setup. See [Production Considerations](#production-considerations) for what must change before real production use.

End-to-end flow:

```text
incident input → agent analysis → safety guard → GitHub issue draft → human approval → GitHub issue creation
```

---

## Why This Project?

The goal is to demonstrate modern AI agent engineering practices in a realistic backend setting:

- **Graph-based agent workflow** with LangGraph (stateful, multi-step, inspectable).
- **Structured LLM outputs** validated by Pydantic at every node.
- **Tool provider abstraction** so context sources can be swapped without touching the agent.
- **Deterministic safety checks** that do not rely on the LLM for safety-sensitive decisions.
- **Human-in-the-loop approval** before any real external side effect.
- **GitHub issue creation** as a concrete, real external tool integration (only after approval).
- **Persistent incident tracking** in a database, including an action-execution audit trail.
- **Alembic migrations** for versioned, reviewable schema changes.
- **Structured logging** (structlog, JSON) with per-run context binding.
- **Testable service design** with dependency injection and fakes.
- **CI-ready codebase** (Ruff lint + format checks, pytest) via GitHub Actions.

---

## Architecture

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#ffffff'}, 'flowchart': {'curve': 'basis'}}}%%
flowchart TD
    Client["Client / Swagger UI"] --> API["FastAPI API Layer"]
    API --> Service["IncidentTriageService"]
    Service --> Graph["LangGraph Incident Workflow"]
    Graph --> Tools["Tool Provider Layer<br/><small>local / demo</small>"]
    Graph --> LLM["LLM Provider<br/><small>langchain-openai</small>"]
    Service --> DB[("SQLite Database")]
    Service --> Approval["Human Approval API"]
    Approval --> GitHub["GitHub Issue Client"]
    GitHub --> Repo["GitHub Repository Issues"]
    Service --> Audit[("Action Execution History")]

    style Client fill:#bfdbfe,stroke:#60a5fa,color:#1e3a5f
    style API fill:#ddd6fe,stroke:#a78bfa,color:#3b1f7a
    style Service fill:#ddd6fe,stroke:#a78bfa,color:#3b1f7a
    style Graph fill:#ddd6fe,stroke:#a78bfa,color:#3b1f7a
    style Tools fill:#fde68a,stroke:#fbbf24,color:#78350f
    style LLM fill:#fde68a,stroke:#fbbf24,color:#78350f
    style DB fill:#bfdbfe,stroke:#60a5fa,color:#1e3a5f
    style Approval fill:#a7f3d0,stroke:#34d399,color:#064e3b
    style GitHub fill:#a7f3d0,stroke:#34d399,color:#064e3b
    style Repo fill:#a7f3d0,stroke:#34d399,color:#064e3b
    style Audit fill:#bfdbfe,stroke:#60a5fa,color:#1e3a5f
```

**Layers:**

- **API layer** (`app/api/routes.py`) — FastAPI routes; thin controllers that delegate to the service.
- **Service layer** (`app/agent/service.py`) — `IncidentTriageService` orchestrates the graph run, persistence, and the approval/GitHub flow.
- **Agent layer** (`app/agent/`) — LangGraph graph, nodes, prompts, state, and Pydantic schemas.
- **Tools layer** (`app/tools/`) — `IncidentToolProvider` abstraction with a local/demo implementation.
- **Integrations** (`app/integrations/github.py`) — GitHub REST issue client.
- **DB layer** (`app/db/`) — SQLAlchemy models, async session, and repository.
- **Core** (`app/core/`) — settings, LLM factory, structured logging.

---

## Agent Workflow

The workflow is a linear LangGraph `StateGraph` with checkpointing (`AsyncSqliteSaver`).

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#ffffff'}, 'flowchart': {'curve': 'basis', 'nodeSpacing': 18, 'rankSpacing': 36}}}%%
flowchart TD
    Start(["Start"]) --> Collect["collect_context"]
    Collect --> Classify["classify_incident"]
    Classify --> RootCause["root_cause_analysis"]
    RootCause --> Recommend["recommend_actions"]
    Recommend --> Safety["safety_guard"]
    Safety --> Draft["github_issue_draft"]
    Draft --> Report["final_report"]
    Report --> End(["End"])

    style Start fill:#f1f5f9,stroke:#94a3b8,color:#334155
    style Collect fill:#bfdbfe,stroke:#60a5fa,color:#1e3a5f
    style Classify fill:#ddd6fe,stroke:#a78bfa,color:#3b1f7a
    style RootCause fill:#ddd6fe,stroke:#a78bfa,color:#3b1f7a
    style Recommend fill:#ddd6fe,stroke:#a78bfa,color:#3b1f7a
    style Safety fill:#fde68a,stroke:#fbbf24,color:#78350f
    style Draft fill:#a7f3d0,stroke:#34d399,color:#064e3b
    style Report fill:#a7f3d0,stroke:#34d399,color:#064e3b
    style End fill:#f1f5f9,stroke:#94a3b8,color:#334155
```

**Nodes:**

- **`collect_context`** — Calls the tool provider to fetch related logs, recent deployments, and endpoint metrics. No LLM call.
- **`classify_incident`** — LLM call with structured output (`IncidentClassification`): severity, category, summary, confidence.
- **`root_cause_analysis`** — LLM call with structured output (`RootCauseAnalysis`): probable causes, evidence, and missing information.
- **`recommend_actions`** — LLM call with structured output (`ActionPlan`): a list of `RecommendedAction`s, each with a risk level and an `requires_approval` flag.
- **`safety_guard`** — **Deterministic, no LLM.** Scans each action's text against a keyword blocklist (e.g. `delete`, `drop`, `truncate`, `restart production`, `deploy`, `migration`, `rotate secret`, `modify database`). Any match forces `requires_approval = True` and flags the incident for human approval.
- **`github_issue_draft`** — LLM call with structured output (`GitHubIssueDraft`): a markdown issue title, body, and labels. This is a **draft only** — no external call is made here.
- **`final_report`** — Assembles the `IncidentReport` (no LLM call) and sets the final recommendation based on whether approval is required.

---

## Human-in-the-loop Flow

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#ffffff', 'actorBkg': '#bfdbfe', 'actorBorder': '#60a5fa', 'actorTextColor': '#1e3a5f', 'signalColor': '#334155', 'signalTextColor': '#334155', 'noteBkgColor': '#fde68a', 'noteBorderColor': '#fbbf24', 'noteTextColor': '#78350f', 'activationBkgColor': '#ddd6fe', 'activationBorderColor': '#a78bfa'}}}%%
sequenceDiagram
    participant User
    participant API as FastAPI
    participant Agent as LangGraph Agent
    participant DB as Database
    participant GH as GitHub API

    User->>API: POST /triage
    API->>Agent: Run incident workflow
    Agent->>DB: Store report and pending approval
    API-->>User: Return report + GitHub issue draft

    User->>API: POST /incidents/{run_id}/approval
    API->>DB: Load pending incident
    API->>GH: Create GitHub issue
    GH-->>API: Issue URL
    API->>DB: Store issue result and mark approved
    API-->>User: Return approved status + issue URL
```

The agent **never executes external side effects directly**. The LLM only prepares a draft and a recommendation. The real GitHub issue is created exclusively by the service layer, and only after a human sends an explicit approval. Each approval-triggered side effect is recorded in the **action-execution history** table (created as `running`, then transitioned to `succeeded` or `failed`), giving a persistent audit trail.

---

## Tech Stack

| Area | Technology |
|------|------------|
| Language | Python 3.12 |
| Web framework | FastAPI + Uvicorn |
| Agent workflow | LangGraph (with SQLite checkpointing) |
| LLM | LangChain / `langchain-openai` (`ChatOpenAI`) |
| Data modeling | Pydantic v2 + `pydantic-settings` |
| Persistence | SQLAlchemy 2.0 (async) + SQLite (`aiosqlite`) |
| Migrations | Alembic |
| External integration | GitHub REST API (`httpx`) |
| Logging | structlog (JSON) |
| Containerization | Docker + Docker Compose |
| Testing | pytest + pytest-asyncio |
| Lint / format | Ruff |
| CI | GitHub Actions |

---

## Design Decisions

- **Why LangGraph?** The task is a stateful, multi-step pipeline (collect → classify → analyze → recommend → guard → draft → report), not a single prompt. A graph makes each step explicit, independently testable, and inspectable, and supports checkpointing.
- **Why structured output?** Production agents should return validated, predictable data structures rather than free-form text. Every LLM node uses `with_structured_output(...)` against a Pydantic model, so downstream code can rely on typed fields.
- **Why a deterministic safety guard?** Safety-sensitive decisions should not depend solely on the LLM. The `safety_guard` node applies a deterministic keyword check that can only *escalate* (force approval) — risky actions such as deployments, restarts, database changes, or secret rotation always require human approval.
- **Why human-in-the-loop?** The agent assists with reasoning and drafting, but real external side effects should be approved by a person. Approval is a separate, explicit API call.
- **Why GitHub issue creation?** It is a concrete, realistic external integration that demonstrates an end-to-end engineering workflow rather than a toy action.
- **Why SQLite?** SQLite keeps local development and demos simple — no external infrastructure required.
- **Production note on PostgreSQL:** A real deployment should use PostgreSQL instead of SQLite for better concurrency, reliability, observability, and backup/restore maturity.
- **Why Alembic?** Schema is managed by versioned migrations rather than auto-creating tables at startup, making schema changes reviewable, reproducible, and safer to roll out.
- **Why a local tool provider?** The default provider is local/demo so the project runs without external observability systems. The `IncidentToolProvider` abstraction leaves room for future Sentry, Datadog, Loki, Prometheus, or deployment-system integrations.

---

## Database Schema

Two tables are defined in `app/db/models.py` and created via Alembic migrations.

- **`incidents`** — one row per triage run; stores the request, the serialized report, status, and any GitHub issue result.
- **`incident_action_executions`** — audit trail of approval-triggered side effects (currently GitHub issue creation), with status and timestamps.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#ffffff'}}}%%
erDiagram
    INCIDENTS {
        string run_id PK
        string thread_id
        string title
        string service_name
        string endpoint
        string status
        text request_json
        text report_json
        string github_issue_url
        int github_issue_number
        text error_message
        datetime created_at
        datetime updated_at
    }

    INCIDENT_ACTION_EXECUTIONS {
        int id PK
        string run_id
        string action_type
        string status
        text request_json
        text result_json
        text error_message
        datetime created_at
        datetime completed_at
    }

    INCIDENTS ||--o{ INCIDENT_ACTION_EXECUTIONS : has
```

> The two tables are linked logically by `run_id` (indexed). There is no enforced foreign-key constraint in the current schema.

`incidents.status` and `incident_action_executions.status` are persisted as string enums:

- **Incident status:** `running`, `completed`, `pending_approval`, `approved`, `rejected`, `failed`.
- **Action execution status:** `pending`, `running`, `succeeded`, `failed`, `skipped`. (The current code only writes `running`, `succeeded`, and `failed`; `pending` and `skipped` are defined for future use.)

---

## API Endpoints

Once running, interactive docs are available at `http://localhost:8000/docs`.

### `GET /health`

Liveness check.

**Request**

```bash
curl http://localhost:8000/health
```

**Response**

```json
{ "status": "ok" }
```

### `POST /triage`

Runs the full incident workflow and persists the result. Returns the report plus a GitHub issue draft. If any action requires approval, status is `pending_approval`.

**Request**

```bash
curl -X POST http://localhost:8000/triage \
  -H "Content-Type: application/json" \
  -d '{
    "title": "500 errors on /api/orders",
    "description": "Users report intermittent 500 errors when creating orders.",
    "logs": "ERROR database timeout after 30000ms endpoint=/api/orders request_id=abc-123",
    "service_name": "order-service",
    "endpoint": "/api/orders"
  }'
```

**Response (abbreviated)**

```json
{
  "run_id": "1f0a...c9",
  "status": "pending_approval",
  "report": {
    "run_id": "1f0a...c9",
    "title": "500 errors on /api/orders",
    "severity": "high",
    "category": "database",
    "summary": "Intermittent database timeouts on /api/orders",
    "probable_causes": ["Slow query after recent order-service deploy"],
    "evidence": ["database timeout after 30000ms", "error_rate_percent=12.5"],
    "recommended_actions": [
      {
        "action": "Roll back order-service to previous version",
        "reason": "Error rate spiked after v1.8.3",
        "risk_level": "high",
        "requires_approval": true
      }
    ],
    "needs_human_approval": true,
    "final_recommendation": "Some recommended actions require human approval before execution.",
    "github_issue_draft": {
      "title": "Database timeouts on /api/orders",
      "body": "## Summary\n...",
      "labels": ["incident", "ai-triage"]
    },
    "github_issue_result": null
  }
}
```

### `GET /incidents/{run_id}`

Fetches the current status and stored report for a run. Returns `404` if the run is unknown.

**Request**

```bash
curl http://localhost:8000/incidents/1f0a...c9
```

**Response (abbreviated)**

```json
{
  "run_id": "1f0a...c9",
  "status": "pending_approval",
  "report": { "...": "..." },
  "error_message": null
}
```

### `POST /incidents/{run_id}/approval`

Approves or rejects a `pending_approval` incident.

- On **approval**, the service creates the real GitHub issue (if GitHub is enabled), records the action execution, stores the issue result, and marks the incident `approved`.
- On **rejection**, the incident is marked `rejected`.
- Returns `404` if the run is unknown, `400` if it is not awaiting approval or the issue creation fails.

**Request**

```bash
curl -X POST http://localhost:8000/incidents/1f0a...c9/approval \
  -H "Content-Type: application/json" \
  -d '{ "approved": true, "reviewer": "arash", "reason": "Confirmed root cause" }'
```

**Response (abbreviated)**

```json
{
  "run_id": "1f0a...c9",
  "status": "approved",
  "report": {
    "github_issue_result": {
      "issue_number": 42,
      "issue_url": "https://api.github.com/repos/owner/repo/issues/42",
      "html_url": "https://github.com/owner/repo/issues/42"
    }
  },
  "error_message": null
}
```

---

## Example Flow

1. **Submit an incident** to `POST /triage` with the payload below.
2. **Receive `pending_approval`** — the response includes the full report and a `github_issue_draft`.
3. **Review the `github_issue_draft`** — title, markdown body, and labels.
4. **Approve** with `POST /incidents/{run_id}/approval` and `{ "approved": true }`.
5. **Receive the GitHub issue URL** in `report.github_issue_result.html_url`.

Sample payload:

```json
{
  "title": "500 errors on /api/orders",
  "description": "Users report intermittent 500 errors when creating orders.",
  "logs": "ERROR database timeout after 30000ms endpoint=/api/orders request_id=abc-123",
  "service_name": "order-service",
  "endpoint": "/api/orders"
}
```

> The local tool provider has built-in demo context for `service_name=order-service` and `endpoint=/api/orders`, so this exact payload produces a rich, realistic triage without external systems.

---

## Local Setup

**Windows (PowerShell / cmd):**

```bash
git clone <repo-url>
cd auto-triage-agent
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
mkdir data
alembic upgrade head
uvicorn app.main:app --reload
```

**Linux / macOS** — activate the virtual environment with:

```bash
source .venv/bin/activate
```

(and use `cp .env.example .env` / `mkdir data` accordingly).

The API will be available at `http://localhost:8000` and Swagger UI at `http://localhost:8000/docs`.

> A valid `OPENAI_API_KEY` is required for the LLM nodes. The local tool provider and GitHub integration can stay disabled for a first run.

---

## Environment Variables

Configured in `.env` (see `.env.example`). Settings are loaded via `pydantic-settings`.

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_NAME` | `auto-triage-agent` | Application name (used in logs and docs). |
| `APP_ENV` | `local` | Environment label (`local`, `test`, etc.). |
| `LOG_LEVEL` | `INFO` | Logging level. |
| `LLM_PROVIDER` | `openai` | LLM provider selector (only `openai` is implemented). |
| `OPENAI_API_KEY` | — | **Required.** OpenAI API key. |
| `OPENAI_MODEL` | `gpt-4o-mini` | Chat model name. |
| `OPENAI_TEMPERATURE` | `0` | Sampling temperature. |
| `TOOL_PROVIDER` | `local` | Context tool provider (only `local` is implemented). |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/app.db` | Async SQLAlchemy database URL. |
| `LANGGRAPH_CHECKPOINT_DB` | `./data/langgraph_checkpoints.db` | SQLite file for LangGraph checkpoints. |
| `GITHUB_ENABLED` | `false` | Master switch for real GitHub issue creation. |
| `GITHUB_TOKEN` | — | GitHub token with Issues read/write. |
| `GITHUB_OWNER` | — | Repository owner (user or org). |
| `GITHUB_REPO` | — | Repository name. |
| `GITHUB_API_URL` | `https://api.github.com` | GitHub REST API base URL. |

Notes:

- **Never commit `.env`** — it is git-ignored; only `.env.example` belongs in version control.
- The **GitHub token needs Issues read/write** permission for the target repository.
- For a **local demo**, keep `GITHUB_ENABLED=false`; the approval flow still works but skips the real API call.
- For **real GitHub issue creation**, set `GITHUB_ENABLED=true` and provide a token, owner, and repo.

---

## GitHub Token Setup

To create a fine-grained personal access token:

1. Open **GitHub → Settings**.
2. Go to **Developer settings**.
3. Select **Personal access tokens → Fine-grained tokens**.
4. **Generate new token** and select the **specific repository** the agent should write to.
5. Grant repository permissions:
   - **Metadata:** Read
   - **Issues:** Read and write
6. Copy the token into `GITHUB_TOKEN` in your `.env` (least privilege — repository-scoped only).

---

## Labels Setup

The agent drafts issues using the labels `incident`, `ai-triage`, and `bug`. These labels must exist in the target repository, otherwise issue creation may fail.

Create them via **Repository → Issues → Labels → New label**:

- `incident`
- `ai-triage`
- `bug`

---

## Running with Docker

Build and run with Docker Compose:

```bash
docker compose up --build
```

The service listens on `http://localhost:8000` and the `./data` directory is mounted into the container so the SQLite databases persist across runs.

**Migrations run automatically on container start** — the Dockerfile's entrypoint executes:

```bash
alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000
```

If you ever need to run migrations manually inside the container:

```bash
docker compose run --rm auto-triage-agent alembic upgrade head
```

---

## Testing

Run the test suite and the lint/format checks:

```bash
pytest
ruff check .
ruff format --check .
```

Tests use a **fake GitHub client** (`tests/fakes.py`) and an **in-memory SQLite database** (`tests/conftest.py`), so they never call the real GitHub API or touch real infrastructure unless explicitly configured. Coverage includes the approval → GitHub issue flow and the deterministic safety guard.

---

## CI/CD

GitHub Actions (`.github/workflows/ci.yaml`) runs on pushes to `main` and on pull requests. The pipeline:

1. Checks out the repo and sets up Python 3.12.
2. Creates the `data/` directory.
3. Installs dependencies from `requirements.txt`.
4. Runs **`ruff check .`** (lint).
5. Runs **`ruff format --check .`** (format check).
6. Runs **`pytest`**.

GitHub integration is disabled in CI (`GITHUB_ENABLED: false`) and a dummy `OPENAI_API_KEY` is used, so tests run without external calls.

---

## Production Considerations

This project is production-*oriented*, not production-*ready*. Before a real deployment, consider:

- Replace **SQLite with PostgreSQL** for concurrency, reliability, and operational maturity.
- Use a **production-grade checkpoint store** instead of local SQLite when scaling LangGraph.
- Move **migrations into the deployment pipeline** rather than relying on container startup.
- Store secrets in a **secret manager**, not `.env`.
- Add **authentication/authorization** to the API endpoints.
- Add **rate limiting**.
- Add **OpenTelemetry or Langfuse tracing** for observability of LLM and tool calls.
- Add **retry and timeout policies** for external APIs.
- Add **idempotency** for approval / external action execution to avoid duplicate side effects.
- Add **stronger PII/secrets redaction** before sending logs to the LLM.
- Add **monitoring and alerting**.
- Add **background jobs** for long-running actions.
- Add **transaction boundaries and row-level locking** if multiple workers process approvals concurrently.

---

## Security Notes

- **Do not log tokens or secrets** — logs are structured and should stay free of credentials.
- **Do not send sensitive raw logs to the LLM** without redaction.
- **External side effects require approval** — the LLM cannot create issues on its own.
- The **GitHub token should have least privilege** (repository-scoped, Issues read/write only).
- **`.env` must not be committed** — keep it out of version control.

---

## Future Improvements

- Real **Sentry** integration as a tool provider.
- Real **Prometheus / Grafana** metrics integration.
- Real **GitHub Actions deployment history** integration.
- **Slack notification** after issue creation.
- **Langfuse / OpenTelemetry** tracing.
- **PostgreSQL** support.
- **Background worker** for action execution.
- **Web UI** for incident review and approval.
- **Evaluation dataset** and regression tests for agent outputs.

---

## LinkedIn Showcase Section

This project is a compact but realistic demonstration of:

- **Production-style agent architecture** — a graph-based, multi-step LangGraph workflow with checkpointing.
- **Backend engineering practices** — layered design, dependency injection, migrations, and structured logging.
- **Safe tool execution** — a deterministic safety guard that the LLM cannot override.
- **Human approval workflow** — explicit human-in-the-loop before any real external side effect.
- **Observability and persistence** — persistent incident records plus an action-execution audit trail.
- **Clean, testable Python code** — typed Pydantic schemas, fakes for external systems, and CI with Ruff + pytest.

> Built as a portfolio/reference project. It uses SQLite and a local/demo tool provider for easy setup; those should be replaced with PostgreSQL and real integrations for production use.
