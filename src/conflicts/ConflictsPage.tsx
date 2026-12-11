import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import { api } from '@/services/api';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner } from '@/components/ui/Feedback';

export function ConflictsPage() {
  const queryClient = useQueryClient();

  const [customValues, setCustomValues] = useState<Record<string, string>>({});
  const [notesById, setNotesById] = useState<Record<string, string>>({});

  const { data: conflicts, isLoading, error, refetch } = useQuery({
    queryKey: ['conflicts'],
    queryFn: () => api.listConflicts(),
  });

  const resolveMutation = useMutation({
    mutationFn: ({
      conflictId,
      choice,
    }: {
      conflictId: string;
      choice: 'first' | 'second' | 'custom' | 'keep_unresolved';
    }) =>
      api.resolveConflict(conflictId, {
        resolution_choice: choice,
        custom_value: choice === 'custom' ? customValues[conflictId] : undefined,
        notes: notesById[conflictId],
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['conflicts'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Conflict Detection Center</h1>
        <p className="text-sm text-gray-500 mt-0.5">
          Conflicting deadlines, duplicate records, and missing owners are never auto-guessed. Choose an option or keep unresolved.
        </p>
      </div>

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}
      {resolveMutation.error && <ErrorBanner message={(resolveMutation.error as Error).message} />}

      {isLoading ? (
        <Card className="p-8 text-center text-sm text-gray-500">Loading conflicts...</Card>
      ) : !conflicts || conflicts.length === 0 ? (
        <EmptyState
          icon={AlertTriangle}
          title="No conflicts detected"
          description="When ContextDrop finds contradictory dates, duplicate spreadsheet rows, or missing owners across uploaded files, they appear here."
        />
      ) : (
        <div className="space-y-4">
          {conflicts.map((c) => (
            <Card key={c.id} className="p-5 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-semibold text-gray-900">{c.title}</h2>
                    <Badge tone="neutral">{c.conflict_type}</Badge>
                  </div>
                  <p className="text-xs text-gray-600 mt-1">{c.description}</p>
                </div>
                <Badge tone={statusTone(c.status)}>{c.status}</Badge>
              </div>

              {(c.option_a_value || c.option_b_value) && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {c.option_a_value && (
                    <div className="p-3 rounded border border-gray-200 bg-gray-50 text-xs">
                      <span className="font-semibold text-gray-700">{c.option_a_label || 'First Source'}</span>
                      <p className="text-sm font-medium text-gray-900 mt-1">{c.option_a_value}</p>
                      {c.option_a_source && <p className="text-gray-500 mt-1">Source: {c.option_a_source}</p>}
                    </div>
                  )}
                  {c.option_b_value && (
                    <div className="p-3 rounded border border-gray-200 bg-gray-50 text-xs">
                      <span className="font-semibold text-gray-700">{c.option_b_label || 'Second Source'}</span>
                      <p className="text-sm font-medium text-gray-900 mt-1">{c.option_b_value}</p>
                      {c.option_b_source && <p className="text-gray-500 mt-1">Source: {c.option_b_source}</p>}
                    </div>
                  )}
                </div>
              )}

              {c.resolved_value && (
                <div className="p-3 rounded bg-sage-50 border border-sage-100 text-xs text-sage-800 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-sage-600 shrink-0" />
                  <span>
                    Resolved value: <strong>{c.resolved_value}</strong>
                    {c.resolved_at ? ` · ${new Date(c.resolved_at).toLocaleString()}` : ''}
                  </span>
                </div>
              )}

              <div className="pt-3 border-t border-gray-200 space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <input
                    type="text"
                    value={customValues[c.id] || ''}
                    onChange={(e) => setCustomValues((p) => ({ ...p, [c.id]: e.target.value }))}
                    placeholder="Enter custom resolution value..."
                    className="px-3 py-1.5 text-xs border border-gray-300 rounded-md"
                  />
                  <input
                    type="text"
                    value={notesById[c.id] || ''}
                    onChange={(e) => setNotesById((p) => ({ ...p, [c.id]: e.target.value }))}
                    placeholder="Resolution note (optional)"
                    className="px-3 py-1.5 text-xs border border-gray-300 rounded-md"
                  />
                </div>
                <div className="flex flex-wrap gap-2">
                  {c.option_a_value && (
                    <Button
                      size="sm"
                      variant="outline"
                      loading={resolveMutation.isPending}
                      onClick={() => resolveMutation.mutate({ conflictId: c.id, choice: 'first' })}
                    >
                      Accept First ({c.option_a_value})
                    </Button>
                  )}
                  {c.option_b_value && (
                    <Button
                      size="sm"
                      variant="outline"
                      loading={resolveMutation.isPending}
                      onClick={() => resolveMutation.mutate({ conflictId: c.id, choice: 'second' })}
                    >
                      Accept Second ({c.option_b_value})
                    </Button>
                  )}
                  <Button
                    size="sm"
                    loading={resolveMutation.isPending}
                    disabled={!customValues[c.id]?.trim()}
                    onClick={() => resolveMutation.mutate({ conflictId: c.id, choice: 'custom' })}
                  >
                    Save Custom Value
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    loading={resolveMutation.isPending}
                    onClick={() => resolveMutation.mutate({ conflictId: c.id, choice: 'keep_unresolved' })}
                  >
                    Keep Unresolved
                  </Button>
                </div>
              </div>

              {c.resolution_history && c.resolution_history.length > 0 && (
                <div className="pt-2 border-t border-gray-100">
                  <p className="text-[11px] font-semibold text-gray-500 uppercase mb-1.5">Resolution History</p>
                  <div className="space-y-1">
                    {c.resolution_history.map((h, idx) => (
                      <p key={idx} className="text-xs text-gray-600">
                        {new Date(h.timestamp).toLocaleString()} — {h.new_status}
                        {h.resolved_value ? ` (${h.resolved_value})` : ''}
                        {h.notes ? ` · "${h.notes}"` : ''}
                      </p>
                    ))}
                  </div>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
