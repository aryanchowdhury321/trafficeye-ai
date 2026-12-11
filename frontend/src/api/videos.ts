import { apiClient } from './client';
import type { Paginated, VideoUpload } from '../types/domain';

export async function listVideosApi(page = 1, pageSize = 20): Promise<Paginated<VideoUpload>> {
  const { data } = await apiClient.get<Paginated<VideoUpload>>('/videos', {
    params: { page, page_size: pageSize },
  });
  return data;
}

export async function uploadVideoApi(
  file: File,
  cameraId: string | null,
  onProgress?: (pct: number) => void,
): Promise<VideoUpload> {
  const form = new FormData();
  form.append('file', file);
  if (cameraId) {
    form.append('camera_id', cameraId);
  }
  const { data } = await apiClient.post<VideoUpload>('/videos/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: (ev) => {
      if (onProgress && ev.total) {
        onProgress(Math.round((ev.loaded / ev.total) * 100));
      }
    },
  });
  return data;
}

export async function processVideoApi(videoId: string, cameraId?: string | null): Promise<VideoUpload> {
  const { data } = await apiClient.post<VideoUpload>(`/videos/${videoId}/process`, {
    camera_id: cameraId ?? null,
  });
  return data;
}

export async function deleteVideoApi(videoId: string): Promise<void> {
  await apiClient.delete(`/videos/${videoId}`);
}

export async function downloadAnnotatedVideoBlobApi(videoId: string): Promise<Blob> {
  const { data } = await apiClient.get<Blob>(`/videos/${videoId}/annotated`, {
    responseType: 'blob',
  });
  return data;
}
