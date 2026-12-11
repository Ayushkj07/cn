import { supabase } from '@/services/supabase';
import type {
  AgentLogItem,
  ApprovalItem,
  CalendarEventItem,
  ConflictItem,
  DashboardSummary,
  EmailDraftItem,
  ExecutionItem,
  IntegrationStatus,
  SessionStatus,
  SystemStatus,
  TaskItem,
  TaskPriority,
  TaskStatus,
  UploadedFileItem,
  Workspace,
} from '@/types/api';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || '';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function getAuthHeaders(): Promise<Record<string, string>> {
  if (!supabase) return {};
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) return {};
  return { Authorization: `Bearer ${token}` };
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const authHeaders = await getAuthHeaders();
  const isFormData = init.body instanceof FormData;
  const headers: Record<string, string> = {
    ...authHeaders,
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...(init.headers as Record<string, string> | undefined),
  };

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const json = await res.json();
      detail = json.detail || json.message || detail;
    } catch {
      const text = await res.text();
      if (text) detail = text;
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  getSystemStatus: () => request<SystemStatus>('/api/system/status'),
  getDashboardSummary: () => request<DashboardSummary>('/api/dashboard/summary'),

  // Workspaces & Sessions
  listWorkspaces: () => request<Workspace[]>('/api/workspaces'),
  getWorkspace: (id: string) => request<Workspace>(`/api/workspaces/${id}`),
  createWorkspace: (payload: { name: string; description?: string }) =>
    request<Workspace>('/api/workspaces', { method: 'POST', body: JSON.stringify(payload) }),
  deleteWorkspace: (id: string) => request<void>(`/api/workspaces/${id}`, { method: 'DELETE' }),
  getSessionStatus: (id: string) => request<SessionStatus>(`/api/sessions/${id}/status`),
  analyzeSession: (id: string, background = false) =>
    request<Record<string, unknown>>(`/api/sessions/${id}/analyze?background=${background}`, {
      method: 'POST',
    }),

  // Files
  listFiles: (workspaceId?: string) =>
    request<UploadedFileItem[]>(workspaceId ? `/api/files?workspace_id=${workspaceId}` : '/api/files'),
  uploadFiles: (workspaceId: string, files: File[]) => {
    const formData = new FormData();
    formData.append('workspace_id', workspaceId);
    files.forEach((f) => formData.append('files', f));
    return request<UploadedFileItem[]>('/api/files/upload', { method: 'POST', body: formData });
  },
  deleteFile: (fileId: string) => request<void>(`/api/files/${fileId}`, { method: 'DELETE' }),

  // Tasks
  listTasks: (params?: { workspace_id?: string; status_filter?: string; priority?: string; search?: string }) => {
    const q = new URLSearchParams();
    if (params?.workspace_id) q.set('workspace_id', params.workspace_id);
    if (params?.status_filter) q.set('status_filter', params.status_filter);
    if (params?.priority) q.set('priority', params.priority);
    if (params?.search) q.set('search', params.search);
    const qs = q.toString();
    return request<TaskItem[]>(qs ? `/api/tasks?${qs}` : '/api/tasks');
  },
  createTask: (payload: {
    workspace_id: string;
    title: string;
    description?: string;
    owner?: string;
    deadline?: string;
    priority?: TaskPriority;
    status?: TaskStatus;
  }) => request<TaskItem>('/api/tasks', { method: 'POST', body: JSON.stringify(payload) }),
  updateTask: (taskId: string, payload: Partial<TaskItem>) =>
    request<TaskItem>(`/api/tasks/${taskId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteTask: (taskId: string) => request<void>(`/api/tasks/${taskId}`, { method: 'DELETE' }),

  // Conflicts
  listConflicts: (workspaceId?: string) =>
    request<ConflictItem[]>(workspaceId ? `/api/conflicts?workspace_id=${workspaceId}` : '/api/conflicts'),
  resolveConflict: (
    conflictId: string,
    payload: { resolution_choice: 'first' | 'second' | 'custom' | 'keep_unresolved'; custom_value?: string; notes?: string }
  ) => request<ConflictItem>(`/api/conflicts/${conflictId}/resolve`, { method: 'POST', body: JSON.stringify(payload) }),

  // Approvals
  listApprovals: (workspaceId?: string) =>
    request<ApprovalItem[]>(workspaceId ? `/api/approvals?workspace_id=${workspaceId}` : '/api/approvals'),
  approveAction: (approvalId: string, payload?: { notes?: string; edited_payload?: Record<string, unknown> }) =>
    request<ApprovalItem>(`/api/approvals/${approvalId}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),
  rejectAction: (approvalId: string, payload?: { notes?: string }) =>
    request<ApprovalItem>(`/api/approvals/${approvalId}/reject`, {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),

  // Email Drafts
  listEmailDrafts: (workspaceId?: string) =>
    request<EmailDraftItem[]>(workspaceId ? `/api/email/drafts?workspace_id=${workspaceId}` : '/api/email/drafts'),
  createEmailDraft: (payload: {
    workspace_id: string;
    recipient: string;
    subject: string;
    body: string;
    related_deadline?: string;
  }) => request<EmailDraftItem>('/api/email/draft', { method: 'POST', body: JSON.stringify(payload) }),
  updateEmailDraft: (draftId: string, payload: { recipient?: string; subject?: string; body?: string }) =>
    request<EmailDraftItem>(`/api/email/${draftId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  sendEmailDraft: (draftId: string) =>
    request<EmailDraftItem>(`/api/email/${draftId}/send`, { method: 'POST' }),

  // Calendar
  listCalendarEvents: (workspaceId?: string) =>
    request<CalendarEventItem[]>(
      workspaceId ? `/api/calendar/events?workspace_id=${workspaceId}` : '/api/calendar/events'
    ),
  listUserCalendars: () =>
    request<Array<{ id: string; summary: string; primary: boolean; timeZone: string }>>('/api/calendar/calendars'),
  previewCalendarEvent: (payload: {
    workspace_id: string;
    title: string;
    description?: string;
    event_date: string;
    event_time?: string;
    timezone?: string;
    duration_minutes?: number;
    calendar_id?: string;
  }) => request<CalendarEventItem>('/api/calendar/preview', { method: 'POST', body: JSON.stringify(payload) }),
  updateCalendarEvent: (
    eventId: string,
    payload: {
      title?: string;
      description?: string;
      event_date?: string;
      event_time?: string;
      timezone?: string;
      duration_minutes?: number;
      calendar_id?: string;
    }
  ) => request<CalendarEventItem>(`/api/calendar/${eventId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  createCalendarEvent: (eventId: string) =>
    request<CalendarEventItem>(`/api/calendar/${eventId}/create`, { method: 'POST' }),

  // Agents & History
  listAgentActivity: (workspaceId?: string) =>
    request<AgentLogItem[]>(workspaceId ? `/api/agents/activity?workspace_id=${workspaceId}` : '/api/agents/activity'),
  listExecutionHistory: (workspaceId?: string) =>
    request<ExecutionItem[]>(workspaceId ? `/api/history?workspace_id=${workspaceId}` : '/api/history'),
  retryExecution: (executionId: string) =>
    request<ExecutionItem>(`/api/history/${executionId}/retry`, { method: 'POST' }),

  // Integrations & Profile
  listIntegrations: () => request<IntegrationStatus[]>('/api/integrations'),
  connectGoogle: (provider: 'gmail' | 'google_calendar' | 'google_all') =>
    request<{ authorization_url: string; provider: string }>('/api/integrations/google/connect', {
      method: 'POST',
      body: JSON.stringify({ provider }),
    }),
  disconnectIntegration: (provider: 'gmail' | 'google_calendar') =>
    request<{ provider: string; status: string }>(`/api/integrations/${provider}/disconnect`, {
      method: 'POST',
    }),
  getProfile: () => request<{ id: string; email: string; full_name: string | null; default_timezone: string }>('/api/profile'),
  updateProfile: (payload: { full_name?: string; default_timezone?: string }) =>
    request<{ id: string; email: string; full_name: string | null; default_timezone: string }>('/api/profile', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
};
