import { type FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Activity, Play, Plus, Sliders, Square, Trash2, X } from 'lucide-react';
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {
  createCameraApi,
  deleteCameraApi,
  getCameraHealthApi,
  listCamerasApi,
  startCameraApi,
  stopCameraApi,
} from '../api/cameras';
import { useAuthStore } from '../store/authStore';
import { useRealtimeStore } from '../store/realtimeStore';
import type { CameraSourceType, SignalMode } from '../types/domain';
import { statusBadgeClass } from '../utils/format';

export function CamerasPage() {
  const user = useAuthStore((s) => s.user);
  const canEdit = user?.role === 'admin' || user?.role === 'operator';
  const addToast = useRealtimeStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const [showAdd, setShowAdd] = useState(false);
  const [healthCamId, setHealthCamId] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [locationName, setLocationName] = useState('');
  const [latitude, setLatitude] = useState('12.9716');
  const [longitude, setLongitude] = useState('77.5946');
  const [sourceType, setSourceType] = useState<CameraSourceType>('rtsp');
  const [sourceUrl, setSourceUrl] = useState('');
  const [signalMode, setSignalMode] = useState<SignalMode>('auto_detect');

  const camsQ = useQuery({ queryKey: ['cameras'], queryFn: () => listCamerasApi(1, 50) });
  const healthQ = useQuery({
    queryKey: ['camera-health', healthCamId],
    queryFn: () => getCameraHealthApi(healthCamId!),
    enabled: Boolean(healthCamId),
  });

  const createMut = useMutation({
    mutationFn: createCameraApi,
    onSuccess: () => {
      setShowAdd(false);
      setName('');
      setLocationName('');
      setSourceUrl('');
      addToast({ title: 'Camera Added', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['cameras'] });
    },
  });

  const startMut = useMutation({
    mutationFn: startCameraApi,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['cameras'] }),
  });
  const stopMut = useMutation({
    mutationFn: stopCameraApi,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['cameras'] }),
  });
  const delMut = useMutation({
    mutationFn: deleteCameraApi,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['cameras'] }),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    createMut.mutate({
      name,
      location_name: locationName,
      latitude: latitude ? Number(latitude) : null,
      longitude: longitude ? Number(longitude) : null,
      source_type: sourceType,
      source_url: sourceUrl,
      signal_mode: signalMode,
    });
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Cameras</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Manage surveillance streams, calibration zones, and worker health
          </p>
        </div>
        {canEdit && (
          <button
            type="button"
            onClick={() => setShowAdd(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
          >
            <Plus className="h-4 w-4" /> Add Camera
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {(camsQ.data?.items ?? []).map((cam) => (
          <div
            key={cam.id}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-semibold text-sm">{cam.name}</h2>
                <p className="text-xs text-slate-400">{cam.location_name}</p>
              </div>
              <span className={`text-[10px] px-2 py-0.5 rounded border ${statusBadgeClass(cam.status)}`}>
                {cam.status}
              </span>
            </div>

            <div className="text-[11px] text-slate-400 space-y-0.5">
              <div>
                Source: <span className="uppercase">{cam.source_type}</span> ·{' '}
                <span className="font-mono break-all">{cam.source_url_masked}</span>
              </div>
              <div>
                Signal Mode: <span className="font-medium">{cam.signal_mode}</span> · {cam.resolution}
              </div>
            </div>

            <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
              <Link
                to={`/cameras/${cam.id}/config`}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-xs font-medium"
              >
                <Sliders className="h-3.5 w-3.5" /> Configure Zones
              </Link>
              <button
                type="button"
                onClick={() => setHealthCamId(cam.id)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-xs"
              >
                <Activity className="h-3.5 w-3.5" /> Health
              </button>
              {canEdit && (
                <>
                  {cam.status === 'online' ? (
                    <button
                      type="button"
                      onClick={() => stopMut.mutate(cam.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-rose-600 text-white text-xs"
                    >
                      <Square className="h-3 w-3" /> Stop
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => startMut.mutate(cam.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded bg-emerald-600 text-white text-xs"
                    >
                      <Play className="h-3 w-3" /> Start
                    </button>
                  )}
                  <button
                    type="button"
                    aria-label={`Delete ${cam.name}`}
                    onClick={() => delMut.mutate(cam.id)}
                    className="ml-auto p-1.5 rounded text-slate-400 hover:text-rose-400"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Add Camera Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <form
            onSubmit={handleSubmit}
            className="w-full max-w-lg rounded-xl border border-slate-700 bg-slate-900 p-6 space-y-4 text-slate-100"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Add Surveillance Camera</h2>
              <button type="button" onClick={() => setShowAdd(false)}>
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Camera Name</label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="MG Road Cam-01"
                  className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Location Name</label>
                <input
                  required
                  value={locationName}
                  onChange={(e) => setLocationName(e.target.value)}
                  placeholder="MG Road & Brigade Rd"
                  className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Source Type</label>
                <select
                  value={sourceType}
                  onChange={(e) => setSourceType(e.target.value as CameraSourceType)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
                >
                  <option value="rtsp">RTSP Stream</option>
                  <option value="file">Video File</option>
                  <option value="webcam">USB Webcam</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Signal Mode</label>
                <select
                  value={signalMode}
                  onChange={(e) => setSignalMode(e.target.value as SignalMode)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
                >
                  <option value="auto_detect">Auto Detect (YOLO + HSV)</option>
                  <option value="manual_roi">Manual ROI (HSV)</option>
                  <option value="timer">Timer Cycle</option>
                  <option value="external">External Controller API</option>
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className="block text-slate-400 mb-1">Source URL / File Path / Index</label>
                <input
                  required
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  placeholder="rtsp://user:pass@192.168.1.50:554/stream1 or sample.mp4"
                  className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Latitude</label>
                <input
                  value={latitude}
                  onChange={(e) => setLatitude(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Longitude</label>
                <input
                  value={longitude}
                  onChange={(e) => setLongitude(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-700 bg-slate-950"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowAdd(false)}
                className="px-4 py-2 rounded-lg border border-slate-700 text-xs"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMut.isPending}
                className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-semibold"
              >
                Save Camera
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Health Chart Modal */}
      {healthCamId && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="w-full max-w-2xl rounded-xl border border-slate-700 bg-slate-900 p-6 space-y-4 text-slate-100">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Camera Worker Health (FPS & Latency)</h2>
              <button type="button" onClick={() => setHealthCamId(null)}>
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={[...(healthQ.data ?? [])].reverse()}>
                  <XAxis dataKey="timestamp" hide />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip />
                  <Line type="monotone" dataKey="fps" stroke="#10b981" name="FPS" />
                  <Line type="monotone" dataKey="latency_ms" stroke="#f59e0b" name="Latency (ms)" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
