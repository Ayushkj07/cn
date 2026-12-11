import React from 'react';
import { AlertCircle, CheckCircle2 } from 'lucide-react';

export function Card({
  children,
  className = '',
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`bg-white border border-gray-200 rounded-lg shadow-subtle ${className}`}>
      {children}
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-12 px-6 bg-gray-50/70 border border-dashed border-gray-200 rounded-lg">
      <div className="h-10 w-10 rounded-md bg-white border border-gray-200 flex items-center justify-center text-gray-500 mb-3 shadow-subtle">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="text-sm font-semibold text-gray-900">{title}</h3>
      <p className="text-sm text-gray-500 max-w-md mt-1">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex items-start justify-between gap-3 p-3.5 bg-red-50 border border-red-200 rounded-md text-sm text-red-800">
      <div className="flex items-start gap-2.5">
        <AlertCircle className="h-4 w-4 text-red-600 mt-0.5 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="text-xs font-medium text-red-700 hover:text-red-900 underline shrink-0"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function SuccessBanner({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2.5 p-3.5 bg-sage-50 border border-sage-100 rounded-md text-sm text-sage-700">
      <CheckCircle2 className="h-4 w-4 text-sage-600 mt-0.5 shrink-0" />
      <span>{message}</span>
    </div>
  );
}
