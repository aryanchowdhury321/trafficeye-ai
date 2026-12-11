import { apiClient } from './client';
import type { TokenResponse, User } from '../types/auth';

export async function loginApi(email: string, password: string): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>('/auth/login', { email, password });
  return data;
}

export async function getMeApi(): Promise<User> {
  const { data } = await apiClient.get<User>('/auth/me');
  return data;
}

export async function logoutApi(): Promise<void> {
  await apiClient.post('/auth/logout');
}
