import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import Incidents from './Incidents';
import IncidentDetail from './IncidentDetail';
import * as api from './api';
import type { Incident } from './types';

const incident: Incident = {
  id: 42, code: 'INC-0042', station_code: 'GS-NORTH-01', subsystem: 'RF Downlink', severity: 'Critical',
  summary: 'Receiver noise', state: 'Detected', owner_id: null, owner_name: null, escalation: 'Normal',
  measured_value: 12, threshold: 5, unit: '%', pass_start: '2025-01-01T09:00:00Z',
  pass_end: '2025-01-01T10:00:00Z', resolution: null, deleted: false,
  created_at: '2025-01-01T08:00:00Z', updated_at: '2025-01-01T08:00:00Z', notes: [],
};
const watch = { id: '1', name: 'Rohan Mehta', email: 'rohan@sectorwatch.local', role: 'watch_officer' };

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('incident workspace', () => {
  it('loads the queue and preserves filters in the route', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    const request = vi.spyOn(api, 'getIncidents').mockResolvedValue({ items: [incident], total: 1 });
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace?state=Detected']}><Incidents /></MemoryRouter>);
    expect(await screen.findByRole('link', { name: /INC-0042/ })).toBeInTheDocument();
    expect(screen.getByLabelText('State')).toHaveValue('Detected');
    await user.selectOptions(screen.getByLabelText('Severity'), 'Critical');
    expect(request).toHaveBeenLastCalledWith(expect.stringContaining('severity=Critical'));
    expect(request).toHaveBeenLastCalledWith(expect.stringContaining('state=Detected'));
  });

  it('shows an accessible queue failure rather than a blank screen', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([]);
    vi.spyOn(api, 'getIncidents').mockRejectedValue(new Error('Database unavailable'));
    render(<MemoryRouter><Incidents /></MemoryRouter>);
    expect(await screen.findByRole('alert')).toHaveTextContent('Database unavailable');
  });

  it('shows telemetry and submits a note without exposing director actions', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    vi.spyOn(api, 'getIncident').mockResolvedValue(incident);
    vi.spyOn(api, 'incidentAction').mockResolvedValue({ ...incident, notes: [{ id: 'n', operator_id: '1', operator_name: 'Rohan Mehta', text: 'Signal checked', created_at: '2025-01-01T09:00:00Z' }] });
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace/incidents/42']}><Routes><Route path="/workspace/incidents/:incidentId" element={<IncidentDetail user={watch} />} /></Routes></MemoryRouter>);
    expect(await screen.findByText('12 / 5 %')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /delete invalid/i })).not.toBeInTheDocument();
    await user.type(screen.getByLabelText('Append note'), 'Signal checked');
    await user.click(screen.getByRole('button', { name: 'APPEND NOTE' }));
    expect(await screen.findByText('Signal checked')).toBeInTheDocument();
  });
});
