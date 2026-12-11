import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { listAuditLogsApi } from '../api/admin';
import { formatIST } from '../utils/format';

export function AuditLogPage() {
  const [page, setPage] = useState(1);
  const [action, setAction] = useState('');
  const [entityType, setEntityType] = useState('');

  const logsQ = useQuery({
    queryKey: ['audit-logs', page, action, entityType],
    queryFn: () => listAuditLogsApi(page, action, entityType),
  });

  const items = logsQ.data?.items ?? [];
  const total = logsQ.data?.total ?? 0;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Audit Log</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Immutable log of logins, violation reviews, evidence views, config updates, and exports
        </p>
      </div>

      <div className="flex flex-wrap gap-3 text-xs">
        <input
          placeholder="Filter by action (e.g. violation.confirm)..."
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 min-w-[240px]"
        />
        <input
          placeholder="Entity type (e.g. evidence, camera, user)..."
          value={entityType}
          onChange={(e) => {
            setEntityType(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 min-w-[220px]"
        />
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-400 uppercase text-[11px]">
            <tr>
              <th className="p-3">Timestamp (IST)</th>
              <th className="p-3">Action</th>
              <th className="p-3">Entity</th>
              <th className="p-3">IP Address</th>
              <th className="p-3">Metadata</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {items.map((log) => (
              <tr key={log.id}>
                <td className="p-3 text-slate-400">{formatIST(log.timestamp)}</td>
                <td className="p-3 font-mono font-semibold text-blue-400">{log.action}</td>
                <td className="p-3">
                  {log.entity_type} {log.entity_id ? `(${log.entity_id.slice(0, 8)}...)` : ''}
                </td>
                <td className="p-3 font-mono text-slate-400">{log.ip_address ?? '—'}</td>
                <td className="p-3 font-mono text-[11px] text-slate-400 max-w-md truncate">
                  {JSON.stringify(log.metadata_json)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>
          Showing {items.length} of {total} audit entries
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
          <button
            type="button"
            disabled={page * 25 >= total}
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
