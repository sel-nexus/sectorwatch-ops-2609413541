import { useState } from 'react';
import type { FormEvent } from 'react';
import { login } from './api';
import type { LoginResponse } from './types';

const roster = [
  { name: 'Cmdr. Nadia Okafor', role: 'Flight Director', email: 'nadia.okafor@sectorwatch.local' },
  { name: 'Tomas Novak', role: 'Ground Systems Engineer', email: 'tomas.novak@sectorwatch.local' },
  { name: 'Rohan Mehta', role: 'Watch Officer', email: 'rohan.mehta@sectorwatch.local' },
];

interface LoginProps {
  onAuthenticated: (session: LoginResponse) => void;
}

/** Render the operator sign-in form and a clearly marked development roster. */
export default function Login({ onAuthenticated }: LoginProps) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      onAuthenticated(await login(email, password));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-layout">
      <section className="identity-panel" aria-labelledby="brand-title">
        <div className="brand-mark">
          <span className="brand-symbol" aria-hidden="true">✳</span> SECTORWATCH <span> / OPS</span>
        </div>
        <div className="identity-content">
          <p className="eyebrow">GROUND SYSTEMS / OPERATIONS CONSOLE</p>
          <h1 id="brand-title">KEEP THE<br />
            <em>WATCH.</em>
          </h1>
          <p className="intro">A shared command surface for the people keeping ground operations in view.</p>
          <div className="plate">
            <span>SECURE ACCESS REQUIRED</span>
            <span>01 / OPERATOR IDENTITY</span>
          </div>
        </div>
        <p className="panel-footer">SECTORWATCH OPS <span>•</span> INTERNAL OPERATIONS</p>
      </section>
      <section className="access-panel" aria-labelledby="login-title">
        <div className="access-top">
          <span>ACCESS CONTROL</span>
          <span>01 / 01</span>
        </div>
        <div className="form-wrap">
          <p className="eyebrow signal">// OPERATOR AUTHENTICATION</p>
          <h2 id="login-title">Sign in to<br />your watch.</h2>
          <p className="form-intro">Enter your assigned credentials to access the command workspace.</p>
          <form onSubmit={submit}>
            <label htmlFor="demo">DEVELOPMENT ROSTER <span>OPTIONAL</span></label>
            <select id="demo" defaultValue="" onChange={(event) => {
              if (event.target.value) {
                setEmail(event.target.value);
                setPassword('watch-demo-only');
                setError('');
              }
            }}>
              <option value="">Select a demo operator</option>
              {roster.map((person) => (
                <option key={person.email} value={person.email}>
                  {person.name} — {person.role} — {person.email}
                </option>
              ))}
            </select>
            <p className="hint">Demo credentials are for local development only.</p>
            <label htmlFor="email">OPERATOR EMAIL</label>
            <input
              id="email" type="email" autoComplete="username" required aria-required="true"
              aria-invalid={Boolean(error)} aria-describedby={error ? 'login-error' : undefined}
              value={email} onChange={(event) => setEmail(event.target.value)} placeholder="name@sectorwatch.local"
            />
            <label htmlFor="password">PASSWORD</label>
            <input
              id="password" type="password" autoComplete="current-password" required aria-required="true"
              aria-invalid={Boolean(error)} aria-describedby={error ? 'login-error' : undefined}
              value={password} onChange={(event) => setPassword(event.target.value)}
            />
            {error && <p id="login-error" className="error" role="alert">{error}</p>}
            <button type="submit" disabled={loading}>
              {loading ? 'VERIFYING…' : 'ENTER CONSOLE'} <span aria-hidden="true">↗</span>
            </button>
          </form>
          <p className="access-note">AUTHORIZED PERSONNEL ONLY <span> / </span> SESSION IS TIME-LIMITED</p>
        </div>
        <div className="access-bottom">
          <span>GROUND SEGMENT</span>
          <span>SECTORWATCH / 01</span>
        </div>
      </section>
    </main>
  );
}
