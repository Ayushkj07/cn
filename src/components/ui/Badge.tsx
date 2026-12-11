import React from 'react';

type BadgeTone = 'neutral' | 'purple' | 'green' | 'amber' | 'red' | 'blue';

const TONES: Record<BadgeTone, string> = {
  neutral: 'bg-gray-100 text-gray-700 border-gray-200',
  purple: 'bg-brand-50 text-brand-700 border-brand-200',
  green: 'bg-sage-50 text-sage-700 border-sage-100',
  amber: 'bg-amber-50 text-amber-800 border-amber-200',
  red: 'bg-red-50 text-red-700 border-red-200',
  blue: 'bg-slate-100 text-slate-700 border-slate-200',
};

export function Badge({
  children,
  tone = 'neutral',
  className = '',
}: {
  children: React.ReactNode;
  tone?: BadgeTone;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded border ${TONES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export function priorityTone(priority: string): BadgeTone {
  switch (priority) {
    case 'Critical':
      return 'red';
    case 'High':
      return 'amber';
    case 'Medium':
      return 'purple';
    default:
      return 'neutral';
  }
}

export function riskTone(risk: string): BadgeTone {
  switch (risk) {
    case 'HIGH':
      return 'red';
    case 'MEDIUM':
      return 'amber';
    default:
      return 'green';
  }
}

export function statusTone(status: string): BadgeTone {
  const s = status.toLowerCase();
  if (s === 'done' || s === 'completed' || s === 'connected' || s === 'sent' || s === 'created' || s === 'executed') {
    return 'green';
  }
  if (s === 'failed' || s === 'rejected' || s === 'error' || s === 'unresolved') {
    return 'red';
  }
  if (s === 'awaiting_review' || s === 'awaiting approval' || s === 'pending' || s === 'ready for review') {
    return 'amber';
  }
  if (s === 'processing' || s === 'executing' || s === 'observing' || s === 'planning' || s === 'running') {
    return 'purple';
  }
  return 'neutral';
}
