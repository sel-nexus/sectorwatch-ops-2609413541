import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '@testing-library/jest-dom/vitest';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import Incidents from './Incidents';
import IncidentDetail from './IncidentDetail';
import * as api from './api';
import type { Incident, IncidentPage } from './types';

const incident: Incident = {
  id: 42, code: 'INC-0042', station_code: 'GS-NORTH-01', subsystem: 'RF Downlink', severity: 'Critical',
  summary: 'Receiver noise', state: 'Detected', owner_id: null, owner_name: null, escalation: 'Normal',
  measured_value: 12, threshold: 5, unit: '%', pass_start: '2025-01-01T09:00:00Z',
  pass_end: '2025-01-01T10:00:00Z', resolution: null, deleted: false,
  created_at: '2025-01-01T08:00:00Z', updated_at: '2025-01-01T08:00:00Z', notes: [],
};
const watch = { id: '1', name: 'Rohan Mehta', email: 'rohan@sectorwatch.local', role: 'watch_officer' };

function CurrentLocation() {
  const location = useLocation();
  return <p data-testid="location">{location.pathname}{location.search}</p>;
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('incident workspace', () => {
  it('loads the queue and preserves filters in the route', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    const advisory = { ...incident, id: 43, code: 'INC-0043', severity: 'Advisory', summary: 'Timing drift' };
    const request = vi.spyOn(api, 'getIncidents').mockImplementation(async (query) => {
      const params = new URLSearchParams(query);
      const items = [incident, advisory].filter((item) =>
        (!params.get('state') || item.state === params.get('state')) &&
        (!params.get('severity') || item.severity === params.get('severity')),
      );
      return { items, total: items.length };
    });
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace?state=Detected']}><Incidents /></MemoryRouter>);
    expect(await screen.findByRole('link', { name: /INC-0042/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /INC-0043/ })).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Severity' })).toHaveValue('');
    expect(screen.getByRole('combobox', { name: 'Subsystem' })).toHaveValue('');
    expect(screen.getByRole('combobox', { name: 'State' })).toHaveValue('Detected');
    expect(screen.getByLabelText('State')).toHaveValue('Detected');
    await user.selectOptions(screen.getByLabelText('Severity'), 'Critical');
    expect(request).toHaveBeenLastCalledWith(expect.stringContaining('severity=Critical'));
    expect(request).toHaveBeenLastCalledWith(expect.stringContaining('state=Detected'));
    expect(screen.getByLabelText('Severity')).toHaveValue('Critical');
    await waitFor(() => expect(screen.queryByRole('link', { name: /INC-0043/ })).not.toBeInTheDocument());
    expect(await screen.findByRole('link', { name: /INC-0042/ })).toBeInTheDocument();
    expect(screen.getByText('1 MATCHES')).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Severity'), '');
    expect(await screen.findByRole('link', { name: /INC-0043/ })).toBeInTheDocument();
    expect(screen.getByLabelText('Severity')).toHaveValue('');
    expect(screen.getByLabelText('State')).toHaveValue('Detected');
    expect(screen.getByText('2 MATCHES')).toBeInTheDocument();
    expect(request).toHaveBeenLastCalledWith('state=Detected');
    await user.selectOptions(screen.getByLabelText('State'), '');
    await waitFor(() => expect(request).toHaveBeenLastCalledWith(''));
    expect(await screen.findByText('2 MATCHES')).toBeInTheDocument();
    expect(screen.getByLabelText('State')).toHaveValue('');
  });

  it('navigates between queue pages and preserves the filter', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    const second = { ...incident, id: 43, code: 'INC-0043', summary: 'Second page' };
    vi.spyOn(api, 'getIncidents').mockImplementation(async (query) => ({
      items: new URLSearchParams(query).get('offset') === '50' ? [second] : [incident],
      total: 51,
    }));
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace?severity=Critical']}><CurrentLocation /><Incidents /></MemoryRouter>);
    expect(await screen.findByRole('link', { name: 'INC-0042' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'PREVIOUS' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'NEXT' }));
    expect(await screen.findByRole('link', { name: 'INC-0043' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'INC-0042' })).not.toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent('/workspace?severity=Critical&offset=50');
    expect(screen.getByRole('button', { name: 'NEXT' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'PREVIOUS' }));
    expect(await screen.findByRole('link', { name: 'INC-0042' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'INC-0043' })).not.toBeInTheDocument();
    expect(screen.getByTestId('location')).toHaveTextContent('/workspace?severity=Critical&offset=0');
    expect(screen.getByRole('button', { name: 'PREVIOUS' })).toBeDisabled();
  });

  it.each(['success', 'failure'] as const)('retains the newer filtered queue after an older request ends in %s', async (outcome) => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    let resolveOld!: (page: IncidentPage) => void;
    let rejectOld!: (error: Error) => void;
    let resolveNew!: (page: IncidentPage) => void;
    const old = new Promise<IncidentPage>((resolve, reject) => { resolveOld = resolve; rejectOld = reject; });
    const newer = new Promise<IncidentPage>((resolve) => { resolveNew = resolve; });
    const request = vi.spyOn(api, 'getIncidents').mockImplementation((query) => query.includes('severity=Critical') ? newer : old);
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace?state=Detected']}><CurrentLocation /><Incidents /></MemoryRouter>);
    expect(screen.getByRole('status')).toHaveTextContent('LOADING WATCH QUEUE');
    expect(request).toHaveBeenCalledWith('state=Detected');
    await user.selectOptions(screen.getByLabelText('Severity'), 'Critical');
    expect(request).toHaveBeenLastCalledWith('state=Detected&severity=Critical');
    const filtered = { ...incident, id: 43, code: 'INC-0043', summary: 'Newer filtered result' };
    await act(async () => { resolveNew({ items: [filtered], total: 1 }); await newer; });
    expect(await screen.findByRole('link', { name: 'INC-0043' })).toBeInTheDocument();
    await act(async () => {
      if (outcome === 'success') resolveOld({ items: [incident], total: 2 });
      else rejectOld(new Error('Stale queue failure'));
      await old.catch(() => undefined);
    });
    expect(screen.getByRole('link', { name: 'INC-0043' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'INC-0042' })).not.toBeInTheDocument();
    expect(screen.getByText('1 MATCHES')).toBeInTheDocument();
    expect(screen.getByLabelText('Severity')).toHaveValue('Critical');
    expect(screen.getByLabelText('State')).toHaveValue('Detected');
    expect(screen.getByTestId('location')).toHaveTextContent('/workspace?state=Detected&severity=Critical');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it.each(['success', 'failure'] as const)('records an anomaly and handles %s', async (outcome) => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    vi.spyOn(api, 'getIncidents').mockResolvedValue({ items: [incident], total: 1 });
    const create = vi.spyOn(api, 'createIncident');
    if (outcome === 'success') create.mockResolvedValue(incident);
    else create.mockRejectedValue(new Error('Creation rejected'));
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/workspace']}>
        <CurrentLocation />
        <Routes>
          <Route path="/workspace" element={<Incidents />} />
          <Route path="/workspace/incidents/:incidentId" element={<p>Incident detail destination</p>} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByRole('link', { name: 'INC-0042' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: '+ LOG ANOMALY' }));
    await user.type(screen.getByLabelText('Station code'), 'GS-NORTH-01');
    await user.selectOptions(screen.getByLabelText('Subsystem', { selector: 'form select' }), 'RF Downlink');
    await user.selectOptions(screen.getByLabelText('Severity', { selector: 'form select' }), 'Critical');
    await user.type(screen.getByLabelText('Summary'), 'Receiver noise');
    await user.type(screen.getByLabelText('Measured value'), '12');
    await user.type(screen.getByLabelText('Threshold'), '5');
    await user.type(screen.getByLabelText('Unit'), '%');
    await user.type(screen.getByLabelText('Pass start'), '2025-01-01T09:00');
    await user.type(screen.getByLabelText('Pass end'), '2025-01-01T10:00');
    await user.click(screen.getByRole('button', { name: 'RECORD INCIDENT' }));
    expect(create).toHaveBeenCalledWith({
      station_code: 'GS-NORTH-01', subsystem: 'RF Downlink', severity: 'Critical', summary: 'Receiver noise',
      measured_value: 12, threshold: 5, unit: '%',
      pass_start: new Date('2025-01-01T09:00').toISOString(), pass_end: new Date('2025-01-01T10:00').toISOString(),
    });
    if (outcome === 'success') {
      expect(await screen.findByText('Incident detail destination')).toBeInTheDocument();
      expect(screen.getByTestId('location')).toHaveTextContent('/workspace/incidents/42');
    } else {
      expect(await screen.findByRole('alert')).toHaveTextContent('Creation rejected');
      expect(screen.getByTestId('location')).toHaveTextContent('/workspace');
      expect(screen.getByLabelText('Summary')).toHaveValue('Receiver noise');
      expect(screen.getByRole('button', { name: 'RECORD INCIDENT' })).toBeEnabled();
      expect(screen.getByRole('link', { name: 'INC-0042' })).toBeInTheDocument();
    }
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

  it('shows command failures and retains the incident for retry', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    vi.spyOn(api, 'getIncident').mockResolvedValue(incident);
    vi.spyOn(api, 'incidentAction').mockRejectedValue(new Error('Transition rejected'));
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace/incidents/42']}><Routes><Route path="/workspace/incidents/:incidentId" element={<IncidentDetail user={watch} />} /></Routes></MemoryRouter>);
    await user.click(await screen.findByRole('button', { name: 'ADVANCE TO ACKNOWLEDGED' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Transition rejected');
    expect(screen.getByText('Critical / Detected')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'ADVANCE TO ACKNOWLEDGED' })).toBeEnabled();
    expect(screen.queryByRole('button', { name: 'SAVE ASSIGNMENT' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'OVERRIDE ESCALATION' })).not.toBeInTheDocument();
  });

  it('offers engineers assignment but not director-only controls', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    vi.spyOn(api, 'getIncident').mockResolvedValue(incident);
    vi.spyOn(api, 'incidentAction').mockResolvedValue({ ...incident, owner_id: watch.id, owner_name: watch.name });
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace/incidents/42']}><Routes><Route path="/workspace/incidents/:incidentId" element={<IncidentDetail user={{ ...watch, role: 'ground_systems_engineer' }} />} /></Routes></MemoryRouter>);
    await user.selectOptions(await screen.findByLabelText('Assigned operator'), watch.id);
    await user.click(screen.getByRole('button', { name: 'SAVE ASSIGNMENT' }));
    expect(await screen.findByText('Rohan Mehta / Normal')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'OVERRIDE ESCALATION' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'DELETE INVALID INCIDENT' })).not.toBeInTheDocument();
  });

  it('shows director escalation and confirmation-gated delete and purge results', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    vi.spyOn(api, 'getIncident').mockResolvedValue(incident);
    vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValue(true);
    const command = vi.spyOn(api, 'incidentAction')
      .mockResolvedValueOnce({ ...incident, escalation: 'High' })
      .mockResolvedValueOnce({ ...incident, escalation: 'High', deleted: true, notes: [{ id: 'n', operator_id: '1', operator_name: 'Rohan Mehta', text: 'To be purged', created_at: '2025-01-01T09:00:00Z' }] })
      .mockResolvedValueOnce({ ...incident, escalation: 'High', deleted: true, notes: [] });
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace/incidents/42']}><Routes><Route path="/workspace/incidents/:incidentId" element={<IncidentDetail user={{ ...watch, role: 'flight_director' }} />} /></Routes></MemoryRouter>);
    await user.selectOptions(await screen.findByLabelText('Escalation'), 'High');
    await user.click(screen.getByRole('button', { name: 'OVERRIDE ESCALATION' }));
    expect(await screen.findByText('Unassigned / High')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'DELETE INVALID INCIDENT' }));
    expect(screen.getByRole('button', { name: 'DELETE INVALID INCIDENT' })).toBeInTheDocument();
    expect(screen.getByText('Critical / Detected')).toBeInTheDocument();
    expect(screen.getByText('Unassigned / High')).toBeInTheDocument();
    expect(screen.getByText('No operator notes.')).toBeInTheDocument();
    expect(screen.queryByText(/INVALID — REMOVED FROM QUEUE/)).not.toBeInTheDocument();
    expect(command).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole('button', { name: 'DELETE INVALID INCIDENT' }));
    expect(await screen.findByText(/INVALID — REMOVED FROM QUEUE/)).toBeInTheDocument();
    expect(screen.getByText('To be purged')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'PURGE INCIDENT LOG' }));
    expect(await screen.findByText('No operator notes.')).toBeInTheDocument();
    expect(screen.queryByText('To be purged')).not.toBeInTheDocument();
  });

  it.each([
    ['Acknowledged', 'INVESTIGATING'],
    ['Investigating', 'MITIGATED'],
    ['Mitigated', 'CLOSED'],
  ])('shows the next command for %s', async (state, next) => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    vi.spyOn(api, 'getIncident').mockResolvedValue({ ...incident, state });
    render(<MemoryRouter initialEntries={['/workspace/incidents/42']}><Routes><Route path="/workspace/incidents/:incidentId" element={<IncidentDetail user={watch} />} /></Routes></MemoryRouter>);
    expect(await screen.findByRole('button', { name: `ADVANCE TO ${next}` })).toBeInTheDocument();
    if (state === 'Mitigated') expect(screen.getByLabelText('Resolution')).toBeRequired();
  });

  it('shows a closed incident without an advance command and preserves notes when purge is cancelled', async () => {
    const note = { id: 'n', operator_id: '1', operator_name: 'Rohan Mehta', text: 'Keep this note', created_at: '2025-01-01T09:00:00Z' };
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    vi.spyOn(api, 'getIncident').mockResolvedValue({ ...incident, state: 'Closed', resolution: 'Resolved', notes: [note] });
    vi.spyOn(window, 'confirm').mockReturnValue(false);
    const action = vi.spyOn(api, 'incidentAction');
    const user = userEvent.setup();
    render(<MemoryRouter initialEntries={['/workspace/incidents/42']}><Routes><Route path="/workspace/incidents/:incidentId" element={<IncidentDetail user={{ ...watch, role: 'flight_director' }} />} /></Routes></MemoryRouter>);
    expect(await screen.findByText('Critical / Closed')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /advance to/i })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'PURGE INCIDENT LOG' }));
    expect(screen.getByText('Keep this note')).toBeInTheDocument();
    expect(screen.getByText('Resolved')).toBeInTheDocument();
    expect(action).not.toHaveBeenCalled();
  });

  it('reports an incident detail loading failure', async () => {
    vi.spyOn(api, 'getRoster').mockResolvedValue([watch]);
    vi.spyOn(api, 'getIncident').mockRejectedValue(new Error('Incident not found'));
    render(<MemoryRouter initialEntries={['/workspace/incidents/42']}><Routes><Route path="/workspace/incidents/:incidentId" element={<IncidentDetail user={watch} />} /></Routes></MemoryRouter>);
    expect(await screen.findByRole('alert')).toHaveTextContent('Incident not found');
    expect(screen.queryByRole('button', { name: 'APPEND NOTE' })).not.toBeInTheDocument();
  });
});
