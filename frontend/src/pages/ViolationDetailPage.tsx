import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Check, Download, ShieldCheck, X } from 'lucide-react';
import { apiClient } from '../api/client';
import {
  getViolationDetailApi,
  reviewViolationApi,
  verifyEvidenceIntegrityApi,
} from '../api/violations';
import { AuthImage, AuthVideo } from '../components/common/AuthMedia';
import { useAuthStore } from '../store/authStore';
import { useRealtimeStore } from '../store/realtimeStore';
import type { EvidenceItem } from '../types/domain';
import { formatIST, formatViolationLabel, statusBadgeClass } from '../utils/format';

export function ViolationDetailPage() {
  const { id } = useParams<{ id: string }>();
  const user = useAuthStore((s) => s.user);
  const canReview = user?.role === 'admin' || user?.role === 'operator';
  const addToast = useRealtimeStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const detailQ = useQuery({
    queryKey: ['violation', id],
    queryFn: () => getViolationDetailApi(id!),
    enabled: Boolean(id),
  });

  const [plateInput, setPlateInput] = useState('');
  const [notes, setNotes] = useState('');
  const [lightboxUrl, setLightboxUrl] = useState<string | null>(null);
  const [verifiedMap, setVerifiedMap] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (detailQ.data) {
      setPlateInput(detailQ.data.plate_number ?? '');
      setNotes(detailQ.data.review_notes ?? '');
    }
  }, [detailQ.data]);

  const reviewMut = useMutation({
    mutationFn: (action: 'confirm' | 'reject') =>
      reviewViolationApi(id!, {
        action,
        plate_number: plateInput || undefined,
        review_notes: notes || undefined,
      }),
    onSuccess: (updated) => {
      addToast({
        title: `Violation ${updated.status}`,
        description: `Plate: ${updated.plate_number ?? 'UNREADABLE'}`,
      });
      void queryClient.invalidateQueries({ queryKey: ['violation', id] });
      void queryClient.invalidateQueries({ queryKey: ['violations'] });
    },
  });

  const verifyHash = async (ev: EvidenceItem) => {
    const res = await verifyEvidenceIntegrityApi(id!, ev.id);
    setVerifiedMap((prev) => ({ ...prev, [ev.id]: res.verified }));
    addToast({
      title: res.verified ? 'SHA-256 Integrity Verified' : 'Integrity Mismatch!',
      description: `${ev.type}: ${res.actual_sha256.slice(0, 16)}...`,
    });
  };

  const downloadChallanDraft = async () => {
    try {
      const res = await apiClient.get<Blob>(`/violations/${id}/challan`, { responseType: 'blob' });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `challan_draft_${id?.slice(0, 8)}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      addToast({ title: 'e-Challan PDF', description: 'Available after Phase 7 reports setup.' });
    }
  };

  if (detailQ.isLoading || !detailQ.data) {
    return <div className="p-8 text-sm text-slate-400">Loading violation evidence...</div>;
  }

  const v = detailQ.data;
  const imageEvidences = v.evidence.filter((e) => e.type !== 'video_clip');
  const clipEvidence = v.evidence.find((e) => e.type === 'video_clip');

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            to="/violations"
            className="p-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-200 dark:hover:bg-slate-800"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold">{formatViolationLabel(v.violation_code)}</h1>
              <span className={`text-xs px-2 py-0.5 rounded border ${statusBadgeClass(v.status)}`}>
                {v.status.replace('_', ' ')}
              </span>
            </div>
            <p className="text-xs text-slate-400">
              {v.camera_name ?? v.camera_id} · {formatIST(v.detected_at)}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void downloadChallanDraft()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
        >
          <Download className="h-4 w-4" /> Download e-Challan Draft PDF
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Evidence Gallery & Clip */}
        <div className="lg:col-span-2 space-y-6">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
            <h2 className="text-sm font-semibold mb-3">Evidence Gallery (click to zoom)</h2>
            {imageEvidences.length === 0 ? (
              <div className="text-xs text-slate-500 py-8 text-center">No image evidence stored.</div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {imageEvidences.map((ev) => (
                  <div key={ev.id} className="rounded-lg border border-slate-200 dark:border-slate-800 overflow-hidden">
                    <AuthImage
                      src={ev.url}
                      alt={ev.type}
                      onClick={() => setLightboxUrl(ev.url)}
                      className="w-full h-48 object-cover cursor-zoom-in"
                    />
                    <div className="p-2.5 flex items-center justify-between gap-2 text-[11px]">
                      <span className="font-semibold capitalize">{ev.type.replace('_', ' ')}</span>
                      <button
                        type="button"
                        onClick={() => void verifyHash(ev)}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                      >
                        <ShieldCheck className="h-3 w-3 text-emerald-400" />
                        {verifiedMap[ev.id] === undefined
                          ? 'Verify SHA-256'
                          : verifiedMap[ev.id]
                            ? 'Verified ✓'
                            : 'Mismatch!'}
                      </button>
                    </div>
                    <div className="px-2.5 pb-2 text-[10px] font-mono text-slate-500 truncate">
                      {ev.sha256}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {clipEvidence && (
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-semibold">Violation Video Clip</h2>
                <button
                  type="button"
                  onClick={() => void verifyHash(clipEvidence)}
                  className="text-xs text-emerald-400 hover:underline"
                >
                  {verifiedMap[clipEvidence.id] ? 'Clip SHA-256 Verified ✓' : 'Verify Clip Integrity'}
                </button>
              </div>
              <AuthVideo src={clipEvidence.url} className="w-full rounded-lg bg-black max-h-96" />
            </div>
          )}
        </div>

        {/* Right: Metadata & Review */}
        <div className="space-y-6">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3 text-xs">
            <h2 className="text-sm font-semibold">AI Detection Metadata</h2>
            <div className="grid grid-cols-2 gap-2">
              <span className="text-slate-400">Plate Number</span>
              <span className="font-mono font-semibold">{v.plate_number ?? 'UNREADABLE'}</span>
              <span className="text-slate-400">OCR Confidence</span>
              <span>{v.plate_confidence ? `${(v.plate_confidence * 100).toFixed(1)}%` : '—'}</span>
              <span className="text-slate-400">Vehicle Class</span>
              <span className="capitalize">{v.vehicle_type}</span>
              <span className="text-slate-400">Signal State</span>
              <span>{v.signal_state_at_event ?? '—'}</span>
              <span className="text-slate-400">Rule Confidence</span>
              <span>{(v.confidence * 100).toFixed(1)}%</span>
              <span className="text-slate-400">Fine Amount</span>
              <span>₹{v.fine_amount.toFixed(0)}</span>
              <span className="text-slate-400">Location</span>
              <span>{v.camera_location ?? '—'}</span>
            </div>
            {typeof v.details?.reason === 'string' && (
              <div className="rounded-lg bg-slate-100 dark:bg-slate-950 p-3 text-slate-300">
                <span className="font-semibold block mb-0.5 text-slate-400">AI Reason</span>
                {v.details.reason}
              </div>
            )}
          </div>

          {canReview && (
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
              <h2 className="text-sm font-semibold">Human-in-the-Loop Review</h2>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Plate Number (editable)</label>
                <input
                  type="text"
                  value={plateInput}
                  onChange={(e) => setPlateInput(e.target.value.toUpperCase())}
                  placeholder="e.g. MH12AB1234"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs font-mono"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Review Notes</label>
                <textarea
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Enter verification notes..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
                />
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={reviewMut.isPending}
                  onClick={() => reviewMut.mutate('confirm')}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold"
                >
                  <Check className="h-4 w-4" /> Confirm Violation
                </button>
                <button
                  type="button"
                  disabled={reviewMut.isPending}
                  onClick={() => reviewMut.mutate('reject')}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold"
                >
                  <X className="h-4 w-4" /> Reject
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Lightbox */}
      {lightboxUrl && (
        <div
          className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center p-4"
          onClick={() => setLightboxUrl(null)}
        >
          <AuthImage src={lightboxUrl} alt="Evidence zoom" className="max-h-[90vh] max-w-[90vw] object-contain" />
        </div>
      )}
    </div>
  );
}
