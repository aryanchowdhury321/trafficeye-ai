import { apiClient } from './client';
import type {
  AnalyticsSummary,
  CameraHotspot,
  HeatmapCell,
  TimeseriesPoint,
  TopOffender,
  TrafficVolumePoint,
} from '../types/domain';

export async function getAnalyticsSummaryApi(cameraId?: string): Promise<AnalyticsSummary> {
  const { data } = await apiClient.get<AnalyticsSummary>('/analytics/summary', {
    params: cameraId ? { camera_id: cameraId } : {},
  });
  return data;
}

export async function getViolationsTimeseriesApi(
  interval: 'hour' | 'day' = 'day',
  cameraId?: string,
): Promise<TimeseriesPoint[]> {
  const { data } = await apiClient.get<TimeseriesPoint[]>('/analytics/violations-timeseries', {
    params: { interval, ...(cameraId ? { camera_id: cameraId } : {}) },
  });
  return data;
}

export async function getTrafficVolumeApi(
  cameraId?: string,
  hours = 24,
): Promise<TrafficVolumePoint[]> {
  const { data } = await apiClient.get<TrafficVolumePoint[]>('/analytics/traffic-volume', {
    params: { hours, ...(cameraId ? { camera_id: cameraId } : {}) },
  });
  return data;
}

export async function getHeatmapApi(cameraId?: string): Promise<HeatmapCell[]> {
  const { data } = await apiClient.get<HeatmapCell[]>('/analytics/heatmap', {
    params: cameraId ? { camera_id: cameraId } : {},
  });
  return data;
}

export async function getTopOffendersApi(): Promise<TopOffender[]> {
  const { data } = await apiClient.get<TopOffender[]>('/analytics/top-offenders');
  return data;
}

export async function getHotspotsApi(): Promise<CameraHotspot[]> {
  const { data } = await apiClient.get<CameraHotspot[]>('/analytics/hotspots');
  return data;
}

export async function getVehicleDistributionApi(
  cameraId?: string,
): Promise<Array<{ vehicle_type: string; count: number }>> {
  const { data } = await apiClient.get<Array<{ vehicle_type: string; count: number }>>(
    '/analytics/vehicle-distribution',
    { params: cameraId ? { camera_id: cameraId } : {} },
  );
  return data;
}
