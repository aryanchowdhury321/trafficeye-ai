import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Save } from 'lucide-react';
import { getSettingsApi, updateSettingsApi } from '../api/admin';
import { useRealtimeStore } from '../store/realtimeStore';

export function SettingsPage() {
  const addToast = useRealtimeStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const settingsQ = useQuery({ queryKey: ['settings'], queryFn: getSettingsApi });

  const [retentionDays, setRetentionDays] = useState(90);
  const [timezone, setTimezone] = useState('Asia/Kolkata');
  const [blurBystanders, setBlurBystanders] = useState(false);
  const [fines, setFines] = useState<Record<string, number>>({});
  const [enabled, setEnabled] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (settingsQ.data) {
      const gen = settingsQ.data.settings.general ?? {};
      setRetentionDays(Number(gen.retention_days ?? 90));
      setTimezone(String(gen.timezone ?? 'Asia/Kolkata'));
      setBlurBystanders(Boolean(gen.blur_bystanders ?? false));

      const fMap: Record<string, number> = {};
      const eMap: Record<string, boolean> = {};
      for (const vt of settingsQ.data.violation_types) {
        fMap[vt.code] = vt.default_fine;
        eMap[vt.code] = vt.is_enabled;
      }
      setFines(fMap);
      setEnabled(eMap);
    }
  }, [settingsQ.data]);

  const saveMut = useMutation({
    mutationFn: () =>
      updateSettingsApi({
        settings: {
          general: {
            retention_days: retentionDays,
            timezone,
            blur_bystanders: blurBystanders,
          },
        },
        violation_fines: fines,
        violation_enabled: enabled,
      }),
    onSuccess: () => {
      addToast({ title: 'System Settings Saved', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['settings'] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">System Settings</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Configure fine amounts, evidence retention policy, privacy, and timezone
          </p>
        </div>
        <button
          type="button"
          disabled={saveMut.isPending}
          onClick={() => saveMut.mutate()}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
        >
          <Save className="h-4 w-4" /> Save Settings
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4 text-xs">
          <h2 className="text-sm font-semibold">General & Privacy Policy</h2>
          <div>
            <label className="block text-slate-400 mb-1">Evidence Retention (Days)</label>
            <input
              type="number"
              min={1}
              max={3650}
              value={retentionDays}
              onChange={(e) => setRetentionDays(Number(e.target.value))}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
            />
            <p className="text-[11px] text-slate-400 mt-1">
              Confirmed violations and issued challans are preserved past retention cleanup.
            </p>
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Display Timezone</label>
            <input
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent"
            />
          </div>
          <label className="flex items-center gap-2 cursor-pointer pt-2">
            <input
              type="checkbox"
              checked={blurBystanders}
              onChange={(e) => setBlurBystanders(e.target.checked)}
            />
            <span>Blur faces of non-violating bystanders in evidence snapshots</span>
          </label>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold">Violation Fine Schedule (INR)</h2>
          <div className="space-y-2.5">
            {(settingsQ.data?.violation_types ?? []).map((vt) => (
              <div
                key={vt.code}
                className="flex items-center justify-between gap-3 p-2.5 rounded-lg border border-slate-200 dark:border-slate-800"
              >
                <div>
                  <div className="font-semibold">{vt.display_name}</div>
                  <div className="text-[11px] text-slate-400 font-mono">{vt.code}</div>
                </div>
                <div className="flex items-center gap-3">
                  <input
                    type="number"
                    min={0}
                    step={50}
                    value={fines[vt.code] ?? vt.default_fine}
                    onChange={(e) =>
                      setFines((prev) => ({ ...prev, [vt.code]: Number(e.target.value) }))
                    }
                    className="w-24 px-2 py-1 rounded border border-slate-700 bg-transparent text-right font-mono"
                  />
                  <input
                    type="checkbox"
                    checked={enabled[vt.code] ?? vt.is_enabled}
                    onChange={(e) =>
                      setEnabled((prev) => ({ ...prev, [vt.code]: e.target.checked }))
                    }
                    title="Default enabled"
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
