import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import Login from './Login';
import * as api from './api';

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('operator login', () => {
  it('fills a selected demo identity and passes the authenticated response to the shell', async () => {
    const session = { access_token: 'token', token_type: 'bearer', user: { id: '1', name: 'Rohan Mehta', role: 'watch_officer', email: 'rohan.mehta@sectorwatch.local' } };
    const request = vi.spyOn(api, 'login').mockResolvedValue(session);
    const authenticated = vi.fn();
    const user = userEvent.setup();
    render(<Login onAuthenticated={authenticated} />);
    await user.selectOptions(screen.getByLabelText(/development roster/i), 'rohan.mehta@sectorwatch.local');
    expect(screen.getByLabelText(/operator email/i)).toHaveValue('rohan.mehta@sectorwatch.local');
    expect(screen.getByLabelText(/^password/i)).toHaveValue('watch-demo-only');
    await user.click(screen.getByRole('button', { name: /enter console/i }));
    await waitFor(() => expect(authenticated).toHaveBeenCalledWith(session));
    expect(request).toHaveBeenCalledWith('rohan.mehta@sectorwatch.local', 'watch-demo-only');
  });

  it('displays an accessible error and keeps the operator on the form after rejection', async () => {
    vi.spyOn(api, 'login').mockRejectedValue(new Error('Invalid email or password.'));
    const authenticated = vi.fn();
    const user = userEvent.setup();
    render(<Login onAuthenticated={authenticated} />);
    await user.type(screen.getByLabelText(/operator email/i), 'rohan.mehta@sectorwatch.local');
    await user.type(screen.getByLabelText(/^password/i), 'wrong');
    await user.click(screen.getByRole('button', { name: /enter console/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.');
    expect(screen.getByLabelText(/operator email/i)).toHaveAttribute('aria-invalid', 'true');
    expect(authenticated).not.toHaveBeenCalled();
  });
});
