import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  Camera,
  Car,
  Clock,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  getAnalyticsSummaryApi,
  getHeatmapApi,
  getHotspotsApi,
  getVehicleDistributionApi,
  getViolationsTimeseriesApi,
} from '../api/analytics';
import { listCamerasApi } from '../api/cameras';
import { listViolationsApi } from '../api/violations';
import { AuthImage } from '../components/common/AuthMedia';
import { useRealtimeStore } from '../store/realtimeStore';
import { formatIST, formatViolationLabel, statusBadgeClass } from '../utils/format';

const PIE_COLORS = ['#ef4444', '#f59e0b', '#3b82f6', '#8b5cf6', '#10b981'];
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export function DashboardPage() {
  const cameraStats = useRealtimeStore((s) => s.cameraStats);

  const summaryQ = useQuery({
    queryKey: ['analytics', 'summary'],
    queryFn: () => getAnalyticsSummaryApi(),
    refetchInterval: 20_000,
  });
  const tsQ = useQuery({
    queryKey: ['analytics', 'timeseries'],
    queryFn: () => getViolationsTimeseriesApi('day'),
  });
  const vehDistQ = useQuery({
    queryKey: ['analytics', 'vehicle-dist'],
    queryFn: () => getVehicleDistributionApi(),
  });
  const heatmapQ = useQuery({
    queryKey: ['analytics', 'heatmap'],
    queryFn: () => getHeatmapApi(),
  });
  const hotspotsQ = useQuery({
    queryKey: ['analytics', 'hotspots'],
    queryFn: () => getHotspotsApi(),
  });
  const recentViolsQ = useQuery({
    queryKey: ['violations', 'recent'],
    queryFn: () => listViolationsApi({ page: 1, page_size: 8 }),
  });
  const camerasQ = useQuery({
    queryKey: ['cameras'],
    queryFn: () => listCamerasApi(1, 12),
  });

  const s = summaryQ.data;
  const typeChartData = Object.entries(s?.by_type ?? {}).map(([code, count]) => ({
    name: formatViolationLabel(code),
    value: count,
  }));

  const heatGrid = new Map<string, number>();
  let maxHeat = 1;
  for (const cell of heatmapQ.data ?? []) {
    heatGrid.set(`${cell.day_of_week}-${cell.hour}`, cell.count);
    if (cell.count > maxHeat) maxHeat = cell.count;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Control Room Overview</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Real-time junction surveillance, violations, and telemetry (IST)
          </p>
        </div>
        <div className="flex gap-2">
          <Link
            to="/videos"
            className="px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
          >
            Upload Video
          </Link>
          <Link
            to="/live"
            className="px-3.5 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-200 dark:hover:bg-slate-800 text-xs font-semibold"
          >
            Live Monitor
          </Link>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 uppercase">
            <span>Violations Today</span>
            <AlertTriangle className="h-4 w-4 text-rose-500" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold">{s?.total_today ?? 0}</span>
            {s && (
              <span
                className={`inline-flex items-center gap-0.5 text-xs font-medium ${
                  s.pct_change_vs_yesterday >= 0 ? 'text-rose-400' : 'text-emerald-400'
                }`}
              >
                {s.pct_change_vs_yesterday >= 0 ? (
                  <TrendingUp className="h-3 w-3" />
                ) : (
                  <TrendingDown className="h-3 w-3" />
                )}
                {s.pct_change_vs_yesterday}%
              </span>
            )}
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            RL: {s?.by_type.RED_LIGHT ?? 0} · WW: {s?.by_type.WRONG_WAY ?? 0} · NH:{' '}
            {s?.by_type.NO_HELMET ?? 0}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 uppercase">
            <span>Pending Reviews</span>
            <Clock className="h-4 w-4 text-amber-500" />
          </div>
          <div className="mt-2 text-2xl font-bold">{s?.pending_reviews ?? 0}</div>
          <Link to="/violations?status=pending_review" className="text-[11px] text-blue-400 hover:underline">
            Open review queue →
          </Link>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 uppercase">
            <span>Vehicles Today</span>
            <Car className="h-4 w-4 text-blue-500" />
          </div>
          <div className="mt-2 text-2xl font-bold">{s?.vehicles_counted_today ?? 0}</div>
          <div className="mt-1 text-[11px] text-slate-400">Tracked across active zones</div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 uppercase">
            <span>Active Cameras</span>
            <Camera className="h-4 w-4 text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-bold">
            {s?.active_cameras ?? 0} / {s?.total_cameras ?? 0}
          </div>
          <div className="mt-1 text-[11px] text-slate-400">Worker processes running</div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <div className="flex items-center justify-between text-xs text-slate-500 uppercase">
            <span>30-Day Total</span>
            <AlertTriangle className="h-4 w-4 text-purple-500" />
          </div>
          <div className="mt-2 text-2xl font-bold">{s?.total_month ?? 0}</div>
          <div className="mt-1 text-[11px] text-slate-400">Week: {s?.total_week ?? 0}</div>
        </div>
      </div>

      {/* Live Feed + Timeseries */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-4">Violations Over Time</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={tsQ.data ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
                <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#0f172a',
                    borderColor: '#334155',
                    borderRadius: '0.5rem',
                    fontSize: '12px',
                  }}
                />
                <Line type="monotone" dataKey="total" stroke="#3b82f6" strokeWidth={2.5} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold">Recent Violation Feed</h2>
            <Link to="/violations" className="text-xs text-blue-400 hover:underline">
              View all
            </Link>
          </div>
          <div className="space-y-2.5 overflow-y-auto max-h-64 pr-1">
            {(recentViolsQ.data?.items ?? []).length === 0 ? (
              <div className="text-xs text-slate-500 text-center py-10">
                No violations detected yet. Upload a video or start a camera.
              </div>
            ) : (
              recentViolsQ.data?.items.map((v) => (
                <Link
                  key={v.id}
                  to={`/violations/${v.id}`}
                  className="flex items-center gap-3 p-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                >
                  {v.thumbnail_url ? (
                    <AuthImage
                      src={v.thumbnail_url}
                      alt={v.violation_code}
                      className="h-11 w-16 object-cover rounded border border-slate-700 shrink-0"
                    />
                  ) : (
                    <div className="h-11 w-16 rounded bg-slate-800 flex items-center justify-center text-[10px] text-slate-400 shrink-0">
                      No Img
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold truncate">
                        {formatViolationLabel(v.violation_code)}
                      </span>
                      <span
                        className={`text-[10px] px-1.5 py-0.5 rounded border ${statusBadgeClass(v.status)}`}
                      >
                        {v.status.replace('_', ' ')}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400 truncate">
                      {v.plate_number ?? 'UNREADABLE'} · {v.camera_name ?? 'Camera'}
                    </div>
                    <div className="text-[10px] text-slate-500">{formatIST(v.detected_at)}</div>
                  </div>
                </Link>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Charts Row: By Type, Vehicle Mix, Hotspots */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-4">Violations by Type</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={typeChartData} dataKey="value" nameKey="name" innerRadius={45} outerRadius={78}>
                  {typeChartData.map((entry, idx) => (
                    <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-4">Vehicle Class Distribution</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={vehDistQ.data ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
                <XAxis dataKey="vehicle_type" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-3">Top Hotspot Cameras</h2>
          <div className="space-y-2.5">
            {(hotspotsQ.data ?? []).slice(0, 5).map((h) => (
              <div key={h.camera_id} className="flex items-center justify-between text-xs">
                <div className="min-w-0">
                  <div className="font-medium truncate">{h.camera_name}</div>
                  <div className="text-slate-400 truncate">{h.location_name}</div>
                </div>
                <span className="px-2 py-0.5 rounded bg-rose-500/15 text-rose-400 font-semibold">
                  {h.violation_count}
                </span>
              </div>
            ))}
            {(hotspotsQ.data ?? []).length === 0 && (
              <div className="text-xs text-slate-500">No cameras configured yet.</div>
            )}
          </div>
        </div>
      </div>

      {/* Heatmap & Camera Status Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-3">Hourly Violation Heatmap (IST)</h2>
          <div className="overflow-x-auto">
            <div className="min-w-[540px] space-y-1">
              {DAYS.map((day, dIdx) => (
                <div key={day} className="flex items-center gap-1">
                  <span className="w-8 text-[10px] text-slate-400">{day}</span>
                  <div className="flex-1 grid grid-cols-24 gap-0.5">
                    {Array.from({ length: 24 }, (_, hr) => {
                      const cnt = heatGrid.get(`${dIdx}-${hr}`) ?? 0;
                      const alpha = cnt === 0 ? 0.08 : 0.25 + (cnt / maxHeat) * 0.75;
                      return (
                        <div
                          key={hr}
                          title={`${day} ${hr}:00 — ${cnt} violations`}
                          className="h-4 rounded-[2px]"
                          style={{
                            backgroundColor:
                              cnt === 0 ? 'rgba(148,163,184,0.12)' : `rgba(239,68,68,${alpha})`,
                          }}
                        />
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-3">Camera Status Grid</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {(camerasQ.data?.items ?? []).map((cam) => {
              const live = cameraStats[cam.id];
              return (
                <div
                  key={cam.id}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 flex items-center justify-between"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold truncate">{cam.name}</div>
                    <div className="text-[11px] text-slate-400 truncate">{cam.location_name}</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">
                      FPS: {live ? live.fps.toFixed(1) : '—'}
                    </div>
                  </div>
                  <span
                    className={`text-[10px] px-2 py-0.5 rounded-full border capitalize ${statusBadgeClass(cam.status)}`}
                  >
                    {cam.status}
                  </span>
                </div>
              );
            })}
            {(camerasQ.data?.items ?? []).length === 0 && (
              <div className="text-xs text-slate-500">Add a camera to monitor live health.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
