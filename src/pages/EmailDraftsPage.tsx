import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Mail, Save, Send, X } from 'lucide-react';
import { api } from '@/services/api';
import type { EmailDraftItem } from '@/types/api';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner, SuccessBanner } from '@/components/ui/Feedback';

export function EmailDraftsPage() {
  const queryClient = useQueryClient();
  const [edits, setEdits] = useState<Record<string, { recipient: string; subject: string; body: string }>>({});
  const [sentMessage, setSentMessage] = useState<string | null>(null);

  const { data: drafts, isLoading, error, refetch } = useQuery({
    queryKey: ['email-drafts'],
    queryFn: () => api.listEmailDrafts(),
  });

  const { data: integrations } = useQuery({
    queryKey: ['integrations'],
    queryFn: api.listIntegrations,
  });

  const gmailIntegration = (integrations || []).find((i) => i.provider === 'gmail');
  const gmailConnected = gmailIntegration?.status === 'connected';

  const getEditable = (d: EmailDraftItem) =>
    edits[d.id] || { recipient: d.recipient, subject: d.subject, body: d.body };

  const saveMutation = useMutation({
    mutationFn: (d: EmailDraftItem) => api.updateEmailDraft(d.id, getEditable(d)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['email-drafts'] });
    },
  });

  const approveMutation = useMutation({
    mutationFn: (approvalId: string) => api.approveAction(approvalId, {}),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['email-drafts'] });
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: (approvalId: string) => api.rejectAction(approvalId, {}),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['email-drafts'] });
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });

  const sendMutation = useMutation({
    mutationFn: (draftId: string) => api.sendEmailDraft(draftId),
    onSuccess: (updated) => {
      setSentMessage(`Email sent to ${updated.recipient} (Gmail ID: ${updated.gmail_message_id || 'confirmed'}).`);
      queryClient.invalidateQueries({ queryKey: ['email-drafts'] });
      queryClient.invalidateQueries({ queryKey: ['execution-history'] });
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Email Draft Center</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Review, edit, approve, and send emails via Gmail API. Sending is blocked without explicit approval.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone={gmailConnected ? 'green' : 'amber'}>
            {gmailConnected ? `Gmail connected (${gmailIntegration?.account_email})` : 'Gmail not connected'}
          </Badge>
          {!gmailConnected && (
            <Link to="/integrations">
              <Button size="sm" variant="outline">Connect Gmail</Button>
            </Link>
          )}
        </div>
      </div>

      {!gmailConnected && (
        <div className="p-3.5 rounded-md bg-amber-50 border border-amber-200 text-xs text-amber-900">
          Gmail not connected. You can inspect, edit, and approve drafts now, but sending requires connecting your Gmail account in Integrations.
        </div>
      )}

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}
      {saveMutation.error && <ErrorBanner message={(saveMutation.error as Error).message} />}
      {approveMutation.error && <ErrorBanner message={(approveMutation.error as Error).message} />}
      {sendMutation.error && <ErrorBanner message={(sendMutation.error as Error).message} />}
      {sentMessage && <SuccessBanner message={sentMessage} />}

      {isLoading ? (
        <Card className="p-8 text-center text-sm text-gray-500">Loading email drafts...</Card>
      ) : !drafts || drafts.length === 0 ? (
        <EmptyState
          icon={Mail}
          title="No email drafts generated"
          description="When uploaded documents require external communication, the Executor Agent generates grounded email drafts here."
        />
      ) : (
        <div className="space-y-4">
          {drafts.map((d) => {
            const val = getEditable(d);
            const locked = d.status === 'sent';
            return (
              <Card key={d.id} className="p-5 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-semibold text-gray-900">{d.subject}</h2>
                    <Badge tone={statusTone(d.status)}>{d.status}</Badge>
                  </div>
                  <span className="text-xs text-gray-500">
                    Deadline: {d.related_deadline || 'Not specified'}
                  </span>
                </div>

                {d.recipient_evidence && (
                  <p className="text-xs text-gray-500">Recipient evidence: {d.recipient_evidence}</p>
                )}

                <div className="space-y-3 text-sm">
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Recipient</label>
                    <input
                      type="text"
                      disabled={locked}
                      value={val.recipient}
                      onChange={(e) =>
                        setEdits((p) => ({ ...p, [d.id]: { ...val, recipient: e.target.value } }))
                      }
                      className="w-full px-3 py-1.5 border border-gray-300 rounded-md disabled:bg-gray-50"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Subject</label>
                    <input
                      type="text"
                      disabled={locked}
                      value={val.subject}
                      onChange={(e) =>
                        setEdits((p) => ({ ...p, [d.id]: { ...val, subject: e.target.value } }))
                      }
                      className="w-full px-3 py-1.5 border border-gray-300 rounded-md disabled:bg-gray-50"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Body</label>
                    <textarea
                      rows={5}
                      disabled={locked}
                      value={val.body}
                      onChange={(e) =>
                        setEdits((p) => ({ ...p, [d.id]: { ...val, body: e.target.value } }))
                      }
                      className="w-full px-3 py-2 border border-gray-300 rounded-md disabled:bg-gray-50"
                    />
                  </div>
                </div>

                {d.send_error && (
                  <p className="text-xs text-red-600 bg-red-50 border border-red-200 rounded p-2">
                    Send error: {d.send_error}
                  </p>
                )}
                {d.gmail_message_id && (
                  <p className="text-xs text-sage-700">
                    Sent via Gmail · Message ID: <span className="font-mono">{d.gmail_message_id}</span>
                  </p>
                )}

                {!locked && (
                  <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-gray-200">
                    <Button
                      size="sm"
                      variant="outline"
                      loading={saveMutation.isPending}
                      onClick={() => saveMutation.mutate(d)}
                    >
                      <Save className="h-3.5 w-3.5" />
                      Save Draft
                    </Button>
                    {d.status === 'draft' && d.approval_id && (
                      <>
                        <Button
                          size="sm"
                          variant="danger"
                          loading={rejectMutation.isPending}
                          onClick={() => rejectMutation.mutate(d.approval_id!)}
                        >
                          <X className="h-3.5 w-3.5" />
                          Reject
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={approveMutation.isPending}
                          onClick={() => approveMutation.mutate(d.approval_id!)}
                        >
                          <Check className="h-3.5 w-3.5" />
                          Approve
                        </Button>
                      </>
                    )}
                    <Button
                      size="sm"
                      loading={sendMutation.isPending}
                      disabled={d.status !== 'approved' && d.status !== 'failed'}
                      onClick={() => sendMutation.mutate(d.id)}
                      title={d.status !== 'approved' ? 'Approve the draft before sending' : 'Send via Gmail'}
                    >
                      <Send className="h-3.5 w-3.5" />
                      Send via Gmail
                    </Button>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
