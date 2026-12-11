from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.core.security import AuthenticatedUser, get_current_user
from backend.database.session import get_db
from backend.schemas.models import (
    ConflictResolveRequest,
    ConflictResponse,
    TaskCreate,
    TaskResponse,
    TaskUpdate,
)
from backend.services import conflict_service, task_service

router = APIRouter(tags=["Tasks & Conflicts"])


@router.get("/api/tasks", response_model=List[TaskResponse])
def get_tasks(
    workspace_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
    priority: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return task_service.list_tasks(
        db=db,
        user_id=current_user.user_id,
        workspace_id=workspace_id,
        status_filter=status_filter,
        priority_filter=priority,
        search=search,
    )


@router.post("/api/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return task_service.create_task(db=db, user_id=current_user.user_id, payload=payload)


@router.patch("/api/tasks/{task_id}", response_model=TaskResponse)
def patch_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return task_service.update_task(db=db, user_id=current_user.user_id, task_id=task_id, payload=payload)


@router.delete("/api/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_task(
    task_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    task_service.delete_task(db=db, user_id=current_user.user_id, task_id=task_id)


@router.get("/api/conflicts", response_model=List[ConflictResponse])
def get_conflicts(
    workspace_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return conflict_service.list_conflicts(
        db=db,
        user_id=current_user.user_id,
        workspace_id=workspace_id,
        status_filter=status_filter,
    )


@router.post("/api/conflicts/{conflict_id}/resolve", response_model=ConflictResponse)
def resolve_conflict_endpoint(
    conflict_id: uuid.UUID,
    payload: ConflictResolveRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return conflict_service.resolve_conflict(
        db=db,
        user_id=current_user.user_id,
        conflict_id=conflict_id,
        payload=payload,
    )
