import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, CheckSquare, Edit3, X } from 'lucide-react';
import { api } from '@/services/api';
import type { ApprovalItem } from '@/types/api';
import { Badge, riskTone, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner } from '@/components/ui/Feedback';

export function ApprovalsPage() {
  const queryClient = useQueryClient();

  const [editingApproval, setEditingApproval] = useState<ApprovalItem | null>(null);
  const [editRecipient, setEditRecipient] = useState('');
  const [editSubject, setEditSubject] = useState('');
  const [editBody, setEditBody] = useState('');
  const [editDate, setEditDate] = useState('');
  const [editTime, setEditTime] = useState('');
  const [decisionNotes, setDecisionNotes] = useState<Record<string, string>>({});

  const { data: approvals, isLoading, error, refetch } = useQuery({
    queryKey: ['approvals'],
    queryFn: () => api.listApprovals(),
  });

  const approveMutation = useMutation({
    mutationFn: ({
      id,
      notes,
      edited_payload,
    }: {
      id: string;
      notes?: string;
      edited_payload?: Record<string, unknown>;
    }) => api.approveAction(id, { notes, edited_payload }),
    onSuccess: () => {
      setEditingApproval(null);
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
      queryClient.invalidateQueries({ queryKey: ['email-drafts'] });
      queryClient.invalidateQueries({ queryKey: ['calendar-events'] });
      queryClient.invalidateQueries({ queryKey: ['execution-history'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: ({ id, notes }: { id: string; notes?: string }) =>
      api.rejectAction(id, { notes }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
      queryClient.invalidateQueries({ queryKey: ['email-drafts'] });
      queryClient.invalidateQueries({ queryKey: ['calendar-events'] });
      queryClient.invalidateQueries({ queryKey: ['execution-history'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  const openEditModal = (app: ApprovalItem) => {
    setEditingApproval(app);
    setEditRecipient(String(app.payload?.recipient || ''));
    setEditSubject(String(app.payload?.subject || ''));
    setEditBody(String(app.payload?.body || ''));
    setEditDate(String(app.payload?.event_date || ''));
    setEditTime(String(app.payload?.event_time || ''));
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Human Approval Center</h1>
        <p className="text-sm text-gray-500 mt-0.5">
          All external communications and calendar modifications require backend-verified approval before execution.
        </p>
      </div>

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}
      {approveMutation.error && <ErrorBanner message={(approveMutation.error as Error).message} />}
      {rejectMutation.error && <ErrorBanner message={(rejectMutation.error as Error).message} />}

      {isLoading ? (
        <Card className="p-8 text-center text-sm text-gray-500">Loading approvals...</Card>
      ) : !approvals || approvals.length === 0 ? (
        <EmptyState
          icon={CheckSquare}
          title="No approval requests"
          description="When the Executor Agent prepares an email or calendar action, it waits here for your explicit authorization."
        />
      ) : (
        <div className="space-y-4">
          {approvals.map((app) => (
            <Card key={app.id} className="p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <h2 className="text-sm font-semibold text-gray-900">{app.action_name}</h2>
                    <Badge tone={riskTone(app.risk_level)}>{app.risk_level} RISK</Badge>
                    <Badge tone={statusTone(app.status)}>{app.status}</Badge>
                  </div>
                  <p className="text-sm text-gray-600 mt-1">{app.action_description}</p>
                </div>
                <span className="text-xs font-mono text-gray-500 shrink-0">
                  Agent: {app.requesting_agent}
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs bg-gray-50 border border-gray-200 rounded-md p-3">
                <div>
                  <span className="text-gray-400 block">Reason</span>
                  <span className="text-gray-800">{app.reason}</span>
                </div>
                <div>
                  <span className="text-gray-400 block">Expected Outcome</span>
                  <span className="text-gray-800">{app.expected_outcome}</span>
                </div>
                <div>
                  <span className="text-gray-400 block">Related Files</span>
                  <span className="text-gray-800">
                    {app.related_files?.length ? app.related_files.join(', ') : 'None'}
                  </span>
                </div>
              </div>

              {app.status === 'pending' ? (
                <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 pt-2 border-t border-gray-200">
                  <input
                    type="text"
                    value={decisionNotes[app.id] || ''}
                    onChange={(e) => setDecisionNotes((p) => ({ ...p, [app.id]: e.target.value }))}
                    placeholder="Optional approval/rejection note..."
                    className="flex-1 px-3 py-1.5 text-xs border border-gray-300 rounded-md"
                  />
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => openEditModal(app)}
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                      Edit &amp; Approve
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      loading={rejectMutation.isPending}
                      onClick={() => rejectMutation.mutate({ id: app.id, notes: decisionNotes[app.id] })}
                    >
                      <X className="h-3.5 w-3.5" />
                      Reject
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={approveMutation.isPending}
                      onClick={() => approveMutation.mutate({ id: app.id, notes: decisionNotes[app.id] })}
                    >
                      <Check className="h-3.5 w-3.5" />
                      Approve
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-gray-500 pt-2 border-t border-gray-100 flex flex-wrap gap-x-4 gap-y-1">
                  <span>Previous status: {app.previous_status}</span>
                  <span>Final status: {app.status}</span>
                  {app.decided_at && <span>Decided: {new Date(app.decided_at).toLocaleString()}</span>}
                  {app.decision_notes && <span>Notes: {app.decision_notes}</span>}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}

      {editingApproval && (
        <div className="fixed inset-0 z-50 bg-gray-900/40 flex items-center justify-center p-4">
          <div className="bg-white border border-gray-200 rounded-lg max-w-lg w-full p-5 shadow-card space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-gray-900">Edit &amp; Approve Action</h3>
              <button onClick={() => setEditingApproval(null)} className="text-gray-400 hover:text-gray-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            {editingApproval.action_type === 'send_email' ? (
              <div className="space-y-3 text-sm">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Recipient</label>
                  <input
                    type="text"
                    value={editRecipient}
                    onChange={(e) => setEditRecipient(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Subject</label>
                  <input
                    type="text"
                    value={editSubject}
                    onChange={(e) => setEditSubject(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Body</label>
                  <textarea
                    rows={5}
                    value={editBody}
                    onChange={(e) => setEditBody(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
              </div>
            ) : (
              <div className="space-y-3 text-sm">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Event Date (YYYY-MM-DD)</label>
                  <input
                    type="text"
                    value={editDate}
                    onChange={(e) => setEditDate(e.target.value)}
                    className="w-full px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Event Time (HH:MM)</label>
                  <input
                    type="text"
                    value={editTime}
                    onChange={(e) => setEditTime(e.target.value)}
                    placeholder="e.g., 14:00"
                    className="w-full px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setEditingApproval(null)}>Cancel</Button>
              <Button
                variant="secondary"
                loading={approveMutation.isPending}
                onClick={() => {
                  const edited_payload =
                    editingApproval.action_type === 'send_email'
                      ? { recipient: editRecipient, subject: editSubject, body: editBody }
                      : { event_date: editDate, event_time: editTime };
                  approveMutation.mutate({
                    id: editingApproval.id,
                    notes: decisionNotes[editingApproval.id],
                    edited_payload,
                  });
                }}
              >
                Save Edits &amp; Approve
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
