import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Logo } from './Icons.jsx';
import { ErrorText } from './ui.jsx';

export const AuthPage = ({ question, to, link, children }) => (
  <div className="auth">
    <header className="auth-header">
      <Link to="/" className="auth-brand"><Logo size={22} /><span>Rumbo</span></Link>
      <span className="auth-switch">{question}<Link to={to}>{link}</Link></span>
    </header>
    {children}
  </div>
);

export const Field = ({ id, label, error, hint, ...input }) => (
  <div className="auth-field">
    <label htmlFor={id}>{label}</label>
    <input id={id} aria-invalid={error ? true : undefined} aria-describedby={error ? `${id}-error` : undefined} {...input} />
    {hint && <p className="auth-hint">{hint}</p>}
    <ErrorText id={`${id}-error`}>{error}</ErrorText>
  </div>
);

export function PasswordField({ error, hint, ...input }) {
  const [show, setShow] = useState(false);
  return (
    <div className="auth-field">
      <div className="password-label">
        <label htmlFor="password">Password</label>
        <button type="button" className="text-link" aria-pressed={show} onClick={() => setShow(!show)}>{show ? 'Hide' : 'Show'}</button>
      </div>
      <input id="password" type={show ? 'text' : 'password'} aria-invalid={error ? true : undefined} aria-describedby={error ? 'password-error' : undefined} {...input} />
      {hint && <p className="auth-hint">{hint}</p>}
      <ErrorText id="password-error">{error}</ErrorText>
    </div>
  );
}

export const isEmail = (v) => /^\S+@\S+\.\S+$/.test(v.trim());
