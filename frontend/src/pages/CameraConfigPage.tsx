import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Save } from 'lucide-react';
import { getCameraApi, updateCalibrationApi, updateRulesApi } from '../api/cameras';
import { ZoneEditorCanvas } from '../components/cameras/ZoneEditorCanvas';
import { useRealtimeStore } from '../store/realtimeStore';
import type { CameraCalibration } from '../types/domain';

const EMPTY_CAL: CameraCalibration = {
  stop_line: [],
  red_light_zone: [],
  traffic_light_roi: null,
  count_line: [],
  no_helmet_zone: [],
  lanes: [],
};

const RULE_LIST = [
  { key: 'red_light', label: 'Red-Light Jumping', desc: 'Crossing stop line into junction on RED' },
  { key: 'wrong_way', label: 'Wrong-Way Driving', desc: 'Driving opposite to calibrated lane arrow' },
  { key: 'no_helmet', label: 'Riding Without Helmet', desc: 'Two-wheeler rider without helmet' },
  { key: 'over_speed', label: 'Over-Speeding (Extensible)', desc: 'Exceeding speed limit between lines' },
  { key: 'triple_riding', label: 'Triple Riding (Extensible)', desc: '3+ riders on a motorcycle' },
  { key: 'stop_line', label: 'Stop-Line Crossing (Extensible)', desc: 'Stopped on/over stop line during RED' },
];

export function CameraConfigPage() {
  const { id } = useParams<{ id: string }>();
  const addToast = useRealtimeStore((s) => s.addToast);
  const queryClient = useQueryClient();

  const camQ = useQuery({
    queryKey: ['camera', id],
    queryFn: () => getCameraApi(id!),
    enabled: Boolean(id),
  });

  const [calibration, setCalibration] = useState<CameraCalibration>(EMPTY_CAL);
  const [enabledRules, setEnabledRules] = useState<Record<string, boolean>>({
    red_light: true,
    wrong_way: true,
    no_helmet: true,
    over_speed: false,
    triple_riding: false,
    stop_line: false,
  });
  const [thresholds, setThresholds] = useState<Record<string, number>>({
    red_light_grace_seconds: 0.5,
    wrong_way_angle_deg: 120,
    speed_limit_kmh: 60,
  });

  useEffect(() => {
    if (camQ.data) {
      setCalibration({ ...EMPTY_CAL, ...(camQ.data.calibration ?? {}) });
      setEnabledRules((prev) => ({ ...prev, ...(camQ.data.enabled_rules ?? {}) }));
      setThresholds((prev) => ({ ...prev, ...(camQ.data.rule_thresholds ?? {}) }));
    }
  }, [camQ.data]);

  const saveCalMut = useMutation({
    mutationFn: () => updateCalibrationApi(id!, calibration),
    onSuccess: () => {
      addToast({ title: 'Calibration Saved', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['camera', id] });
    },
  });

  const saveRulesMut = useMutation({
    mutationFn: () => updateRulesApi(id!, enabledRules, thresholds),
    onSuccess: () => {
      addToast({ title: 'Rules Updated', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['camera', id] });
    },
  });

  if (camQ.isLoading || !camQ.data) {
    return <div className="p-8 text-sm text-slate-400">Loading camera configuration...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            to="/cameras"
            className="p-2 rounded-lg border border-slate-300 dark:border-slate-700"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div>
            <h1 className="text-xl font-bold">Zone Editor & Rules — {camQ.data.name}</h1>
            <p className="text-xs text-slate-400">{camQ.data.location_name}</p>
          </div>
        </div>
        <button
          type="button"
          disabled={saveCalMut.isPending}
          onClick={() => saveCalMut.mutate()}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold"
        >
          <Save className="h-4 w-4" /> Save Zones
        </button>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
          <ZoneEditorCanvas
            snapshotUrl={`/api/v1/cameras/${id}/snapshot`}
            calibration={calibration}
            onChange={setCalibration}
          />
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Violation Rules & Thresholds</h2>
            <button
              type="button"
              disabled={saveRulesMut.isPending}
              onClick={() => saveRulesMut.mutate()}
              className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold"
            >
              Save Rules
            </button>
          </div>

          <div className="space-y-3">
            {RULE_LIST.map((r) => (
              <label
                key={r.key}
                className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 dark:border-slate-800 p-3 cursor-pointer"
              >
                <div>
                  <div className="text-xs font-semibold">{r.label}</div>
                  <div className="text-[11px] text-slate-400">{r.desc}</div>
                </div>
                <input
                  type="checkbox"
                  checked={Boolean(enabledRules[r.key])}
                  onChange={(e) =>
                    setEnabledRules((prev) => ({ ...prev, [r.key]: e.target.checked }))
                  }
                />
              </label>
            ))}
          </div>

          <div className="space-y-3 pt-2 border-t border-slate-200 dark:border-slate-800 text-xs">
            <div>
              <div className="flex justify-between mb-1">
                <span>Red-Light Grace Period</span>
                <span className="font-mono">{thresholds.red_light_grace_seconds ?? 0.5} s</span>
              </div>
              <input
                type="range"
                min={0}
                max={3}
                step={0.1}
                value={thresholds.red_light_grace_seconds ?? 0.5}
                onChange={(e) =>
                  setThresholds((t) => ({ ...t, red_light_grace_seconds: Number(e.target.value) }))
                }
                className="w-full"
              />
            </div>

            <div>
              <div className="flex justify-between mb-1">
                <span>Wrong-Way Angle Threshold</span>
                <span className="font-mono">{thresholds.wrong_way_angle_deg ?? 120}°</span>
              </div>
              <input
                type="range"
                min={90}
                max={165}
                step={5}
                value={thresholds.wrong_way_angle_deg ?? 120}
                onChange={(e) =>
                  setThresholds((t) => ({ ...t, wrong_way_angle_deg: Number(e.target.value) }))
                }
                className="w-full"
              />
            </div>

            <div>
              <div className="flex justify-between mb-1">
                <span>Speed Limit (km/h)</span>
                <span className="font-mono">{thresholds.speed_limit_kmh ?? 60} km/h</span>
              </div>
              <input
                type="range"
                min={20}
                max={120}
                step={5}
                value={thresholds.speed_limit_kmh ?? 60}
                onChange={(e) =>
                  setThresholds((t) => ({ ...t, speed_limit_kmh: Number(e.target.value) }))
                }
                className="w-full"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
