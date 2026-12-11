import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '@/hooks/useAuth';
import { Button } from '@/components/ui/Button';
import { ErrorBanner, SuccessBanner } from '@/components/ui/Feedback';

export function ForgotPasswordPage() {
  const { resetPassword, isConfigured } = useAuth();
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSent(false);
    setLoading(true);
    const res = await resetPassword(email);
    setLoading(false);
    if (res.error) {
      setError(res.error);
    } else {
      setSent(true);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col justify-center py-12 px-4 sm:px-6">
      <div className="sm:mx-auto sm:w-full sm:max-w-md">
        <Link to="/" className="flex items-center justify-center gap-2 mb-6">
          <div className="h-8 w-8 rounded-md bg-brand-600 text-white flex items-center justify-center font-semibold text-xs">
            CD
          </div>
          <span className="font-semibold text-lg text-gray-900">ContextDrop</span>
        </Link>
        <div className="bg-white border border-gray-200 rounded-lg shadow-card p-6 sm:p-8">
          <h1 className="text-xl font-semibold text-gray-900">Reset your password</h1>
          <p className="text-sm text-gray-500 mt-1">
            Enter your account email and we will send a Supabase password recovery link.
          </p>

          {!isConfigured && (
            <div className="mt-4">
              <ErrorBanner message="Supabase Auth is not configured in frontend/.env." />
            </div>
          )}
          {error && <div className="mt-4"><ErrorBanner message={error} /></div>}
          {sent && (
            <div className="mt-4">
              <SuccessBanner message="Password reset email sent. Check your inbox." />
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full px-3 py-2 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-brand-600/30 focus:border-brand-600"
              />
            </div>
            <Button type="submit" loading={loading} className="w-full">
              Send Reset Link
            </Button>
          </form>

          <p className="mt-5 text-center text-xs text-gray-500">
            Remembered it?{' '}
            <Link to="/login" className="text-brand-700 font-medium hover:underline">
              Back to sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
