from typing import List, Optional
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.core.security import (
    AuthenticatedUser,
    compute_sha256,
    get_current_user,
    limiter,
    validate_file_magic_and_type,
)
from backend.database.models import (
    ActionPlan,
    AgentLog,
    Approval,
    CalendarEvent,
    Conflict,
    ContextSnapshot,
    EmailDraft,
    Execution,
    ExtractedEntity,
    Task,
    UploadedFile,
    Workspace,
)
from backend.database.session import get_db, get_session_factory
from backend.processors.dispatcher import process_file_bytes
from backend.schemas.models import (
    SessionStatusResponse,
    UploadedFileResponse,
    WorkspaceCreate,
    WorkspaceResponse,
)
from backend.services.execution_service import run_workspace_analysis_pipeline
from backend.services.storage_service import StorageService

router = APIRouter(tags=["Workspaces & Files"])


def _workspace_to_response(db: Session, ws: Workspace) -> WorkspaceResponse:
    file_count = db.query(func.count(UploadedFile.id)).filter(UploadedFile.workspace_id == ws.id).scalar() or 0
    task_count = db.query(func.count(Task.id)).filter(Task.workspace_id == ws.id).scalar() or 0
    conflict_count = (
        db.query(func.count(Conflict.id))
        .filter(Conflict.workspace_id == ws.id, Conflict.status == "unresolved")
        .scalar()
        or 0
    )
    pending_approval_count = (
        db.query(func.count(Approval.id))
        .filter(Approval.workspace_id == ws.id, Approval.status == "pending")
        .scalar()
        or 0
    )
    return WorkspaceResponse(
        id=ws.id,
        user_id=ws.user_id,
        name=ws.name,
        description=ws.description,
        status=ws.status,
        shared_state=ws.shared_state or {},
        error_message=ws.error_message,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
        file_count=file_count,
        task_count=task_count,
        conflict_count=conflict_count,
        pending_approval_count=pending_approval_count,
    )


@router.post("/api/workspaces", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def create_workspace(
    request: Request,
    payload: WorkspaceCreate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    ws = Workspace(
        user_id=current_user.user_id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        status="created",
        shared_state={
            "files": [],
            "context_snapshot": {},
            "execution_plan": [],
            "tasks": [],
            "conflicts": [],
            "approvals": [],
            "execution_results": [],
            "session_status": "created",
        },
    )
    db.add(ws)
    db.commit()
    db.refresh(ws)
    return _workspace_to_response(db, ws)


@router.get("/api/workspaces", response_model=List[WorkspaceResponse])
def list_workspaces(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    items = (
        db.query(Workspace)
        .filter(Workspace.user_id == current_user.user_id)
        .order_by(Workspace.created_at.desc())
        .all()
    )
    return [_workspace_to_response(db, ws) for ws in items]


@router.get("/api/workspaces/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(
    workspace_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.user_id == current_user.user_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return _workspace_to_response(db, ws)


@router.delete("/api/workspaces/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    workspace_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.user_id == current_user.user_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    db.delete(ws)
    db.commit()


@router.post("/api/files/upload", response_model=List[UploadedFileResponse], status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
async def upload_files(
    request: Request,
    workspace_id: uuid.UUID = Form(...),
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.user_id == current_user.user_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    existing_count = db.query(UploadedFile).filter(UploadedFile.workspace_id == ws.id).count()
    if existing_count + len(files) > settings.MAX_FILES_PER_WORKSPACE:
        raise HTTPException(
            status_code=400,
            detail=f"Upload limit exceeded: maximum {settings.MAX_FILES_PER_WORKSPACE} files per workspace.",
        )

    storage = StorageService(settings)
    uploaded_records: List[UploadedFile] = []

    for upload in files:
        raw_bytes = await upload.read()
        filename = upload.filename or "untitled"
        ext, canonical_mime = validate_file_magic_and_type(
            filename=filename,
            declared_mime=upload.content_type or "",
            content=raw_bytes,
            max_size_bytes=settings.max_file_size_bytes,
        )
        checksum = compute_sha256(raw_bytes)
        storage_path = storage.build_storage_path(current_user.user_id, ws.id, filename)
        await storage.upload_file(storage_path, raw_bytes, canonical_mime)

        # Immediately extract structural preview metadata so user sees real extraction status
        processed = process_file_bytes(filename, ext, canonical_mime, raw_bytes)

        record = UploadedFile(
            workspace_id=ws.id,
            user_id=current_user.user_id,
            filename=filename,
            file_ext=ext,
            mime_type=canonical_mime,
            file_size_bytes=len(raw_bytes),
            storage_path=storage_path,
            checksum_sha256=checksum,
            upload_status="failed" if processed.error else "uploaded",
            extracted_text=processed.extracted_text if not processed.error else None,
            extracted_metadata=processed.metadata,
            extraction_error=processed.error,
        )
        db.add(record)
        db.flush()
        uploaded_records.append(record)

    ws.status = "uploading"
    db.commit()
    for rec in uploaded_records:
        db.refresh(rec)
    return uploaded_records


@router.get("/api/files", response_model=List[UploadedFileResponse])
def list_files(
    workspace_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    query = db.query(UploadedFile).filter(UploadedFile.user_id == current_user.user_id)
    if workspace_id:
        query = query.filter(UploadedFile.workspace_id == workspace_id)
    return query.order_by(UploadedFile.created_at.desc()).all()


@router.get("/api/files/{file_id}", response_model=UploadedFileResponse)
def get_file(
    file_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    record = (
        db.query(UploadedFile)
        .filter(UploadedFile.id == file_id, UploadedFile.user_id == current_user.user_id)
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="Uploaded file not found.")
    return record


@router.delete("/api/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(
    file_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    record = (
        db.query(UploadedFile)
        .filter(UploadedFile.id == file_id, UploadedFile.user_id == current_user.user_id)
        .first()
    )
    if not record:
        raise HTTPException(status_code=404, detail="Uploaded file not found.")

    if settings.is_supabase_storage_configured:
        storage = StorageService(settings)
        await storage.delete_file(record.storage_path)

    db.delete(record)
    db.commit()


async def _background_analyze_task(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    settings: Settings,
) -> None:
    SessionLocal = get_session_factory(settings.effective_database_url)
    db = SessionLocal()
    try:
        ws = db.query(Workspace).filter(Workspace.id == workspace_id, Workspace.user_id == user_id).first()
        if not ws:
            return
        await run_workspace_analysis_pipeline(db=db, workspace=ws, user_id=user_id, settings=settings)
    except Exception:
        # Errors are already persisted on Workspace and AgentLog inside run_workspace_analysis_pipeline
        pass
    finally:
        db.close()


@router.post("/api/sessions/{session_id}/analyze")
@limiter.limit("10/minute")
async def analyze_session(
    request: Request,
    session_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    background: bool = False,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == session_id, Workspace.user_id == current_user.user_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace session not found.")

    if background:
        ws.status = "processing_files"
        ws.error_message = None
        db.commit()
        background_tasks.add_task(_background_analyze_task, ws.id, current_user.user_id, settings)
        return {"workspace_id": str(ws.id), "status": "processing_files", "queued": True}

    return await run_workspace_analysis_pipeline(
        db=db,
        workspace=ws,
        user_id=current_user.user_id,
        settings=settings,
    )


@router.get("/api/sessions/{session_id}/status", response_model=SessionStatusResponse)
def get_session_status(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == session_id, Workspace.user_id == current_user.user_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace session not found.")

    files = (
        db.query(UploadedFile)
        .filter(UploadedFile.workspace_id == ws.id, UploadedFile.user_id == current_user.user_id)
        .order_by(UploadedFile.created_at.asc())
        .all()
    )
    latest_snapshot = (
        db.query(ContextSnapshot)
        .filter(ContextSnapshot.workspace_id == ws.id, ContextSnapshot.user_id == current_user.user_id)
        .order_by(ContextSnapshot.created_at.desc())
        .first()
    )
    entities = (
        db.query(ExtractedEntity)
        .filter(ExtractedEntity.workspace_id == ws.id, ExtractedEntity.user_id == current_user.user_id)
        .order_by(ExtractedEntity.created_at.asc())
        .all()
    )
    plans = (
        db.query(ActionPlan)
        .filter(ActionPlan.workspace_id == ws.id, ActionPlan.user_id == current_user.user_id)
        .order_by(ActionPlan.step_number.asc())
        .all()
    )
    tasks = (
        db.query(Task)
        .filter(Task.workspace_id == ws.id, Task.user_id == current_user.user_id)
        .order_by(Task.created_at.desc())
        .all()
    )
    conflicts = (
        db.query(Conflict)
        .filter(Conflict.workspace_id == ws.id, Conflict.user_id == current_user.user_id)
        .order_by(Conflict.created_at.desc())
        .all()
    )
    approvals = (
        db.query(Approval)
        .filter(Approval.workspace_id == ws.id, Approval.user_id == current_user.user_id)
        .order_by(Approval.created_at.desc())
        .all()
    )
    executions = (
        db.query(Execution)
        .filter(Execution.workspace_id == ws.id, Execution.user_id == current_user.user_id)
        .order_by(Execution.executed_at.desc())
        .all()
    )
    agent_logs = (
        db.query(AgentLog)
        .filter(AgentLog.workspace_id == ws.id, AgentLog.user_id == current_user.user_id)
        .order_by(AgentLog.created_at.desc())
        .all()
    )
    email_drafts = (
        db.query(EmailDraft)
        .filter(EmailDraft.workspace_id == ws.id, EmailDraft.user_id == current_user.user_id)
        .order_by(EmailDraft.created_at.desc())
        .all()
    )
    calendar_events = (
        db.query(CalendarEvent)
        .filter(CalendarEvent.workspace_id == ws.id, CalendarEvent.user_id == current_user.user_id)
        .order_by(CalendarEvent.created_at.desc())
        .all()
    )

    return SessionStatusResponse(
        workspace=_workspace_to_response(db, ws),
        files=files,
        context_snapshot=latest_snapshot.snapshot_json if latest_snapshot else None,
        entities=[
            {
                "id": str(e.id),
                "entity_type": e.entity_type,
                "name": e.name,
                "role_or_context": e.role_or_context,
                "source_file": e.source_file,
                "source_reference": e.source_reference,
                "confidence_score": e.confidence_score,
                "confidence_reason": e.confidence_reason,
            }
            for e in entities
        ],
        execution_plan=[
            {
                "id": str(p.id),
                "step_number": p.step_number,
                "action_name": p.action_name,
                "action_type": p.action_type,
                "description": p.description,
                "reason": p.reason,
                "risk_level": p.risk_level,
                "requires_approval": p.requires_approval,
                "dependencies": p.dependencies,
                "status": p.status,
            }
            for p in plans
        ],
        tasks=tasks,
        conflicts=conflicts,
        approvals=approvals,
        executions=executions,
        agent_logs=agent_logs,
        email_drafts=email_drafts,
        calendar_events=calendar_events,
    )
