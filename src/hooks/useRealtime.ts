import { useEffect, useId } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { supabase } from '@/services/supabase';
import { useAuth } from '@/hooks/useAuth';

export function useRealtimeSync(workspaceId?: string) {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const instanceId = useId();

  useEffect(() => {
    if (!supabase || !user) return;

    const channelName = workspaceId
      ? `contextdrop-ws-${workspaceId}-${instanceId}`
      : `contextdrop-user-${user.id}-${instanceId}`;
    const channel = supabase
      .channel(channelName)
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'tasks' },
        () => {
          queryClient.invalidateQueries({ queryKey: ['tasks'] });
          queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
          if (workspaceId) queryClient.invalidateQueries({ queryKey: ['session-status', workspaceId] });
        }
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'conflicts' },
        () => {
          queryClient.invalidateQueries({ queryKey: ['conflicts'] });
          queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
          if (workspaceId) queryClient.invalidateQueries({ queryKey: ['session-status', workspaceId] });
        }
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'approvals' },
        () => {
          queryClient.invalidateQueries({ queryKey: ['approvals'] });
          queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
          if (workspaceId) queryClient.invalidateQueries({ queryKey: ['session-status', workspaceId] });
        }
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'agent_logs' },
        () => {
          queryClient.invalidateQueries({ queryKey: ['agent-activity'] });
          if (workspaceId) queryClient.invalidateQueries({ queryKey: ['session-status', workspaceId] });
        }
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'executions' },
        () => {
          queryClient.invalidateQueries({ queryKey: ['execution-history'] });
          queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
        }
      )
      .on(
        'postgres_changes',
        { event: '*', schema: 'public', table: 'workspaces' },
        () => {
          queryClient.invalidateQueries({ queryKey: ['workspaces'] });
          if (workspaceId) queryClient.invalidateQueries({ queryKey: ['session-status', workspaceId] });
        }
      )
      .subscribe();

    return () => {
      supabase?.removeChannel(channel);
    };
  }, [queryClient, user, workspaceId, instanceId]);
}
