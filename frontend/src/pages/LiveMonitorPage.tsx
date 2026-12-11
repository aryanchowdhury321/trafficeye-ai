import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Maximize2, Play, Square, X } from 'lucide-react';
import { API_BASE_URL } from '../api/client';
import { listCamerasApi, setSignalStateApi, startCameraApi, stopCameraApi } from '../api/cameras';
import { listViolationsApi } from '../api/violations';
import { AuthImage } from '../components/common/AuthMedia';
import { useAuthStore } from '../store/authStore';
import { useRealtimeStore } from '../store/realtimeStore';
import type { Camera } from '../types/domain';
import { formatIST, statusBadgeClass } from '../utils/format';

function LiveCameraTile({
  cam,
  onExpand,
  canControl,
  onStart,
  onStop,
}: {
  cam: Camera;
  onExpand: () => void;
  canControl: boolean;
  onStart: () => void;
  onStop: () => void;
}) {
  const accessToken = useAuthStore((s) => s.accessToken);
  const stats = useRealtimeStore((s) => s.cameraStats[cam.id]);
  const flashTs = useRealtimeStore((s) => s.flashingCameras[cam.id]);
  const [frameSrc, setFrameSrc] = useState<string | null>(null);
  const [isFlashing, setIsFlashing] = useState(false);

  useEffect(() => {
    if (!flashTs) return;
    setIsFlashing(true);
    const t = setTimeout(() => setIsFlashing(false), 3500);
    return () => clearTimeout(t);
  }, [flashTs]);

  useEffect(() => {
    if (cam.status !== 'online' || !accessToken) {
      setFrameSrc(null);
      return;
    }
    const wsBase = API_BASE_URL.replace(/^http/, 'ws');
    const ws = new WebSocket(
      `${wsBase}/ws/cameras/${cam.id}/frames?token=${encodeURIComponent(accessToken)}`,
    );
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data) as { image_b64?: string };
        if (msg.image_b64) {
          setFrameSrc(`data:image/jpeg;base64,${msg.image_b64}`);
        }
      } catch {
        // ignore
      }
    };
    return () => ws.close();
  }, [accessToken, cam.id, cam.status]);

  return (
    <div
      className={`rounded-xl border bg-white dark:bg-slate-900 overflow-hidden transition-all ${
        isFlashing
          ? 'border-rose-500 ring-2 ring-rose-500/60'
          : 'border-slate-200 dark:border-slate-800'
      }`}
    >
      <div className="relative aspect-video bg-slate-950 flex items-center justify-center">
        {frameSrc ? (
          <img src={frameSrc} alt={cam.name} className="w-full h-full object-contain" />
        ) : (
          <AuthImage
            src={`/api/v1/cameras/${cam.id}/snapshot`}
            alt={cam.name}
            className="w-full h-full object-cover opacity-80"
          />
        )}
        <div className="absolute top-2 left-2 flex items-center gap-1.5">
          <span className={`text-[10px] px-2 py-0.5 rounded border ${statusBadgeClass(cam.status)}`}>
            {cam.status.toUpperCase()}
          </span>
          {stats && (
            <span className="text-[10px] px-2 py-0.5 rounded bg-slate-900/80 text-white">
              SIG: {stats.signal_state} · {stats.fps.toFixed(1)} FPS
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={onExpand}
          aria-label={`Expand ${cam.name}`}
          className="absolute top-2 right-2 p-1.5 rounded-lg bg-slate-900/80 hover:bg-slate-800 text-white"
        >
          <Maximize2 className="h-4 w-4" />
        </button>
      </div>

      <div className="p-3 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="text-sm font-semibold truncate">{cam.name}</div>
          <div className="text-xs text-slate-400 truncate">
            {cam.location_name} · Vehicles: {stats?.counts.total ?? 0}
          </div>
        </div>
        {canControl && (
          <div className="flex gap-1.5">
            {cam.status === 'online' ? (
              <button
                type="button"
                onClick={onStop}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-rose-600 hover:bg-rose-500 text-white text-xs"
              >
                <Square className="h-3 w-3" /> Stop
              </button>
            ) : (
              <button
                type="button"
                onClick={onStart}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs"
              >
                <Play className="h-3 w-3" /> Start
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function LiveMonitorPage() {
  const [gridCols, setGridCols] = useState<1 | 2 | 3>(2);
  const [expanded, setExpanded] = useState<Camera | null>(null);
  const user = useAuthStore((s) => s.user);
  const canControl = user?.role === 'admin' || user?.role === 'operator';
  const queryClient = useQueryClient();

  const camsQ = useQuery({
    queryKey: ['cameras'],
    queryFn: () => listCamerasApi(1, 20),
  });

  const expandedViolsQ = useQuery({
    queryKey: ['violations', 'camera', expanded?.id],
    queryFn: () => listViolationsApi({ camera_id: expanded?.id, page: 1, page_size: 10 }),
    enabled: Boolean(expanded),
  });

  const startMut = useMutation({
    mutationFn: startCameraApi,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['cameras'] }),
  });
  const stopMut = useMutation({
    mutationFn: stopCameraApi,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['cameras'] }),
  });

  const cameras = camsQ.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Live Monitor</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Annotated real-time camera feeds with signal & violation overlays
          </p>
        </div>
        <div className="flex items-center gap-1 rounded-lg border border-slate-300 dark:border-slate-700 p-1">
          {([1, 2, 3] as const).map((cols) => (
            <button
              key={cols}
              type="button"
              onClick={() => setGridCols(cols)}
              className={`px-3 py-1 rounded text-xs font-medium ${
                gridCols === cols
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-500 hover:text-slate-200'
              }`}
            >
              {cols * cols} Grid
            </button>
          ))}
        </div>
      </div>

      {cameras.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-12 text-center text-sm text-slate-500">
          No cameras registered yet. Add a camera from the Cameras page to monitor live feeds.
        </div>
      ) : (
        <div
          className={`grid gap-4 ${
            gridCols === 1
              ? 'grid-cols-1'
              : gridCols === 2
                ? 'grid-cols-1 md:grid-cols-2'
                : 'grid-cols-1 md:grid-cols-2 xl:grid-cols-3'
          }`}
        >
          {cameras.map((cam) => (
            <LiveCameraTile
              key={cam.id}
              cam={cam}
              canControl={canControl}
              onExpand={() => setExpanded(cam)}
              onStart={() => startMut.mutate(cam.id)}
              onStop={() => stopMut.mutate(cam.id)}
            />
          ))}
        </div>
      )}

      {/* Expanded Fullscreen Modal */}
      {expanded && (
        <div className="fixed inset-0 z-50 bg-slate-950/90 flex flex-col lg:flex-row p-4 gap-4">
          <div className="flex-1 flex flex-col bg-slate-900 rounded-xl border border-slate-800 overflow-hidden">
            <div className="p-3 border-b border-slate-800 flex items-center justify-between">
              <div className="font-semibold text-sm text-white">
                {expanded.name} — {expanded.location_name}
              </div>
              <div className="flex items-center gap-2">
                {canControl && expanded.signal_mode === 'external' && (
                  <div className="flex gap-1">
                    {(['RED', 'YELLOW', 'GREEN'] as const).map((sig) => (
                      <button
                        key={sig}
                        type="button"
                        onClick={() => void setSignalStateApi(expanded.id, sig)}
                        className="px-2 py-1 rounded text-[11px] font-semibold bg-slate-800 hover:bg-slate-700 text-white"
                      >
                        Set {sig}
                      </button>
                    ))}
                  </div>
                )}
                <button
                  type="button"
                  onClick={() => setExpanded(null)}
                  className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>
            <div className="flex-1 bg-black flex items-center justify-center">
              <AuthImage
                src={`/api/v1/cameras/${expanded.id}/snapshot`}
                alt={expanded.name}
                className="max-h-full max-w-full object-contain"
              />
            </div>
          </div>

          <div className="w-full lg:w-96 bg-slate-900 rounded-xl border border-slate-800 p-4 overflow-y-auto">
            <h3 className="text-sm font-semibold text-white mb-3">Recent Violations</h3>
            <div className="space-y-2">
              {(expandedViolsQ.data?.items ?? []).map((v) => (
                <div key={v.id} className="rounded-lg border border-slate-800 p-2.5 text-xs">
                  <div className="font-semibold text-rose-400">{v.violation_code}</div>
                  <div className="text-slate-300">Plate: {v.plate_number ?? 'UNREADABLE'}</div>
                  <div className="text-slate-500">{formatIST(v.detected_at)}</div>
                </div>
              ))}
              {(expandedViolsQ.data?.items ?? []).length === 0 && (
                <div className="text-xs text-slate-500">No violations recorded for this camera.</div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
