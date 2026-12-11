from datetime import datetime, timezone
from typing import Any, Dict, List
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.agents.executor import ExecutorAgent
from backend.agents.observer import ObserverAgent
from backend.agents.planner import PlannerAgent
from backend.core.config import Settings
from backend.database.models import (
    AgentLog,
    ContextSnapshot,
    ExtractedEntity,
    UploadedFile,
    Workspace,
)
from backend.processors.dispatcher import process_file_bytes
from backend.processors.pdf_processor import ProcessedDocument
from backend.services.llm_client import AIConfigurationError, AIExecutionError, MultimodalLLMClient
from backend.services.storage_service import StorageService


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def run_workspace_analysis_pipeline(
    db: Session,
    workspace: Workspace,
    user_id: uuid.UUID,
    settings: Settings,
    file_bytes_override: Dict[uuid.UUID, bytes] | None = None,
) -> Dict[str, Any]:
    """
    Runs the complete autonomous ContextDrop pipeline:
    DOCUMENT PROCESSING -> OBSERVER -> PLANNER -> EXECUTOR -> HUMAN REVIEW / COMPLETED.
    Updates shared_state, agent_logs, and database tables at each real step.
    Never falls back silently to dummy/mock AI.
    """
    files: List[UploadedFile] = (
        db.query(UploadedFile)
        .filter(UploadedFile.workspace_id == workspace.id, UploadedFile.user_id == user_id)
        .order_by(UploadedFile.created_at.asc())
        .all()
    )
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files uploaded in this workspace. Upload at least one supported file before analyzing.",
        )

    llm_client = MultimodalLLMClient(settings)
    try:
        llm_client.ensure_configured()
    except AIConfigurationError as exc:
        workspace.status = "failed"
        workspace.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    analysis_run_id = uuid.uuid4().hex[:12]
    storage = StorageService(settings)

    def update_shared_state(patch: Dict[str, Any], new_status: str) -> None:
        current = dict(workspace.shared_state or {})
        current.update(patch)
        current["session_id"] = str(workspace.id)
        current["session_status"] = new_status
        workspace.shared_state = current
        workspace.status = new_status
        workspace.error_message = None
        db.commit()

    # --------------------------------------------------
    # STAGE 1: DOCUMENT PROCESSING
    # --------------------------------------------------
    update_shared_state(
        {"files": [{"id": str(f.id), "filename": f.filename, "mime_type": f.mime_type} for f in files]},
        "processing_files",
    )

    processed_docs: List[ProcessedDocument] = []
    file_metadata_summary: List[Dict[str, Any]] = []
    processing_errors: List[str] = []

    for f in files:
        f.upload_status = "processing"
        db.commit()

        try:
            if file_bytes_override and f.id in file_bytes_override:
                raw_bytes = file_bytes_override[f.id]
            else:
                raw_bytes = await storage.download_file(f.storage_path)

            doc = process_file_bytes(f.filename, f.file_ext, f.mime_type, raw_bytes)
            if doc.error:
                f.upload_status = "failed"
                f.extraction_error = doc.error
                processing_errors.append(f"{f.filename}: {doc.error}")
            else:
                f.upload_status = "processed"
                f.extracted_text = doc.extracted_text
                f.extracted_metadata = doc.metadata
                f.extraction_error = None
                processed_docs.append(doc)
                file_metadata_summary.append({"filename": f.filename, "metadata": doc.metadata})
        except Exception as exc:
            f.upload_status = "failed"
            f.extraction_error = str(exc)
            processing_errors.append(f"{f.filename}: {exc}")
        db.commit()

    if not processed_docs:
        err_msg = "All uploaded files failed document extraction: " + "; ".join(processing_errors)
        workspace.status = "failed"
        workspace.error_message = err_msg
        db.commit()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err_msg)

    # --------------------------------------------------
    # STAGE 2: OBSERVER AGENT
    # --------------------------------------------------
    update_shared_state({}, "observing")
    observer_start = utcnow()
    observer_log = AgentLog(
        workspace_id=workspace.id,
        user_id=user_id,
        agent_name="OBSERVER",
        status="Processing",
        operation=f"Reading {len(processed_docs)} processed document(s) and extracting context.",
        details={"files": [d.filename for d in processed_docs]},
        started_at=observer_start,
    )
    db.add(observer_log)
    db.commit()

    observer = ObserverAgent(llm_client)
    try:
        snapshot_data = await observer.run(str(workspace.id), processed_docs)
    except (AIExecutionError, Exception) as exc:
        observer_log.status = "Failed"
        observer_log.error_details = str(exc)
        observer_log.completed_at = utcnow()
        workspace.status = "failed"
        workspace.error_message = f"Observer Agent failed: {exc}"
        db.commit()
        raise HTTPException(status_code=502, detail=workspace.error_message) from exc

    observer_log.status = "Completed"
    observer_log.completed_at = utcnow()
    observer_log.details = {
        "document_type": snapshot_data.get("document_type"),
        "people_count": len(snapshot_data.get("people", [])),
        "tasks_detected": len(snapshot_data.get("tasks", [])),
        "deadlines_detected": len(snapshot_data.get("deadlines", [])),
    }

    snapshot_record = ContextSnapshot(
        workspace_id=workspace.id,
        user_id=user_id,
        document_type=snapshot_data.get("document_type", "mixed"),
        goal=snapshot_data.get("goal"),
        summary=snapshot_data.get("summary"),
        snapshot_json=snapshot_data,
        missing_information=snapshot_data.get("missing_information", []),
        source_references=snapshot_data.get("source_references", []),
        confidence_assessment=snapshot_data.get("confidence_assessment", {}),
        model_used=llm_client.model_name,
    )
    db.add(snapshot_record)
    db.flush()

    for person in snapshot_data.get("people", []):
        db.add(
            ExtractedEntity(
                workspace_id=workspace.id,
                user_id=user_id,
                snapshot_id=snapshot_record.id,
                entity_type="person",
                name=person["name"],
                role_or_context=person.get("role_or_context") or person.get("email"),
                source_file=person.get("source_file"),
                source_reference=person.get("source_reference"),
                confidence_score=snapshot_data.get("confidence_assessment", {}).get("overall_clarity"),
                confidence_reason=snapshot_data.get("confidence_assessment", {}).get("explanation"),
            )
        )

    for org in snapshot_data.get("organizations", []):
        db.add(
            ExtractedEntity(
                workspace_id=workspace.id,
                user_id=user_id,
                snapshot_id=snapshot_record.id,
                entity_type="organization",
                name=str(org),
            )
        )

    update_shared_state({"context_snapshot": snapshot_data}, "planning")

    # --------------------------------------------------
    # STAGE 3: PLANNER AGENT
    # --------------------------------------------------
    planner_start = utcnow()
    planner_log = AgentLog(
        workspace_id=workspace.id,
        user_id=user_id,
        agent_name="PLANNER",
        status="Processing",
        operation="Creating execution plan, prioritizing tasks, classifying risks, and detecting conflicts.",
        started_at=planner_start,
    )
    db.add(planner_log)
    db.commit()

    planner = PlannerAgent(llm_client)
    try:
        planner_output = await planner.run(snapshot_data, file_metadata_summary)
    except (AIExecutionError, Exception) as exc:
        planner_log.status = "Failed"
        planner_log.error_details = str(exc)
        planner_log.completed_at = utcnow()
        workspace.status = "failed"
        workspace.error_message = f"Planner Agent failed: {exc}"
        db.commit()
        raise HTTPException(status_code=502, detail=workspace.error_message) from exc

    planner_log.status = "Completed"
    planner_log.completed_at = utcnow()
    planner_log.details = {
        "plan_steps": len(planner_output.get("execution_plan", [])),
        "planned_tasks": len(planner_output.get("tasks", [])),
        "conflicts_detected": len(planner_output.get("conflicts", [])),
    }

    update_shared_state(
        {
            "execution_plan": planner_output.get("execution_plan", []),
            "tasks": planner_output.get("tasks", []),
            "conflicts": planner_output.get("conflicts", []),
        },
        "executing",
    )

    # --------------------------------------------------
    # STAGE 4: EXECUTOR AGENT
    # --------------------------------------------------
    executor = ExecutorAgent()
    exec_summary = executor.run(
        db=db,
        workspace=workspace,
        user_id=user_id,
        planner_output=planner_output,
        files=files,
        analysis_run_id=analysis_run_id,
    )

    final_status = "awaiting_review" if exec_summary["has_pending_approvals"] else "completed"
    update_shared_state(
        {
            "execution_results": exec_summary["execution_results"],
            "processing_errors": processing_errors,
        },
        final_status,
    )

    return {
        "workspace_id": str(workspace.id),
        "status": final_status,
        "snapshot": snapshot_data,
        "planner_output": planner_output,
        "execution_summary": exec_summary,
        "processing_errors": processing_errors,
    }
