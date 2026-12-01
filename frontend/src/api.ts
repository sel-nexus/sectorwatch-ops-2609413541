import type { AuditEvent, Identity, Incident, IncidentPage, LoginResponse, Page, Station } from './types';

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

/** Call an authenticated incident endpoint and surface API failures. */
async function incidentRequest<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(`${base}/incidents${path}`, {
    method,
    headers: { Authorization: `Bearer ${sessionStorage.getItem(SESSION_KEY) ?? ''}`, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 401) {
    sessionStorage.removeItem(SESSION_KEY);
    window.location.assign('/login');
    throw new Error('Session expired. Sign in again.');
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'Request failed. Check your input and try again.');
  }
  return response.json() as Promise<T>;
}

export const getIncidents = (query: string) => incidentRequest<IncidentPage>(query ? `?${query}` : '');
export const getRoster = () => incidentRequest<Identity[]>('/roster');
export const getIncident = (id: string) => incidentRequest<Incident>(`/${id}`);
export const createIncident = (body: unknown) => incidentRequest<Incident>('', 'POST', body);
export const incidentAction = (id: string, action: string, body: unknown) => incidentRequest<Incident>(`/${id}/${action}`, 'POST', body);

/** Call an authenticated station or audit endpoint. */
async function operationsRequest<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(`${base}${path}`, {
    method,
    headers: { Authorization: `Bearer ${sessionStorage.getItem(SESSION_KEY) ?? ''}`, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 401) {
    sessionStorage.removeItem(SESSION_KEY);
    window.location.assign('/login');
    throw new Error('Session expired. Sign in again.');
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { detail?: unknown } | null;
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'Request failed. Check your input and try again.');
  }
  return response.json() as Promise<T>;
}

export const getStations = (offset = 0) => operationsRequest<Page<Station>>(`/stations?limit=50&offset=${offset}`);
export const createStation = (body: unknown) => operationsRequest<Station>('/stations', 'POST', body);
export const updateStation = (id: string, body: unknown) => operationsRequest<Station>(`/stations/${id}`, 'PATCH', body);
export const decommissionStation = (id: string) => operationsRequest<Station>(`/stations/${id}/decommission`, 'POST', { confirmed: true });
export const getAudit = (offset = 0) => operationsRequest<Page<AuditEvent>>(`/audit?limit=50&offset=${offset}`);
