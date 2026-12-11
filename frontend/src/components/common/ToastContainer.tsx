import { X } from 'lucide-react';
import { useRealtimeStore } from '../../store/realtimeStore';

export function ToastContainer() {
  const { toasts, dismissToast } = useRealtimeStore();
  if (toasts.length === 0) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 space-y-2 max-w-sm w-full pointer-events-none">
      {toasts.map((t) => (
        <div
          key={t.id}
          className="pointer-events-auto flex items-start justify-between gap-3 rounded-xl border border-slate-700 bg-slate-900/95 text-slate-100 p-3.5 shadow-xl"
        >
          <div>
            <div className="text-sm font-semibold">{t.title}</div>
            {t.description && <div className="text-xs text-slate-400 mt-0.5">{t.description}</div>}
          </div>
          <button
            type="button"
            aria-label="Dismiss notification"
            onClick={() => dismissToast(t.id)}
            className="text-slate-400 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ))}
    </div>
  );
}
