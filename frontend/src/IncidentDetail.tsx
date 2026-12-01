import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getIncident, getRoster, incidentAction } from './api';
import type { Identity, Incident } from './types';

const nextState: Record<string, string> = { Detected: 'Acknowledged', Acknowledged: 'Investigating', Investigating: 'Mitigated', Mitigated: 'Closed' };

/** Render telemetry, chronological logs, and authorized incident commands. */
export default function IncidentDetail({ user }: { user: Identity }) {
  const { incidentId = '' } = useParams();
  const [incident, setIncident] = useState<Incident | null>(null);
  const [roster, setRoster] = useState<Identity[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [resolution, setResolution] = useState('');
  const [owner, setOwner] = useState('');
  const [escalation, setEscalation] = useState('Normal');
  const director = user.role === 'flight_director';
  const canAssign = director || user.role === 'ground_systems_engineer';

  useEffect(() => {
    let active = true;
    Promise.all([getIncident(incidentId), getRoster()]).then(([item, people]) => {
      if (active) { setIncident(item); setRoster(people); setOwner(item.owner_id ?? ''); setEscalation(item.escalation); }
    }).catch((err: unknown) => { if (active) setError(err instanceof Error ? err.message : 'Unable to load incident.'); });
    return () => { active = false; };
  }, [incidentId]);

  async function action(name: string, body: unknown) {
    setBusy(true); setError('');
    try {
      const result = await incidentAction(incidentId, name, body);
      setIncident(result);
      if (name === 'notes') setNote('');
    } catch (err) { setError(err instanceof Error ? err.message : 'Command failed.'); }
    finally { setBusy(false); }
  }

  return (
    <section className="console">
      <Link to="/workspace">← INCIDENT QUEUE</Link>
      {error && <p className="error" role="alert">{error}</p>}
      {!incident && !error && <p role="status">LOADING INCIDENT…</p>}
      {incident && (
        <>
          <p className="eyebrow signal">// INCIDENT COMMAND / {incident.code}</p>
          <h1>
            {incident.code}<span>.</span>
          </h1>
          <p className="detail-summary">{incident.summary}{incident.deleted && ' / INVALID — REMOVED FROM QUEUE'}</p>
          <div className="snapshot-grid">
            <div>
              <span>STATION / SUBSYSTEM</span>
              <strong>{incident.station_code} / {incident.subsystem}</strong>
            </div>
            <div>
              <span>SEVERITY / STATE</span>
              <strong>{incident.severity} / {incident.state}</strong>
            </div>
            <div>
              <span>OWNER / ESCALATION</span>
              <strong>{incident.owner_name ?? 'Unassigned'} / {incident.escalation}</strong>
            </div>
            <div>
              <span>MEASURED / LIMIT</span>
              <strong>{incident.measured_value} / {incident.threshold} {incident.unit}</strong>
            </div>
            <div>
              <span>PASS WINDOW</span>
              <strong>{new Date(incident.pass_start).toLocaleString()} — {new Date(incident.pass_end).toLocaleString()}</strong>
            </div>
            {incident.resolution && (
              <div>
                <span>RESOLUTION</span>
                <strong>{incident.resolution}</strong>
              </div>
            )}
          </div>
          <div className="detail-columns">
            <div>
              <h2>Operator log</h2>
              {incident.notes.length === 0 && <p className="muted">No operator notes.</p>}
              <ol className="notes">
                {incident.notes.map((item) => (
                  <li key={item.id}>
                    <span>{new Date(item.created_at).toLocaleString()} / {item.operator_name}</span>
                    <p>{item.text}</p>
                  </li>
                ))}
              </ol>
              {!incident.deleted && (
                <form onSubmit={(e) => { e.preventDefault(); void action('notes', { text: note }); }}>
                  <label>
                    Append note
                    <textarea value={note} onChange={(e) => setNote(e.target.value)} required maxLength={5000} />
                  </label>
                  <button disabled={busy}>APPEND NOTE</button>
                </form>
              )}
            </div>
            <div className="commands">
              <h2>Command</h2>
              {!incident.deleted && nextState[incident.state] && (
                <form onSubmit={(e) => { e.preventDefault(); void action('transition', { state: nextState[incident.state], resolution }); }}>
                  {nextState[incident.state] === 'Closed' && (
                    <label>
                      Resolution
                      <textarea required value={resolution} onChange={(e) => setResolution(e.target.value)} maxLength={5000} />
                    </label>
                  )}
                  <button disabled={busy}>ADVANCE TO {nextState[incident.state].toUpperCase()}</button>
                </form>
              )}
              {!incident.deleted && canAssign && (
                <form onSubmit={(e) => { e.preventDefault(); void action('assignment', { owner_id: owner || null }); }}>
                  <label>
                    Assigned operator
                    <select value={owner} onChange={(e) => setOwner(e.target.value)}>
                      <option value="">Unassigned</option>
                      {roster.map((p) => <option value={p.id} key={p.id}>{p.name}</option>)}
                    </select>
                  </label>
                  <button disabled={busy}>SAVE ASSIGNMENT</button>
                </form>
              )}
              {!incident.deleted && director && (
                <form onSubmit={(e) => { e.preventDefault(); void action('escalation', { escalation }); }}>
                  <label>
                    Escalation
                    <select value={escalation} onChange={(e) => setEscalation(e.target.value)}>
                      <option>Low</option>
                      <option>Normal</option>
                      <option>High</option>
                    </select>
                  </label>
                  <button disabled={busy}>OVERRIDE ESCALATION</button>
                </form>
              )}
              {director && (
                <div className="exceptional">
                  <h3>Exceptional actions</h3>
                  {(incident.state === 'Closed' || incident.deleted) && (
                    <button disabled={busy} onClick={() => {
                      if (window.confirm('Permanently purge all operator notes?')) void action('purge', { confirmed: true });
                    }}>
                      PURGE INCIDENT LOG
                    </button>
                  )}
                  {!incident.deleted && (
                    <button disabled={busy} onClick={() => {
                      if (window.confirm('Mark this incident invalid or duplicate and remove it from the queue?')) {
                        void action('delete', { confirmed: true });
                      }
                    }}>
                      DELETE INVALID INCIDENT
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  );
}
