import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { History, RefreshCw, Search } from 'lucide-react';
import { api } from '@/services/api';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner } from '@/components/ui/Feedback';

export function ExecutionHistoryPage() {
  const queryClient = useQueryClient();

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [sortOrder, setSortOrder] = useState<'desc' | 'asc'>('desc');

  const { data: history, isLoading, error, refetch } = useQuery({
    queryKey: ['execution-history'],
    queryFn: () => api.listExecutionHistory(),
  });

  const retryMutation = useMutation({
    mutationFn: (id: string) => api.retryExecution(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['execution-history'] });
      queryClient.invalidateQueries({ queryKey: ['email-drafts'] });
      queryClient.invalidateQueries({ queryKey: ['calendar-events'] });
    },
  });

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = (history || []).filter((item) => {
      if (statusFilter !== 'ALL' && item.status !== statusFilter) return false;
      if (q) {
        const hay = `${item.action_type} ${item.agent_name} ${item.error_details || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    return [...list].sort((a, b) => {
      const diff = new Date(a.executed_at).getTime() - new Date(b.executed_at).getTime();
      return sortOrder === 'desc' ? -diff : diff;
    });
  }, [history, search, statusFilter, sortOrder]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Execution History</h1>
        <p className="text-sm text-gray-500 mt-0.5">
          Persistent audit log of every agent action, approval state, idempotency key, and retry count.
        </p>
      </div>

      <Card className="p-3.5 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search action type, agent, or error..."
            className="w-full pl-9 pr-3 py-1.5 text-sm border border-gray-300 rounded-md"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="text-sm border border-gray-300 rounded-md px-2.5 py-1.5 bg-white"
        >
          <option value="ALL">All Statuses</option>
          <option value="Queued">Queued</option>
          <option value="Running">Running</option>
          <option value="Completed">Completed</option>
          <option value="Failed">Failed</option>
          <option value="Awaiting Approval">Awaiting Approval</option>
          <option value="Rejected">Rejected</option>
        </select>
        <select
          value={sortOrder}
          onChange={(e) => setSortOrder(e.target.value as 'desc' | 'asc')}
          className="text-sm border border-gray-300 rounded-md px-2.5 py-1.5 bg-white"
        >
          <option value="desc">Newest First</option>
          <option value="asc">Oldest First</option>
        </select>
      </Card>

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}
      {retryMutation.error && <ErrorBanner message={(retryMutation.error as Error).message} />}

      {isLoading ? (
        <Card className="p-8 text-center text-sm text-gray-500">Loading execution history...</Card>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={History}
          title="No executions recorded"
          description="Every internal and external execution triggered by the Executor Agent is logged permanently here."
        />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-gray-200 bg-gray-50 text-gray-500 uppercase">
                <th className="py-3 px-4 font-semibold">Timestamp</th>
                <th className="py-3 px-4 font-semibold">Agent</th>
                <th className="py-3 px-4 font-semibold">Action Type</th>
                <th className="py-3 px-4 font-semibold">Status</th>
                <th className="py-3 px-4 font-semibold">Approval</th>
                <th className="py-3 px-4 font-semibold">Result / Error</th>
                <th className="py-3 px-4 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200">
              {filtered.map((ex) => (
                <tr key={ex.id} className="hover:bg-gray-50/70">
                  <td className="py-3 px-4 whitespace-nowrap text-gray-600">
                    {new Date(ex.executed_at).toLocaleString()}
                  </td>
                  <td className="py-3 px-4 font-mono font-semibold text-brand-700">{ex.agent_name}</td>
                  <td className="py-3 px-4 font-medium text-gray-900">{ex.action_type}</td>
                  <td className="py-3 px-4">
                    <Badge tone={statusTone(ex.status)}>{ex.status}</Badge>
                  </td>
                  <td className="py-3 px-4 text-gray-600">{ex.approval_status}</td>
                  <td className="py-3 px-4 max-w-xs">
                    {ex.error_details ? (
                      <span className="text-red-600">{ex.error_details}</span>
                    ) : (
                      <span className="font-mono text-gray-500 truncate block">
                        {JSON.stringify(ex.result)}
                      </span>
                    )}
                    {ex.retry_count > 0 && (
                      <span className="text-[11px] text-gray-400 block">Retries: {ex.retry_count}</span>
                    )}
                  </td>
                  <td className="py-3 px-4 text-right">
                    {ex.status === 'Failed' && ex.is_retryable && (
                      <Button
                        size="sm"
                        variant="outline"
                        loading={retryMutation.isPending}
                        onClick={() => retryMutation.mutate(ex.id)}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Retry
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
