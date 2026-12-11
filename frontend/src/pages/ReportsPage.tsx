import { type FormEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileBarChart2 } from 'lucide-react';
import { downloadReportBlobApi, generateReportApi, listReportsApi } from '../api/admin';
import { useAuthStore } from '../store/authStore';
import { useRealtimeStore } from '../store/realtimeStore';
import { formatIST, statusBadgeClass } from '../utils/format';

export function ReportsPage() {
  const [reportType, setReportType] = useState<'daily' | 'weekly' | 'monthly' | 'custom'>('weekly');
  const [format, setFormat] = useState<'pdf' | 'csv' | 'xlsx'>('pdf');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const user = useAuthStore((s) => s.user);
  const canGenerate = user?.role === 'admin' || user?.role === 'operator';
  const addToast = useRealtimeStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const reportsQ = useQuery({
    queryKey: ['reports'],
    queryFn: listReportsApi,
    refetchInterval: 4000,
  });

  const genMut = useMutation({
    mutationFn: generateReportApi,
    onSuccess: () => {
      addToast({ title: 'Report Queued', description: 'Generating report file...' });
      void queryClient.invalidateQueries({ queryKey: ['reports'] });
    },
  });

  const handleGenerate = (e: FormEvent) => {
    e.preventDefault();
    genMut.mutate({
      report_type: reportType,
      format,
      date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
      date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
    });
  };

  const handleDownload = async (id: string, type: string, fmt: string) => {
    const blob = await downloadReportBlobApi(id);
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `trafficeye_${type}_${id.slice(0, 8)}.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Reports & Exports</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Generate PDF, CSV, and Excel violation & analytics summaries
        </p>
      </div>

      {canGenerate && (
        <form
          onSubmit={handleGenerate}
          className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end text-xs"
        >
          <div>
            <label className="block text-slate-400 mb-1">Report Period</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value as 'daily' | 'weekly' | 'monthly' | 'custom')}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
            >
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
              <option value="custom">Custom Range</option>
            </select>
          </div>

          <div>
            <label className="block text-slate-400 mb-1">Format</label>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value as 'pdf' | 'csv' | 'xlsx')}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
            >
              <option value="pdf">PDF Document</option>
              <option value="csv">CSV Spreadsheet</option>
              <option value="xlsx">Excel Workbook (.xlsx)</option>
            </select>
          </div>

          <div>
            <label className="block text-slate-400 mb-1">From Date</label>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
            />
          </div>

          <div>
            <label className="block text-slate-400 mb-1">To Date</label>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
            />
          </div>

          <button
            type="submit"
            disabled={genMut.isPending}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold"
          >
            <FileBarChart2 className="h-4 w-4" /> Generate Report
          </button>
        </form>
      )}

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400 uppercase text-[11px]">
            <tr>
              <th className="p-3">Type</th>
              <th className="p-3">Format</th>
              <th className="p-3">Status</th>
              <th className="p-3">Size</th>
              <th className="p-3">Created (IST)</th>
              <th className="p-3">Download</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {(reportsQ.data ?? []).map((r) => (
              <tr key={r.id}>
                <td className="p-3 capitalize font-medium">{r.report_type}</td>
                <td className="p-3 uppercase font-mono">{r.format}</td>
                <td className="p-3">
                  <span className={`px-2 py-0.5 rounded border ${statusBadgeClass(r.status)}`}>
                    {r.status}
                  </span>
                </td>
                <td className="p-3 text-slate-400">
                  {r.file_size ? `${(r.file_size / 1024).toFixed(1)} KB` : '—'}
                </td>
                <td className="p-3 text-slate-400">{formatIST(r.created_at)}</td>
                <td className="p-3">
                  {r.status === 'completed' ? (
                    <button
                      type="button"
                      onClick={() => void handleDownload(r.id, r.report_type, r.format)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white"
                    >
                      <Download className="h-3.5 w-3.5" /> Download
                    </button>
                  ) : (
                    <span className="text-slate-500">—</span>
                  )}
                </td>
              </tr>
            ))}
            {(reportsQ.data ?? []).length === 0 && (
              <tr>
                <td colSpan={6} className="p-8 text-center text-slate-500">
                  No reports generated yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
