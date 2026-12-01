import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { createIncident, getIncidents, getRoster } from './api';
import type { Identity, IncidentPage } from './types';

const subsystems = ['RF Downlink', 'Tracking Gimbal', 'Cryo Cooling', 'Timing Sync', 'Power Bus'];
const severities = ['Advisory', 'Degraded', 'Critical'];
const states = ['Detected', 'Acknowledged', 'Investigating', 'Mitigated', 'Closed'];

/** Display the searchable watch queue and manual incident form. */
export default function Incidents() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [page, setPage] = useState<IncidentPage | null>(null);
  const [roster, setRoster] = useState<Identity[]>([]);
  const [error, setError] = useState('');
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const query = params.toString();

  useEffect(() => {
    let active = true;
    setPage(null);
    setError('');
    Promise.all([getIncidents(query), getRoster()]).then(([result, people]) => {
      if (active) { setPage(result); setRoster(people); }
    }).catch((err: unknown) => {
      if (active) setError(err instanceof Error ? err.message : 'Unable to load queue.');
    });
    return () => { active = false; };
  }, [query]);

  function filter(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    next.delete('offset');
    setParams(next, { replace: true });
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const incident = await createIncident({
        station_code: data.get('station_code'), subsystem: data.get('subsystem'),
        severity: data.get('severity'), summary: data.get('summary'),
        measured_value: Number(data.get('measured_value')), threshold: Number(data.get('threshold')),
        unit: data.get('unit'), pass_start: new Date(String(data.get('pass_start'))).toISOString(),
        pass_end: new Date(String(data.get('pass_end'))).toISOString(),
      });
      navigate(`/workspace/incidents/${incident.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create incident.');
    } finally { setBusy(false); }
  }

  const offset = Number(params.get('offset') || 0);
  return (
    <section className="console">
      <div className="console-title">
        <div>
          <p className="eyebrow signal">// WATCH OPERATIONS / 01</p>
          <h1>Incident queue<span>.</span></h1>
          <p className="muted">Ground segment anomalies / shared operational record</p>
        </div>
        <button onClick={() => setCreating(!creating)}>{creating ? 'CLOSE FORM' : '+ LOG ANOMALY'}</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {creating && (
        <form className="command-form" onSubmit={submit}>
          <h2>New anomaly</h2>
          <div className="form-grid">
            <label>Station code <input name="station_code" required maxLength={80} /></label>
            <label>
              Subsystem
              <select name="subsystem">
                {subsystems.map((v) => <option key={v}>{v}</option>)}
              </select>
            </label>
            <label>
              Severity
              <select name="severity">
                {severities.map((v) => <option key={v}>{v}</option>)}
              </select>
            </label>
            <label>Summary <input name="summary" required maxLength={500} /></label>
            <label>Measured value <input name="measured_value" type="number" step="any" required /></label>
            <label>Threshold <input name="threshold" type="number" step="any" required /></label>
            <label>Unit <input name="unit" required maxLength={40} /></label>
            <label>Pass start <input name="pass_start" type="datetime-local" required /></label>
            <label>Pass end <input name="pass_end" type="datetime-local" required /></label>
          </div>
          <button disabled={busy}>{busy ? 'RECORDING…' : 'RECORD INCIDENT'}</button>
        </form>
      )}
      <div className="filter-grid">
        <label>
          Search
          <input
            value={params.get('search') ?? ''}
            onChange={(e) => filter('search', e.target.value)}
            placeholder="Code, station or summary"
          />
        </label>
        {([['severity', 'Severity', severities], ['subsystem', 'Subsystem', subsystems], ['state', 'State', states]] as const).map(([key, label, options]) => (
          <label key={key}>
            {label}
            <select value={params.get(key) ?? ''} onChange={(e) => filter(key, e.target.value)}>
              <option value="">All</option>
              {options.map((value) => <option key={value}>{value}</option>)}
            </select>
          </label>
        ))}
        <label>
          Assigned operator
          <select value={params.get('owner_id') ?? ''} onChange={(e) => filter('owner_id', e.target.value)}>
            <option value="">All</option>
            {roster.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}
          </select>
        </label>
      </div>
      {!page && !error && <p role="status">LOADING WATCH QUEUE…</p>}
      {page && (
        <>
          <div className="table-heading">LIVE RECORDS <span>{page.total} MATCHES</span></div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Incident</th>
                  <th>Station / subsystem</th>
                  <th>Severity</th>
                  <th>State</th>
                  <th>Owner</th>
                  <th>Elapsed</th>
                </tr>
              </thead>
              <tbody>
                {page.items.map((incident) => (
                  <tr key={incident.id}>
                    <td>
                      <Link to={`/workspace/incidents/${incident.id}`}>{incident.code}</Link>
                      <small>{incident.summary}</small>
                    </td>
                    <td>{incident.station_code}<small>{incident.subsystem}</small></td>
                    <td>{incident.severity}</td>
                    <td>{incident.state}</td>
                    <td>{incident.owner_name ?? 'Unassigned'}</td>
                    <td>{Math.max(0, Math.floor((Date.now() - Date.parse(incident.created_at)) / 3600000))}h</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {page.items.length === 0 && <p className="empty">No incidents match these filters.</p>}
          <div className="pagination">
            <button disabled={offset === 0} onClick={() => {
              const next = new URLSearchParams(params);
              next.set('offset', String(Math.max(0, offset - 50)));
              setParams(next);
            }}>
              PREVIOUS
            </button>
            <button disabled={offset + 50 >= page.total} onClick={() => {
              const next = new URLSearchParams(params);
              next.set('offset', String(offset + 50));
              setParams(next);
            }}>
              NEXT
            </button>
          </div>
        </>
      )}
    </section>
  );
}
