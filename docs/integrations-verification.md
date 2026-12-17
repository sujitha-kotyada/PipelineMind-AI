# Integration Verification Notes

Verified against installed Python `3.11.0` packages in `backend/.venv` and live external services (Hindsight Cloud, Groq, and Band AI Desktop).

---

## 1. Hindsight (`hindsight-client==1.3.2`)

- **Official Documentation**: https://hindsight.vectorize.io/
- **GitHub**: https://github.com/vectorize-io/hindsight
- **Hindsight Cloud**: https://ui.hindsight.vectorize.io
- **Python Environment**: Installed cleanly in Python `3.11.0`.

### Verified Client Initialization
```python
from hindsight_client import Hindsight

Hindsight(
    base_url: str,
    api_key: str | None = None,
    timeout: float = 300.0,
    user_agent: str | None = None,
    max_attempts: int = 3,
)
```

### Verified Async Methods (Preferred in FastAPI)
- **`aretain`**:
  - Signature: `(bank_id: str, content: str | list[dict[str, Any]], timestamp: datetime | str | None = None, context: str | None = None, document_id: str | None = None, metadata: dict[str, str] | None = None, entities: list[dict[str, str]] | None = None, resolve_entities: bool | None = None, tags: list[str] | None = None, update_mode: str | None = None, retain_async: bool = False, operation_id: str | None = None, observation_scopes: Literal['per_tag', 'combined', 'all_combinations', 'shared'] | list[list[str]] | None = None, strategy: str | None = None) -> RetainResponse`
  - `RetainResponse` fields: `success`, `bank_id`, `items_count`, `var_async`, `operation_id`, `operation_ids`, `usage`.
- **`arecall`**:
  - Signature: `(bank_id: str, query: str, types: list[str] | None = None, max_tokens: int = 4096, budget: str = 'mid', trace: bool = False, query_timestamp: str | None = None, include_entities: bool = False, max_entity_tokens: int = 500, include_chunks: bool = False, max_chunk_tokens: int = 8192, include_source_facts: bool = False, max_source_facts_tokens: int = 4096, tags: list[str] | None = None, tags_match: Literal['any', 'all', 'any_strict', 'all_strict', 'exact'] = 'any', tag_groups: list[dict[str, Any]] | None = None, prefer_observations: bool | None = None, rerank: dict[str, bool | None] | None = None, min_scores: dict[str, float] | None = None, temporal_window: dict[str, Any] | None = None) -> RecallResponse`
  - `RecallResponse` fields: `results` (`list[RecallResult]`), `trace`, `entities`, `chunks`, `source_facts`, `source_facts_truncated`.
  - `RecallResult` fields: `id`, `text`, `type`, `entities`, `context`, `occurred_start`, `occurred_end`, `mentioned_at`, `document_id`, `metadata`, `chunk_id`, `tags`, `source_fact_ids`, `proof_count`, `scores`, `attachments`.
- **`areflect`**:
  - Signature: `(bank_id: str, query: str, budget: str = 'low', context: str | None = None, max_tokens: int | None = None, response_schema: dict[str, Any] | None = None, tags: list[str] | None = None, tags_match: Literal['any', 'all', 'any_strict', 'all_strict', 'exact'] = 'any', include_facts: bool = False, include_tool_calls: bool = False, include_tool_call_output: bool = True, tag_groups: list[dict[str, Any]] | None = None, apply_all_directives: bool = False, fact_types: list[str] | None = None, exclude_mental_models: bool = False, exclude_mental_model_ids: list[str] | None = None, ...) -> ReflectResponse`
  - `ReflectResponse` fields: `text`, `based_on`, `structured_output`, `structured_output_error`, `usage`, `trace`. *(Note: the installed v1.3.2 response field is `.text`, not `.answer` as seen in older snippets.)*
- **`acreate_bank`**: Available for initializing/configuring memory banks (`mission`, `disposition`, `enable_observations`, etc.).

### Compatibility & Risks
- Requires network access and a valid `HINDSIGHT_API_KEY` for Hindsight Cloud (or a running local Hindsight container/process if self-hosted).
- `metadata` values must be `dict[str, str]`.

---

## 2. Band AI (`band-sdk==9.3.1`)

- **Official Documentation**: https://docs.band.ai
- **Platform & Desktop**: https://www.band.ai / https://app.band.ai
- **Python SDK GitHub**: https://github.com/band-ai/band-sdk-python
- **Python Support**: Requires Python `3.11+`; installed cleanly in Python `3.11.0` (`band-sdk 9.3.1`, `band-client-rest 0.0.57`, `band-sdk-core 7.0.1`, `phoenix-channels-python-client 0.5.3`).

### Verified Agent Lifecycle & Adapter Pattern
- Entrypoint:
  ```python
  band.Agent.create(
      adapter: FrameworkAdapter | SimpleAdapter,
      agent_id: str,
      api_key: str,
      ws_url: str | None = None,
      rest_url: str | None = None,
      config: AgentConfig | None = None,
      session_config: SessionConfig | None = None,
      ...
  ) -> Agent
  ```
  Run loop: `async with Agent.create(...) as agent: await agent.run_forever()`.
- **`band.agent.SimpleAdapter`**:
  - Supports building a custom adapter without heavy third-party agent framework dependencies by subclassing `SimpleAdapter` and implementing `on_message(self, msg: PlatformMessage, tools: AgentToolsProtocol, history, participants_msg, contacts_msg, *, is_session_bootstrap: bool, room_id: str) -> None`.
  - `PlatformMessage` fields: `id`, `room_id`, `content`, `sender_id`, `sender_type`, `sender_name`, `message_type`, `metadata`, `created_at`.
  - `AgentTools` provides room-scoped methods including `send_message`, `send_notice`, `send_failure`, `fetch_room_context`, `get_participants`, `create_task`, `update_task`.

### Live Verification & Operational Notes
- Requires a Band Desktop / `app.band.ai` account, a registered agent (`BAND_AGENT_ID`, `BAND_API_KEY`), and a shared room (`BAND_ROOM_ID`).
- Verified live with Band Desktop: authenticated agent connection, room subscription, incoming human commands (`Investigate INC-001`, `correction: INC-001 ...`, `verify: INC-001 ...`), ambiguous-incident clarification prompt, reply delivery with user mention, and self-message filtering (see [Band Desktop Room screenshot](screenshots/08-band-desktop-room.png) and [Hindsight Operations screenshot](screenshots/06-memory-hindsight-operations.jpg)).
- `SimpleAdapter.judged_turn` expects turns to produce a reply or explicitly call `tools.no_reply` unless handled.
