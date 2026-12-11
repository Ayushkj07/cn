import uuid
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.database.models import Task, Workspace
from backend.schemas.models import TaskCreate, TaskUpdate


def list_tasks(
    db: Session,
    user_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
    priority_filter: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Task]:
    query = db.query(Task).filter(Task.user_id == user_id)
    if workspace_id:
        query = query.filter(Task.workspace_id == workspace_id)
    if status_filter:
        query = query.filter(Task.status == status_filter)
    if priority_filter:
        query = query.filter(Task.priority == priority_filter)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            (Task.title.ilike(pattern))
            | (Task.description.ilike(pattern))
            | (Task.owner.ilike(pattern))
        )
    return query.order_by(Task.created_at.desc()).all()


def create_task(db: Session, user_id: uuid.UUID, payload: TaskCreate) -> Task:
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == payload.workspace_id, Workspace.user_id == user_id)
        .first()
    )
    if not workspace:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    task = Task(
        workspace_id=payload.workspace_id,
        user_id=user_id,
        title=payload.title,
        description=payload.description,
        owner=payload.owner or "Not specified",
        deadline=payload.deadline or "Not specified",
        priority=payload.priority,
        status=payload.status,
        risk_level=payload.risk_level,
        source_file=payload.source_file or "Manual entry",
        source_reference=payload.source_reference or "User created",
        requires_approval=(payload.risk_level == "HIGH"),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def update_task(db: Session, user_id: uuid.UUID, task_id: uuid.UUID, payload: TaskUpdate) -> Task:
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == user_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if field in ("owner", "deadline") and (value is None or not str(value).strip()):
            value = "Not specified"
        setattr(task, field, value)

    if "risk_level" in update_data:
        task.requires_approval = task.risk_level == "HIGH"

    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, user_id: uuid.UUID, task_id: uuid.UUID) -> None:
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == user_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    db.delete(task)
    db.commit()
