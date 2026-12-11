import { create } from 'zustand';

export interface ToastMessage {
  id: string;
  title: string;
  description?: string;
  variant?: 'info' | 'success' | 'error' | 'warning';
}

interface RealtimeStore {
  wsConnected: boolean;
  liveAlerts: Array<{
    id: string;
    violation_code: string;
    plate_number: string | null;
    camera_id: string;
    detected_at: string;
  }>;
  cameraStats: Record<
    string,
    { fps: number; signal_state: string; counts: { total?: number; line_in?: number; line_out?: number } }
  >;
  flashingCameras: Record<string, number>;
  toasts: ToastMessage[];
  setWsConnected: (connected: boolean) => void;
  pushLiveAlert: (alert: {
    id: string;
    violation_code: string;
    plate_number: string | null;
    camera_id: string;
    detected_at: string;
  }) => void;
  updateCameraStats: (
    cameraId: string,
    stats: { fps: number; signal_state: string; counts: { total?: number; line_in?: number; line_out?: number } },
  ) => void;
  addToast: (toast: Omit<ToastMessage, 'id'>) => void;
  dismissToast: (id: string) => void;
}

export const useRealtimeStore = create<RealtimeStore>((set) => ({
  wsConnected: false,
  liveAlerts: [],
  cameraStats: {},
  flashingCameras: {},
  toasts: [],
  setWsConnected: (wsConnected) => set({ wsConnected }),
  pushLiveAlert: (alert) =>
    set((state) => ({
      liveAlerts: [alert, ...state.liveAlerts].slice(0, 30),
      flashingCameras: { ...state.flashingCameras, [alert.camera_id]: Date.now() },
    })),
  updateCameraStats: (cameraId, stats) =>
    set((state) => ({
      cameraStats: { ...state.cameraStats, [cameraId]: stats },
    })),
  addToast: (toast) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    set((state) => ({ toasts: [...state.toasts, { ...toast, id }].slice(-5) }));
    setTimeout(() => {
      set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) }));
    }, 4500);
  },
  dismissToast: (id) => set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) })),
}));
