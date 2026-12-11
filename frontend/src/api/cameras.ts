import { apiClient } from './client';
import type {
  Camera,
  CameraCalibration,
  CameraHealthPoint,
  CameraSourceType,
  Paginated,
  SignalMode,
} from '../types/domain';

export interface CameraCreatePayload {
  name: string;
  location_name: string;
  latitude?: number | null;
  longitude?: number | null;
  source_type: CameraSourceType;
  source_url: string;
  resolution?: string;
  fps?: number;
  signal_mode?: SignalMode;
  signal_timer_config?: Record<string, number>;
}

export async function listCamerasApi(page = 1, pageSize = 50): Promise<Paginated<Camera>> {
  const { data } = await apiClient.get<Paginated<Camera>>('/cameras', {
    params: { page, page_size: pageSize },
  });
  return data;
}

export async function getCameraApi(id: string): Promise<Camera> {
  const { data } = await apiClient.get<Camera>(`/cameras/${id}`);
  return data;
}

export async function createCameraApi(payload: CameraCreatePayload): Promise<Camera> {
  const { data } = await apiClient.post<Camera>('/cameras', payload);
  return data;
}

export async function deleteCameraApi(id: string): Promise<void> {
  await apiClient.delete(`/cameras/${id}`);
}

export async function startCameraApi(id: string): Promise<Camera> {
  const { data } = await apiClient.post<Camera>(`/cameras/${id}/start`);
  return data;
}

export async function stopCameraApi(id: string): Promise<Camera> {
  const { data } = await apiClient.post<Camera>(`/cameras/${id}/stop`);
  return data;
}

export async function updateCalibrationApi(
  id: string,
  calibration: CameraCalibration,
): Promise<Camera> {
  const { data } = await apiClient.put<Camera>(`/cameras/${id}/calibration`, calibration);
  return data;
}

export async function updateRulesApi(
  id: string,
  enabled_rules: Record<string, boolean>,
  rule_thresholds: Record<string, number>,
): Promise<Camera> {
  const { data } = await apiClient.put<Camera>(`/cameras/${id}/rules`, {
    enabled_rules,
    rule_thresholds,
  });
  return data;
}

export async function setSignalStateApi(
  id: string,
  state: 'RED' | 'YELLOW' | 'GREEN' | 'UNKNOWN',
): Promise<void> {
  await apiClient.post(`/cameras/${id}/signal-state`, { state });
}

export async function getCameraHealthApi(id: string): Promise<CameraHealthPoint[]> {
  const { data } = await apiClient.get<CameraHealthPoint[]>(`/cameras/${id}/health`);
  return data;
}
