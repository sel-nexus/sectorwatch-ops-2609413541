import { useEffect, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { currentUser, SESSION_KEY } from './api';
import Login from './Login';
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
          <div className="workspace-body">
            <p className="eyebrow signal">// OPERATOR SESSION / ACTIVE</p>
            <h1>Watch<br /><em>authenticated.</em></h1>
            <p className="intro">Your identity has been verified for the ground operations console.</p>
            <div className="operator-card">
              <div><span className="card-label">OPERATOR</span><strong>{user.name}</strong></div>
              <div><span className="card-label">WATCH ROLE</span><strong>{roles[user.role] ?? user.role}</strong></div>
              <div><span className="card-label">IDENTITY</span><strong>{user.email}</strong></div>
            </div>
            <p className="workspace-note">Incident command and station controls are not included in this authentication slice.</p>
          </div>
        </main>
      ) : <Navigate to="/login" replace />} />
      <Route path="*" element={<Navigate to={user ? '/workspace' : '/login'} replace />} />
    </Routes>
  );
}

/** Provide the single client-side router. */
export default function App() {
  return <BrowserRouter><SessionRoutes /></BrowserRouter>;
}
