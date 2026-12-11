import { type DragEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Play, Trash2, Upload } from 'lucide-react';
import { listCamerasApi } from '../api/cameras';
import {
  deleteVideoApi,
  downloadAnnotatedVideoBlobApi,
  listVideosApi,
  processVideoApi,
  uploadVideoApi,
} from '../api/videos';
import { useRealtimeStore } from '../store/realtimeStore';
import { formatIST, statusBadgeClass } from '../utils/format';

export function VideoUploadPage() {
  const [selectedCameraId, setSelectedCameraId] = useState('');
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const addToast = useRealtimeStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const camsQ = useQuery({ queryKey: ['cameras'], queryFn: () => listCamerasApi(1, 50) });
  const videosQ = useQuery({
    queryKey: ['videos'],
    queryFn: () => listVideosApi(1, 30),
    refetchInterval: 4000,
  });

  const processMut = useMutation({
    mutationFn: ({ videoId, cameraId }: { videoId: string; cameraId: string | null }) =>
      processVideoApi(videoId, cameraId),
    onSuccess: () => {
      addToast({ title: 'Processing Queued', description: 'Live progress will stream via WebSocket' });
      void queryClient.invalidateQueries({ queryKey: ['videos'] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: deleteVideoApi,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['videos'] }),
  });

  const handleFile = async (file: File) => {
    setUploadPct(0);
    try {
      const uploaded = await uploadVideoApi(file, selectedCameraId || null, setUploadPct);
      addToast({ title: 'Upload Complete', description: uploaded.original_filename, variant: 'success' });
      await queryClient.invalidateQueries({ queryKey: ['videos'] });
      if (selectedCameraId) {
        processMut.mutate({ videoId: uploaded.id, cameraId: selectedCameraId });
      }
    } catch {
      addToast({ title: 'Upload Failed', description: 'Check file format (mp4/avi/mkv/mov)', variant: 'error' });
    } finally {
      setUploadPct(null);
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const f = e.dataTransfer.files?.[0];
    if (f) void handleFile(f);
  };

  const handleDownloadAnnotated = async (videoId: string, filename: string) => {
    const blob = await downloadAnnotatedVideoBlobApi(videoId);
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${filename.replace(/\.[^.]+$/, '')}_annotated.mp4`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Video Upload & Processing</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Upload recorded traffic footage, bind a calibrated camera profile, and track AI processing live
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 space-y-4">
        <div className="max-w-md">
          <label className="block text-xs text-slate-400 mb-1">
            Target Camera / Zone Calibration Profile
          </label>
          <select
            value={selectedCameraId}
            onChange={(e) => setSelectedCameraId(e.target.value)}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
          >
            <option value="">Select camera calibration (optional before processing)</option>
            {(camsQ.data?.items ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} — {c.location_name}
              </option>
            ))}
          </select>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`rounded-xl border-2 border-dashed p-10 text-center transition-colors ${
            isDragging
              ? 'border-blue-500 bg-blue-500/10'
              : 'border-slate-300 dark:border-slate-700 hover:border-blue-500/60'
          }`}
        >
          <Upload className="h-8 w-8 mx-auto text-blue-500 mb-2" />
          <div className="text-sm font-medium">Drag & drop traffic video (.mp4, .avi, .mkv, .mov)</div>
          <p className="text-xs text-slate-400 mt-1 mb-4">Or select a file from disk</p>
          <label className="inline-block cursor-pointer px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold">
            Choose Video File
            <input
              type="file"
              accept=".mp4,.avi,.mkv,.mov,video/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void handleFile(f);
              }}
            />
          </label>
          {uploadPct !== null && (
            <div className="max-w-md mx-auto mt-4">
              <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                <div className="h-full bg-blue-500 transition-all" style={{ width: `${uploadPct}%` }} />
              </div>
              <div className="text-xs text-slate-400 mt-1">Uploading {uploadPct}%</div>
            </div>
          )}
        </div>
      </div>

      {/* Queue Table */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400 uppercase text-[11px]">
            <tr>
              <th className="p-3">Filename</th>
              <th className="p-3">Duration / FPS</th>
              <th className="p-3">Status</th>
              <th className="p-3">Progress</th>
              <th className="p-3">Uploaded (IST)</th>
              <th className="p-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {(videosQ.data?.items ?? []).map((v) => (
              <tr key={v.id}>
                <td className="p-3 font-medium">{v.original_filename}</td>
                <td className="p-3 text-slate-400">
                  {v.duration_s ? `${v.duration_s}s` : '—'} · {v.fps ? `${v.fps} FPS` : '—'}
                </td>
                <td className="p-3">
                  <span className={`px-2 py-0.5 rounded border ${statusBadgeClass(v.status)}`}>
                    {v.status}
                  </span>
                </td>
                <td className="p-3 w-48">
                  <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className="h-full bg-emerald-500 transition-all"
                      style={{ width: `${v.progress_pct}%` }}
                    />
                  </div>
                  <div className="text-[10px] text-slate-400 mt-0.5">{v.progress_pct.toFixed(0)}%</div>
                </td>
                <td className="p-3 text-slate-400">{formatIST(v.created_at)}</td>
                <td className="p-3 flex items-center gap-2">
                  {v.status !== 'processing' && (
                    <button
                      type="button"
                      onClick={() =>
                        processMut.mutate({
                          videoId: v.id,
                          cameraId: selectedCameraId || v.camera_id,
                        })
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-blue-600 text-white"
                    >
                      <Play className="h-3 w-3" /> Process
                    </button>
                  )}
                  {v.status === 'completed' && v.annotated_storage_path && (
                    <button
                      type="button"
                      onClick={() => void handleDownloadAnnotated(v.id, v.original_filename)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white"
                    >
                      <Download className="h-3 w-3" /> Annotated MP4
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => deleteMut.mutate(v.id)}
                    className="p-1 text-slate-400 hover:text-rose-400"
                    aria-label="Delete video"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </td>
              </tr>
            ))}
            {(videosQ.data?.items ?? []).length === 0 && (
              <tr>
                <td colSpan={6} className="p-8 text-center text-slate-500">
                  No uploaded videos yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
