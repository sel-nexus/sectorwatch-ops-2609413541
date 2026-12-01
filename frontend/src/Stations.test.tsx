import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { Link, MemoryRouter, useLocation } from 'react-router-dom';
import Stations from './Stations';
import Audit from './Audit';
import * as api from './api';
import type { AuditEvent, Page, Station } from './types';

const station: Station = { id: '1', code: 'GS-NORTH-01', region: 'North', latitude: 69, longitude: 18, status: 'Nominal', uplink_band: 'X-band', threshold: 5, active: true, created_at: '2025-01-01T00:00:00Z', updated_at: '2025-01-01T00:00:00Z' };
const engineer = { id: '1', email: 'tomas@example.com', name: 'Tomas Novak', role: 'ground_systems_engineer' };
const auditEvent: AuditEvent = { id: '1', subject_type: 'incident', subject_id: 'INC-OLD', action: 'state', operator_id: '1', operator_name: 'Rohan Mehta', previous_value: 'Detected', new_value: 'Acknowledged', created_at: '2025-01-01T09:00:00Z' };

function CurrentLocation() {
  const location = useLocation();
  return <p data-testid="location">{location.pathname}{location.search}</p>;
}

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
    const added = { ...station, id: '2', code: 'GS-NEW', region: 'Polar', threshold: 7 };
    vi.spyOn(api, 'getStations').mockResolvedValueOnce({ items: [station], total: 1 }).mockResolvedValue({ items: [station, added], total: 2 });
    const create = vi.spyOn(api, 'createStation').mockResolvedValue(added);
    const user = userEvent.setup();
    render(<MemoryRouter><Stations user={engineer} /></MemoryRouter>);
    await screen.findByText('GS-NORTH-01');
    expect(screen.getByRole('cell', { name: 'GS-NORTH-01 ACTIVE' })).toBeInTheDocument();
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
    expect(await screen.findByText('GS-NEW')).toBeInTheDocument();
    expect(screen.getByRole('cell', { name: 'GS-NEW ACTIVE' })).toBeInTheDocument();
    expect(screen.getByText('Polar')).toBeInTheDocument();
  });

  it('requires confirmation before director decommission', async () => {
    const offline = { ...station, active: false, status: 'Offline' as const };
    vi.spyOn(api, 'getStations').mockResolvedValueOnce({ items: [station], total: 1 }).mockResolvedValue({ items: [offline], total: 1 });
    const action = vi.spyOn(api, 'decommissionStation').mockResolvedValue(offline);
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true);
    const user = userEvent.setup();
    render(<MemoryRouter><Stations user={{ ...engineer, role: 'flight_director' }} /></MemoryRouter>);
    const button = await screen.findByRole('button', { name: /decommission GS-NORTH-01/i });
    await user.click(button);
    expect(action).not.toHaveBeenCalled();
    expect(screen.getByText('ACTIVE')).toBeInTheDocument();
    await user.click(button);
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(action).toHaveBeenCalledWith('1');
    expect(await screen.findByText('DECOMMISSIONED')).toBeInTheDocument();
    expect(screen.getByText('Offline')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /decommission GS-NORTH-01/i })).not.toBeInTheDocument();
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

  it('shows the empty audit state with disabled pagination', async () => {
    vi.spyOn(api, 'getAudit').mockResolvedValue({ items: [], total: 0 });
    render(<MemoryRouter><Audit /></MemoryRouter>);
    expect(await screen.findByText('No audit events on this page.')).toBeInTheDocument();
    expect(screen.getByText('0 RECORDS')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'PREVIOUS' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'NEXT' })).toBeDisabled();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('navigates audit pages using URL offsets and displays each page', async () => {
    const second = { ...auditEvent, id: '2', subject_id: 'INC-NEW' };
    const request = vi.spyOn(api, 'getAudit').mockImplementation(async (offset = 0) => ({ items: [offset === 50 ? second : auditEvent], total: 51 }));
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/audit']}><CurrentLocation /><Audit /></MemoryRouter>);
    expect(await screen.findByText('INC-OLD')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'PREVIOUS' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'NEXT' }));
    expect(await screen.findByText('INC-NEW')).toBeInTheDocument();
    expect(screen.queryByText('INC-OLD')).not.toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent('/audit?offset=50');
    expect(request).toHaveBeenLastCalledWith(50);
    expect(screen.getByRole('button', { name: 'NEXT' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'PREVIOUS' }));
    expect(await screen.findByText('INC-OLD')).toBeInTheDocument();
    expect(screen.queryByText('INC-NEW')).not.toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent('/audit?offset=0');
    expect(request).toHaveBeenLastCalledWith(0);
    expect(screen.getByRole('button', { name: 'PREVIOUS' })).toBeDisabled();
  });

  it.each(['success', 'failure'] as const)('keeps the newer audit page when an older request ends in %s', async (outcome) => {
    let resolveOld!: (page: Page<AuditEvent>) => void;
    let rejectOld!: (error: Error) => void;
    const old = new Promise<Page<AuditEvent>>((resolve, reject) => { resolveOld = resolve; rejectOld = reject; });
    const second = { ...auditEvent, id: '2', subject_id: 'INC-NEW' };
    const request = vi.spyOn(api, 'getAudit').mockImplementation((offset = 0) => offset === 0 ? old : Promise.resolve({ items: [second], total: 51 }));
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/audit?offset=0']}><CurrentLocation /><Link to="/audit?offset=50">Next audit page</Link><Audit /></MemoryRouter>);
    expect(screen.getByRole('status')).toHaveTextContent('LOADING AUDIT');
    expect(request).toHaveBeenCalledWith(0);
    await user.click(screen.getByRole('link', { name: 'Next audit page' }));
    expect(await screen.findByText('INC-NEW')).toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent('/audit?offset=50');
    await act(async () => {
      if (outcome === 'success') resolveOld({ items: [auditEvent], total: 51 });
      else rejectOld(new Error('Stale audit failure'));
      await old.catch(() => undefined);
    });
    expect(screen.getByText('INC-NEW')).toBeInTheDocument();
    expect(screen.queryByText('INC-OLD')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByText('51 RECORDS')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'PREVIOUS' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'NEXT' })).toBeDisabled();
  });
});
