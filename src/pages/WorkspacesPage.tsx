import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FileSearch, FolderKanban, FolderPlus, Trash2, Upload } from 'lucide-react';
import { api } from '@/services/api';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner } from '@/components/ui/Feedback';

export function WorkspacesPage() {
  const queryClient = useQueryClient();
  const { data: workspaces, isLoading, error, refetch } = useQuery({
    queryKey: ['workspaces'],
    queryFn: api.listWorkspaces,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteWorkspace(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['workspaces'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">My Workspaces</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Every workspace maintains isolated user files, shared agent state, tasks, and approval records.
          </p>
        </div>
        <Link to="/workspaces/new">
          <Button>
            <FolderPlus className="h-4 w-4" />
            New Workspace
          </Button>
        </Link>
      </div>

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}
      {deleteMutation.error && <ErrorBanner message={(deleteMutation.error as Error).message} />}

      {isLoading ? (
        <Card className="p-8 text-center text-sm text-gray-500">Loading workspaces...</Card>
      ) : !workspaces || workspaces.length === 0 ? (
        <EmptyState
          icon={FolderKanban}
          title="No workspaces found"
          description="Create your first workspace to upload meeting notes, screenshots, spreadsheets, or audio recordings."
          action={
            <Link to="/workspaces/new">
              <Button>Create Workspace</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {workspaces.map((ws) => (
            <Card key={ws.id} className="p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h2 className="font-semibold text-sm text-gray-900 truncate">{ws.name}</h2>
                  <Badge tone={statusTone(ws.status)}>{ws.status}</Badge>
                </div>
                {ws.description && (
                  <p className="text-xs text-gray-500 mt-1.5 line-clamp-2">{ws.description}</p>
                )}
                {ws.error_message && (
                  <p className="text-xs text-red-600 mt-2 bg-red-50 border border-red-200 rounded p-2">
                    {ws.error_message}
                  </p>
                )}
                <div className="grid grid-cols-2 gap-2 mt-4 text-xs text-gray-600">
                  <div className="bg-gray-50 border border-gray-200 rounded px-2.5 py-1.5">
                    <span className="text-gray-400 block">Files</span>
                    <span className="font-semibold text-gray-900">{ws.file_count}</span>
                  </div>
                  <div className="bg-gray-50 border border-gray-200 rounded px-2.5 py-1.5">
                    <span className="text-gray-400 block">Tasks</span>
                    <span className="font-semibold text-gray-900">{ws.task_count}</span>
                  </div>
                  <div className="bg-gray-50 border border-gray-200 rounded px-2.5 py-1.5">
                    <span className="text-gray-400 block">Conflicts</span>
                    <span className="font-semibold text-gray-900">{ws.conflict_count}</span>
                  </div>
                  <div className="bg-gray-50 border border-gray-200 rounded px-2.5 py-1.5">
                    <span className="text-gray-400 block">Approvals</span>
                    <span className="font-semibold text-gray-900">{ws.pending_approval_count}</span>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between pt-3 border-t border-gray-200 gap-2">
                <div className="flex items-center gap-2">
                  <Link to={`/workspaces/${ws.id}/upload`}>
                    <Button size="sm" variant="outline">
                      <Upload className="h-3.5 w-3.5" />
                      Upload
                    </Button>
                  </Link>
                  <Link to={`/workspaces/${ws.id}/analysis`}>
                    <Button size="sm" variant="outline">
                      <FileSearch className="h-3.5 w-3.5" />
                      Analysis
                    </Button>
                  </Link>
                </div>
                <button
                  onClick={() => deleteMutation.mutate(ws.id)}
                  disabled={deleteMutation.isPending}
                  title="Delete workspace"
                  className="p-1.5 text-gray-400 hover:text-red-600 rounded hover:bg-red-50"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
