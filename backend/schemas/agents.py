from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ConfidenceBreakdown(BaseModel):
    task_identification: float = Field(..., ge=0.0, le=1.0)
    owner_identification: float = Field(..., ge=0.0, le=1.0)
    deadline_extraction: float = Field(..., ge=0.0, le=1.0)
    source_clarity: float = Field(..., ge=0.0, le=1.0)
    explanation: str


class ObservedPerson(BaseModel):
    name: str
    role_or_context: Optional[str] = None
    email: Optional[str] = None
    source_file: str
    source_reference: str


class ObservedTask(BaseModel):
    title: str
    description: str
    owner: str = "Not specified"
    deadline: str = "Not specified"
    urgency: Literal["Critical", "High", "Medium", "Low"] = "Medium"
    source_file: str
    source_reference: str
    evidence_quote: str


class ObservedDeadline(BaseModel):
    label: str
    date_text: str
    time_text: Optional[str] = None
    related_person: Optional[str] = None
    source_file: str
    source_reference: str


class SourceReference(BaseModel):
    source_file: str
    document_type: str
    location: str
    excerpt: str


class ContextSnapshotSchema(BaseModel):
    session_id: str
    document_type: str
    goal: str
    summary: str
    people: List[ObservedPerson] = Field(default_factory=list)
    organizations: List[str] = Field(default_factory=list)
    tasks: List[ObservedTask] = Field(default_factory=list)
    deadlines: List[ObservedDeadline] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)
    source_references: List[SourceReference] = Field(default_factory=list)
    confidence_assessment: Dict[str, Any] = Field(default_factory=dict)


class PlannedStep(BaseModel):
    step_number: int = Field(..., ge=1, le=10)
    action_name: str
    action_type: Literal[
        "summarize_documents",
        "structure_tasks",
        "detect_conflicts",
        "prepare_report",
        "draft_email",
        "send_email",
        "suggest_calendar_event",
        "create_calendar_event",
    ]
    description: str
    reason: str
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    requires_approval: bool
    dependencies: List[int] = Field(default_factory=list)
    parameters: Dict[str, Any] = Field(default_factory=dict)


class PlannedTask(BaseModel):
    title: str
    description: str
    owner: str = "Not specified"
    deadline: str = "Not specified"
    priority: Literal["Critical", "High", "Medium", "Low"] = "Medium"
    risk_level: Literal["LOW", "MEDIUM", "HIGH"] = "LOW"
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    confidence_breakdown: ConfidenceBreakdown
    source_file: str
    source_reference: str
    requires_approval: bool = False


class DetectedConflict(BaseModel):
    conflict_type: Literal[
        "deadline_mismatch",
        "duplicate_task",
        "missing_owner",
        "missing_deadline",
        "contradictory_instruction",
        "calendar_conflict",
        "inconsistent_information",
    ]
    title: str
    description: str
    option_a_label: Optional[str] = None
    option_a_value: Optional[str] = None
    option_a_source: Optional[str] = None
    option_b_label: Optional[str] = None
    option_b_value: Optional[str] = None
    option_b_source: Optional[str] = None


class PlannedEmailDraft(BaseModel):
    related_task_title: Optional[str] = None
    recipient: str = "Not specified"
    recipient_evidence: Optional[str] = None
    subject: str
    body: str
    related_deadline: str = "Not specified"


class PlannedCalendarSuggestion(BaseModel):
    related_task_title: Optional[str] = None
    title: str
    description: Optional[str] = None
    event_date: str
    event_time: Optional[str] = None
    duration_minutes: int = 30
    source_reference: Optional[str] = None


class PlannerOutputSchema(BaseModel):
    execution_plan: List[PlannedStep] = Field(..., min_length=3, max_length=7)
    tasks: List[PlannedTask] = Field(default_factory=list)
    conflicts: List[DetectedConflict] = Field(default_factory=list)
    email_drafts: List[PlannedEmailDraft] = Field(default_factory=list)
    calendar_suggestions: List[PlannedCalendarSuggestion] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)
