import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  getHotspotsApi,
  getTopOffendersApi,
  getTrafficVolumeApi,
  getViolationsTimeseriesApi,
} from '../api/analytics';
import { listCamerasApi } from '../api/cameras';
import { formatIST } from '../utils/format';

export function AnalyticsPage() {
  const [cameraId, setCameraId] = useState('');
  const [interval, setInterval] = useState<'hour' | 'day'>('day');
  const mapRef = useRef<HTMLDivElement | null>(null);
  const leafletMapRef = useRef<L.Map | null>(null);

  const camsQ = useQuery({ queryKey: ['cameras'], queryFn: () => listCamerasApi(1, 50) });
  const tsQ = useQuery({
    queryKey: ['analytics', 'ts', interval, cameraId],
    queryFn: () => getViolationsTimeseriesApi(interval, cameraId || undefined),
  });
  const volQ = useQuery({
    queryKey: ['analytics', 'volume', cameraId],
    queryFn: () => getTrafficVolumeApi(cameraId || undefined, 72),
  });
  const hotspotsQ = useQuery({
    queryKey: ['analytics', 'hotspots'],
    queryFn: () => getHotspotsApi(),
  });
  const offendersQ = useQuery({
    queryKey: ['analytics', 'offenders'],
    queryFn: () => getTopOffendersApi(),
  });

  useEffect(() => {
    if (!mapRef.current) return;
    if (!leafletMapRef.current) {
      leafletMapRef.current = L.map(mapRef.current).setView([12.9716, 77.5946], 11);
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap',
      }).addTo(leafletMapRef.current);
    }

    const map = leafletMapRef.current;
    const markers: L.CircleMarker[] = [];
    for (const h of hotspotsQ.data ?? []) {
      if (h.latitude != null && h.longitude != null) {
        const radius = Math.min(28, Math.max(7, 7 + h.violation_count * 2));
        const m = L.circleMarker([h.latitude, h.longitude], {
          radius,
          color: '#ef4444',
          fillColor: '#ef4444',
          fillOpacity: 0.45,
        })
          .bindPopup(`<b>${h.camera_name}</b><br/>${h.location_name}<br/>Violations: ${h.violation_count}`)
          .addTo(map);
        markers.push(m);
      }
    }
    if (markers.length > 0) {
      map.setView(markers[0].getLatLng(), 12);
    }
    return () => {
      markers.forEach((m) => m.remove());
    };
  }, [hotspotsQ.data]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Traffic & Violation Analytics</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Flow congestion trends, hotspot intersections, and repeat offenders
          </p>
        </div>
        <div className="flex gap-2">
          <select
            value={cameraId}
            onChange={(e) => setCameraId(e.target.value)}
            className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
          >
            <option value="">All Cameras</option>
            {(camsQ.data?.items ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <select
            value={interval}
            onChange={(e) => setInterval(e.target.value as 'hour' | 'day')}
            className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
          >
            <option value="day">Daily</option>
            <option value="hour">Hourly</option>
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-4">Violation Trends</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={tsQ.data ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
                <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                <Tooltip />
                <Area type="monotone" dataKey="total" stroke="#ef4444" fill="#ef4444" fillOpacity={0.2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-4">Traffic Volume Trend</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={volQ.data ?? []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.35} />
                <XAxis dataKey="congestion_level" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="total_vehicles" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-3">Hotspot Map</h2>
          <div ref={mapRef} className="h-72 w-full rounded-lg overflow-hidden z-10" />
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-3">Top Repeat Offenders</h2>
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400">
              <tr>
                <th className="py-2">Plate</th>
                <th className="py-2">Class</th>
                <th className="py-2">Violations</th>
                <th className="py-2">Last Seen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {(offendersQ.data ?? []).map((o) => (
                <tr key={o.vehicle_id}>
                  <td className="py-2 font-mono font-semibold">{o.plate_number}</td>
                  <td className="py-2 capitalize">{o.vehicle_type}</td>
                  <td className="py-2 font-bold text-rose-400">{o.total_violations}</td>
                  <td className="py-2 text-slate-400">{formatIST(o.last_seen_at)}</td>
                </tr>
              ))}
              {(offendersQ.data ?? []).length === 0 && (
                <tr>
                  <td colSpan={4} className="py-8 text-center text-slate-500">
                    No repeat plate records yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
