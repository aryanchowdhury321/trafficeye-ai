import { apiClient } from './client';
import type { Paginated, Violation, ViolationDetail } from '../types/domain';

export interface ViolationsFilterParams {
  page?: number;
  page_size?: number;
  camera_id?: string;
  violation_code?: string;
  status?: string;
  plate?: string;
  vehicle_type?: string;
  min_confidence?: number;
  manual_review_only?: boolean;
  date_from?: string;
  date_to?: string;
  sort_by?: string;
  sort_dir?: 'asc' | 'desc';
}

export async function listViolationsApi(
  params: ViolationsFilterParams,
): Promise<Paginated<Violation>> {
  const cleanParams = Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== '' && v !== undefined && v !== null),
  );
  const { data } = await apiClient.get<Paginated<Violation>>('/violations', {
    params: cleanParams,
  });
  return data;
}

export async function getViolationDetailApi(id: string): Promise<ViolationDetail> {
  const { data } = await apiClient.get<ViolationDetail>(`/violations/${id}`);
  return data;
}

export async function reviewViolationApi(
  id: string,
  payload: { action: 'confirm' | 'reject'; plate_number?: string; review_notes?: string },
): Promise<Violation> {
  const { data } = await apiClient.patch<Violation>(`/violations/${id}/review`, payload);
  return data;
}

export async function bulkReviewViolationsApi(payload: {
  violation_ids: string[];
  action: 'confirm' | 'reject';
  review_notes?: string;
}): Promise<{ message: string }> {
  const { data } = await apiClient.post<{ message: string }>('/violations/bulk-review', payload);
  return data;
}

export async function verifyEvidenceIntegrityApi(
  violationId: string,
  evidenceId: string,
): Promise<{ evidence_id: string; expected_sha256: string; actual_sha256: string; verified: boolean }> {
  const { data } = await apiClient.get<{
    evidence_id: string;
    expected_sha256: string;
    actual_sha256: string;
    verified: boolean;
  }>(`/violations/${violationId}/evidence/${evidenceId}/verify`);
  return data;
}
