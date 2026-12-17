# PipelineMind AI

**A Self-Learning ETL/ELT Pipeline Troubleshooting Agent** that remembers failed troubleshooting attempts, confirmed root causes, and verified fixes across pipeline incidents—instead of starting from scratch on every outage.

Built with **FastAPI**, **React + TypeScript**, **SQLAlchemy** (SQLite default for local setup; PostgreSQL-ready via `DATABASE_URL`), **Hindsight** (`hindsight-client`), **Groq** (with deterministic fallback), and **Band AI** (`band-sdk`).

> **Safety & Simulation Notice:** All seeded pipelines, execution runs, and failure scenarios are **synthetic**. PipelineMind AI never modifies real production pipelines, and it never marks an LLM suggestion as resolved without simulation or human verification.

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React + TypeScript Dashboard<br/>(frontend/src)"] -->|REST /api| API["FastAPI Backend<br/>(backend/app)"]
    Band["Band AI Desktop Room"] <-->|WebSocket / band-sdk| Worker["Band Worker<br/>(band_worker/worker.py)"]
    Worker -->|POST /api/band/messages| API

    API --> Cls["Deterministic Classifier<br/>(classifier.py)"]
    API --> Sim["ETL Simulator<br/>(simulator/engine.py)"]
    API --> Orch["Agent Orchestrator<br/>(orchestrator.py)"]
    API --> DB[("SQLAlchemy DB<br/>SQLite / PostgreSQL")]

    Orch -->|aretain / arecall / areflect| HS["Hindsight Memory<br/>(hindsight_adapter.py)"]
    Orch -->|OpenAI-compatible / Groq| LLM["LLM Provider<br/>(llm_provider.py)"]
```

See [docs/architecture.md](docs/architecture.md) for the data model, memory lifecycle, and safety boundaries, and [docs/integrations-verification.md](docs/integrations-verification.md) for verified `hindsight-client` and `band-sdk` API details.

---

## Core Capabilities & Dashboard Modules

| Dashboard View | Purpose |
| --- | --- |
| **Overview** | Operational summary of configured pipelines, open vs. resolved incidents, retained Hindsight lessons, live Hindsight/Band connectivity, and recent incidents. |
| **Pipelines** | Inspect synthetic ETL/ELT pipelines (`customer_etl`, `orders_etl`, `billing_elt`, `inventory_etl`), trigger simulated failure/healthy runs, inspect execution logs, and apply configuration patches. |
| **Incidents** | Filter and create incidents; switch between **Investigate with Hindsight**, **Run Baseline (Memory OFF)**, and **Save Lesson to Hindsight**; record failed/successful troubleshooting attempts, engineer corrections, and verified resolutions. |
| **Compare Memory** | Run **Memory OFF** and **Memory ON** side by side on the same incident to inspect retrieved Hindsight evidence, avoided failed attempts, and recommendation differences. |
| **Memory & Band** | Monitor Hindsight `RETAIN` / `RECALL` / `REFLECT` operation logs, browse learned lessons, inspect Band worker room status, and send commands through the Band collaboration feed. |

### Deterministic Failure Categories (`FailureCategory`)
Classification is kept strictly separate from LLM reasoning (`backend/app/agent/classifier.py`) and outputs one of 9 categories while sanitizing log secrets and prompt-injection patterns:
`SCHEMA_MISMATCH`, `MISSING_DATA`, `DATABASE_CONNECTION`, `API_FAILURE`, `PERMISSION_ERROR`, `TRANSFORMATION_ERROR`, `RESOURCE_TIMEOUT`, `DEPENDENCY_FAILURE`, `UNKNOWN`.

---

## Quick Start

### Prerequisites
- **Python `3.11+`** (`backend/pyproject.toml` targets `>=3.11,<3.14`)
- **Node.js `18+`** and **npm** (for `frontend/`)
- Optional external keys for full live integrations:
  - **Hindsight Cloud** (`HINDSIGHT_API_KEY`)
  - **Groq** (`GROQ_API_KEY`) — falls back deterministically when absent
  - **Band AI** (`BAND_AGENT_ID`, `BAND_API_KEY`, `BAND_ROOM_ID`)

### 1. Configure Environment
Copy `.env.example` to `.env` in the repository root and populate your local credentials (`.env` is gitignored — never commit real keys):

```env
DATABASE_URL=sqlite:///./pipelinemind.db
HINDSIGHT_BASE_URL=https://api.hindsight.ai
HINDSIGHT_API_KEY=<your-hindsight-api-key>
HINDSIGHT_BANK_ID=pipelinemind-mvp
GROQ_API_KEY=<your-groq-api-key>
LLM_MODEL=openai/gpt-oss-120b
BAND_AGENT_ID=<your-band-agent-id>
BAND_API_KEY=<your-band-api-key>
BAND_ROOM_ID=<your-band-room-id>
```

> **Optional PostgreSQL Setup:** To use PostgreSQL instead of SQLite, provision a dedicated application user and database with [backend/scripts/setup_postgres.sql](backend/scripts/setup_postgres.sql), update `DATABASE_URL=postgresql+psycopg://...` in `.env`, and run Alembic migrations (`alembic upgrade head`).

### 2. Install & Start the Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[dev,integrations]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Verify startup at `http://127.0.0.1:8000/api/health`.

### 3. Install & Start the Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Start the Band Collaboration Worker (Optional)
With `BAND_AGENT_ID`, `BAND_API_KEY`, and `BAND_ROOM_ID` configured in `.env` and the FastAPI backend running:

```powershell
backend\.venv\Scripts\python.exe band_worker\worker.py
```

Supported commands in your Band Desktop room (or in the **Memory & Band** view):
- `Investigate INC-001` — Runs a Memory ON investigation and posts the recommendation and cited evidence to the room.
- `correction: INC-001 <details>` — Records operator root-cause guidance as structured feedback and retains it in Hindsight.
- `verify: INC-001 <fix summary>` — Marks the incident `ENGINEER_VERIFIED` & `RESOLVED` and retains the verified lesson in Hindsight.

*(If an incident code is omitted and room context is ambiguous, PipelineMind asks which incident you mean instead of modifying the wrong record.)*

---

## Demo Walkthrough

1. **Incident 1 (`customer_etl` — Schema Mismatch & Negative Memory)**
   - In **Pipelines**, run `customer_etl` with the **Renamed Source Column (`customer_name → full_name`)** scenario.
   - Open the incident in **Incidents**, record `Restart pipeline` with result `FAILED`, apply **Apply Mapping Fix** on **Pipelines**, re-run `customer_etl` to verify success, and save a `SIMULATION_VERIFIED` resolution (retained in Hindsight).
2. **Incident 2 (`orders_etl` — Memory OFF vs. Memory ON)**
   - Trigger `orders_etl` (`orders_schema_mismatch`).
   - Open **Compare Memory** and run **Compare Memory OFF vs. ON**: Memory OFF returns generic triage with `0` evidence, while Memory ON recalls `INC-001`, warns that restarting failed previously, and recommends checking the source-to-target column mapping first.
3. **Changed-Condition Check (`orders_etl` — HTTP 429 / API v3)**
   - Trigger `orders_etl` (`orders_upstream_api_change`) and run **Investigate with Hindsight**: the agent identifies the upstream API v3 rate-limit condition instead of blindly repeating the earlier mapping fix.
4. **Band AI Room Collaboration**
   - Send `Investigate INC-001`, `correction: INC-001 ...`, or `verify: INC-001 ...` in Band Desktop or **Memory & Band** and inspect retained lessons in Hindsight.

---

## Screenshots

### 1. Overview Dashboard
![Overview Dashboard](docs/screenshots/01-overview-dashboard.jpg)

### 2. Incident Investigation & Hindsight Memory Synthesis
![Incident Investigation and Hindsight Synthesis](docs/screenshots/02-incident-investigation-hindsight.jpg)
![Hindsight Synthesis Root Cause and Resolution](docs/screenshots/03-incident-hindsight-synthesis.jpg)

### 3. Memory OFF vs. Memory ON Comparison
![Observed Difference Memory OFF vs ON](docs/screenshots/04-compare-observed-difference.jpg)
![Side-by-Side Comparison Panels](docs/screenshots/05-compare-side-by-side.jpg)

### 4. Hindsight Operations & Band AI Collaboration
![Hindsight Long-Term Memory Operations](docs/screenshots/06-memory-hindsight-operations.jpg)
![Band Collaboration Feed and Bridge](docs/screenshots/07-band-collaboration-feed.jpg)

### 5. Live Band AI Desktop Room
![Band AI Desktop Room Collaboration](docs/screenshots/08-band-desktop-room.png)

---

## REST API Summary

| Method & Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Service and database connectivity status |
| `GET /api/dashboard` | Summary counters and recent incidents |
| `GET /api/pipelines`, `GET /api/pipelines/{id}` | List pipelines, config, and run history |
| `PATCH /api/pipelines/{id}/config` | Apply configuration patch (e.g., column mapping, backoff) |
| `POST /api/pipelines/{id}/simulate` | Execute a synthetic failure or healthy run |
| `GET /api/incidents`, `POST /api/incidents`, `GET /api/incidents/{id}` | Filter, create/classify, and inspect incident details |
| `POST /api/incidents/{id}/recommend` | Run investigation in Memory ON or Memory OFF mode |
| `POST /api/incidents/{id}/compare` | Run side-by-side Memory OFF vs. Memory ON comparison |
| `POST /api/incidents/{id}/attempts` | Record troubleshooting attempt (`SUCCESS`/`FAILED`/etc.) |
| `POST /api/incidents/{id}/feedback` | Submit engineer feedback/correction to Hindsight |
| `POST /api/incidents/{id}/resolution` | Confirm resolution (`UNVERIFIED`/`SIMULATION_VERIFIED`/`ENGINEER_VERIFIED`) |
| `POST /api/incidents/{id}/retain` | Explicitly retain an incident lesson in Hindsight |
| `GET /api/memory/status` | Hindsight bank status and recent `RETAIN`/`RECALL`/`REFLECT` logs |
| `GET /api/band/status`, `POST /api/band/status` | Band worker connection and subscription status |
| `GET /api/band/messages`, `POST /api/band/messages` | Read or process Band room collaboration messages |

---

## Running Tests & Builds

```powershell
# Backend unit & workflow integration tests
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend TypeScript check & production bundle
cd frontend
npm run build
```

---

## Repository Structure

```text
PipelineMind/
├── backend/
│   ├── alembic/                  # Alembic migrations configuration & baseline
│   ├── app/
│   │   ├── agent/                # Classifier, LLM provider, agent orchestrator
│   │   ├── api/                  # FastAPI route handlers
│   │   ├── core/                 # Settings & secret-redacting logging
│   │   ├── db/                   # SQLAlchemy models & session management
│   │   ├── memory/               # Hindsight client adapter (aretain/arecall/areflect)
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── simulator/            # Synthetic ETL/ELT simulator & seed data
│   │   └── main.py               # FastAPI app entrypoint
│   ├── scripts/setup_postgres.sql
│   ├── tests/                    # pytest suites (health, workflow, Band worker)
│   └── pyproject.toml
├── band_worker/worker.py         # Band AI SDK room worker
├── docs/                         # Architecture, SDK notes & screenshots gallery
│   └── screenshots/              # Dashboard & Band Desktop screenshots
├── frontend/                     # React + TypeScript + Vite dashboard
├── guide/                        # Hackathon problem statement reference
├── .env.example                  # Documented environment template (no secrets)
├── project_document.md           # Project specification
└── SRS.md                        # Software Requirements Specification
```
