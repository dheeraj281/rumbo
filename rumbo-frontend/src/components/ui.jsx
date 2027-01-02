import { useEffect, useState } from 'react';

export const useTitle = (title) => useEffect(() => { document.title = `${title} | Rumbo`; }, [title]);

// Waits a moment before showing, so fast responses don't flicker.
export function Loading() {
  const [show, setShow] = useState(false);
  useEffect(() => { const t = setTimeout(() => setShow(true), 300); return () => clearTimeout(t); }, []);
  return <p className="page-note" role="status">{show ? 'Loading…' : ''}</p>;
}

export const Failed = ({ error, retry }) => (
  <div className="page-note" role="alert">
    <strong>{error.status === 404 ? 'This page no longer exists' : 'This page couldn’t load'}</strong>
    <p>{error.message}</p>
    {error.status !== 404 && <button type="button" className="btn" onClick={retry}>Try again</button>}
  </div>
);

export const ErrorText = ({ id, children }) => (children ? <p id={id} role="alert" className="error">{children}</p> : null);

export const PageHeader = ({ title, children }) => (
  <header className="page-header"><h1>{title}</h1>{children}</header>
);

const STATUS = {
  success: ['Finished', 'done'], ok: ['Finished', 'done'], completed: ['Finished', 'done'],
  running: ['Running', 'quiet'],
  quota_exceeded: ['Quota exceeded', 'warn'],
  discovery_failed: ['Discovery failed', 'bad'],
};
export function runStatus(status) {
  if (!status) return { label: 'Not run yet', tone: 'quiet' };
  const known = STATUS[status];
  if (known) return { label: known[0], tone: known[1] };
  const label = status.replaceAll('_', ' ');
  return { label: label[0].toUpperCase() + label.slice(1), tone: 'bad' };
}
export function RunStatus({ status }) {
  const { label, tone } = runStatus(status);
  return <span className={`run-status ${tone}`}>{label}</span>;
}
