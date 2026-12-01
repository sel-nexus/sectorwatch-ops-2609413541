import type { Identity, LoginResponse } from './types';

const base = import.meta.env.VITE_API_BASE_URL ?? '/api/v1';
export const SESSION_KEY = 'sectorwatch.token';

/** Authenticate without clearing an existing session on an invalid login. */
export async function login(email: string, password: string): Promise<LoginResponse> {
  const response = await fetch(`${base}/auth/login`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  if (response.status === 401) throw new Error('Invalid email or password.');
  if (!response.ok) throw new Error('Sign-in service unavailable. Please try again.');
  return response.json() as Promise<LoginResponse>;
}

/** Validate a stored token with the server before revealing the workspace. */
export async function currentUser(token: string): Promise<Identity> {
  const response = await fetch(`${base}/auth/me`, { headers: { Authorization: `Bearer ${token}` } });
  if (response.status === 401) {
    sessionStorage.removeItem(SESSION_KEY);
    throw new Error('Session expired. Sign in again.');
  }
  if (!response.ok) throw new Error('Unable to verify session. Please try again.');
  return response.json() as Promise<Identity>;
}
