import { apiClient } from './client';
import type { Paginated, Vehicle, VehicleDetail } from '../types/domain';

export async function listVehiclesApi(
  plate = '',
  repeatOnly = false,
  page = 1,
): Promise<Paginated<Vehicle>> {
  const { data } = await apiClient.get<Paginated<Vehicle>>('/vehicles', {
    params: {
      page,
      page_size: 20,
      ...(plate ? { plate } : {}),
      ...(repeatOnly ? { repeat_only: true } : {}),
    },
  });
  return data;
}

export async function getVehicleDetailApi(id: string): Promise<VehicleDetail> {
  const { data } = await apiClient.get<VehicleDetail>(`/vehicles/${id}`);
  return data;
}
