import { useQuery } from '@tanstack/react-query';
import { Activity, Bot, Cpu, Eye } from 'lucide-react';
import { api } from '@/services/api';
import type { AgentLogItem } from '@/types/api';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Card, EmptyState, ErrorBanner } from '@/components/ui/Feedback';

const AGENTS = [
  {
    name: 'OBSERVER' as const,
    title: 'Observer Agent',
    subtitle: 'Reading documents, extracting info, identifying people & dates',
    icon: Eye,
  },
  {
    name: 'PLANNER' as const,
    title: 'Planner Agent',
    subtitle: 'Creating execution plans, prioritizing tasks, detecting conflicts',
    icon: Cpu,
  },
  {
    name: 'EXECUTOR' as const,
    title: 'Executor Agent',
    subtitle: 'Executing safe actions, preparing emails, waiting for approvals',
    icon: Bot,
  },
];

export function AgentActivityPage() {
  const { data: logs, isLoading, error, refetch } = useQuery({
    queryKey: ['agent-activity'],
    queryFn: () => api.listAgentActivity(),
    refetchInterval: 4000,
  });

  const latestByAgent = (agentName: string): AgentLogItem | undefined =>
    (logs || []).find((l) => l.agent_name === agentName);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Agent Activity Monitor</h1>
        <p className="text-sm text-gray-500 mt-0.5">
          Real-time agent execution states and backend operation logs. Never simulated.
        </p>
      </div>

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}

      {/* Live 3-Agent Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {AGENTS.map((agent) => {
          const Icon = agent.icon;
          const latest = latestByAgent(agent.name);
          const status = latest?.status || 'Idle';
          return (
            <Card key={agent.name} className="p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="h-8 w-8 rounded bg-brand-50 border border-brand-200 flex items-center justify-center text-brand-700">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <h2 className="text-sm font-semibold text-gray-900">{agent.title}</h2>
                    <p className="text-[11px] text-gray-500">{agent.subtitle}</p>
                  </div>
                </div>
                <Badge tone={statusTone(status)}>{status}</Badge>
              </div>
              <div className="text-xs bg-gray-50 border border-gray-200 rounded p-2.5 space-y-1">
                <p className="font-medium text-gray-800">
                  {latest ? latest.operation : 'Waiting for workspace analysis'}
                </p>
                {latest?.started_at && (
                  <p className="text-gray-500">Started: {new Date(latest.started_at).toLocaleString()}</p>
                )}
                {latest?.completed_at && (
                  <p className="text-gray-500">Completed: {new Date(latest.completed_at).toLocaleString()}</p>
                )}
                {latest?.error_details && (
                  <p className="text-red-600">Error: {latest.error_details}</p>
                )}
              </div>
            </Card>
          );
        })}
      </div>

      {/* Detailed Execution Logs */}
      <Card className="p-5">
        <h2 className="text-sm font-semibold text-gray-900 mb-4">Agent Execution Log Stream</h2>
        {isLoading ? (
          <p className="text-sm text-gray-500 py-6">Loading logs...</p>
        ) : !logs || logs.length === 0 ? (
          <EmptyState
            icon={Activity}
            title="No agent activity recorded yet"
            description="Run Autonomous Analysis on a workspace to observe real Observer, Planner, and Executor logs."
          />
        ) : (
          <div className="divide-y divide-gray-200">
            {logs.map((log) => (
              <div key={log.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold text-brand-700">{log.agent_name}</span>
                    <Badge tone={statusTone(log.status)}>{log.status}</Badge>
                    <span className="text-gray-400">{new Date(log.started_at).toLocaleString()}</span>
                  </div>
                  <p className="text-sm text-gray-800">{log.operation}</p>
                  {log.error_details && <p className="text-red-600">{log.error_details}</p>}
                </div>
                {log.details && Object.keys(log.details).length > 0 && (
                  <pre className="text-[11px] font-mono bg-gray-50 border border-gray-200 rounded px-2 py-1 text-gray-600 max-w-xs overflow-x-auto">
                    {JSON.stringify(log.details)}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
