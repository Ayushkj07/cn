import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, Calendar, Check, ExternalLink, Save } from 'lucide-react';
import { api } from '@/services/api';
import type { CalendarEventItem } from '@/types/api';
import { Badge, statusTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, EmptyState, ErrorBanner, SuccessBanner } from '@/components/ui/Feedback';

export function CalendarPage() {
  const queryClient = useQueryClient();
  const [edits, setEdits] = useState<
    Record<string, { title: string; event_date: string; event_time: string; description: string; calendar_id: string }>
  >({});
  const [createdBanner, setCreatedBanner] = useState<string | null>(null);

  const { data: events, isLoading, error, refetch } = useQuery({
    queryKey: ['calendar-events'],
    queryFn: () => api.listCalendarEvents(),
  });

  const { data: integrations } = useQuery({
    queryKey: ['integrations'],
    queryFn: api.listIntegrations,
  });

  const calIntegration = (integrations || []).find((i) => i.provider === 'google_calendar');
  const calConnected = calIntegration?.status === 'connected';

  const { data: userCalendars } = useQuery({
    queryKey: ['google-calendars'],
    queryFn: api.listUserCalendars,
    enabled: calConnected,
    retry: false,
  });

  const getEditable = (ev: CalendarEventItem) =>
    edits[ev.id] || {
      title: ev.title,
      event_date: ev.event_date,
      event_time: ev.event_time || '',
      description: ev.description || '',
      calendar_id: ev.calendar_id || 'primary',
    };

  const saveMutation = useMutation({
    mutationFn: (ev: CalendarEventItem) => {
      const val = getEditable(ev);
      return api.updateCalendarEvent(ev.id, {
        title: val.title,
        event_date: val.event_date,
        event_time: val.event_time || undefined,
        description: val.description,
        calendar_id: val.calendar_id,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['calendar-events'] });
    },
  });

  const approveMutation = useMutation({
    mutationFn: (approvalId: string) => api.approveAction(approvalId, {}),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['calendar-events'] });
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });

  const createEventMutation = useMutation({
    mutationFn: (eventId: string) => api.createCalendarEvent(eventId),
    onSuccess: (created) => {
      setCreatedBanner(`Created Google Calendar event '${created.title}' (${created.google_event_id}).`);
      queryClient.invalidateQueries({ queryKey: ['calendar-events'] });
      queryClient.invalidateQueries({ queryKey: ['execution-history'] });
      queryClient.invalidateQueries({ queryKey: ['approvals'] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900">Calendar Management</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Preview extracted deadlines, supply missing times explicitly, approve, and create Google Calendar events.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone={calConnected ? 'green' : 'amber'}>
            {calConnected ? `Google Calendar connected (${calIntegration?.account_email})` : 'Google Calendar not connected'}
          </Badge>
          {!calConnected && (
            <Link to="/integrations">
              <Button size="sm" variant="outline">Connect Calendar</Button>
            </Link>
          )}
        </div>
      </div>

      {error && <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />}
      {saveMutation.error && <ErrorBanner message={(saveMutation.error as Error).message} />}
      {approveMutation.error && <ErrorBanner message={(approveMutation.error as Error).message} />}
      {createEventMutation.error && <ErrorBanner message={(createEventMutation.error as Error).message} />}
      {createdBanner && <SuccessBanner message={createdBanner} />}

      {isLoading ? (
        <Card className="p-8 text-center text-sm text-gray-500">Loading calendar suggestions...</Card>
      ) : !events || events.length === 0 ? (
        <EmptyState
          icon={Calendar}
          title="No calendar events suggested"
          description="Deadlines extracted from uploaded documents appear here as calendar previews requiring your review."
        />
      ) : (
        <div className="space-y-4">
          {events.map((ev) => {
            const val = getEditable(ev);
            const locked = ev.status === 'created';
            return (
              <Card key={ev.id} className="p-5 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <h2 className="text-sm font-semibold text-gray-900">{ev.title}</h2>
                    <Badge tone={statusTone(ev.status)}>{ev.status}</Badge>
                    {ev.missing_time && <Badge tone="amber">Time missing — input required</Badge>}
                  </div>
                  <span className="text-xs text-gray-500">Duration: {ev.duration_minutes} min · {ev.timezone}</span>
                </div>

                {ev.missing_time && (
                  <div className="p-3 rounded bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-center gap-2">
                    <AlertCircle className="h-4 w-4 text-amber-600 shrink-0" />
                    <span>
                      Only a date was found in the source document. ContextDrop never invents times — please specify HH:MM (e.g., 14:00) and save before creating the event.
                    </span>
                  </div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-sm">
                  <div className="md:col-span-2">
                    <label className="block text-xs font-medium text-gray-700 mb-1">Event Title</label>
                    <input
                      type="text"
                      disabled={locked}
                      value={val.title}
                      onChange={(e) => setEdits((p) => ({ ...p, [ev.id]: { ...val, title: e.target.value } }))}
                      className="w-full px-3 py-1.5 border border-gray-300 rounded-md disabled:bg-gray-50"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Date (YYYY-MM-DD)</label>
                    <input
                      type="text"
                      disabled={locked}
                      value={val.event_date}
                      onChange={(e) => setEdits((p) => ({ ...p, [ev.id]: { ...val, event_date: e.target.value } }))}
                      className="w-full px-3 py-1.5 border border-gray-300 rounded-md disabled:bg-gray-50"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Time (HH:MM)</label>
                    <input
                      type="time"
                      disabled={locked}
                      value={val.event_time}
                      onChange={(e) => setEdits((p) => ({ ...p, [ev.id]: { ...val, event_time: e.target.value } }))}
                      className="w-full px-3 py-1.5 border border-gray-300 rounded-md disabled:bg-gray-50"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
                  <div className="md:col-span-2">
                    <label className="block text-xs font-medium text-gray-700 mb-1">Description</label>
                    <input
                      type="text"
                      disabled={locked}
                      value={val.description}
                      onChange={(e) => setEdits((p) => ({ ...p, [ev.id]: { ...val, description: e.target.value } }))}
                      className="w-full px-3 py-1.5 border border-gray-300 rounded-md disabled:bg-gray-50"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Target Calendar</label>
                    <select
                      disabled={locked}
                      value={val.calendar_id}
                      onChange={(e) => setEdits((p) => ({ ...p, [ev.id]: { ...val, calendar_id: e.target.value } }))}
                      className="w-full px-3 py-1.5 border border-gray-300 rounded-md bg-white disabled:bg-gray-50"
                    >
                      <option value="primary">Primary Calendar</option>
                      {(userCalendars || []).map((c) => (
                        <option key={c.id} value={c.id}>{c.summary}</option>
                      ))}
                    </select>
                  </div>
                </div>

                {ev.api_error && (
                  <p className="text-xs text-red-600 bg-red-50 border border-red-200 rounded p-2">
                    Calendar API error: {ev.api_error}
                  </p>
                )}

                {ev.google_html_link && (
                  <a
                    href={ev.google_html_link}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-brand-700 hover:underline"
                  >
                    Open in Google Calendar <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}

                {!locked && (
                  <div className="flex flex-wrap justify-end gap-2 pt-2 border-t border-gray-200">
                    <Button
                      size="sm"
                      variant="outline"
                      loading={saveMutation.isPending}
                      onClick={() => saveMutation.mutate(ev)}
                    >
                      <Save className="h-3.5 w-3.5" />
                      Save Preview
                    </Button>
                    {ev.status === 'suggested' && ev.approval_id && (
                      <Button
                        size="sm"
                        variant="secondary"
                        loading={approveMutation.isPending}
                        onClick={() => approveMutation.mutate(ev.approval_id!)}
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve Event
                      </Button>
                    )}
                    <Button
                      size="sm"
                      loading={createEventMutation.isPending}
                      disabled={ev.missing_time || (ev.status !== 'approved' && ev.status !== 'failed')}
                      onClick={() => createEventMutation.mutate(ev.id)}
                    >
                      <Calendar className="h-3.5 w-3.5" />
                      Create in Google Calendar
                    </Button>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
