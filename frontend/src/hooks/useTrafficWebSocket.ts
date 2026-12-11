import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { API_BASE_URL } from '../api/client';
import { useAuthStore } from '../store/authStore';
import { useRealtimeStore } from '../store/realtimeStore';

export function useTrafficWebSocket(): void {
  const accessToken = useAuthStore((s) => s.accessToken);
  const queryClient = useQueryClient();
  const { setWsConnected, pushLiveAlert, updateCameraStats, addToast } = useRealtimeStore();

  useEffect(() => {
    if (!accessToken) {
      setWsConnected(false);
      return;
    }

    const wsBase = API_BASE_URL.replace(/^http/, 'ws');
    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let closedByUser = false;

    const connect = () => {
      ws = new WebSocket(`${wsBase}/ws/events?token=${encodeURIComponent(accessToken)}`);

      ws.onopen = () => {
        setWsConnected(true);
      };

      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data) as {
            event: string;
            data: Record<string, unknown>;
          };
          if (msg.event === 'violation.created') {
            const d = msg.data;
            pushLiveAlert({
              id: String(d.id ?? ''),
              violation_code: String(d.violation_code ?? ''),
              plate_number: (d.plate_number as string | null) ?? null,
              camera_id: String(d.camera_id ?? ''),
              detected_at: String(d.detected_at ?? new Date().toISOString()),
            });
            addToast({
              title: `Violation: ${String(d.violation_code ?? '')}`,
              description: `Plate ${String(d.plate_number ?? 'UNREADABLE')}`,
              variant: 'warning',
            });
            void queryClient.invalidateQueries({ queryKey: ['violations'] });
            void queryClient.invalidateQueries({ queryKey: ['analytics'] });
          } else if (msg.event === 'violation.updated') {
            void queryClient.invalidateQueries({ queryKey: ['violations'] });
            void queryClient.invalidateQueries({ queryKey: ['violation'] });
            void queryClient.invalidateQueries({ queryKey: ['analytics'] });
          } else if (msg.event === 'camera.status') {
            void queryClient.invalidateQueries({ queryKey: ['cameras'] });
          } else if (msg.event === 'video.progress') {
            void queryClient.invalidateQueries({ queryKey: ['videos'] });
          } else if (msg.event === 'stats.update') {
            const d = msg.data;
            const cid = String(d.camera_id ?? '');
            if (cid) {
              updateCameraStats(cid, {
                fps: Number(d.fps ?? 0),
                signal_state: String(d.signal_state ?? 'UNKNOWN'),
                counts: (d.counts as { total?: number; line_in?: number; line_out?: number }) ?? {},
              });
            }
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (!closedByUser) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();
    return () => {
      closedByUser = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, [accessToken, addToast, pushLiveAlert, queryClient, setWsConnected, updateCameraStats]);
}
