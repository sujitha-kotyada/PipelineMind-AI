"""Realistic synthetic ETL/ELT pipeline simulator supporting failure & recovery verification."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import FailureCategory, Incident, Pipeline, PipelineRun

DEFAULT_PIPELINES: list[dict[str, Any]] = [
    {
        "name": "customer_etl",
        "pipeline_type": "ETL",
        "source_system": "Postgres_Customers_DB",
        "destination_system": "Analytics_Warehouse.dim_customers",
        "environment": "development",
        "description": "Ingests customer profile records into analytics warehouse (Synthetic).",
        "config_json": {
            "source_table": "public.customers",
            "column_mapping": {
                "customer_name": "customer_name",
                "email": "email",
                "tier": "tier",
            },
            "retry_policy": {"max_retries": 2},
        },
        "simulated_state_json": {
            "default_scenario": "customer_schema_mismatch",
            "source_columns": ["id", "full_name", "email", "tier"],
            "required_targets": ["customer_name", "email", "tier"],
        },
    },
    {
        "name": "orders_etl",
        "pipeline_type": "ELT",
        "source_system": "Orders_API_v2",
        "destination_system": "Analytics_Warehouse.fct_orders",
        "environment": "development",
        "description": "Extracts order events and loads into fact tables (Synthetic).",
        "config_json": {
            "api_version": "v2",
            "backoff_enabled": False,
            "column_mapping": {
                "order_total_cents": "order_total_cents",
                "order_status": "order_status",
            },
        },
        "simulated_state_json": {
            "default_scenario": "orders_schema_mismatch",
            "source_columns": ["order_id", "total_amount_cents", "order_status"],
            "required_targets": ["order_total_cents", "order_status"],
            "upstream_api_contract": "v2",
        },
    },
    {
        "name": "billing_elt",
        "pipeline_type": "ELT",
        "source_system": "Stripe_Webhook_Staging",
        "destination_system": "Finance_Mart.invoices",
        "environment": "staging",
        "description": "Daily invoice reconciliation pipeline (Synthetic).",
        "config_json": {
            "partition_window_hours": 24,
            "min_expected_rows": 500,
            "db_host": "finance-db.internal",
        },
        "simulated_state_json": {
            "default_scenario": "billing_missing_data",
            "available_rows": 0,
        },
    },
    {
        "name": "inventory_etl",
        "pipeline_type": "ETL",
        "source_system": "ERP_Inventory_DB",
        "destination_system": "Supply_Warehouse.stock_levels",
        "environment": "staging",
        "description": "Hourly warehouse inventory merge job (Synthetic).",
        "config_json": {
            "statement_timeout_sec": 300,
            "batch_size": 250000,
        },
        "simulated_state_json": {
            "default_scenario": "inventory_resource_timeout",
            "estimated_query_sec": 490,
        },
    },
]


def seed_default_pipelines(db: Session) -> list[Pipeline]:
    """Ensure the default synthetic pipelines exist idempotently."""
    created_or_existing: list[Pipeline] = []
    for spec in DEFAULT_PIPELINES:
        existing = db.query(Pipeline).filter(Pipeline.name == spec["name"]).first()
        if existing is None:
            existing = Pipeline(**spec, is_synthetic=True)
            db.add(existing)
            db.flush()
        created_or_existing.append(existing)
    db.commit()
    return created_or_existing


def generate_next_incident_code(db: Session) -> str:
    """Return a guaranteed-unique sequential INC-NNN code."""
    existing_codes = {row[0] for row in db.query(Incident.incident_code).all()}
    max_num = 0
    for code in existing_codes:
        if code.startswith("INC-") and code[4:].isdigit():
            max_num = max(max_num, int(code[4:]))
    candidate_num = max(max_num + 1, len(existing_codes) + 1)
    code = f"INC-{candidate_num:03d}"
    while code in existing_codes:
        candidate_num += 1
        code = f"INC-{candidate_num:03d}"
    return code


def _evaluate_pipeline_execution(
    pipeline: Pipeline, scenario_key: str
) -> tuple[bool, str | None, str, int, dict[str, Any]]:
    """Simulate running the pipeline based on its current config and active scenario.

    Returns (succeeded, error_message, logs, rows_processed, failure_metadata).
    """
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cfg = pipeline.config_json or {}
    state = pipeline.simulated_state_json or {}

    if scenario_key == "healthy_run":
        logs = (
            f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}'\n"
            f"[{ts}] INFO  Connected to {pipeline.source_system}\n"
            f"[{ts}] INFO  Validated schema and contract checks\n"
            f"[{ts}] INFO  Loaded 12450 rows into {pipeline.destination_system}\n"
            f"[{ts}] INFO  Pipeline finished with status SUCCESS"
        )
        return True, None, logs, 12450, {}

    if scenario_key == "customer_schema_mismatch":
        mapping: dict[str, str] = cfg.get("column_mapping", {})
        source_cols: list[str] = state.get("source_columns", ["id", "full_name", "email", "tier"])
        # Valid when every mapped source column exists in source_cols and 'customer_name' target is mapped
        mapped_sources = set(mapping.keys())
        mapped_targets = set(mapping.values())
        missing_in_source = [s for s in mapped_sources if s not in source_cols]
        if not missing_in_source and "customer_name" in mapped_targets:
            logs = (
                f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}'\n"
                f"[{ts}] INFO  Source columns verified: {source_cols}\n"
                f"[{ts}] INFO  Applied column mapping {mapping}\n"
                f"[{ts}] INFO  Loaded 14820 rows into {pipeline.destination_system}\n"
                f"[{ts}] INFO  Pipeline finished with status SUCCESS"
            )
            return True, None, logs, 14820, {}

        err = (
            "SchemaMismatchError: Source column 'customer_name' not found in table 'public.customers'. "
            f"Available source columns: {source_cols}. Configured mapping: {mapping}"
        )
        logs = (
            f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}'\n"
            f"[{ts}] INFO  Extracting from {pipeline.source_system} (public.customers)\n"
            f"[{ts}] ERROR {err}\n"
            f"[{ts}] ERROR Extraction aborted at transform_customer_projection (0 rows loaded)"
        )
        return (
            False,
            err,
            logs,
            0,
            {
                "title": "Customer ETL failed: source column 'customer_name' missing",
                "description": (
                    "Synthetic Scenario 1: Upstream CRM renamed column 'customer_name' to 'full_name'. "
                    "Pipeline fails until source-to-target column mapping is updated."
                ),
                "category_hint": FailureCategory.SCHEMA_MISMATCH.value,
            },
        )

    if scenario_key == "orders_schema_mismatch":
        mapping = cfg.get("column_mapping", {})
        source_cols = state.get("source_columns", ["order_id", "total_amount_cents", "order_status"])
        missing_in_source = [s for s in mapping.keys() if s not in source_cols]
        if not missing_in_source and "order_total_cents" in set(mapping.values()):
            logs = (
                f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}'\n"
                f"[{ts}] INFO  Source fields verified: {source_cols}\n"
                f"[{ts}] INFO  Applied column mapping {mapping}\n"
                f"[{ts}] INFO  Loaded 9340 rows into {pipeline.destination_system}\n"
                f"[{ts}] INFO  Pipeline finished with status SUCCESS"
            )
            return True, None, logs, 9340, {}

        err = (
            "SchemaMismatchError: Source column 'order_total_cents' not found in 'Orders_API_v2' payload. "
            f"Available source fields: {source_cols}. Configured mapping: {mapping}"
        )
        logs = (
            f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}'\n"
            f"[{ts}] INFO  Fetching orders batch from {pipeline.source_system}\n"
            f"[{ts}] ERROR {err}\n"
            f"[{ts}] ERROR Mapping validation failed before load into {pipeline.destination_system}"
        )
        return (
            False,
            err,
            logs,
            0,
            {
                "title": "Orders ETL failed: source field 'order_total_cents' missing",
                "description": (
                    "Synthetic Scenario 2: Orders API renamed 'order_total_cents' to 'total_amount_cents'."
                ),
                "category_hint": FailureCategory.SCHEMA_MISMATCH.value,
            },
        )

    if scenario_key == "orders_upstream_api_change":
        api_ver = cfg.get("api_version", "v2")
        backoff = bool(cfg.get("backoff_enabled", False))
        if api_ver == "v3" and backoff:
            logs = (
                f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}' with Orders API v3 + backoff\n"
                f"[{ts}] INFO  Parsed envelope 'items_v3' successfully\n"
                f"[{ts}] INFO  Loaded 11200 rows into {pipeline.destination_system}\n"
                f"[{ts}] INFO  Pipeline finished with status SUCCESS"
            )
            return True, None, logs, 11200, {}

        err = (
            "APIRateLimitAndContractError: Upstream Orders API returned HTTP 429 (Retry-After: 30s) "
            "and deprecated v2 field 'data.line_items' in favor of 'items_v3' (contract mismatch on endpoint /v2/orders)."
        )
        logs = (
            f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}' (api_version={api_ver}, backoff={backoff})\n"
            f"[{ts}] WARN  Column mapping check passed, proceeding to HTTP extraction\n"
            f"[{ts}] WARN  HTTP 429 Too Many Requests from Orders_API on page 4 (backoff disabled)\n"
            f"[{ts}] ERROR {err}\n"
            f"[{ts}] ERROR Pipeline aborted — column mapping update alone will not resolve upstream API v3 break"
        )
        return (
            False,
            err,
            logs,
            0,
            {
                "title": "Orders ETL failed: upstream API contract change & HTTP 429 rate limit",
                "description": (
                    "Synthetic Scenario 3 (Changed Condition): Despite similar pipeline name, failure is caused by "
                    "upstream API v2->v3 contract deprecation and HTTP 429 rate limiting, NOT a simple column rename."
                ),
                "category_hint": FailureCategory.API_FAILURE.value,
            },
        )

    if scenario_key == "billing_missing_data":
        min_rows = int(cfg.get("min_expected_rows", 500))
        available = int(state.get("available_rows", 0))
        if available >= min_rows:
            logs = f"[{ts}] INFO  Billing partition complete ({available} rows loaded)."
            return True, None, logs, available, {}
        err = (
            f"MissingDataError: Expected >= {min_rows} invoice rows in partition 2026-12-17, "
            f"found {available} rows in {pipeline.source_system}."
        )
        logs = (
            f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}'\n"
            f"[{ts}] ERROR {err}\n"
            f"[{ts}] ERROR Quality gate halted load into {pipeline.destination_system}"
        )
        return (
            False,
            err,
            logs,
            0,
            {
                "title": "Billing ELT failed: 0 rows in daily invoice partition",
                "description": "Synthetic missing-data scenario where upstream staging partition is empty.",
                "category_hint": FailureCategory.MISSING_DATA.value,
            },
        )

    if scenario_key == "inventory_resource_timeout":
        timeout_sec = int(cfg.get("statement_timeout_sec", 300))
        est_sec = int(state.get("estimated_query_sec", 490))
        if timeout_sec >= est_sec:
            logs = f"[{ts}] INFO  Inventory MERGE completed within timeout ({timeout_sec}s)."
            return True, None, logs, 250000, {}
        err = (
            f"QueryTimeoutError: Warehouse MERGE exceeded statement_timeout={timeout_sec}s "
            f"(batch_size={cfg.get('batch_size', 250000)})."
        )
        logs = (
            f"[{ts}] INFO  Starting synthetic pipeline '{pipeline.name}'\n"
            f"[{ts}] ERROR {err}\n"
            f"[{ts}] ERROR Transaction rolled back on {pipeline.destination_system}"
        )
        return (
            False,
            err,
            logs,
            0,
            {
                "title": "Inventory ETL failed: warehouse MERGE exceeded statement timeout",
                "description": "Synthetic resource/timeout scenario during large batch merge.",
                "category_hint": FailureCategory.RESOURCE_TIMEOUT.value,
            },
        )

    # Generic fallback scenario if custom scenario key supplied
    err = f"SimulatedPipelineError: Scenario '{scenario_key}' triggered failure in {pipeline.name}"
    logs = f"[{ts}] ERROR {err}"
    return (
        False,
        err,
        logs,
        0,
        {
            "title": f"{pipeline.name} failed during scenario '{scenario_key}'",
            "description": "Synthetic simulated failure.",
            "category_hint": FailureCategory.UNKNOWN.value,
        },
    )


def trigger_pipeline_simulation(
    db: Session,
    pipeline: Pipeline,
    scenario_key: str | None = None,
    create_incident_on_failure: bool = True,
) -> tuple[PipelineRun, Incident | None]:
    """Execute a simulated pipeline run and optionally open a structured Incident on failure."""
    from app.agent.classifier import classify_failure

    chosen_scenario = scenario_key or (pipeline.simulated_state_json or {}).get(
        "default_scenario", "healthy_run"
    )
    succeeded, error_msg, logs, rows_processed, meta = _evaluate_pipeline_execution(
        pipeline, chosen_scenario
    )

    now = datetime.now(timezone.utc)
    run = PipelineRun(
        pipeline_id=pipeline.id,
        status="SUCCESS" if succeeded else "FAILED",
        scenario_key=chosen_scenario,
        error_message=error_msg,
        logs=logs,
        rows_processed=rows_processed,
        is_synthetic=True,
        started_at=now,
        finished_at=now,
    )
    db.add(run)
    pipeline.status = "HEALTHY" if succeeded else "FAILED"
    pipeline.updated_at = now
    db.flush()

    created_incident: Incident | None = None
    if not succeeded and create_incident_on_failure:
        classification = classify_failure(error_msg or "", logs)
        created_incident = Incident(
            incident_code=generate_next_incident_code(db),
            pipeline_id=pipeline.id,
            pipeline_name=pipeline.name,
            pipeline_run_id=run.id,
            source_system=pipeline.source_system,
            destination_system=pipeline.destination_system,
            environment=pipeline.environment,
            title=meta.get("title", f"{pipeline.name} failed"),
            description=meta.get("description", ""),
            error_message=error_msg or "Unknown failure",
            logs=logs,
            pipeline_context_json={
                "scenario_key": chosen_scenario,
                "config": pipeline.config_json,
                "pipeline_type": pipeline.pipeline_type,
            },
            detected_category=classification.category.value,
            classification_confidence=classification.confidence.value,
            classification_reason=classification.reason,
            is_synthetic=True,
        )
        db.add(created_incident)

    db.commit()
    db.refresh(pipeline)
    db.refresh(run)
    if created_incident is not None:
        db.refresh(created_incident)
    return run, created_incident
