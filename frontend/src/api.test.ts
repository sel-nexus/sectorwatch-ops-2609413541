// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createIncident, createStation, currentUser, getIncidents, getStations, login, SESSION_KEY } from './api';

const assign = vi.fn();
let storage: Map<string, string>;

beforeEach(() => {
  storage = new Map([[SESSION_KEY, 'test-token']]);
  vi.stubGlobal('sessionStorage', {
    getItem: (key: string) => storage.get(key) ?? null,
    removeItem: (key: string) => storage.delete(key),
  });
  vi.stubGlobal('window', { location: { assign } });
  assign.mockReset();
});

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe('authenticated request helpers', () => {
  it.each([
    ['incident', () => createIncident({ summary: 'Noise' }), '/incidents'],
    ['station', () => createStation({ code: 'GS-01' }), '/stations'],
  ])('returns the %s response and sends the token and JSON body', async (_name, request, path) => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ id: 'new' }), { status: 201 }));
    await expect(request()).resolves.toEqual({ id: 'new' });
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining(path), expect.objectContaining({
      method: 'POST',
      headers: { Authorization: 'Bearer test-token', 'Content-Type': 'application/json' },
      body: expect.any(String),
    }));
    const options = fetchMock.mock.calls[0][1];
    expect(JSON.parse(String(options?.body))).toEqual(path === '/incidents' ? { summary: 'Noise' } : { code: 'GS-01' });
  });

  it.each([
    ['incident', () => getIncidents('state=Detected')],
    ['operations', () => getStations()],
  ])('%s clears the session and redirects on 401', async (_name, request) => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('', { status: 401 }));
    await expect(request()).rejects.toThrow('Session expired. Sign in again.');
    expect(storage.has(SESSION_KEY)).toBe(false);
    expect(assign).toHaveBeenCalledWith('/login');
  });

  it.each([
    ['incident', () => getIncidents('')],
    ['operations', () => getStations()],
  ])('%s surfaces API errors and falls back for invalid payloads', async (_name, request) => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'Rejected' }), { status: 422 }))
      .mockResolvedValueOnce(new Response('not json', { status: 500 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: ['invalid'] }), { status: 400 }));
    await expect(request()).rejects.toThrow('Rejected');
    await expect(request()).rejects.toThrow('Request failed. Check your input and try again.');
    await expect(request()).rejects.toThrow('Request failed. Check your input and try again.');
    expect(storage.get(SESSION_KEY)).toBe('test-token');
    expect(assign).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });
});

describe('authentication requests', () => {
  it('returns a login response and preserves the session on invalid credentials', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: 'new-token' }), { status: 200 }))
      .mockResolvedValueOnce(new Response('', { status: 401 }))
      .mockResolvedValueOnce(new Response('', { status: 503 }));
    await expect(login('a@example.com', 'password')).resolves.toEqual({ access_token: 'new-token' });
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ method: 'POST', body: JSON.stringify({ email: 'a@example.com', password: 'password' }) });
    await expect(login('a@example.com', 'bad')).rejects.toThrow('Invalid email or password.');
    await expect(login('a@example.com', 'bad')).rejects.toThrow('Sign-in service unavailable. Please try again.');
    expect(storage.get(SESSION_KEY)).toBe('test-token');
  });

  it('validates the token and clears it only on an expired session', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify({ id: 'user' }), { status: 200 }))
      .mockResolvedValueOnce(new Response('', { status: 503 }))
      .mockResolvedValueOnce(new Response('', { status: 401 }));
    await expect(currentUser('test-token')).resolves.toEqual({ id: 'user' });
    expect(fetchMock.mock.calls[0][1]).toEqual({ headers: { Authorization: 'Bearer test-token' } });
    await expect(currentUser('test-token')).rejects.toThrow('Unable to verify session. Please try again.');
    expect(storage.has(SESSION_KEY)).toBe(true);
    await expect(currentUser('test-token')).rejects.toThrow('Session expired. Sign in again.');
    expect(storage.has(SESSION_KEY)).toBe(false);
  });
});
