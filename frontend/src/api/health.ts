import { apiClient } from './client';
import type { HealthResponse } from '../types/auth';

export async function fetchHealthApi(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>('/health');
  return data;
}
