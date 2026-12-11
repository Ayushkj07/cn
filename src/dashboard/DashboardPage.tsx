import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckSquare,
  FileText,
  FolderKanban,
  FolderPlus,
  Kanban,
} from 'lucide-react';
import { api } from '@/services/api';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner } from '@/components/ui/Feedback';

export function DashboardPage() {
  const {
    data: summary,
    isLoading: summaryLoading,
    error: summaryError,
    refetch: refetchSummary,
  } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: api.getDashboardSummary,
  });

  const { data: workspaces, isLoading: wsLoading } = useQuery({
    queryKey: ['workspaces'],
    queryFn: api.listWorkspaces,
  });

  const { data: approvals } = useQuery({
    queryKey: ['approvals'],
    queryFn: () => api.listApprovals(),
  });

  const pendingApprovals = (approvals || []).filter((a) => a.status === 'pending').slice(0, 5);
  const recentWorkspaces = (workspaces || []).slice(0, 5);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Dashboard</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Live operational overview queried directly from PostgreSQL.
          </p>
        </div>
        <Link to="/workspaces/new">
          <Button>
            <FolderPlus className="h-4 w-4" />
            New Workspace
          </Button>
        </Link>
      </div>

      {summaryError && (
        <ErrorBanner
          message={(summaryError as Error).message}
          onRetry={() => refetchSummary()}
        />
      )}

      {/* Real DB Metrics */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-gray-500">
            <span>Workspaces</span>
            <FolderKanban className="h-4 w-4 text-gray-400" />
          </div>
          <p className="text-2xl font-semibold text-gray-900 mt-2">
            {summaryLoading ? '—' : summary?.workspaces_count ?? 0}
          </p>
          <p className="text-xs text-gray-500 mt-1">
            {summary?.files_count ?? 0} uploaded file(s)
          </p>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-gray-500">
            <span>Extracted Tasks</span>
            <Kanban className="h-4 w-4 text-brand-600" />
          </div>
          <p className="text-2xl font-semibold text-gray-900 mt-2">
            {summaryLoading ? '—' : summary?.tasks_total ?? 0}
          </p>
          <p className="text-xs text-sage-700 mt-1">
            {summary?.tasks_done ?? 0} completed
          </p>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-gray-500">
            <span>Unresolved Conflicts</span>
            <AlertTriangle className="h-4 w-4 text-amber-600" />
          </div>
          <p className="text-2xl font-semibold text-gray-900 mt-2">
            {summaryLoading ? '—' : summary?.unresolved_conflicts ?? 0}
          </p>
          <Link to="/conflicts" className="text-xs text-brand-700 hover:underline mt-1 inline-block">
            Review conflicts
          </Link>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-gray-500">
            <span>Pending Approvals</span>
            <CheckSquare className="h-4 w-4 text-brand-600" />
          </div>
          <p className="text-2xl font-semibold text-gray-900 mt-2">
            {summaryLoading ? '—' : summary?.pending_approvals ?? 0}
          </p>
          <p className="text-xs text-gray-500 mt-1">
            {summary?.executions_completed ?? 0} executed · {summary?.executions_failed ?? 0} failed
          </p>
        </Card>
      </div>

      {/* Two-Column Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-gray-900">Recent Workspaces</h2>
            <Link to="/workspaces" className="text-xs text-brand-700 hover:underline flex items-center gap-1">
              View all <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {wsLoading ? (
            <p className="text-sm text-gray-500 py-6">Loading workspaces...</p>
          ) : recentWorkspaces.length === 0 ? (
            <EmptyState
              icon={FileText}
              title="No workspaces yet"
              description="Create a workspace and drop your PDFs, screenshots, spreadsheets, or audio notes."
              action={
                <Link to="/workspaces/new">
                  <Button size="sm">Create Workspace</Button>
                </Link>
              }
            />
          ) : (
            <div className="divide-y divide-gray-200">
              {recentWorkspaces.map((ws) => (
                <Link
                  key={ws.id}
                  to={`/workspaces/${ws.id}/upload`}
                  className="py-3 flex items-center justify-between hover:bg-gray-50/80 -mx-2 px-2 rounded"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-gray-900 truncate">{ws.name}</p>
                    <p className="text-xs text-gray-500 mt-0.5">
                      {ws.file_count} files · {ws.task_count} tasks · {ws.conflict_count} conflicts
                    </p>
                  </div>
                  <Badge tone={statusTone(ws.status)}>{ws.status}</Badge>
                </Link>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-gray-900">Pending Human Approvals</h2>
            <Link to="/approvals" className="text-xs text-brand-700 hover:underline flex items-center gap-1">
              Approval Center <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {pendingApprovals.length === 0 ? (
            <EmptyState
              icon={CheckSquare}
              title="No pending approvals"
              description="External actions like sending emails or creating calendar events appear here for your authorization."
            />
          ) : (
            <div className="divide-y divide-gray-200">
              {pendingApprovals.map((app) => (
                <Link
                  key={app.id}
                  to="/approvals"
                  className="py-3 flex items-center justify-between hover:bg-gray-50/80 -mx-2 px-2 rounded"
                >
                  <div className="min-w-0 pr-3">
                    <p className="text-sm font-medium text-gray-900 truncate">{app.action_name}</p>
                    <p className="text-xs text-gray-500 truncate mt-0.5">{app.action_description}</p>
                  </div>
                  <Badge tone="red">{app.risk_level}</Badge>
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
