export type UserRole = 'admin' | 'operator' | 'viewer';

export interface User {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface HealthComponent {
  status: 'ok' | 'degraded' | 'error';
  detail: string;
}

export interface HealthResponse {
  status: 'healthy' | 'degraded' | 'unhealthy';
  version: string;
  timestamp: string;
  database: HealthComponent;
  storage: HealthComponent;
  workers: HealthComponent;
}
