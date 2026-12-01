import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { createStation, decommissionStation, getStations, updateStation } from './api';
import type { Identity, Page, Station } from './types';

/** Manage the registered ground stations according to operator authority. */
export default function Stations({ user }: { user: Identity }) {
  const [params, setParams] = useSearchParams();
  const offset = Math.max(0, Number(params.get('offset')) || 0);
  const [page, setPage] = useState<Page<Station> | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const [revision, setRevision] = useState(0);
  const canEdit = user.role === 'flight_director' || user.role === 'ground_systems_engineer';

  useEffect(() => {
    let active = true;
    setPage(null);
    setError('');
    getStations(offset).then((result) => { if (active) setPage(result); }).catch((err: unknown) => {
      if (active) setError(err instanceof Error ? err.message : 'Unable to load stations.');
    });
    return () => { active = false; };
  }, [offset, revision]);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError('');
    try {
      await action();
      setCreating(false);
      setRevision((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Station command failed.');
    } finally { setBusy(false); }
  }

  function register(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void run(() => createStation({ code: data.get('code'), region: data.get('region'), latitude: Number(data.get('latitude')), longitude: Number(data.get('longitude')), uplink_band: data.get('uplink_band'), status: data.get('status'), threshold: Number(data.get('threshold')) }));
  }

  function save(event: React.FormEvent<HTMLFormElement>, station: Station) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void run(() => updateStation(station.id, { status: data.get('status'), threshold: Number(data.get('threshold')) }));
  }

  return (
    <section className="console">
      <div className="console-title">
        <div>
          <p className="eyebrow signal">// GROUND SEGMENT / 02</p>
          <h1>Station registry<span>.</span></h1>
          <p className="muted">Operational configuration / packet-loss limits in percent</p>
        </div>
        {canEdit && <button onClick={() => setCreating(!creating)}>{creating ? 'CLOSE FORM' : '+ REGISTER STATION'}</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {creating && (
        <form className="command-form" onSubmit={register}>
          <h2>Register station</h2>
          <div className="form-grid">
            <label>Station code <input name="code" required maxLength={80} /></label>
            <label>Region <input name="region" required maxLength={120} /></label>
            <label>Latitude <input name="latitude" type="number" required min="-90" max="90" step="any" /></label>
            <label>Longitude <input name="longitude" type="number" required min="-180" max="180" step="any" /></label>
            <label>Uplink band <input name="uplink_band" required maxLength={40} /></label>
            <label>
              Initial status
              <select name="status">
                <option>Nominal</option>
                <option>Maintenance</option>
                <option>Offline</option>
              </select>
            </label>
            <label>Packet-loss threshold % <input name="threshold" type="number" required min="0" max="100" step="any" /></label>
          </div>
          <button disabled={busy}>{busy ? 'REGISTERING…' : 'REGISTER STATION'}</button>
        </form>
      )}
      {!page && !error && <p role="status">LOADING STATIONS…</p>}
      {page && (
        <>
          <div className="table-heading">REGISTERED STATIONS <span>{page.total} RECORDS</span></div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Station</th>
                  <th>Region / coordinates</th>
                  <th>Uplink</th>
                  <th>Status</th>
                  <th>Threshold</th>
                  {canEdit && <th>Commands</th>}
                </tr>
              </thead>
              <tbody>
                {page.items.map((station) => (
                  <tr key={station.id}>
                    <td>{station.code}<small>{station.active ? 'ACTIVE' : 'DECOMMISSIONED'}</small></td>
                    <td>{station.region}<small>{station.latitude}°, {station.longitude}°</small></td>
                    <td>{station.uplink_band}</td>
                    <td>{station.status}</td>
                    <td>{station.threshold}%</td>
                    {canEdit && <td className="station-actions">
                      {station.active && <form onSubmit={(event) => save(event, station)}>
                        <label>
                          Status for {station.code}
                          <select name="status" defaultValue={station.status}>
                            <option>Nominal</option>
                            <option>Maintenance</option>
                            <option>Offline</option>
                          </select>
                        </label>
                        <label>
                          Threshold for {station.code}
                          <input name="threshold" type="number" min="0" max="100" step="any" required defaultValue={station.threshold} />
                        </label>
                        <button disabled={busy}>SAVE SETTINGS</button>
                      </form>}
                      {station.active && user.role === 'flight_director' && <button disabled={busy} onClick={() => {
                        if (window.confirm(`Decommission ${station.code}? It will be offline and inactive.`)) void run(() => decommissionStation(station.id));
                      }}>DECOMMISSION {station.code}</button>}
                    </td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {page.items.length === 0 && <p className="empty">No stations on this page.</p>}
          <div className="pagination">
            <button disabled={offset === 0} onClick={() => setParams({ offset: String(Math.max(0, offset - 50)) })}>PREVIOUS</button>
            <button disabled={offset + 50 >= page.total} onClick={() => setParams({ offset: String(offset + 50) })}>NEXT</button>
          </div>
        </>
      )}
    </section>
  );
}
