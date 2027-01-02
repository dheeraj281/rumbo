import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api.js';
import DraftCard from '../components/DraftCard.jsx';
import { Failed, Loading, PageHeader, runStatus, useTitle } from '../components/ui.jsx';
import { plural } from '../lib/text.js';
import { when } from '../lib/time.js';
import { useLoad } from '../lib/useLoad.js';

const TABS = { note: 'Notes', post: 'Posts', comment: 'Comments' };
const UNDO_MS = 6000;

function lastRunText(run) {
  if (!run) return 'Not run yet';
  if (run.status === 'running' || (!run.finished_at && !run.status)) return 'Running now';
  const time = when(run.finished_at || run.started_at);
  return `${runStatus(run.status).label} ${time.replace(/^(Today|Yesterday)/, (d) => d.toLowerCase())}`.trim();
}

// The API can't un-reject a draft, so the reject is only sent once the Undo message has gone.
function useReject(setData) {
  const waiting = useRef(null);
  const [pendingId, setPendingId] = useState(null);
  const [error, setError] = useState('');

  const send = useCallback(() => {
    if (!waiting.current) return;
    const { id, timer } = waiting.current;
    clearTimeout(timer);
    waiting.current = null;
    setPendingId(null);
    let removed;
    setData((d) => { removed = d?.find((x) => x.id === id) ?? removed; return d?.filter((x) => x.id !== id); });
    api.rejectDraft(id).catch((e) => {
      setError(`The draft wasn’t rejected. ${e.message}`);
      setData((d) => (d && removed && !d.some((x) => x.id === id) ? [...d, removed] : d));
    });
  }, [setData]);

  const reject = (id) => { send(); setError(''); setPendingId(id); waiting.current = { id, timer: setTimeout(send, UNDO_MS) }; };
  const undo = () => { clearTimeout(waiting.current?.timer); waiting.current = null; setPendingId(null); };

  // Leaving the page or closing the tab counts as "yes, reject it".
  useEffect(() => {
    window.addEventListener('pagehide', send);
    return () => { window.removeEventListener('pagehide', send); send(); };
  }, [send]);
  return { pendingId, reject, undo, error };
}

export default function Queue() {
  useTitle('Review queue');
  const [params, setParams] = useSearchParams();
  const tab = TABS[params.get('tab')] ? params.get('tab') : 'note';
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('all');
  const [sort, setSort] = useState('new');
  const [lastRun, setLastRun] = useState(null);

  const { data, error, reload, setData } = useLoad(async () => {
    const r = await api.drafts();
    setLastRun(r.last_run);
    return [...r.pending, ...r.approved];
  }, []);
  const { pendingId, reject, undo, error: rejectError } = useReject(setData);

  const header = <PageHeader title="Review queue"><Link to="/polish" className="btn">Polish a draft</Link></PageHeader>;
  if (error) return <>{header}<Failed error={error} retry={reload} /></>;
  if (!data) return <>{header}<Loading /></>;

  const kind = (d) => (TABS[d.type] ? d.type : 'note');
  const live = data.filter((d) => d.id !== pendingId);
  const inTab = live.filter((d) => kind(d) === tab);
  const count = (s) => live.filter((d) => d.status === s).length;
  const canSortByScore = live.some((d) => d.relevance_score != null);
  const q = query.trim().toLowerCase();
  const shown = inTab
    .filter((d) => (status === 'all' || d.status === status)
      && (!q || [d.content, d.source_post_title, d.source_post_author, d.keyword, d.angle_used].join(' ').toLowerCase().includes(q)))
    .sort((a, b) => (sort === 'score' && (b.relevance_score ?? 0) - (a.relevance_score ?? 0)) || String(b.created_at).localeCompare(String(a.created_at)));

  return (
    <>
      {header}
      <dl className="summary">
        <div><dt>Waiting for you</dt><dd>{plural(count('needs_review'), 'draft')}</dd></div>
        <div><dt>Approved, ready to copy</dt><dd>{plural(count('approved'), 'draft')}</dd></div>
        <div className="summary-run"><dt>Last pipeline run</dt><dd>{lastRunText(lastRun)}</dd></div>
      </dl>
      <div className="toolbar">
        <div className="tabs">
          {Object.entries(TABS).map(([k, label]) => (
            <button key={k} type="button" className="tab" aria-pressed={tab === k} onClick={() => setParams(k === 'note' ? {} : { tab: k }, { replace: true })}>
              {label}<span>{live.filter((d) => kind(d) === k).length}</span>
            </button>
          ))}
        </div>
        <div className="filters">
          <input type="search" className="control" aria-label="Search drafts" placeholder="Search drafts" value={query} onChange={(e) => setQuery(e.target.value)} />
          <select className="control" aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="all">Any status</option><option value="needs_review">Needs review</option><option value="approved">Approved</option>
          </select>
          <select className="control" aria-label="Sort drafts" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="new">Newest first</option>{canSortByScore && <option value="score">Most relevant first</option>}
          </select>
        </div>
      </div>
      <div className="drafts">
        {rejectError && <p role="alert" className="error">{rejectError}</p>}
        {shown.map((d) => (
          <DraftCard key={d.id} draft={d} onReject={reject}
            onChange={(patch) => setData((all) => all.map((x) => (x.id === d.id ? { ...x, ...patch } : x)))} />
        ))}
        {!shown.length && (
          <div className="empty">
            <div>{inTab.length ? 'No drafts match these filters' : `No ${TABS[tab].toLowerCase()} to review`}</div>
            <p>{inTab.length ? 'Clear the search or choose any status to see the rest.' : 'Run the pipeline, or polish a draft of your own.'}</p>
          </div>
        )}
      </div>
      <div role="status" className="toast-area">
        {pendingId !== null && <div className="toast"><span>Draft rejected</span><button type="button" onClick={undo}>Undo</button></div>}
      </div>
    </>
  );
}
