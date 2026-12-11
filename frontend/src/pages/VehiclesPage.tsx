import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { AlertCircle, Search } from 'lucide-react';
import { getVehicleDetailApi, listVehiclesApi } from '../api/vehicles';
import { formatIST, formatViolationLabel, statusBadgeClass } from '../utils/format';

export function VehiclesPage() {
  const [plate, setPlate] = useState('');
  const [repeatOnly, setRepeatOnly] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const vehiclesQ = useQuery({
    queryKey: ['vehicles', plate, repeatOnly],
    queryFn: () => listVehiclesApi(plate, repeatOnly),
  });

  const detailQ = useQuery({
    queryKey: ['vehicle', selectedId],
    queryFn: () => getVehicleDetailApi(selectedId!),
    enabled: Boolean(selectedId),
  });

  const items = vehiclesQ.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Vehicles Registry</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Search licence plates and inspect repeat-offender violation histories
        </p>
      </div>

      <div className="flex flex-wrap gap-3 items-center">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search registration plate..."
            value={plate}
            onChange={(e) => setPlate(e.target.value)}
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
          />
        </div>
        <label className="flex items-center gap-2 text-xs cursor-pointer">
          <input
            type="checkbox"
            checked={repeatOnly}
            onChange={(e) => setRepeatOnly(e.target.checked)}
          />
          <span>Repeat offenders only (2+ violations)</span>
        </label>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400 uppercase text-[11px]">
              <tr>
                <th className="p-3">Plate Number</th>
                <th className="p-3">Class</th>
                <th className="p-3">Violations</th>
                <th className="p-3">Last Seen (IST)</th>
                <th className="p-3">Flag</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={5} className="p-8 text-center text-slate-500">
                    No vehicles recorded yet.
                  </td>
                </tr>
              ) : (
                items.map((v) => (
                  <tr
                    key={v.id}
                    onClick={() => setSelectedId(v.id)}
                    className={`cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50 ${
                      selectedId === v.id ? 'bg-blue-500/10' : ''
                    }`}
                  >
                    <td className="p-3 font-mono font-semibold">{v.plate_number ?? 'TRACK-ONLY'}</td>
                    <td className="p-3 capitalize">{v.vehicle_type}</td>
                    <td className="p-3 font-bold">{v.total_violations}</td>
                    <td className="p-3 text-slate-400">{formatIST(v.last_seen_at)}</td>
                    <td className="p-3">
                      {v.is_repeat_offender && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-500/15 text-rose-400 border border-rose-500/30">
                          <AlertCircle className="h-3 w-3" /> Repeat Offender
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-3">Vehicle Violation History</h2>
          {!selectedId ? (
            <div className="text-xs text-slate-500 py-8 text-center">
              Select a vehicle row to inspect its violation timeline.
            </div>
          ) : detailQ.isLoading ? (
            <div className="text-xs text-slate-400">Loading history...</div>
          ) : (
            <div className="space-y-3">
              <div className="font-mono text-base font-bold">
                {detailQ.data?.plate_number ?? 'Track-only vehicle'}
              </div>
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {(detailQ.data?.violations ?? []).map((viol) => (
                  <Link
                    key={viol.id}
                    to={`/violations/${viol.id}`}
                    className="block rounded-lg border border-slate-200 dark:border-slate-800 p-2.5 text-xs hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <div className="flex justify-between">
                      <span className="font-semibold">{formatViolationLabel(viol.violation_code)}</span>
                      <span className={`px-1.5 py-0.5 rounded border ${statusBadgeClass(viol.status)}`}>
                        {viol.status}
                      </span>
                    </div>
                    <div className="text-slate-400 mt-1">{formatIST(viol.detected_at)}</div>
                  </Link>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
