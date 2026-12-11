import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/hooks/useAuth';
import { AppShell } from '@/components/layout/AppShell';
import { ProtectedRoute } from '@/components/layout/ProtectedRoute';

import { LandingPage } from '@/pages/LandingPage';
import { RegisterPage } from '@/pages/RegisterPage';
import { LoginPage } from '@/pages/LoginPage';
import { ForgotPasswordPage } from '@/pages/ForgotPasswordPage';
import { DashboardPage } from '@/dashboard/DashboardPage';
import { NewWorkspacePage } from '@/pages/NewWorkspacePage';
import { WorkspacesPage } from '@/pages/WorkspacesPage';
import { UploadWorkspacePage } from '@/upload/UploadWorkspacePage';
import { DocumentAnalysisPage } from '@/pages/DocumentAnalysisPage';
import { ActionBoardPage } from '@/action-board/ActionBoardPage';
import { ConflictsPage } from '@/conflicts/ConflictsPage';
import { ApprovalsPage } from '@/approvals/ApprovalsPage';
import { AgentActivityPage } from '@/agents/AgentActivityPage';
import { EmailDraftsPage } from '@/pages/EmailDraftsPage';
import { CalendarPage } from '@/pages/CalendarPage';
import { ExecutionHistoryPage } from '@/pages/ExecutionHistoryPage';
import { IntegrationsPage } from '@/integrations/IntegrationsPage';
import { SettingsPage } from '@/pages/SettingsPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: 1,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            {/* Public routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />

            {/* Protected workspace routes */}
            <Route element={<ProtectedRoute />}>
              <Route element={<AppShell />}>
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/workspaces/new" element={<NewWorkspacePage />} />
                <Route path="/workspaces" element={<WorkspacesPage />} />
                <Route path="/workspaces/:workspaceId/upload" element={<UploadWorkspacePage />} />
                <Route path="/upload" element={<UploadWorkspacePage />} />
                <Route path="/workspaces/:workspaceId/analysis" element={<DocumentAnalysisPage />} />
                <Route path="/analysis" element={<DocumentAnalysisPage />} />
                <Route path="/action-board" element={<ActionBoardPage />} />
                <Route path="/conflicts" element={<ConflictsPage />} />
                <Route path="/approvals" element={<ApprovalsPage />} />
                <Route path="/agents" element={<AgentActivityPage />} />
                <Route path="/email-drafts" element={<EmailDraftsPage />} />
                <Route path="/calendar" element={<CalendarPage />} />
                <Route path="/history" element={<ExecutionHistoryPage />} />
                <Route path="/integrations" element={<IntegrationsPage />} />
                <Route path="/settings" element={<SettingsPage />} />
              </Route>
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
