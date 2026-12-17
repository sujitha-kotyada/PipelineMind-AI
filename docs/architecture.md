# PipelineMind AI — Technical Architecture

This document explains the internal architecture, data model, agent reasoning flow, and safety boundaries of **PipelineMind AI**.

---

## 1. Layered System Design

PipelineMind AI separates deterministic infrastructure state, failure classification, external long-term memory, LLM synthesis, and human collaboration into distinct modules:

| Layer | Directory / Module | Responsibility |
| --- | --- | --- |
| **API Layer** | `backend/app/api/` | FastAPI routers (`health.py`, `pipelines.py`, `incidents.py`, `memory_band.py`) with Pydantic v2 request/response validation. |
| **Agent Layer** | `backend/app/agent/` | Deterministic failure classification (`classifier.py`), provider-agnostic LLM invocation (`llm_provider.py`), and investigation orchestration (`orchestrator.py`). |
| **Memory Layer** | `backend/app/memory/hindsight_adapter.py` | Wraps `hindsight-client` (`aretain`, `arecall`, `areflect`, `acreate_bank`), records `MemoryOperationLog` rows, and handles degraded/offline memory gracefully. |
| **Simulator Layer** | `backend/app/simulator/engine.py` | Seeds synthetic ETL/ELT pipelines (`customer_etl`, `orders_etl`, `billing_elt`, `inventory_etl`), runs failure/recovery scenarios, and generates unique `INC-NNN` incident codes. |
| **Persistence Layer** | `backend/app/db/` | SQLAlchemy 2.0 ORM (`models.py`) and engine/session builder (`session.py`) supporting SQLite (default MVP) and PostgreSQL (`psycopg`). |
| **Collaboration Bridge** | `band_worker/worker.py` | Connects a Band AI room via `band-sdk` (`SimpleAdapter`) to `/api/band/messages` and `/api/band/status`. |
| **Dashboard** | `frontend/src/` | React + TypeScript + Vite single-page application (`OverviewPage`, `PipelinesPage`, `IncidentsPage`, `ComparePage`, `MemoryBandPage`). |

---

## 2. Relational Data Model (`backend/app/db/models.py`)

```mermaid
erDiagram
    Pipeline ||--o{ PipelineRun : executes
    Pipeline ||--o{ Incident : triggers
    PipelineRun ||--o{ Incident : causes
    Incident ||--o{ TroubleshootingAttempt : tracks
    Incident ||--o{ Recommendation : receives
    Incident ||--o{ FeedbackRecord : collects
    Incident ||--o{ MemoryOperationLog : logs
    Incident ||--o{ BandMessageLog : discusses
    Recommendation ||--o{ FeedbackRecord : evaluates
```

### Key State Enums
- **FailureCategory (9 unified categories)**:
  `SCHEMA_MISMATCH`, `MISSING_DATA`, `DATABASE_CONNECTION`, `API_FAILURE`, `PERMISSION_ERROR`, `TRANSFORMATION_ERROR`, `RESOURCE_TIMEOUT`, `DEPENDENCY_FAILURE`, `UNKNOWN`.
- **IncidentStatus**: `OPEN` → `INVESTIGATING` → `RESOLVED`.
- **VerificationStatus**: `UNVERIFIED`, `SIMULATION_VERIFIED`, `ENGINEER_VERIFIED`.
- **AttemptResult**: `SUCCESS`, `FAILED`, `PARTIAL`, `INCONCLUSIVE`.
- **MemoryStatus**: `MEMORY_OFF`, `RETRIEVED`, `NO_MATCH`, `UNAVAILABLE`.

---

## 3. Investigation & Memory Lifecycle

### Memory OFF vs. Memory ON (`orchestrator.py`)
1. **Deterministic Classification (`classifier.py`)**:
   - Inspects error text and logs using rule-based pattern matching before any LLM call.
   - Redacts inline secret patterns (`password=`, `api_key=`, `token=`, `bearer`) and neutralizes prompt-injection phrases (`ignore previous instructions`, `system prompt:`, etc.).
2. **Retrieval (`HindsightMemoryAdapter.recall_relevant_experiences`)**:
   - Skipped entirely in `Memory OFF` baseline mode (`memory_status = MEMORY_OFF`, zero retrieved evidence).
   - In `Memory ON` mode, queries Hindsight (`arecall`) with incident category, pipeline context, and error summary, and optionally synthesizes historical patterns with `areflect`.
   - Separates retrieved records into **prior failed attempts** (what not to repeat) and **prior verified fixes** (what resolved similar conditions).
3. **Recommendation Generation (`llm_provider.py`)**:
   - Sends sanitized symptoms plus retrieved Hindsight evidence (when Memory ON) to the configured OpenAI-compatible provider (Groq preferred) or falls back cleanly to deterministic rule-based guidance if no API key is configured or the provider is unreachable.
   - Outputs structured fields: `proposed_action`, `explanation`, `confidence`, `uncertainty_notes`, and cited `evidence_json`.
4. **Human Verification Gate & Retention (`incidents.py`)**:
   - Recording a recommendation never marks an incident `RESOLVED`.
   - Only `POST /api/incidents/{id}/resolution` with `SIMULATION_VERIFIED` or `ENGINEER_VERIFIED` closes the incident and calls `retain_verified_incident_experience` (`aretain`), ensuring unverified guesses do not pollute long-term Hindsight memory.

---

## 4. Band AI Collaboration Safety (`memory_band.py` & `band_worker/worker.py`)

- **Self-Message & Loop Prevention**: `worker.py` ignores messages whose `sender_type` is `"agent"` or `"system"` or whose `sender_id` matches `BAND_AGENT_ID`.
- **Explicit Incident Scoping**:
  - Commands support explicit incident codes (`Investigate INC-001`, `correction: INC-001 <details>`, `verify: INC-001 <fix summary>`).
  - If an operator omits an incident code and active room context is ambiguous across multiple incidents, the backend prompts the user to clarify rather than updating an arbitrary incident.
- **Operator Feedback Loop**: `correction:` and `verify:` messages write structured `FeedbackRecord` / verified resolution state to the database and trigger Hindsight `aretain` so future investigations recall engineer guidance.
