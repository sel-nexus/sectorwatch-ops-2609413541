import { useEffect, useState } from 'react';
import { BrowserRouter, Link, Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { currentUser, SESSION_KEY } from './api';
import Login from './Login';
import Incidents from './Incidents';
import IncidentDetail from './IncidentDetail';
import Stations from './Stations';
import Audit from './Audit';
import type { Identity, LoginResponse } from './types';

const roles: Record<string, string> = {
  flight_director: 'Flight Director',
  ground_systems_engineer: 'Ground Systems Engineer',
  watch_officer: 'Watch Officer',
};

/** Protect the workspace by validating the stored bearer token on load. */
function SessionRoutes() {
  const navigate = useNavigate();
  const [user, setUser] = useState<Identity | null>(null);
  const [checking, setChecking] = useState(Boolean(sessionStorage.getItem(SESSION_KEY)));
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    const token = sessionStorage.getItem(SESSION_KEY);
    if (!token) { setChecking(false); return; }
    setChecking(true);
    setError('');
    currentUser(token).then((identity) => {
      if (active) setUser(identity);
    }).catch((err: unknown) => {
      if (active && sessionStorage.getItem(SESSION_KEY)) setError(err instanceof Error ? err.message : 'Unable to verify session.');
    }).finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, [attempt]);

  function authenticated(session: LoginResponse) {
    sessionStorage.setItem(SESSION_KEY, session.access_token);
    setUser(session.user);
    navigate('/workspace', { replace: true });
  }

  function signOut() {
    sessionStorage.removeItem(SESSION_KEY);
    setUser(null);
    navigate('/login', { replace: true });
  }

  if (checking) return <main className="session-status" role="status">VERIFYING OPERATOR SESSION…</main>;
  if (error) return (
    <main className="session-status">
      <p role="alert">{error}</p>
      <button onClick={() => setAttempt((value) => value + 1)}>RETRY</button>
      <button onClick={() => { setError(''); signOut(); }}>SIGN OUT</button>
    </main>
  );
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/workspace" replace /> : <Login onAuthenticated={authenticated} />} />
      <Route path="/workspace" element={user ? (
        <main className="workspace">
          <header className="workspace-header">
            <div className="brand-mark">SECTORWATCH <span>/ OPS</span></div>
            <button className="signout" onClick={signOut}>SIGN OUT ↗</button>
          </header>
          <div className="operator-strip">{user.name} / {roles[user.role] ?? user.role}</div>
          <nav className="workspace-nav" aria-label="Workspace">
            <Link to="/workspace">INCIDENT QUEUE</Link>
            <Link to="/workspace/stations">STATIONS</Link>
            <Link to="/workspace/audit">SHIFT AUDIT</Link>
          </nav>
          <Incidents />
        </main>
      ) : <Navigate to="/login" replace />} />
      <Route path="/workspace/incidents/:incidentId" element={user ? (
        <main className="workspace">
          <header className="workspace-header">
            <div className="brand-mark">SECTORWATCH <span>/ OPS</span></div>
            <button className="signout" onClick={signOut}>SIGN OUT ↗</button>
          </header>
          <div className="operator-strip">{user.name} / {roles[user.role] ?? user.role}</div>
          <nav className="workspace-nav" aria-label="Workspace">
            <Link to="/workspace">INCIDENT QUEUE</Link>
            <Link to="/workspace/stations">STATIONS</Link>
            <Link to="/workspace/audit">SHIFT AUDIT</Link>
          </nav>
          <IncidentDetail user={user} />
        </main>
      ) : <Navigate to="/login" replace />} />
      {['stations', 'audit'].map((page) => <Route key={page} path={`/workspace/${page}`} element={user ? (
        <main className="workspace">
          <header className="workspace-header">
            <div className="brand-mark">SECTORWATCH <span>/ OPS</span></div>
            <button className="signout" onClick={signOut}>SIGN OUT ↗</button>
          </header>
          <div className="operator-strip">{user.name} / {roles[user.role] ?? user.role}</div>
          <nav className="workspace-nav" aria-label="Workspace">
            <Link to="/workspace">INCIDENT QUEUE</Link>
            <Link to="/workspace/stations">STATIONS</Link>
            <Link to="/workspace/audit">SHIFT AUDIT</Link>
          </nav>
          {page === 'stations' ? <Stations user={user} /> : <Audit />}
        </main>
      ) : <Navigate to="/login" replace />} />)}
      <Route path="*" element={<Navigate to={user ? '/workspace' : '/login'} replace />} />
    </Routes>
  );
}

/** Provide the single client-side router. */
export default function App() {
  return <BrowserRouter><SessionRoutes /></BrowserRouter>;
}
