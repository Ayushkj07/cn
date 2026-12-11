import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class SystemStatusResponse(BaseModel):
    app_env: str
    database_configured: bool
    supabase_auth_configured: bool
    supabase_storage_configured: bool
    ai_configured: bool
    ai_provider: str
    ai_model: str
    google_oauth_configured: bool
    missing_configurations: List[str]


class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)


class WorkspaceResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    description: Optional[str]
    status: str
    shared_state: Dict[str, Any]
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime
    file_count: int = 0
    task_count: int = 0
    conflict_count: int = 0
    pending_approval_count: int = 0

    model_config = {"from_attributes": True}


class UploadedFileResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    filename: str
    file_ext: str
    mime_type: str
    file_size_bytes: int
    storage_path: str
    checksum_sha256: Optional[str]
    upload_status: str
    extracted_text: Optional[str]
    extracted_metadata: Dict[str, Any]
    extraction_error: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskCreate(BaseModel):
    workspace_id: uuid.UUID
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    owner: str = Field(default="Not specified", max_length=255)
    deadline: str = Field(default="Not specified", max_length=255)
    priority: Literal["Critical", "High", "Medium", "Low"] = "Medium"
    status: Literal["DETECTED", "EXECUTING", "READY FOR REVIEW", "DONE"] = "DETECTED"
    risk_level: Literal["LOW", "MEDIUM", "HIGH"] = "LOW"
    source_file: Optional[str] = None
    source_reference: Optional[str] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=500)
    description: Optional[str] = None
    owner: Optional[str] = Field(default=None, max_length=255)
    deadline: Optional[str] = Field(default=None, max_length=255)
    priority: Optional[Literal["Critical", "High", "Medium", "Low"]] = None
    status: Optional[Literal["DETECTED", "EXECUTING", "READY FOR REVIEW", "DONE"]] = None
    risk_level: Optional[Literal["LOW", "MEDIUM", "HIGH"]] = None


class TaskResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    description: Optional[str]
    owner: str
    deadline: str
    priority: str
    status: str
    risk_level: str
    confidence_score: Optional[float]
    confidence_breakdown: Dict[str, Any]
    source_file: Optional[str]
    source_reference: Optional[str]
    requires_approval: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ConflictResolveRequest(BaseModel):
    resolution_choice: Literal["first", "second", "custom", "keep_unresolved"]
    custom_value: Optional[str] = None
    notes: Optional[str] = None


class ConflictResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    conflict_type: str
    title: str
    description: str
    option_a_label: Optional[str]
    option_a_value: Optional[str]
    option_a_source: Optional[str]
    option_b_label: Optional[str]
    option_b_value: Optional[str]
    option_b_source: Optional[str]
    status: str
    resolved_value: Optional[str]
    resolution_notes: Optional[str]
    resolved_at: Optional[datetime]
    resolution_history: List[Dict[str, Any]]
    created_at: datetime

    model_config = {"from_attributes": True}


class ApprovalDecisionRequest(BaseModel):
    notes: Optional[str] = None
    edited_payload: Optional[Dict[str, Any]] = None


class ApprovalResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    action_plan_id: Optional[uuid.UUID]
    action_name: str
    action_type: str
    action_description: str
    requesting_agent: str
    reason: str
    risk_level: str
    related_files: List[Any]
    expected_outcome: str
    payload: Dict[str, Any]
    previous_status: str
    status: str
    decision_notes: Optional[str]
    decided_by: Optional[uuid.UUID]
    decided_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class EmailDraftCreate(BaseModel):
    workspace_id: uuid.UUID
    task_id: Optional[uuid.UUID] = None
    recipient: str = Field(default="Not specified", max_length=255)
    recipient_evidence: Optional[str] = None
    subject: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=1)
    related_deadline: Optional[str] = "Not specified"


class EmailDraftUpdate(BaseModel):
    recipient: Optional[str] = Field(default=None, max_length=255)
    subject: Optional[str] = Field(default=None, min_length=1, max_length=500)
    body: Optional[str] = Field(default=None, min_length=1)
    related_deadline: Optional[str] = None


class EmailDraftResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    task_id: Optional[uuid.UUID]
    approval_id: Optional[uuid.UUID]
    recipient: str
    recipient_evidence: Optional[str]
    subject: str
    body: str
    related_deadline: Optional[str]
    status: str
    gmail_message_id: Optional[str]
    send_error: Optional[str]
    sent_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CalendarPreviewRequest(BaseModel):
    workspace_id: uuid.UUID
    task_id: Optional[uuid.UUID] = None
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    event_date: str = Field(..., min_length=1, max_length=50)
    event_time: Optional[str] = Field(default=None, max_length=50)
    timezone: str = Field(default="UTC", max_length=64)
    duration_minutes: int = Field(default=30, ge=5, le=480)
    calendar_id: str = Field(default="primary", max_length=255)


class CalendarEventUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=500)
    description: Optional[str] = None
    event_date: Optional[str] = Field(default=None, max_length=50)
    event_time: Optional[str] = Field(default=None, max_length=50)
    timezone: Optional[str] = Field(default=None, max_length=64)
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=480)
    calendar_id: Optional[str] = Field(default=None, max_length=255)


class CalendarEventResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    task_id: Optional[uuid.UUID]
    approval_id: Optional[uuid.UUID]
    title: str
    description: Optional[str]
    event_date: str
    event_time: Optional[str]
    timezone: str
    duration_minutes: int
    calendar_id: str
    missing_time: bool
    dedupe_fingerprint: str
    status: str
    google_event_id: Optional[str]
    google_html_link: Optional[str]
    api_error: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExecutionResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    action_plan_id: Optional[uuid.UUID]
    approval_id: Optional[uuid.UUID]
    idempotency_key: str
    agent_name: str
    action_type: str
    status: str
    approval_status: str
    result: Dict[str, Any]
    error_details: Optional[str]
    retry_count: int
    is_retryable: bool
    executed_at: datetime

    model_config = {"from_attributes": True}


class AgentLogResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    agent_name: str
    status: str
    operation: str
    details: Dict[str, Any]
    error_details: Optional[str]
    started_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class IntegrationStatusResponse(BaseModel):
    provider: str
    status: str
    account_email: Optional[str]
    scopes: List[str]
    last_error: Optional[str]
    oauth_configured: bool
    updated_at: Optional[datetime] = None


class SessionStatusResponse(BaseModel):
    workspace: WorkspaceResponse
    files: List[UploadedFileResponse]
    context_snapshot: Optional[Dict[str, Any]]
    entities: List[Dict[str, Any]]
    execution_plan: List[Dict[str, Any]]
    tasks: List[TaskResponse]
    conflicts: List[ConflictResponse]
    approvals: List[ApprovalResponse]
    executions: List[ExecutionResponse]
    agent_logs: List[AgentLogResponse]
    email_drafts: List[EmailDraftResponse]
    calendar_events: List[CalendarEventResponse]
