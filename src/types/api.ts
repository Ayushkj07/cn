export interface SystemStatus {
  app_env: string;
  database_configured: boolean;
  supabase_auth_configured: boolean;
  supabase_storage_configured: boolean;
  ai_configured: boolean;
  ai_provider: string;
  ai_model: string;
  google_oauth_configured: boolean;
  missing_configurations: string[];
}

export interface DashboardSummary {
  workspaces_count: number;
  files_count: number;
  tasks_total: number;
  tasks_done: number;
  unresolved_conflicts: number;
  pending_approvals: number;
  executions_completed: number;
  executions_failed: number;
}

export interface Workspace {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  status: string;
  shared_state: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  file_count: number;
  task_count: number;
  conflict_count: number;
  pending_approval_count: number;
}

export interface UploadedFileItem {
  id: string;
  workspace_id: string;
  filename: string;
  file_ext: string;
  mime_type: string;
  file_size_bytes: number;
  storage_path: string;
  checksum_sha256: string | null;
  upload_status: string;
  extracted_text: string | null;
  extracted_metadata: Record<string, unknown>;
  extraction_error: string | null;
  created_at: string;
}

export interface ConfidenceBreakdown {
  task_identification?: number;
  owner_identification?: number;
  deadline_extraction?: number;
  source_clarity?: number;
  explanation?: string;
}

export type TaskPriority = 'Critical' | 'High' | 'Medium' | 'Low';
export type TaskStatus = 'DETECTED' | 'EXECUTING' | 'READY FOR REVIEW' | 'DONE';
export type RiskLevel = 'LOW' | 'MEDIUM' | 'HIGH';

export interface TaskItem {
  id: string;
  workspace_id: string;
  title: string;
  description: string | null;
  owner: string;
  deadline: string;
  priority: TaskPriority;
  status: TaskStatus;
  risk_level: RiskLevel;
  confidence_score: number | null;
  confidence_breakdown: ConfidenceBreakdown;
  source_file: string | null;
  source_reference: string | null;
  requires_approval: boolean;
  created_at: string;
  updated_at: string;
}

export interface ConflictItem {
  id: string;
  workspace_id: string;
  conflict_type: string;
  title: string;
  description: string;
  option_a_label: string | null;
  option_a_value: string | null;
  option_a_source: string | null;
  option_b_label: string | null;
  option_b_value: string | null;
  option_b_source: string | null;
  status: string;
  resolved_value: string | null;
  resolution_notes: string | null;
  resolved_at: string | null;
  resolution_history: Array<{
    timestamp: string;
    user_id: string;
    previous_status: string;
    new_status: string;
    choice: string;
    resolved_value: string | null;
    notes: string | null;
  }>;
  created_at: string;
}

export interface ApprovalItem {
  id: string;
  workspace_id: string;
  action_plan_id: string | null;
  action_name: string;
  action_type: string;
  action_description: string;
  requesting_agent: string;
  reason: string;
  risk_level: RiskLevel;
  related_files: string[];
  expected_outcome: string;
  payload: Record<string, unknown>;
  previous_status: string;
  status: string;
  decision_notes: string | null;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
}

export interface ExecutionItem {
  id: string;
  workspace_id: string;
  action_plan_id: string | null;
  approval_id: string | null;
  idempotency_key: string;
  agent_name: 'OBSERVER' | 'PLANNER' | 'EXECUTOR';
  action_type: string;
  status: 'Queued' | 'Running' | 'Completed' | 'Failed' | 'Awaiting Approval' | 'Rejected';
  approval_status: string;
  result: Record<string, unknown>;
  error_details: string | null;
  retry_count: number;
  is_retryable: boolean;
  executed_at: string;
}

export interface AgentLogItem {
  id: string;
  workspace_id: string;
  agent_name: 'OBSERVER' | 'PLANNER' | 'EXECUTOR';
  status: 'Idle' | 'Processing' | 'Completed' | 'Failed' | 'Awaiting Approval';
  operation: string;
  details: Record<string, unknown>;
  error_details: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface EmailDraftItem {
  id: string;
  workspace_id: string;
  task_id: string | null;
  approval_id: string | null;
  recipient: string;
  recipient_evidence: string | null;
  subject: string;
  body: string;
  related_deadline: string | null;
  status: string;
  gmail_message_id: string | null;
  send_error: string | null;
  sent_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CalendarEventItem {
  id: string;
  workspace_id: string;
  task_id: string | null;
  approval_id: string | null;
  title: string;
  description: string | null;
  event_date: string;
  event_time: string | null;
  timezone: string;
  duration_minutes: number;
  calendar_id: string;
  missing_time: boolean;
  dedupe_fingerprint: string;
  status: string;
  google_event_id: string | null;
  google_html_link: string | null;
  api_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface IntegrationStatus {
  provider: 'gmail' | 'google_calendar';
  status: 'connected' | 'disconnected' | 'error' | 'expired';
  account_email: string | null;
  scopes: string[];
  last_error: string | null;
  oauth_configured: boolean;
  updated_at?: string | null;
}

export interface SessionStatus {
  workspace: Workspace;
  files: UploadedFileItem[];
  context_snapshot: Record<string, unknown> | null;
  entities: Array<{
    id: string;
    entity_type: string;
    name: string;
    role_or_context: string | null;
    source_file: string | null;
    source_reference: string | null;
    confidence_score: number | null;
    confidence_reason: string | null;
  }>;
  execution_plan: Array<{
    id: string;
    step_number: number;
    action_name: string;
    action_type: string;
    description: string;
    reason: string;
    risk_level: RiskLevel;
    requires_approval: boolean;
    dependencies: number[];
    status: string;
  }>;
  tasks: TaskItem[];
  conflicts: ConflictItem[];
  approvals: ApprovalItem[];
  executions: ExecutionItem[];
  agent_logs: AgentLogItem[];
  email_drafts: EmailDraftItem[];
  calendar_events: CalendarEventItem[];
}
