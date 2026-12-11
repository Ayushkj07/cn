import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, FileSearch, ShieldAlert } from 'lucide-react';
import { api } from '@/services/api';
import { Badge, riskTone, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner } from '@/components/ui/Feedback';

export function DocumentAnalysisPage() {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const navigate = useNavigate();

  const { data: workspaces } = useQuery({
    queryKey: ['workspaces'],
    queryFn: api.listWorkspaces,
  });

  const activeWorkspaceId = workspaceId || workspaces?.[0]?.id;

  const { data: session, isLoading, error, refetch } = useQuery({
    queryKey: ['session-status', activeWorkspaceId],
    queryFn: () => api.getSessionStatus(activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  if (!activeWorkspaceId) {
    return (
      <EmptyState
        icon={FileSearch}
        title="No workspace selected"
        description="Create a workspace and run autonomous analysis to inspect document understanding."
        action={<Link to="/workspaces/new"><Button>Create Workspace</Button></Link>}
      />
    );
  }

  const snapshot = session?.context_snapshot as Record<string, unknown> | null;
  const missingInfo = (snapshot?.missing_information as string[] | undefined) || [];
  const sourceRefs = (snapshot?.source_references as Array<{ source_file: string; document_type: string; location: string; excerpt: string }> | undefined) || [];
  const confidence = snapshot?.confidence_assessment as { overall_clarity?: number; explanation?: string; security_warnings?: Array<{ filename: string; note: string }> } | undefined;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Link to={`/workspaces/${activeWorkspaceId}/upload`} className="text-gray-500 hover:text-gray-900">
              <ArrowLeft className="h-4 w-4" />
            </Link>
            <h1 className="text-xl font-semibold text-gray-900">
              Document Analysis {session?.workspace ? `— ${session.workspace.name}` : ''}
            </h1>
          </div>
          <p className="text-sm text-gray-500 mt-0.5">
            Structured Context Snapshot, entities, missing information, and Planner execution steps.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {workspaces && workspaces.length > 1 && (
            <select
              value={activeWorkspaceId}
              onChange={(e) => navigate(`/workspaces/${e.target.value}/analysis`)}
              className="text-sm border border-gray-300 rounded-md px-2.5 py-1.5 bg-white"
            >
              {workspaces.map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </select>
          )}
          <Link to="/action-board">
            <Button variant="outline">Open Action Board</Button>
          </Link>
        </div>
      </div>

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}

      {isLoading ? (
        <Card className="p-8 text-center text-sm text-gray-500">Loading document analysis...</Card>
      ) : !session || !snapshot ? (
        <EmptyState
          icon={FileSearch}
          title="No analysis run yet"
          description="Upload files in this workspace and click Run Autonomous Analysis to generate a Context Snapshot and execution plan."
          action={
            <Link to={`/workspaces/${activeWorkspaceId}/upload`}>
              <Button>Go to Upload Workspace</Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-6">
          {confidence?.security_warnings && confidence.security_warnings.length > 0 && (
            <div className="p-4 rounded-md bg-amber-50 border border-amber-200 flex items-start gap-2.5 text-sm text-amber-900">
              <ShieldAlert className="h-4 w-4 text-amber-600 mt-0.5 shrink-0" />
              <div>
                <p className="font-semibold">Prompt-Injection Guard Triggered</p>
                <p className="text-xs mt-0.5">
                  Instruction-like text inside uploaded files was quarantined inside untrusted data tags and ignored.
                </p>
              </div>
            </div>
          )}

          {/* Context Snapshot Summary */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <Card className="p-5 lg:col-span-2 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-gray-900">Observer Context Snapshot</h2>
                <Badge tone="purple">{String(snapshot.document_type || 'mixed')}</Badge>
              </div>
              <div>
                <span className="text-xs font-medium text-gray-500 uppercase">Implied Goal</span>
                <p className="text-sm font-medium text-gray-900 mt-0.5">{String(snapshot.goal || 'Not specified')}</p>
              </div>
              <div>
                <span className="text-xs font-medium text-gray-500 uppercase">Summary</span>
                <p className="text-sm text-gray-700 mt-0.5 leading-relaxed">{String(snapshot.summary || '')}</p>
              </div>
              {confidence?.explanation && (
                <div className="p-3 rounded bg-gray-50 border border-gray-200 text-xs text-gray-700">
                  <span className="font-semibold">Evidence Clarity ({typeof confidence.overall_clarity === 'number' ? `${Math.round(confidence.overall_clarity * 100)}%` : 'Assessed'}): </span>
                  {confidence.explanation}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-3">
              <h2 className="text-sm font-semibold text-gray-900">Missing Information</h2>
              {missingInfo.length === 0 ? (
                <p className="text-xs text-gray-500">No missing information gaps reported.</p>
              ) : (
                <ul className="space-y-2 text-xs text-amber-800">
                  {missingInfo.map((m, i) => (
                    <li key={i} className="p-2 rounded bg-amber-50 border border-amber-200">{m}</li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          {/* Planner Execution Plan */}
          <Card className="p-5">
            <h2 className="text-sm font-semibold text-gray-900 mb-4">Planner Execution Plan</h2>
            {session.execution_plan.length === 0 ? (
              <p className="text-sm text-gray-500">No execution plan steps recorded.</p>
            ) : (
              <div className="space-y-3">
                {session.execution_plan.map((step) => (
                  <div key={step.id} className="p-3.5 rounded-md border border-gray-200 bg-gray-50/50 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-mono font-semibold text-brand-700">Step {step.step_number}</span>
                        <span className="text-sm font-semibold text-gray-900">{step.action_name}</span>
                        <Badge tone={riskTone(step.risk_level)}>{step.risk_level} RISK</Badge>
                        {step.requires_approval && <Badge tone="amber">Approval Required</Badge>}
                      </div>
                      <p className="text-xs text-gray-600 mt-1">{step.description}</p>
                      <p className="text-xs text-gray-500 mt-0.5">Reason: {step.reason}</p>
                    </div>
                    <Badge tone={statusTone(step.status)}>{step.status}</Badge>
                  </div>
                ))}
              </div>
            )}
          </Card>

          {/* Entities & Source References */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card className="p-5">
              <h2 className="text-sm font-semibold text-gray-900 mb-3">Extracted People &amp; Organizations</h2>
              {session.entities.length === 0 ? (
                <p className="text-xs text-gray-500">No entities extracted.</p>
              ) : (
                <div className="divide-y divide-gray-200">
                  {session.entities.map((ent) => (
                    <div key={ent.id} className="py-2.5 flex items-start justify-between gap-2 text-xs">
                      <div>
                        <span className="font-semibold text-gray-900">{ent.name}</span>
                        {ent.role_or_context && <span className="text-gray-500 ml-1.5">· {ent.role_or_context}</span>}
                        {ent.source_file && (
                          <p className="text-gray-400 mt-0.5">{ent.source_file} ({ent.source_reference})</p>
                        )}
                      </div>
                      <Badge tone="neutral">{ent.entity_type}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-5">
              <h2 className="text-sm font-semibold text-gray-900 mb-3">Source References</h2>
              {sourceRefs.length === 0 ? (
                <p className="text-xs text-gray-500">No source citations attached.</p>
              ) : (
                <div className="space-y-2.5">
                  {sourceRefs.map((ref, idx) => (
                    <div key={idx} className="p-2.5 rounded border border-gray-200 bg-gray-50 text-xs">
                      <div className="flex items-center justify-between font-medium text-gray-900">
                        <span>{ref.source_file}</span>
                        <span className="text-gray-500">{ref.location}</span>
                      </div>
                      <p className="text-gray-600 mt-1">{ref.excerpt}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
