import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import App from './App';
import * as api from './api';

const operator = { id: '1', name: 'Rohan Mehta', email: 'rohan@sectorwatch.local', role: 'watch_officer' };

beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState({}, '', '/workspace');
  vi.spyOn(api, 'getRoster').mockResolvedValue([]);
  vi.spyOn(api, 'getIncidents').mockResolvedValue({ items: [], total: 0 });
});

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe('operator session', () => {
  it('authenticates through login and signs out of the workspace', async () => {
    vi.spyOn(api, 'login').mockResolvedValue({ access_token: 'token', token_type: 'bearer', user: operator });
    const user = userEvent.setup();
    render(<App />);
    await user.selectOptions(await screen.findByLabelText('DEVELOPMENT ROSTER OPTIONAL'), 'rohan.mehta@sectorwatch.local');
    await user.click(screen.getByRole('button', { name: /enter console/i }));
    expect(await screen.findByRole('heading', { name: /incident queue/i })).toBeInTheDocument();
    expect(screen.getByText('Rohan Mehta / Watch Officer')).toBeInTheDocument();
    expect(sessionStorage.getItem(api.SESSION_KEY)).toBe('token');
    await user.click(screen.getByRole('button', { name: /sign out/i }));
    expect(await screen.findByRole('heading', { name: /sign in to/i })).toBeInTheDocument();
    expect(sessionStorage.getItem(api.SESSION_KEY)).toBeNull();
  });

  it('verifies a stored session before showing the workspace', async () => {
    sessionStorage.setItem(api.SESSION_KEY, 'valid');
    let resolve!: (value: typeof operator) => void;
    vi.spyOn(api, 'currentUser').mockReturnValue(new Promise((done) => { resolve = done; }));
    render(<App />);
    expect(screen.getByRole('status')).toHaveTextContent('VERIFYING OPERATOR SESSION');
    resolve(operator);
    expect(await screen.findByRole('heading', { name: /incident queue/i })).toBeInTheDocument();
  });

  it('returns to sign-in when a stored session expires', async () => {
    sessionStorage.setItem(api.SESSION_KEY, 'expired');
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('', { status: 401 }));
    render(<App />);
    expect(await screen.findByRole('heading', { name: /sign in to/i })).toBeInTheDocument();
    expect(sessionStorage.getItem(api.SESSION_KEY)).toBeNull();
    expect(screen.queryByRole('heading', { name: /incident queue/i })).not.toBeInTheDocument();
  });

  it('retries a verification failure and restores the workspace', async () => {
    sessionStorage.setItem(api.SESSION_KEY, 'valid');
    vi.spyOn(api, 'currentUser').mockRejectedValueOnce(new Error('Verification unavailable')).mockResolvedValueOnce(operator);
    const user = userEvent.setup();
    render(<App />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Verification unavailable');
    await user.click(screen.getByRole('button', { name: 'RETRY' }));
    expect(await screen.findByRole('heading', { name: /incident queue/i })).toBeInTheDocument();
  });

  it('allows sign out after a verification failure', async () => {
    sessionStorage.setItem(api.SESSION_KEY, 'valid');
    vi.spyOn(api, 'currentUser').mockRejectedValue(new Error('Verification unavailable'));
    const user = userEvent.setup();
    render(<App />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Verification unavailable');
    await user.click(screen.getByRole('button', { name: 'SIGN OUT' }));
    expect(await screen.findByRole('heading', { name: /sign in to/i })).toBeInTheDocument();
    expect(sessionStorage.getItem(api.SESSION_KEY)).toBeNull();
  });
});
