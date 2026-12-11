from datetime import datetime, timezone
from typing import List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.database.models import Conflict
from backend.schemas.models import ConflictResolveRequest


def list_conflicts(
    db: Session,
    user_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
) -> List[Conflict]:
    query = db.query(Conflict).filter(Conflict.user_id == user_id)
    if workspace_id:
        query = query.filter(Conflict.workspace_id == workspace_id)
    if status_filter:
        query = query.filter(Conflict.status == status_filter)
    return query.order_by(Conflict.created_at.desc()).all()


def resolve_conflict(
    db: Session,
    user_id: uuid.UUID,
    conflict_id: uuid.UUID,
    payload: ConflictResolveRequest,
) -> Conflict:
    conflict = (
        db.query(Conflict)
        .filter(Conflict.id == conflict_id, Conflict.user_id == user_id)
        .first()
    )
    if not conflict:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found.")

    previous_status = conflict.status
    now = datetime.now(timezone.utc)

    if payload.resolution_choice == "first":
        if not conflict.option_a_value:
            raise HTTPException(status_code=400, detail="First option has no value to accept.")
        conflict.status = "resolved_first"
        conflict.resolved_value = conflict.option_a_value
    elif payload.resolution_choice == "second":
        if not conflict.option_b_value:
            raise HTTPException(status_code=400, detail="Second option has no value to accept.")
        conflict.status = "resolved_second"
        conflict.resolved_value = conflict.option_b_value
    elif payload.resolution_choice == "custom":
        if not payload.custom_value or not payload.custom_value.strip():
            raise HTTPException(status_code=400, detail="A custom value must be provided.")
        conflict.status = "resolved_custom"
        conflict.resolved_value = payload.custom_value.strip()
    elif payload.resolution_choice == "keep_unresolved":
        conflict.status = "kept_unresolved"
        conflict.resolved_value = None

    conflict.resolution_notes = payload.notes
    conflict.resolved_by = user_id
    conflict.resolved_at = now

    history = list(conflict.resolution_history or [])
    history.append(
        {
            "timestamp": now.isoformat(),
            "user_id": str(user_id),
            "previous_status": previous_status,
            "new_status": conflict.status,
            "choice": payload.resolution_choice,
            "resolved_value": conflict.resolved_value,
            "notes": payload.notes,
        }
    )
    conflict.resolution_history = history

    db.commit()
    db.refresh(conflict)
    return conflict
