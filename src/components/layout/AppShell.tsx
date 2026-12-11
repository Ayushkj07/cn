import { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Calendar,
  CheckSquare,
  FolderKanban,
  FolderPlus,
  History,
  Kanban,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  Plug,
  Settings,
  X,
} from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/hooks/useAuth';
import { useRealtimeSync } from '@/hooks/useRealtime';
import { api } from '@/services/api';

const NAV_ITEMS = [
  { label: 'Dashboard', to: '/dashboard', icon: LayoutDashboard },
  { label: 'New Workspace', to: '/workspaces/new', icon: FolderPlus },
  { label: 'My Workspaces', to: '/workspaces', icon: FolderKanban },
  { label: 'Action Board', to: '/action-board', icon: Kanban },
  { label: 'Conflicts', to: '/conflicts', icon: AlertTriangle },
  { label: 'Approvals', to: '/approvals', icon: CheckSquare },
  { label: 'Agent Activity', to: '/agents', icon: Activity },
  { label: 'Email Drafts', to: '/email-drafts', icon: Mail },
  { label: 'Calendar', to: '/calendar', icon: Calendar },
  { label: 'Execution History', to: '/history', icon: History },
  { label: 'Integrations', to: '/integrations', icon: Plug },
  { label: 'Settings', to: '/settings', icon: Settings },
];

export function AppShell() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  useRealtimeSync();

  const { data: systemStatus } = useQuery({
    queryKey: ['system-status'],
    queryFn: api.getSystemStatus,
    retry: false,
  });

  const handleSignOut = async () => {
    await signOut();
    navigate('/login');
  };

  const sidebarContent = (
    <div className="flex flex-col h-full bg-gray-50 border-r border-gray-200 w-60">
      <div className="h-14 px-4 flex items-center justify-between border-b border-gray-200 bg-white">
        <NavLink to="/dashboard" className="flex items-center gap-2.5">
          <div className="h-7 w-7 rounded-md bg-brand-600 text-white flex items-center justify-center font-semibold text-xs">
            CD
          </div>
          <span className="font-semibold text-sm tracking-tight text-gray-900">ContextDrop</span>
        </NavLink>
        <button
          onClick={() => setMobileOpen(false)}
          className="lg:hidden p-1 text-gray-500 hover:text-gray-800"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/workspaces'}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-2.5 py-2 rounded-md text-sm transition-colors ${
                  isActive
                    ? 'bg-white text-brand-700 font-medium border border-gray-200 shadow-subtle'
                    : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100/80 border border-transparent'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="p-3 border-t border-gray-200 bg-white space-y-2.5">
        {systemStatus && systemStatus.missing_configurations.length > 0 && (
          <NavLink
            to="/settings"
            className="block px-2.5 py-1.5 rounded bg-amber-50 border border-amber-200 text-xs text-amber-800 hover:bg-amber-100/60"
          >
            {systemStatus.missing_configurations.length} config item(s) missing
          </NavLink>
        )}
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-xs font-medium text-gray-900 truncate">
              {user?.user_metadata?.full_name || user?.email || 'Authenticated User'}
            </p>
            <p className="text-[11px] text-gray-500 truncate">{user?.email}</p>
          </div>
          <button
            onClick={handleSignOut}
            title="Sign out"
            className="p-1.5 rounded hover:bg-gray-100 text-gray-500 hover:text-gray-900"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-white text-gray-900">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block shrink-0">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="relative z-10">{sidebarContent}</div>
          <div className="flex-1 bg-gray-900/20" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-gray-200 bg-white px-4 lg:px-6 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded border border-gray-200 text-gray-600 hover:bg-gray-50"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="text-xs font-medium text-gray-500">
              Just Drop It. AI Understands It. Work Gets Done.
            </span>
          </div>
          <div className="flex items-center gap-2">
            {systemStatus && (
              <span
                className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded border ${
                  systemStatus.ai_configured
                    ? 'bg-sage-50 text-sage-700 border-sage-100'
                    : 'bg-amber-50 text-amber-800 border-amber-200'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    systemStatus.ai_configured ? 'bg-sage-600' : 'bg-amber-500'
                  }`}
                />
                {systemStatus.ai_configured
                  ? `${systemStatus.ai_provider} (${systemStatus.ai_model})`
                  : 'AI Key Required'}
              </span>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 bg-gray-50/40 overflow-y-auto">
          <div className="max-w-7xl mx-auto">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
