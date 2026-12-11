import { apiClient } from './client';
import type { User, UserRole } from '../types/auth';
import type { Paginated } from '../types/domain';

export interface ReportJob {
  id: string;
  report_type: string;
  format: string;
  status: string;
  file_size: number | null;
  error_message: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface ViolationTypeSetting {
  code: string;
  display_name: string;
  description: string;
  default_fine: number;
  severity: string;
  is_enabled: boolean;
}

export interface SettingsBundle {
  settings: Record<string, Record<string, unknown>>;
  violation_types: ViolationTypeSetting[];
}

export interface AuditLogEntry {
  id: string;
  user_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  ip_address: string | null;
  metadata_json: Record<string, unknown>;
  timestamp: string;
}

export async function generateReportApi(payload: {
  report_type: 'daily' | 'weekly' | 'monthly' | 'custom';
  format: 'pdf' | 'csv' | 'xlsx';
  date_from?: string;
  date_to?: string;
  camera_ids?: string[];
  violation_codes?: string[];
}): Promise<ReportJob> {
  const { data } = await apiClient.post<ReportJob>('/reports/generate', payload);
  return data;
}

export async function listReportsApi(): Promise<ReportJob[]> {
  const { data } = await apiClient.get<ReportJob[]>('/reports');
  return data;
}

export async function downloadReportBlobApi(id: string): Promise<Blob> {
  const { data } = await apiClient.get<Blob>(`/reports/${id}/download`, { responseType: 'blob' });
  return data;
}

export async function listUsersApi(page = 1): Promise<Paginated<User>> {
  const { data } = await apiClient.get<Paginated<User>>('/users', {
    params: { page, page_size: 50 },
  });
  return data;
}

export async function createUserApi(payload: {
  full_name: string;
  email: string;
  password: string;
  role: UserRole;
}): Promise<User> {
  const { data } = await apiClient.post<User>('/users', payload);
  return data;
}

export async function updateUserApi(
  id: string,
  payload: { full_name?: string; role?: UserRole; is_active?: boolean; password?: string },
): Promise<User> {
  const { data } = await apiClient.patch<User>(`/users/${id}`, payload);
  return data;
}

export async function deleteUserApi(id: string): Promise<void> {
  await apiClient.delete(`/users/${id}`);
}

export async function getSettingsApi(): Promise<SettingsBundle> {
  const { data } = await apiClient.get<SettingsBundle>('/settings');
  return data;
}

export async function updateSettingsApi(payload: {
  settings: Record<string, Record<string, unknown>>;
  violation_fines: Record<string, number>;
  violation_enabled: Record<string, boolean>;
}): Promise<SettingsBundle> {
  const { data } = await apiClient.put<SettingsBundle>('/settings', payload);
  return data;
}

export async function listAuditLogsApi(
  page = 1,
  action = '',
  entityType = '',
): Promise<Paginated<AuditLogEntry>> {
  const { data } = await apiClient.get<Paginated<AuditLogEntry>>('/audit-logs', {
    params: {
      page,
      page_size: 25,
      ...(action ? { action } : {}),
      ...(entityType ? { entity_type: entityType } : {}),
    },
  });
  return data;
}
