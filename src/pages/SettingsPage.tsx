import React, { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { CheckCircle2, Save, XCircle } from 'lucide-react';
import { api } from '@/services/api';
import { Button } from '@/components/ui/Button';
import { Card, ErrorBanner, SuccessBanner } from '@/components/ui/Feedback';

export function SettingsPage() {
  const [fullName, setFullName] = useState('');
  const [timezone, setTimezone] = useState('UTC');
  const [saved, setSaved] = useState(false);

  const { data: profile, error: profileError } = useQuery({
    queryKey: ['profile'],
    queryFn: api.getProfile,
  });

  const { data: sysStatus } = useQuery({
    queryKey: ['system-status'],
    queryFn: api.getSystemStatus,
  });

  useEffect(() => {
    if (profile) {
      setFullName(profile.full_name || '');
      setTimezone(profile.default_timezone || 'UTC');
    }
  }, [profile]);

  const updateMutation = useMutation({
    mutationFn: () => api.updateProfile({ full_name: fullName, default_timezone: timezone }),
    onSuccess: () => setSaved(true),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    updateMutation.mutate();
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-gray-900">Settings</h1>
        <p className="text-sm text-gray-500 mt-0.5">
          Manage your profile preferences and inspect real-time backend service configuration.
        </p>
      </div>

      {profileError && <ErrorBanner message={(profileError as Error).message} />}
      {updateMutation.error && <ErrorBanner message={(updateMutation.error as Error).message} />}
      {saved && <SuccessBanner message="Profile preferences saved to PostgreSQL." />}

      <Card className="p-6">
        <h2 className="text-sm font-semibold text-gray-900 mb-4">User Profile</h2>
        <form onSubmit={handleSubmit} className="space-y-4 text-sm">
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Email</label>
            <input
              type="text"
              disabled
              value={profile?.email || ''}
              className="w-full px-3 py-2 border border-gray-200 rounded-md bg-gray-50 text-gray-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Full Name</label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Default Timezone</label>
            <input
              type="text"
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              placeholder="e.g., UTC or America/New_York"
              className="w-full px-3 py-2 border border-gray-300 rounded-md"
            />
          </div>
          <div className="flex justify-end">
            <Button type="submit" loading={updateMutation.isPending}>
              <Save className="h-4 w-4" />
              Save Preferences
            </Button>
          </div>
        </form>
      </Card>

      <Card className="p-6 space-y-4">
        <h2 className="text-sm font-semibold text-gray-900">Backend &amp; AI Configuration Status</h2>
        {sysStatus ? (
          <div className="space-y-2.5 text-xs">
            {[
              { label: 'PostgreSQL Database (DATABASE_URL)', ok: sysStatus.database_configured },
              { label: 'Supabase Authentication', ok: sysStatus.supabase_auth_configured },
              { label: 'Supabase Storage', ok: sysStatus.supabase_storage_configured },
              { label: `Multimodal AI (${sysStatus.ai_provider} · ${sysStatus.ai_model})`, ok: sysStatus.ai_configured },
              { label: 'Google OAuth 2.0 (Gmail & Calendar)', ok: sysStatus.google_oauth_configured },
            ].map((row) => (
              <div key={row.label} className="flex items-center justify-between p-2.5 rounded bg-gray-50 border border-gray-200">
                <span className="font-medium text-gray-800">{row.label}</span>
                {row.ok ? (
                  <span className="inline-flex items-center gap-1 text-sage-700 font-medium">
                    <CheckCircle2 className="h-4 w-4" /> Configured
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-red-700 font-medium">
                    <XCircle className="h-4 w-4" /> Missing
                  </span>
                )}
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-gray-500">Checking backend status...</p>
        )}
      </Card>
    </div>
  );
}
