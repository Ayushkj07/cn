import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { FolderPlus } from 'lucide-react';
import { api } from '@/services/api';
import { Button } from '@/components/ui/Button';
import { Card, ErrorBanner } from '@/components/ui/Feedback';

export function NewWorkspacePage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');

  const mutation = useMutation({
    mutationFn: () => api.createWorkspace({ name, description: description || undefined }),
    onSuccess: (ws) => {
      queryClient.invalidateQueries({ queryKey: ['workspaces'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
      navigate(`/workspaces/${ws.id}/upload`);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    mutation.mutate();
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">New Workspace</h1>
        <p className="text-sm text-gray-500 mt-0.5">
          Create a dedicated session to drop related files, screenshots, spreadsheets, and recordings.
        </p>
      </div>

      <Card className="p-6">
        {mutation.error && (
          <div className="mb-4">
            <ErrorBanner message={(mutation.error as Error).message} />
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Workspace name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Q4 Product Launch Sync"
              className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-600/30 focus:border-brand-600"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">
              Context note (optional)
            </label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional description for this workspace session (no prompt required)."
              className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-600/30 focus:border-brand-600"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => navigate('/workspaces')}>
              Cancel
            </Button>
            <Button type="submit" loading={mutation.isPending}>
              <FolderPlus className="h-4 w-4" />
              Create &amp; Upload Files
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
