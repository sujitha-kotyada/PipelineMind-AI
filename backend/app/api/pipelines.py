"""Pipeline management and synthetic ETL/ELT simulation endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.db.models import Pipeline, PipelineRun
from app.db.session import get_db
from app.schemas.domain import (
    IncidentDetailOut,
    PipelineDetailOut,
    PipelineOut,
    PipelineRunOut,
    SimulationTriggerResultOut,
    TriggerSimulationRequest,
    UpdatePipelineConfigRequest,
)
from app.simulator.engine import trigger_pipeline_simulation

router = APIRouter(prefix="/api/pipelines", tags=["pipelines"])


@router.get("", response_model=list[PipelineOut])
def list_pipelines(db: Session = Depends(get_db)) -> list[Pipeline]:
    """List all synthetic ETL/ELT pipelines."""
    return db.query(Pipeline).order_by(Pipeline.name).all()


@router.get("/{pipeline_id}", response_model=PipelineDetailOut)
def get_pipeline(pipeline_id: str, db: Session = Depends(get_db)) -> Pipeline:
    """Get pipeline configuration and execution history."""
    pipeline = (
        db.query(Pipeline)
        .options(selectinload(Pipeline.runs))
        .filter(Pipeline.id == pipeline_id)
        .first()
    )
    if pipeline is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline not found")
    pipeline.runs.sort(key=lambda r: r.started_at, reverse=True)
    return pipeline


@router.patch("/{pipeline_id}/config", response_model=PipelineOut)
def update_pipeline_config(
    pipeline_id: str,
    payload: UpdatePipelineConfigRequest,
    db: Session = Depends(get_db),
) -> Pipeline:
    """Update simulated pipeline configuration (e.g. column_mapping or API backoff)."""
    pipeline = db.query(Pipeline).filter(Pipeline.id == pipeline_id).first()
    if pipeline is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline not found")

    merged = dict(pipeline.config_json or {})
    merged.update(payload.config_patch)
    pipeline.config_json = merged
    db.commit()
    db.refresh(pipeline)
    return pipeline


@router.post("/{pipeline_id}/simulate", response_model=SimulationTriggerResultOut)
def simulate_pipeline_run(
    pipeline_id: str,
    payload: TriggerSimulationRequest,
    db: Session = Depends(get_db),
) -> SimulationTriggerResultOut:
    """Trigger a synthetic pipeline run and optionally create an Incident on failure."""
    pipeline = db.query(Pipeline).filter(Pipeline.id == pipeline_id).first()
    if pipeline is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline not found")

    run, incident = trigger_pipeline_simulation(
        db,
        pipeline,
        scenario_key=payload.scenario_key,
        create_incident_on_failure=payload.create_incident_on_failure,
    )
    return SimulationTriggerResultOut(
        pipeline=PipelineOut.model_validate(pipeline),
        run=PipelineRunOut.model_validate(run),
        incident=IncidentDetailOut.model_validate(incident) if incident else None,
    )


@router.get("/{pipeline_id}/runs", response_model=list[PipelineRunOut])
def list_pipeline_runs(pipeline_id: str, db: Session = Depends(get_db)) -> list[PipelineRun]:
    """List execution history for a pipeline."""
    pipeline = db.query(Pipeline).filter(Pipeline.id == pipeline_id).first()
    if pipeline is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline not found")
    return (
        db.query(PipelineRun)
        .filter(PipelineRun.pipeline_id == pipeline_id)
        .order_by(PipelineRun.started_at.desc())
        .all()
    )
