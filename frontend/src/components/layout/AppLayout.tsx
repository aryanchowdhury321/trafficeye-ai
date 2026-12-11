import { useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  Bell,
  Camera,
  Car,
  FileBarChart2,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  Shield,
  Sun,
  Upload,
  Users,
  Video,
  X,
} from 'lucide-react';
import { logoutApi } from '../../api/auth';
import { useTrafficWebSocket } from '../../hooks/useTrafficWebSocket';
import { useAuthStore } from '../../store/authStore';
import { useRealtimeStore } from '../../store/realtimeStore';
import { useThemeStore } from '../../store/themeStore';
import type { UserRole } from '../../types/auth';
import { formatIST, formatViolationLabel } from '../../utils/format';
import { ToastContainer } from '../common/ToastContainer';

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  roles?: UserRole[];
}

const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/live', label: 'Live Monitor', icon: Video },
  { to: '/violations', label: 'Violations', icon: AlertTriangle },
  { to: '/vehicles', label: 'Vehicles', icon: Car },
  { to: '/cameras', label: 'Cameras', icon: Camera },
  { to: '/videos', label: 'Video Upload', icon: Upload },
  { to: '/analytics', label: 'Analytics', icon: Activity },
  { to: '/reports', label: 'Reports', icon: FileBarChart2 },
  { to: '/users', label: 'Users', icon: Users, roles: ['admin'] },
  { to: '/settings', label: 'Settings', icon: Settings, roles: ['admin'] },
  { to: '/audit-logs', label: 'Audit Log', icon: FileText, roles: ['admin'] },
];

export function AppLayout() {
  useTrafficWebSocket();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [alertsOpen, setAlertsOpen] = useState(false);
  const { user, clearSession } = useAuthStore();
  const { theme, toggleTheme } = useThemeStore();
  const { wsConnected, liveAlerts } = useRealtimeStore();
  const navigate = useNavigate();

  const handleLogout = async () => {
    try {
      await logoutApi();
    } catch {
      // Ignore API errors when clearing local JWT session
    } finally {
      clearSession();
      navigate('/login');
    }
  };

  const visibleNav = NAV_ITEMS.filter(
    (item) => !item.roles || (user && item.roles.includes(user.role)),
  );

  return (
    <div className="min-h-screen flex bg-slate-100 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 transform bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="h-16 flex items-center justify-between px-5 border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-blue-600 flex items-center justify-center text-white">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <div className="font-bold tracking-tight text-sm">TrafficEye AI</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">Control Room</div>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="p-3 space-y-1 overflow-y-auto h-[calc(100vh-4rem)]" aria-label="Main">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-blue-600 text-white'
                      : 'text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white/90 dark:bg-slate-900/90 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-4 lg:px-6 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span
              className={`inline-flex items-center gap-2 text-xs font-medium px-2.5 py-1 rounded-full border ${
                wsConnected
                  ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20'
                  : 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  wsConnected ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'
                }`}
              />
              {wsConnected ? 'Live Stream Connected' : 'Reconnecting...'}
            </span>
          </div>

          <div className="flex items-center gap-2 sm:gap-3 relative">
            <button
              type="button"
              aria-label="Alerts"
              onClick={() => setAlertsOpen((o) => !o)}
              className="relative p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
            >
              <Bell className="h-5 w-5" />
              {liveAlerts.length > 0 && (
                <span className="absolute top-1 right-1 h-2 w-2 rounded-full bg-rose-500" />
              )}
            </button>

            {alertsOpen && (
              <div className="absolute right-0 top-12 w-80 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-xl p-3 z-50">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
                  Live Alerts ({liveAlerts.length})
                </div>
                {liveAlerts.length === 0 ? (
                  <div className="text-xs text-slate-500 py-4 text-center">No live alerts yet.</div>
                ) : (
                  <div className="space-y-1.5 max-h-72 overflow-y-auto">
                    {liveAlerts.slice(0, 8).map((a) => (
                      <Link
                        key={a.id}
                        to={`/violations/${a.id}`}
                        onClick={() => setAlertsOpen(false)}
                        className="block rounded-lg p-2 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs"
                      >
                        <div className="font-semibold text-rose-400">
                          {formatViolationLabel(a.violation_code)} — {a.plate_number ?? 'UNREADABLE'}
                        </div>
                        <div className="text-slate-400">{formatIST(a.detected_at)}</div>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            )}

            <button
              type="button"
              aria-label="Toggle color theme"
              onClick={toggleTheme}
              className="p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
            >
              {theme === 'dark' ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
            </button>
            <div className="hidden sm:flex flex-col items-end text-right pl-2 border-l border-slate-200 dark:border-slate-800">
              <span className="text-xs font-semibold">{user?.full_name}</span>
              <span className="text-[11px] uppercase tracking-wider text-blue-600 dark:text-blue-400">
                {user?.role}
              </span>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Sign out"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700"
            >
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
      <ToastContainer />
    </div>
  );
}
