import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getAudit } from './api';
import type { AuditEvent, Page } from './types';

/** Display a chronological, attributed shift command history. */
export default function Audit() {
  const [params, setParams] = useSearchParams();
  const offset = Math.max(0, Number(params.get('offset')) || 0);
  const [page, setPage] = useState<Page<AuditEvent> | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    setPage(null);
    setError('');
    getAudit(offset).then((result) => { if (active) setPage(result); }).catch((err: unknown) => {
      if (active) setError(err instanceof Error ? err.message : 'Unable to load audit.');
    });
    return () => { active = false; };
  }, [offset]);

  return (
    <section className="console">
      <p className="eyebrow signal">// COMMAND HISTORY / 03</p>
      <h1>
        Shift audit<span>.</span>
      </h1>
      <p className="muted">Newest first / times shown in UTC</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!page && !error && <p role="status">LOADING AUDIT…</p>}
      {page && (
        <>
          <div className="table-heading">
            COMMAND EVENTS <span>{page.total} RECORDS</span>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Time UTC</th>
                  <th>Subject</th>
                  <th>Action</th>
                  <th>Operator</th>
                  <th>Previous</th>
                  <th>New</th>
                </tr>
              </thead>
              <tbody>
                {page.items.map((event) => (
                  <tr key={event.id}>
                    <td>{new Date(event.created_at).toISOString().replace('T', ' ').replace('Z', ' UTC')}</td>
                    <td>
                      {event.subject_id}<small>{event.subject_type}</small>
                    </td>
                    <td>{event.action}</td>
                    <td>{event.operator_name}</td>
                    <td>{event.previous_value ?? '—'}</td>
                    <td>{event.new_value ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {page.items.length === 0 && <p className="empty">No audit events on this page.</p>}
          <div className="pagination">
            <button disabled={offset === 0} onClick={() => setParams({ offset: String(Math.max(0, offset - 50)) })}>
              PREVIOUS
            </button>
            <button disabled={offset + 50 >= page.total} onClick={() => setParams({ offset: String(offset + 50) })}>
              NEXT
            </button>
          </div>
        </>
      )}
    </section>
  );
}
