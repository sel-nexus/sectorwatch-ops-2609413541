import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { MemoryRouter } from 'react-router-dom';
import Stations from './Stations';
import Audit from './Audit';
import * as api from './api';
import type { Station } from './types';

const station: Station = { id: '1', code: 'GS-NORTH-01', region: 'North', latitude: 69, longitude: 18, status: 'Nominal', uplink_band: 'X-band', threshold: 5, active: true, created_at: '2025-01-01T00:00:00Z', updated_at: '2025-01-01T00:00:00Z' };
const engineer = { id: '1', email: 'tomas@example.com', name: 'Tomas Novak', role: 'ground_systems_engineer' };
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('station registry and shift audit', () => {
  it('shows stations to watch officers without mutation controls', async () => {
    vi.spyOn(api, 'getStations').mockResolvedValue({ items: [station], total: 1 });
    render(<MemoryRouter><Stations user={{ ...engineer, role: 'watch_officer' }} /></MemoryRouter>);
    expect(await screen.findByText('GS-NORTH-01')).toBeInTheDocument();
    expect(screen.getByText('5%')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /register station/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /decommission/i })).not.toBeInTheDocument();
  });

  it('submits engineer changes and surfaces errors', async () => {
    vi.spyOn(api, 'getStations').mockResolvedValue({ items: [station], total: 1 });
    const update = vi.spyOn(api, 'updateStation').mockRejectedValue(new Error('Command rejected'));
    const user = userEvent.setup();
    render(<MemoryRouter><Stations user={engineer} /></MemoryRouter>);
    await screen.findByText('GS-NORTH-01');
    await user.clear(screen.getByLabelText('Threshold for GS-NORTH-01'));
    await user.type(screen.getByLabelText('Threshold for GS-NORTH-01'), '12');
    await user.click(screen.getByRole('button', { name: 'SAVE SETTINGS' }));
    expect(update).toHaveBeenCalledWith('1', { status: 'Nominal', threshold: 12 });
    expect(await screen.findByRole('alert')).toHaveTextContent('Command rejected');
  });

  it('registers a complete station and reloads the registry', async () => {
    const listing = vi.spyOn(api, 'getStations').mockResolvedValue({ items: [station], total: 1 });
    const create = vi.spyOn(api, 'createStation').mockResolvedValue(station);
    const user = userEvent.setup();
    render(<MemoryRouter><Stations user={engineer} /></MemoryRouter>);
    await screen.findByText('GS-NORTH-01');
    await user.click(screen.getByRole('button', { name: '+ REGISTER STATION' }));
    await user.type(screen.getByLabelText('Station code'), 'GS-NEW');
    await user.type(screen.getByLabelText('Region'), 'Polar');
    await user.type(screen.getByLabelText('Latitude'), '70');
    await user.type(screen.getByLabelText('Longitude'), '-15');
    await user.type(screen.getByLabelText('Uplink band'), 'X-band');
    await user.type(screen.getByLabelText('Packet-loss threshold %'), '7');
    await user.click(screen.getByRole('button', { name: /^REGISTER STATION$/ }));
    expect(create).toHaveBeenCalledWith({ code: 'GS-NEW', region: 'Polar', latitude: 70, longitude: -15, uplink_band: 'X-band', status: 'Nominal', threshold: 7 });
    expect(await screen.findByRole('button', { name: '+ REGISTER STATION' })).toBeInTheDocument();
    expect(listing.mock.calls.length).toBeGreaterThan(1);
  });

  it('requires confirmation before director decommission', async () => {
    vi.spyOn(api, 'getStations').mockResolvedValue({ items: [station], total: 1 });
    const action = vi.spyOn(api, 'decommissionStation').mockResolvedValue({ ...station, active: false, status: 'Offline' });
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true);
    const user = userEvent.setup();
    render(<MemoryRouter><Stations user={{ ...engineer, role: 'flight_director' }} /></MemoryRouter>);
    const button = await screen.findByRole('button', { name: /decommission GS-NORTH-01/i });
    await user.click(button);
    expect(action).not.toHaveBeenCalled();
    await user.click(button);
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(action).toHaveBeenCalledWith('1');
  });

  it('renders attributed audit changes and handles failures', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue({ items: [{ id: '1', subject_type: 'incident', subject_id: 'INC-4082', action: 'state', operator_id: '1', operator_name: 'Rohan Mehta', previous_value: 'Detected', new_value: 'Acknowledged', created_at: '2025-01-01T09:00:00Z' }], total: 1 });
    const view = render(<MemoryRouter><Audit /></MemoryRouter>);
    expect(await screen.findByText('INC-4082')).toBeInTheDocument();
    expect(screen.getByText('Rohan Mehta')).toBeInTheDocument();
    expect(screen.getByText('Detected')).toBeInTheDocument();
    view.unmount();
    vi.spyOn(api, 'getAudit').mockRejectedValue(new Error('Audit unavailable'));
    render(<MemoryRouter><Audit /></MemoryRouter>);
    expect(await screen.findByRole('alert')).toHaveTextContent('Audit unavailable');
  });
});
