import React, { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Kanban, Plus, Search, Trash2, X } from 'lucide-react';
import { api } from '@/services/api';
import type { TaskItem, TaskPriority, TaskStatus } from '@/types/api';
import { Badge, priorityTone, riskTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner } from '@/components/ui/Feedback';

const COLUMNS: TaskStatus[] = ['DETECTED', 'EXECUTING', 'READY FOR REVIEW', 'DONE'];
const PRIORITY_ORDER: Record<string, number> = { Critical: 0, High: 1, Medium: 2, Low: 3 };

export function ActionBoardPage() {
  const queryClient = useQueryClient();

  const [search, setSearch] = useState('');
  const [workspaceFilter, setWorkspaceFilter] = useState<string>('ALL');
  const [priorityFilter, setPriorityFilter] = useState<string>('ALL');
  const [sortBy, setSortBy] = useState<'newest' | 'priority'>('newest');
  const [dragTaskId, setDragTaskId] = useState<string | null>(null);
  const [dragOverCol, setDragOverCol] = useState<TaskStatus | null>(null);
  const [selectedTask, setSelectedTask] = useState<TaskItem | null>(null);
  const [createModalOpen, setCreateModalOpen] = useState(false);

  // Create form state
  const [newWsId, setNewWsId] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newDesc, setNewDesc] = useState('');
  const [newOwner, setNewOwner] = useState('');
  const [newDeadline, setNewDeadline] = useState('');
  const [newPriority, setNewPriority] = useState<TaskPriority>('Medium');

  const { data: workspaces } = useQuery({ queryKey: ['workspaces'], queryFn: api.listWorkspaces });
  const { data: tasks, isLoading, error, refetch } = useQuery({
    queryKey: ['tasks'],
    queryFn: () => api.listTasks(),
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<TaskItem> }) =>
      api.updateTask(id, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData<TaskItem[]>(['tasks'], (prev) =>
        prev ? prev.map((t) => (t.id === updated.id ? updated : t)) : prev
      );
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
      if (selectedTask?.id === updated.id) {
        setSelectedTask(null);
      }
    },
  });

  const createMutation = useMutation({
    mutationFn: () => {
      const targetWs = newWsId || workspaces?.[0]?.id;
      if (!targetWs) {
        throw new Error('Select or create a workspace before adding a task.');
      }
      return api.createTask({
        workspace_id: targetWs,
        title: newTitle.trim(),
        description: newDesc.trim() || undefined,
        owner: newOwner.trim() || 'Not specified',
        deadline: newDeadline.trim() || 'Not specified',
        priority: newPriority,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
      setCreateModalOpen(false);
      setNewTitle('');
      setNewDesc('');
      setNewOwner('');
      setNewDeadline('');
      setNewPriority('Medium');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteTask(id),
    onSuccess: (_data, deletedId) => {
      queryClient.setQueryData<TaskItem[]>(['tasks'], (prev) =>
        prev ? prev.filter((t) => t.id !== deletedId) : prev
      );
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
      setSelectedTask(null);
    },
  });

  const filteredTasks = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = (tasks || []).filter((t) => {
      if (workspaceFilter !== 'ALL' && t.workspace_id !== workspaceFilter) return false;
      if (priorityFilter !== 'ALL' && t.priority !== priorityFilter) return false;
      if (q) {
        const hay = `${t.title} ${t.description || ''} ${t.owner} ${t.source_file || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    if (sortBy === 'priority') {
      return [...list].sort((a, b) => (PRIORITY_ORDER[a.priority] ?? 9) - (PRIORITY_ORDER[b.priority] ?? 9));
    }
    return list;
  }, [tasks, search, workspaceFilter, priorityFilter, sortBy]);

  const handleDropOnColumn = (e: React.DragEvent<HTMLDivElement>, targetStatus: TaskStatus) => {
    e.preventDefault();
    const transferredId = e.dataTransfer.getData('text/plain') || dragTaskId;
    setDragTaskId(null);
    setDragOverCol(null);
    if (!transferredId) return;
    const task = (tasks || []).find((t) => t.id === transferredId);
    if (!task || task.status === targetStatus) return;
    updateMutation.mutate({ id: task.id, payload: { status: targetStatus } });
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Live Action Board</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Drag and drop tasks across workflow stages or change status directly. Synchronized with PostgreSQL.
          </p>
        </div>
        <Button
          onClick={() => {
            setNewWsId(workspaces?.[0]?.id || '');
            createMutation.reset();
            setCreateModalOpen(true);
          }}
          disabled={!workspaces || workspaces.length === 0}
        >
          <Plus className="h-4 w-4" />
          New Task
        </Button>
      </div>

      {/* Filters */}
      <Card className="p-3.5 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search tasks, owners, or source files..."
            className="w-full pl-9 pr-3 py-1.5 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-600/30"
          />
        </div>
        <select
          value={workspaceFilter}
          onChange={(e) => setWorkspaceFilter(e.target.value)}
          className="text-sm border border-gray-300 rounded-md px-2.5 py-1.5 bg-white"
        >
          <option value="ALL">All Workspaces</option>
          {(workspaces || []).map((w) => (
            <option key={w.id} value={w.id}>{w.name}</option>
          ))}
        </select>
        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
          className="text-sm border border-gray-300 rounded-md px-2.5 py-1.5 bg-white"
        >
          <option value="ALL">All Priorities</option>
          <option value="Critical">Critical</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
          <option value="Low">Low</option>
        </select>
        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as 'newest' | 'priority')}
          className="text-sm border border-gray-300 rounded-md px-2.5 py-1.5 bg-white"
        >
          <option value="newest">Sort: Newest</option>
          <option value="priority">Sort: Priority</option>
        </select>
      </Card>

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}
      {updateMutation.error && <ErrorBanner message={(updateMutation.error as Error).message} />}

      {isLoading ? (
        <Card className="p-8 text-center text-sm text-gray-500">Loading Action Board...</Card>
      ) : !tasks || tasks.length === 0 ? (
        <EmptyState
          icon={Kanban}
          title="No tasks extracted yet"
          description="Upload documents in a workspace and run Autonomous Analysis to populate this Action Board."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 items-start">
          {COLUMNS.map((col) => {
            const colTasks = filteredTasks.filter((t) => t.status === col);
            const isOver = dragOverCol === col;
            return (
              <div
                key={col}
                onDragOver={(e) => {
                  e.preventDefault();
                  e.dataTransfer.dropEffect = 'move';
                  if (dragOverCol !== col) setDragOverCol(col);
                }}
                onDragLeave={() => {
                  if (dragOverCol === col) setDragOverCol(null);
                }}
                onDrop={(e) => handleDropOnColumn(e, col)}
                className={`border rounded-lg p-3 min-h-[420px] transition-colors ${
                  isOver
                    ? 'bg-brand-50/50 border-brand-600'
                    : 'bg-gray-100/70 border-gray-200'
                }`}
              >
                <div className="flex items-center justify-between mb-3 px-1">
                  <span className="text-xs font-semibold tracking-wider text-gray-700">{col}</span>
                  <span className="text-xs font-medium text-gray-500 bg-white border border-gray-200 px-2 py-0.5 rounded">
                    {colTasks.length}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {colTasks.map((task) => (
                    <div
                      key={task.id}
                      draggable
                      onDragStart={(e) => {
                        e.dataTransfer.setData('text/plain', task.id);
                        e.dataTransfer.effectAllowed = 'move';
                        setDragTaskId(task.id);
                      }}
                      onDragEnd={() => {
                        setDragTaskId(null);
                        setDragOverCol(null);
                      }}
                      onClick={() => {
                        updateMutation.reset();
                        deleteMutation.reset();
                        setSelectedTask(task);
                      }}
                      className={`bg-white border rounded-md p-3 shadow-subtle hover:border-brand-300 cursor-grab active:cursor-grabbing transition-colors ${
                        dragTaskId === task.id ? 'opacity-50 border-brand-400' : 'border-gray-200'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="text-sm font-medium text-gray-900 leading-snug">{task.title}</h3>
                        <Badge tone={priorityTone(task.priority)}>{task.priority}</Badge>
                      </div>
                      {task.description && (
                        <p className="text-xs text-gray-500 mt-1.5 line-clamp-2">{task.description}</p>
                      )}
                      <div className="mt-3 pt-2.5 border-t border-gray-100 space-y-1.5 text-[11px] text-gray-600">
                        <div className="flex justify-between">
                          <span className="text-gray-400">Owner:</span>
                          <span className="font-medium text-gray-800 truncate max-w-[140px]">{task.owner}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-gray-400">Deadline:</span>
                          <span className="font-medium text-gray-800 truncate max-w-[140px]">{task.deadline}</span>
                        </div>
                        <div className="flex items-center justify-between pt-1">
                          <Badge tone={riskTone(task.risk_level)}>{task.risk_level}</Badge>
                          {typeof task.confidence_score === 'number' && (
                            <span className="text-gray-500 font-mono">
                              Conf: {(task.confidence_score * 100).toFixed(0)}%
                            </span>
                          )}
                        </div>
                        <div
                          className="pt-1 flex items-center justify-between gap-2"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <span className="text-[10px] text-gray-400 truncate">
                            {task.source_file ? `Source: ${task.source_file}` : ''}
                          </span>
                          <select
                            aria-label={`Move ${task.title} status`}
                            value={task.status}
                            disabled={updateMutation.isPending}
                            onChange={(e) =>
                              updateMutation.mutate({
                                id: task.id,
                                payload: { status: e.target.value as TaskStatus },
                              })
                            }
                            className="text-[11px] border border-gray-200 rounded px-1.5 py-0.5 bg-gray-50 text-gray-700 hover:bg-white"
                          >
                            {COLUMNS.map((c) => (
                              <option key={c} value={c}>{c}</option>
                            ))}
                          </select>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Task Detail / Edit Modal */}
      {selectedTask && (
        <TaskDetailModal
          task={selectedTask}
          saving={updateMutation.isPending}
          deleting={deleteMutation.isPending}
          errorMessage={
            (updateMutation.error as Error | null)?.message ||
            (deleteMutation.error as Error | null)?.message ||
            null
          }
          onClose={() => setSelectedTask(null)}
          onSave={(payload) => updateMutation.mutate({ id: selectedTask.id, payload })}
          onDelete={() => deleteMutation.mutate(selectedTask.id)}
        />
      )}

      {/* Create Task Modal */}
      {createModalOpen && (
        <div className="fixed inset-0 z-50 bg-gray-900/40 flex items-center justify-center p-4">
          <div className="bg-white border border-gray-200 rounded-lg max-w-md w-full p-5 shadow-card space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-gray-900">Create Task</h2>
              <button onClick={() => setCreateModalOpen(false)} className="text-gray-400 hover:text-gray-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            {createMutation.error && <ErrorBanner message={(createMutation.error as Error).message} />}
            <div className="space-y-3 text-sm">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Workspace</label>
                <select
                  value={newWsId}
                  onChange={(e) => setNewWsId(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md bg-white"
                >
                  {(workspaces || []).map((w) => (
                    <option key={w.id} value={w.id}>{w.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Title</label>
                <input
                  type="text"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  rows={2}
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Owner</label>
                  <input
                    type="text"
                    value={newOwner}
                    onChange={(e) => setNewOwner(e.target.value)}
                    placeholder="Not specified"
                    className="w-full px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Deadline</label>
                  <input
                    type="text"
                    value={newDeadline}
                    onChange={(e) => setNewDeadline(e.target.value)}
                    placeholder="YYYY-MM-DD or Not specified"
                    className="w-full px-3 py-2 border border-gray-300 rounded-md"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Priority</label>
                <select
                  value={newPriority}
                  onChange={(e) => setNewPriority(e.target.value as TaskPriority)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md bg-white"
                >
                  <option value="Critical">Critical</option>
                  <option value="High">High</option>
                  <option value="Medium">Medium</option>
                  <option value="Low">Low</option>
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setCreateModalOpen(false)}>Cancel</Button>
              <Button onClick={() => createMutation.mutate()} loading={createMutation.isPending} disabled={!newTitle.trim()}>
                Save Task
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function TaskDetailModal({
  task,
  saving,
  deleting,
  errorMessage,
  onClose,
  onSave,
  onDelete,
}: {
  task: TaskItem;
  saving: boolean;
  deleting: boolean;
  errorMessage: string | null;
  onClose: () => void;
  onSave: (payload: Partial<TaskItem>) => void;
  onDelete: () => void;
}) {
  const [title, setTitle] = useState(task.title);
  const [description, setDescription] = useState(task.description || '');
  const [owner, setOwner] = useState(task.owner);
  const [deadline, setDeadline] = useState(task.deadline);
  const [priority, setPriority] = useState<TaskPriority>(task.priority);
  const [status, setStatus] = useState<TaskStatus>(task.status);

  useEffect(() => {
    setTitle(task.title);
    setDescription(task.description || '');
    setOwner(task.owner);
    setDeadline(task.deadline);
    setPriority(task.priority);
    setStatus(task.status);
  }, [task]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSave({ title, description, owner, deadline, priority, status });
  };

  return (
    <div className="fixed inset-0 z-50 bg-gray-900/40 flex items-center justify-center p-4">
      <div className="bg-white border border-gray-200 rounded-lg max-w-lg w-full max-h-[90vh] overflow-y-auto p-5 shadow-card">
        <div className="flex items-center justify-between pb-3 border-b border-gray-200">
          <h2 className="text-base font-semibold text-gray-900">Task Details</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-700">
            <X className="h-4 w-4" />
          </button>
        </div>
        {errorMessage && (
          <div className="mt-3">
            <ErrorBanner message={errorMessage} />
          </div>
        )}
        <form onSubmit={handleSubmit} className="mt-4 space-y-3.5 text-sm">
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Title</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Description</label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Owner</label>
              <input
                type="text"
                value={owner}
                onChange={(e) => setOwner(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Deadline</label>
              <input
                type="text"
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Status</label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as TaskStatus)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md bg-white"
              >
                {COLUMNS.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Priority</label>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value as TaskPriority)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md bg-white"
              >
                <option value="Critical">Critical</option>
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>
            </div>
          </div>

          {task.confidence_breakdown?.explanation && (
            <div className="p-3 rounded bg-gray-50 border border-gray-200 text-xs space-y-1">
              <p className="font-semibold text-gray-800">
                Confidence Breakdown ({typeof task.confidence_score === 'number' ? `${Math.round(task.confidence_score * 100)}%` : 'N/A'})
              </p>
              <p className="text-gray-600">{task.confidence_breakdown.explanation}</p>
              <p className="text-gray-400">
                Source: {task.source_file || 'Unknown'} {task.source_reference ? `(${task.source_reference})` : ''}
              </p>
            </div>
          )}

          <div className="flex items-center justify-between pt-3 border-t border-gray-200">
            <Button type="button" variant="danger" size="sm" onClick={onDelete} loading={deleting}>
              <Trash2 className="h-3.5 w-3.5" />
              Delete
            </Button>
            <div className="flex items-center gap-2">
              <Button type="button" variant="outline" onClick={onClose}>Close</Button>
              <Button type="submit" loading={saving}>Save Changes</Button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
