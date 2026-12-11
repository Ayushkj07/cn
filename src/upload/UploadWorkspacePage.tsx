import { useCallback, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Mic,
  Play,
  RefreshCw,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import { api } from '@/services/api';
import { useRealtimeSync } from '@/hooks/useRealtime';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, ErrorBanner, SuccessBanner } from '@/components/ui/Feedback';

const ALLOWED_EXTS = ['.pdf', '.png', '.jpg', '.jpeg', '.csv', '.xlsx', '.txt', '.mp3', '.wav'];
const MAX_MB = 25;

interface QueuedFile {
  id: string;
  file: File;
  previewUrl?: string;
  status: 'ready' | 'uploading' | 'failed';
  error?: string;
}

const PIPELINE_STAGES = [
  { key: 'uploading', label: 'UPLOAD' },
  { key: 'processing_files', label: 'DOCUMENT PROCESSING' },
  { key: 'observing', label: 'OBSERVER' },
  { key: 'planning', label: 'PLANNER' },
  { key: 'executing', label: 'EXECUTOR' },
  { key: 'awaiting_review', label: 'HUMAN REVIEW' },
  { key: 'completed', label: 'COMPLETED' },
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function fileIcon(ext: string) {
  if (['.png', '.jpg', '.jpeg'].includes(ext)) return <ImageIcon className="h-4 w-4 text-brand-600" />;
  if (['.csv', '.xlsx'].includes(ext)) return <FileSpreadsheet className="h-4 w-4 text-sage-600" />;
  if (['.mp3', '.wav'].includes(ext)) return <Mic className="h-4 w-4 text-amber-600" />;
  return <FileText className="h-4 w-4 text-gray-600" />;
}

export function UploadWorkspacePage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [queue, setQueue] = useState<QueuedFile[]>([]);
  const [uploadBanner, setUploadBanner] = useState<string | null>(null);
  const [analysisSuccess, setAnalysisSuccess] = useState<string | null>(null);

  useRealtimeSync(workspaceId);

  const { data: workspaces } = useQuery({
    queryKey: ['workspaces'],
    queryFn: api.listWorkspaces,
  });

  const activeWorkspaceId = workspaceId || workspaces?.[0]?.id;

  const {
    data: sessionStatus,
    isLoading,
    error: sessionError,
    refetch,
  } = useQuery({
    queryKey: ['session-status', activeWorkspaceId],
    queryFn: () => api.getSessionStatus(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
    refetchInterval: (query) => {
      const st = query.state.data?.workspace?.status;
      if (st && ['processing_files', 'observing', 'planning', 'executing'].includes(st)) {
        return 2000;
      }
      return false;
    },
  });

  const addFilesToQueue = useCallback((fileList: FileList | File[]) => {
    const incoming = Array.from(fileList);
    const items: QueuedFile[] = incoming.map((file) => {
      const lower = file.name.toLowerCase();
      const validExt = ALLOWED_EXTS.some((ext) => lower.endsWith(ext));
      if (!validExt) {
        return {
          id: `${file.name}-${file.size}-${Math.random()}`,
          file,
          status: 'failed',
          error: `Unsupported extension. Allowed: ${ALLOWED_EXTS.join(', ')}`,
        };
      }
      if (file.size === 0) {
        return {
          id: `${file.name}-${file.size}-${Math.random()}`,
          file,
          status: 'failed',
          error: 'File is empty (0 bytes).',
        };
      }
      if (file.size > MAX_MB * 1024 * 1024) {
        return {
          id: `${file.name}-${file.size}-${Math.random()}`,
          file,
          status: 'failed',
          error: `Exceeds ${MAX_MB} MB limit.`,
        };
      }
      const previewUrl = file.type.startsWith('image/') ? URL.createObjectURL(file) : undefined;
      return {
        id: `${file.name}-${file.size}-${Math.random()}`,
        file,
        previewUrl,
        status: 'ready',
      };
    });
    setQueue((prev) => [...prev, ...items]);
  }, []);

  const uploadMutation = useMutation({
    mutationFn: async (itemsToUpload: QueuedFile[]) => {
      if (!activeWorkspaceId) throw new Error('Select or create a workspace first.');
      const validFiles = itemsToUpload.filter((q) => q.status !== 'failed').map((q) => q.file);
      if (validFiles.length === 0) throw new Error('No valid files queued for upload.');
      setQueue((prev) =>
        prev.map((q) => (q.status === 'ready' ? { ...q, status: 'uploading', error: undefined } : q))
      );
      return api.uploadFiles(activeWorkspaceId, validFiles);
    },
    onSuccess: (uploaded) => {
      setQueue((prev) => prev.filter((q) => q.status === 'failed'));
      setUploadBanner(`Uploaded ${uploaded.length} file(s) to Supabase Storage.`);
      queryClient.invalidateQueries({ queryKey: ['session-status', activeWorkspaceId] });
      queryClient.invalidateQueries({ queryKey: ['workspaces'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
    onError: (err: Error) => {
      setQueue((prev) =>
        prev.map((q) => (q.status === 'uploading' ? { ...q, status: 'failed', error: err.message } : q))
      );
    },
  });

  const deleteFileMutation = useMutation({
    mutationFn: (fileId: string) => api.deleteFile(fileId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['session-status', activeWorkspaceId] });
      queryClient.invalidateQueries({ queryKey: ['workspaces'] });
    },
  });

  const analyzeMutation = useMutation({
    mutationFn: () => api.analyzeSession(activeWorkspaceId!, false),
    onSuccess: () => {
      setAnalysisSuccess('Autonomous analysis completed across Observer, Planner, and Executor agents.');
      queryClient.invalidateQueries({ queryKey: ['session-status', activeWorkspaceId] });
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['conflicts'] });
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
      queryClient.invalidateQueries({ queryKey: ['agent-activity'] });
      queryClient.invalidateQueries({ queryKey: ['execution-history'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    },
  });

  const retryQueuedItem = (item: QueuedFile) => {
    const reset: QueuedFile = { ...item, status: 'ready', error: undefined };
    setQueue((prev) => prev.map((q) => (q.id === item.id ? reset : q)));
    uploadMutation.mutate([reset]);
  };

  if (!activeWorkspaceId) {
    return (
      <Card className="p-6">
        <h1 className="text-lg font-semibold text-gray-900">File Upload Workspace</h1>
        <p className="text-sm text-gray-500 mt-1">Create a workspace first to start dropping files.</p>
        <Link to="/workspaces/new" className="mt-4 inline-block">
          <Button>Create Workspace</Button>
        </Link>
      </Card>
    );
  }

  const ws = sessionStatus?.workspace;
  const uploadedFiles = sessionStatus?.files || [];
  const currentStageIndex = PIPELINE_STAGES.findIndex((s) => s.key === ws?.status);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-semibold text-gray-900">
              {ws ? ws.name : 'File Upload Workspace'}
            </h1>
            {ws && <Badge tone={statusTone(ws.status)}>{ws.status}</Badge>}
          </div>
          <p className="text-sm text-gray-500 mt-0.5">
            Drop multiple files without typing prompts. Observer, Planner, and Executor process the full context.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {workspaces && workspaces.length > 1 && (
            <select
              value={activeWorkspaceId}
              onChange={(e) => navigate(`/workspaces/${e.target.value}/upload`)}
              className="text-sm border border-gray-300 rounded-md px-2.5 py-1.5 bg-white"
            >
              {workspaces.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          )}
          <Link to={`/workspaces/${activeWorkspaceId}/analysis`}>
            <Button variant="outline">
              Document Analysis
              <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
          <Button
            onClick={() => analyzeMutation.mutate()}
            loading={analyzeMutation.isPending}
            disabled={uploadedFiles.length === 0}
          >
            <Play className="h-4 w-4" />
            Run Autonomous Analysis
          </Button>
        </div>
      </div>

      {/* Pipeline Status Stepper */}
      <Card className="p-4 overflow-x-auto">
        <div className="flex items-center justify-between min-w-[640px] gap-2">
          {PIPELINE_STAGES.map((stage, idx) => {
            const isActive = ws?.status === stage.key;
            const isDone = currentStageIndex > idx || ws?.status === 'completed';
            return (
              <div key={stage.key} className="flex items-center gap-2 flex-1">
                <div
                  className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded text-xs font-medium border w-full justify-center ${
                    isActive
                      ? 'bg-brand-50 text-brand-700 border-brand-200'
                      : isDone
                      ? 'bg-sage-50 text-sage-700 border-sage-100'
                      : 'bg-gray-50 text-gray-500 border-gray-200'
                  }`}
                >
                  {isDone && !isActive && <CheckCircle2 className="h-3.5 w-3.5 text-sage-600 shrink-0" />}
                  <span className="truncate">{stage.label}</span>
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      {sessionError && <ErrorBanner message={(sessionError as Error).message} onRetry={() => refetch()} />}
      {uploadMutation.error && <ErrorBanner message={(uploadMutation.error as Error).message} />}
      {analyzeMutation.error && <ErrorBanner message={(analyzeMutation.error as Error).message} />}
      {ws?.error_message && <ErrorBanner message={`Pipeline Error: ${ws.error_message}`} />}
      {uploadBanner && <SuccessBanner message={uploadBanner} />}
      {analysisSuccess && (
        <SuccessBanner message={`${analysisSuccess} View results in Document Analysis or Action Board.`} />
      )}

      {/* Drag & Drop Zone */}
      <Card className="p-6">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            if (e.dataTransfer.files?.length) {
              addFilesToQueue(e.dataTransfer.files);
            }
          }}
          onClick={() => inputRef.current?.click()}
          className={`border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition-colors ${
            dragActive ? 'border-brand-600 bg-brand-50/40' : 'border-gray-300 hover:border-gray-400 bg-gray-50/50'
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            multiple
            accept={ALLOWED_EXTS.join(',')}
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.length) {
                addFilesToQueue(e.target.files);
                e.target.value = '';
              }
            }}
          />
          <UploadCloud className="h-8 w-8 text-brand-600 mx-auto mb-3" />
          <p className="text-sm font-medium text-gray-900">
            Drag and drop files here, or click to browse
          </p>
          <p className="text-xs text-gray-500 mt-1">
            Supported: PDF, PNG, JPG, JPEG, CSV, XLSX, TXT, MP3, WAV · Max {MAX_MB} MB per file
          </p>
        </div>

        {/* Staged Queue */}
        {queue.length > 0 && (
          <div className="mt-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-500">
                Staged Files ({queue.length})
              </h3>
              <Button
                size="sm"
                loading={uploadMutation.isPending}
                onClick={() => uploadMutation.mutate(queue)}
                disabled={queue.every((q) => q.status === 'failed')}
              >
                Upload Valid Files
              </Button>
            </div>
            <div className="divide-y divide-gray-200 border border-gray-200 rounded-md">
              {queue.map((item) => (
                <div key={item.id} className="p-3 flex items-center justify-between gap-3 bg-white">
                  <div className="flex items-center gap-3 min-w-0">
                    {item.previewUrl ? (
                      <img
                        src={item.previewUrl}
                        alt={item.file.name}
                        className="h-9 w-9 rounded object-cover border border-gray-200 shrink-0"
                      />
                    ) : (
                      <div className="h-9 w-9 rounded bg-gray-50 border border-gray-200 flex items-center justify-center shrink-0">
                        {fileIcon('.' + (item.file.name.split('.').pop()?.toLowerCase() || ''))}
                      </div>
                    )}
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-gray-900 truncate">{item.file.name}</p>
                      <p className="text-xs text-gray-500">
                        {formatBytes(item.file.size)} ·{' '}
                        <span className={item.status === 'failed' ? 'text-red-600' : 'text-gray-600'}>
                          {item.error || item.status}
                        </span>
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {item.status === 'failed' && !item.error?.includes('Unsupported') && (
                      <button
                        onClick={() => retryQueuedItem(item)}
                        className="text-xs text-brand-700 hover:underline flex items-center gap-1"
                      >
                        <RefreshCw className="h-3.5 w-3.5" /> Retry
                      </button>
                    )}
                    <button
                      onClick={() => setQueue((prev) => prev.filter((q) => q.id !== item.id))}
                      className="p-1 text-gray-400 hover:text-gray-700"
                      aria-label="Remove staged file"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </Card>

      {/* Uploaded Files History & Extraction Status */}
      <Card className="p-5">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-gray-900">
            Uploaded Files in Workspace ({uploadedFiles.length})
          </h2>
          {isLoading && <span className="text-xs text-gray-400">Refreshing...</span>}
        </div>
        {uploadedFiles.length === 0 ? (
          <p className="text-sm text-gray-500 py-6 text-center">
            No files uploaded to this workspace yet.
          </p>
        ) : (
          <div className="divide-y divide-gray-200">
            {uploadedFiles.map((f) => (
              <div key={f.id} className="py-3.5 flex items-start justify-between gap-4">
                <div className="flex items-start gap-3 min-w-0">
                  <div className="h-9 w-9 rounded bg-gray-50 border border-gray-200 flex items-center justify-center shrink-0 mt-0.5">
                    {fileIcon(f.file_ext)}
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-medium text-gray-900 truncate">{f.filename}</span>
                      <Badge tone={statusTone(f.upload_status)}>{f.upload_status}</Badge>
                    </div>
                    <p className="text-xs text-gray-500 mt-0.5">
                      {formatBytes(f.file_size_bytes)} · {f.mime_type} · Uploaded{' '}
                      {new Date(f.created_at).toLocaleString()}
                    </p>
                    {f.extraction_error && (
                      <p className="text-xs text-red-600 mt-1 flex items-center gap-1">
                        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                        {f.extraction_error}
                      </p>
                    )}
                    {f.extracted_text && (
                      <pre className="mt-2 text-[11px] text-gray-600 bg-gray-50 border border-gray-200 rounded p-2 max-h-24 overflow-y-auto whitespace-pre-wrap font-mono">
                        {f.extracted_text.slice(0, 400)}
                        {f.extracted_text.length > 400 ? '...' : ''}
                      </pre>
                    )}
                  </div>
                </div>
                <button
                  onClick={() => deleteFileMutation.mutate(f.id)}
                  className="p-1.5 text-gray-400 hover:text-red-600 rounded hover:bg-red-50 shrink-0"
                  title="Delete file"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
