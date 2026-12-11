import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Calendar, Mail, Plug, Unplug } from 'lucide-react';
import { api } from '@/services/api';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, ErrorBanner, SuccessBanner } from '@/components/ui/Feedback';

export function IntegrationsPage() {
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const [banner, setBanner] = useState<string | null>(null);
  const [oauthErr, setOauthErr] = useState<string | null>(null);

  useEffect(() => {
    const connected = searchParams.get('connected');
    const err = searchParams.get('oauth_error');
    if (connected) setBanner(`Connected ${connected} successfully via Google OAuth 2.0.`);
    if (err) setOauthErr(`Google OAuth failed: ${err}`);
  }, [searchParams]);

  const { data: integrations, isLoading, error, refetch } = useQuery({
    queryKey: ['integrations'],
    queryFn: api.listIntegrations,
  });

  const connectMutation = useMutation({
    mutationFn: (provider: 'gmail' | 'google_calendar' | 'google_all') =>
      api.connectGoogle(provider),
    onSuccess: (res) => {
      window.location.href = res.authorization_url;
    },
  });

  const disconnectMutation = useMutation({
    mutationFn: (provider: 'gmail' | 'google_calendar') => api.disconnectIntegration(provider),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['integrations'] });
    },
  });

  const gmail = (integrations || []).find((i) => i.provider === 'gmail');
  const calendar = (integrations || []).find((i) => i.provider === 'google_calendar');
  const oauthConfigured = gmail?.oauth_configured || calendar?.oauth_configured;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Integrations</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Connect Gmail and Google Calendar with OAuth 2.0. Tokens are encrypted at rest on the backend.
          </p>
        </div>
        <Button
          variant="outline"
          loading={connectMutation.isPending}
          disabled={!oauthConfigured}
          onClick={() => connectMutation.mutate('google_all')}
        >
          <Plug className="h-4 w-4" />
          Connect Gmail + Calendar
        </Button>
      </div>

      {banner && <SuccessBanner message={banner} />}
      {oauthErr && <ErrorBanner message={oauthErr} />}
      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}
      {connectMutation.error && <ErrorBanner message={(connectMutation.error as Error).message} />}

      {!isLoading && !oauthConfigured && (
        <div className="p-4 rounded-md bg-amber-50 border border-amber-200 text-xs text-amber-900">
          Google OAuth 2.0 credentials are not configured on the backend. Set{' '}
          <code className="font-mono">GOOGLE_CLIENT_ID</code>,{' '}
          <code className="font-mono">GOOGLE_CLIENT_SECRET</code>, and{' '}
          <code className="font-mono">TOKEN_ENCRYPTION_KEY</code> in <code className="font-mono">.env</code> to enable OAuth sign-in.
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {[
          {
            key: 'gmail' as const,
            title: 'Gmail API',
            desc: 'Send human-approved email drafts directly from your authenticated Google account.',
            icon: Mail,
            data: gmail,
          },
          {
            key: 'google_calendar' as const,
            title: 'Google Calendar API',
            desc: 'Create approved calendar events from extracted deadlines with duplicate prevention.',
            icon: Calendar,
            data: calendar,
          },
        ].map((item) => {
          const Icon = item.icon;
          const isConnected = item.data?.status === 'connected';
          return (
            <Card key={item.key} className="p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <div className="h-9 w-9 rounded bg-brand-50 border border-brand-200 flex items-center justify-center text-brand-700">
                      <Icon className="h-4 w-4" />
                    </div>
                    <div>
                      <h2 className="text-sm font-semibold text-gray-900">{item.title}</h2>
                      <p className="text-xs text-gray-500 mt-0.5">{item.desc}</p>
                    </div>
                  </div>
                  <Badge tone={statusTone(item.data?.status || 'disconnected')}>
                    {item.data?.status || 'disconnected'}
                  </Badge>
                </div>

                {item.data?.account_email && (
                  <p className="text-xs text-gray-700 mt-3">
                    Connected account: <span className="font-medium">{item.data.account_email}</span>
                  </p>
                )}
                {item.data?.scopes && item.data.scopes.length > 0 && (
                  <p className="text-[11px] text-gray-500 mt-1 break-all">
                    Scopes: {item.data.scopes.join(', ')}
                  </p>
                )}
                {item.data?.last_error && (
                  <p className="text-xs text-red-600 mt-2 bg-red-50 border border-red-200 rounded p-2">
                    {item.data.last_error}
                  </p>
                )}
              </div>

              <div className="pt-3 border-t border-gray-200 flex justify-end gap-2">
                {isConnected ? (
                  <Button
                    size="sm"
                    variant="outline"
                    loading={disconnectMutation.isPending}
                    onClick={() => disconnectMutation.mutate(item.key)}
                  >
                    <Unplug className="h-3.5 w-3.5" />
                    Disconnect
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    loading={connectMutation.isPending}
                    disabled={!oauthConfigured}
                    onClick={() => connectMutation.mutate(item.key)}
                  >
                    <Plug className="h-3.5 w-3.5" />
                    Connect {item.title}
                  </Button>
                )}
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
