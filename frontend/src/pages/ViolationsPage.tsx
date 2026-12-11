import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { Check, Download, Search, X } from 'lucide-react';
import { listCamerasApi } from '../api/cameras';
import { bulkReviewViolationsApi, listViolationsApi } from '../api/violations';
import { AuthImage } from '../components/common/AuthMedia';
import { useAuthStore } from '../store/authStore';
import { useRealtimeStore } from '../store/realtimeStore';
import { formatIST, formatViolationLabel, statusBadgeClass } from '../utils/format';

export function ViolationsPage() {
  const [searchParams] = useSearchParams();
  const [page, setPage] = useState(1);
  const [cameraId, setCameraId] = useState('');
  const [violationCode, setViolationCode] = useState('');
  const [statusFilter, setStatusFilter] = useState(searchParams.get('status') ?? '');
  const [plate, setPlate] = useState('');
  const [minConfidence, setMinConfidence] = useState(0);
  const [manualReviewOnly, setManualReviewOnly] = useState(false);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const user = useAuthStore((s) => s.user);
  const canReview = user?.role === 'admin' || user?.role === 'operator';
  const addToast = useRealtimeStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const camsQ = useQuery({ queryKey: ['cameras'], queryFn: () => listCamerasApi(1, 50) });
  const violsQ = useQuery({
    queryKey: [
      'violations',
      page,
      cameraId,
      violationCode,
      statusFilter,
      plate,
      minConfidence,
      manualReviewOnly,
      dateFrom,
      dateTo,
    ],
    queryFn: () =>
      listViolationsApi({
        page,
        page_size: 20,
        camera_id: cameraId || undefined,
        violation_code: violationCode || undefined,
        status: statusFilter || undefined,
        plate: plate || undefined,
        min_confidence: minConfidence > 0 ? minConfidence : undefined,
        manual_review_only: manualReviewOnly,
        date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
        date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
      }),
  });

  const bulkMut = useMutation({
    mutationFn: bulkReviewViolationsApi,
    onSuccess: (res) => {
      setSelectedIds([]);
      addToast({ title: 'Bulk Review Complete', description: res.message, variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['violations'] });
    },
  });

  const items = violsQ.data?.items ?? [];
  const total = violsQ.data?.total ?? 0;

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  };

  const exportCsv = () => {
    const headers = ['ID', 'Type', 'Plate', 'Vehicle', 'Camera', 'DetectedAt(IST)', 'Confidence', 'Status', 'Fine'];
    const rows = items.map((v) => [
      v.id,
      v.violation_code,
      v.plate_number ?? 'UNREADABLE',
      v.vehicle_type,
      v.camera_name ?? v.camera_id,
      formatIST(v.detected_at),
      v.confidence.toFixed(2),
      v.status,
      String(v.fine_amount),
    ]);
    const csv = [headers, ...rows].map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `violations_page_${page}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Violations</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Review AI-detected infractions before any e-Challan draft is generated
          </p>
        </div>
        <button
          type="button"
          onClick={exportCsv}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium hover:bg-slate-200 dark:hover:bg-slate-800"
        >
          <Download className="h-4 w-4" /> Export CSV
        </button>
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="relative">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search plate (e.g. MH12)..."
            value={plate}
            onChange={(e) => {
              setPlate(e.target.value);
              setPage(1);
            }}
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
          />
        </div>

        <select
          aria-label="Filter by camera"
          value={cameraId}
          onChange={(e) => {
            setCameraId(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
        >
          <option value="">All Cameras</option>
          {(camsQ.data?.items ?? []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by violation type"
          value={violationCode}
          onChange={(e) => {
            setViolationCode(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
        >
          <option value="">All Violation Types</option>
          <option value="RED_LIGHT">Red-Light Jump</option>
          <option value="WRONG_WAY">Wrong-Way</option>
          <option value="NO_HELMET">No Helmet</option>
          <option value="OVER_SPEED">Over-Speed</option>
          <option value="TRIPLE_RIDING">Triple Riding</option>
          <option value="STOP_LINE">Stop-Line</option>
        </select>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
        >
          <option value="">All Statuses</option>
          <option value="pending_review">Pending Review</option>
          <option value="confirmed">Confirmed</option>
          <option value="rejected">Rejected</option>
          <option value="challan_issued">Challan Issued</option>
        </select>

        <input
          type="date"
          aria-label="Date from"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
        />
        <input
          type="date"
          aria-label="Date to"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
        />

        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-400">Min Conf: {(minConfidence * 100).toFixed(0)}%</span>
          <input
            type="range"
            min={0}
            max={0.95}
            step={0.05}
            value={minConfidence}
            onChange={(e) => setMinConfidence(Number(e.target.value))}
            className="flex-1"
          />
        </div>

        <label className="flex items-center gap-2 text-xs cursor-pointer">
          <input
            type="checkbox"
            checked={manualReviewOnly}
            onChange={(e) => setManualReviewOnly(e.target.checked)}
          />
          <span>Manual plate review required</span>
        </label>
      </div>

      {/* Bulk actions */}
      {canReview && selectedIds.length > 0 && (
        <div className="flex items-center justify-between rounded-xl border border-blue-500/30 bg-blue-500/10 px-4 py-2.5 text-xs">
          <span className="font-semibold">{selectedIds.length} violations selected</span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => bulkMut.mutate({ violation_ids: selectedIds, action: 'confirm' })}
              className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-medium"
            >
              <Check className="h-3.5 w-3.5" /> Bulk Confirm
            </button>
            <button
              type="button"
              onClick={() => bulkMut.mutate({ violation_ids: selectedIds, action: 'reject' })}
              className="inline-flex items-center gap-1 px-3 py-1 rounded bg-rose-600 hover:bg-rose-500 text-white font-medium"
            >
              <X className="h-3.5 w-3.5" /> Bulk Reject
            </button>
          </div>
        </div>
      )}

      {/* Table */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400 uppercase text-[11px]">
            <tr>
              {canReview && <th className="p-3 w-8" />}
              <th className="p-3">Snapshot</th>
              <th className="p-3">Violation</th>
              <th className="p-3">Plate</th>
              <th className="p-3">Vehicle</th>
              <th className="p-3">Camera</th>
              <th className="p-3">Detected (IST)</th>
              <th className="p-3">Conf</th>
              <th className="p-3">Status</th>
              <th className="p-3">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {items.length === 0 ? (
              <tr>
                <td colSpan={10} className="p-8 text-center text-slate-500">
                  {violsQ.isLoading ? 'Loading violations...' : 'No matching violations found.'}
                </td>
              </tr>
            ) : (
              items.map((v) => (
                <tr key={v.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                  {canReview && (
                    <td className="p-3">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(v.id)}
                        onChange={() => toggleSelect(v.id)}
                      />
                    </td>
                  )}
                  <td className="p-3">
                    {v.thumbnail_url ? (
                      <AuthImage
                        src={v.thumbnail_url}
                        alt={v.violation_code}
                        className="h-10 w-16 rounded object-cover border border-slate-700"
                      />
                    ) : (
                      <div className="h-10 w-16 rounded bg-slate-800" />
                    )}
                  </td>
                  <td className="p-3 font-semibold">{formatViolationLabel(v.violation_code)}</td>
                  <td className="p-3 font-mono">{v.plate_number ?? 'UNREADABLE'}</td>
                  <td className="p-3 capitalize">{v.vehicle_type}</td>
                  <td className="p-3">{v.camera_name ?? '—'}</td>
                  <td className="p-3 text-slate-400">{formatIST(v.detected_at)}</td>
                  <td className="p-3">{(v.confidence * 100).toFixed(0)}%</td>
                  <td className="p-3">
                    <span className={`px-2 py-0.5 rounded border ${statusBadgeClass(v.status)}`}>
                      {v.status.replace('_', ' ')}
                    </span>
                  </td>
                  <td className="p-3">
                    <Link to={`/violations/${v.id}`} className="text-blue-400 hover:underline font-medium">
                      Inspect →
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>
          Showing {items.length} of {total} violations
        </span>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="px-3 py-1 rounded border border-slate-700 disabled:opacity-40"
          >
            Previous
          </button>
          <span className="px-2 py-1">Page {page}</span>
          <button
            type="button"
            disabled={page * 20 >= total}
            onClick={() => setPage((p) => p + 1)}
            className="px-3 py-1 rounded border border-slate-700 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
