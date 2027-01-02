import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import { ErrorText, Failed, Loading, PageHeader, RunStatus, useTitle } from '../components/ui.jsx';
import { TIME_ZONE } from '../config.js';
import { describe, fromCron, upcoming } from '../lib/schedule.js';
import { nextRun, parseTime, when } from '../lib/time.js';
import { useLoad } from '../lib/useLoad.js';

const nameOf = (lists, id) => lists.find((l) => l.id === id)?.name ?? 'Deleted list';

async function load() {
  const r = await api.schedules();
  // The list has no next run time, so ask for each active schedule's own.
  const next = await Promise.allSettled(r.jobs.map((j) => (j.enabled ? api.schedule(j.id) : null)));
  return { ...r, jobs: r.jobs.map((j, i) => ({ ...j, next: next[i].value?.next_runs?.[0] })) };
}

function nextText(job) {
  if (!job.enabled) return 'Paused';
  const d = (job.next && parseTime(job.next, false)) || upcoming(fromCron(job.cron_expr), 1)[0];
  return d ? nextRun(d) : 'Custom';
}

const Step = ({ n, title, text, children }) => (
  <li><span className={`step-number ${n === 3 ? 'muted' : ''}`}>{n}</span><div><h3>{title}</h3><p>{text}</p></div>{children}</li>
);

function FirstVisit({ hasWatchlist, hasKeywords }) {
  return (
    <div className="setup">
      <h2>Three steps to automatic drafts</h2>
      <p>A schedule needs to know who to read and what to look for. Set those up once and Rumbo does the rest.</p>
      <ol>
        <Step n={1} title="Create a watchlist" text="The Substack writers and publications Rumbo reads.">
          {hasWatchlist ? <span className="success">Done</span> : <Link to="/watchlists/new" className="btn btn-primary">Create watchlist</Link>}
        </Step>
        <Step n={2} title="Create a keyword list" text="The topics that decide which posts Rumbo keeps.">
          {hasKeywords ? <span className="success">Done</span> : <Link to="/keyword-lists/new" className={`btn ${hasWatchlist ? 'btn-primary' : ''}`}>Create keyword list</Link>}
        </Step>
        <Step n={3} title="Choose when it runs" text="Drafts then arrive in your review queue by themselves.">
          <span className="muted">{hasWatchlist ? 'Finish step 2 first' : hasKeywords ? 'Finish step 1 first' : 'Finish steps 1 and 2 first'}</span>
        </Step>
      </ol>
    </div>
  );
}

export default function Schedules() {
  useTitle('Schedules');
  const { data, error, reload, setData } = useLoad(load, []);
  const [asking, setAsking] = useState(null);
  const [busy, setBusy] = useState(null);
  const [note, setNote] = useState('');
  const [problem, setProblem] = useState('');

  if (error) return <><PageHeader title="Schedules" /><Failed error={error} retry={reload} /></>;
  if (!data) return <><PageHeader title="Schedules" /><Loading /></>;
  const { jobs, watchlists, keyword_lists } = data;
  if (!jobs.length && (!watchlists.length || !keyword_lists.length)) {
    return <><PageHeader title="Schedules" /><FirstVisit hasWatchlist={watchlists.length > 0} hasKeywords={keyword_lists.length > 0} /></>;
  }

  const setJobs = (fn) => setData((d) => ({ ...d, jobs: fn(d.jobs) }));
  async function act(job, action, done) {
    setBusy(job.id);
    setProblem('');
    try { await action(); setNote(done); } catch (e) { setProblem(e.message); }
    setBusy(null);
  }
  const toggle = (job) => act(job, async () => {
    await api.setScheduleOn(job.id, !job.enabled);
    const next = job.enabled ? null : (await api.schedule(job.id).catch(() => null))?.next_runs?.[0];
    setJobs((all) => all.map((j) => (j.id === job.id ? { ...j, enabled: !job.enabled, next } : j)));
  }, `${job.name}${job.enabled ? ' is paused.' : ' is on.'}`);
  const remove = (job) => act(job, async () => {
    await api.deleteSchedule(job.id);
    setAsking(null);
    setJobs((all) => all.filter((j) => j.id !== job.id));
  }, `${job.name} was deleted. Its lists and drafts are still here.`);

  return (
    <>
      <PageHeader title="Schedules"><Link to="/schedules/new" className="btn btn-primary">New schedule</Link></PageHeader>
      {!jobs.length ? (
        <div className="empty inset"><div>No schedules yet</div><p>Create one to run the pipeline automatically.</p></div>
      ) : (
        <div className="scroll-x">
          <table className="table schedules-table">
            <thead><tr><th scope="col">Schedule</th><th scope="col">Reads and looks for</th><th scope="col">Last run</th><th scope="col">Next run</th><th scope="col">On</th><th scope="col">Actions</th></tr></thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <th scope="row"><div className="job-name">{j.name}</div><div className="cell-second">{describe(fromCron(j.cron_expr))}</div></th>
                  <td><div>{nameOf(watchlists, j.watchlist_id)}</div><div className="cell-second">{nameOf(keyword_lists, j.keyword_list_id)}</div></td>
                  <td><div><RunStatus status={j.last_run_status} /></div>{j.last_run_at && <div className="cell-second run-time">{when(j.last_run_at)}</div>}</td>
                  <td>{nextText(j)}</td>
                  <td><button type="button" role="switch" className="switch" aria-checked={j.enabled} aria-label={`Run ${j.name}`} disabled={busy === j.id} onClick={() => toggle(j)}><span /></button></td>
                  <td><div className="row-actions">
                    {asking === j.id ? (
                      <>
                        <button type="button" className="btn-danger" disabled={busy === j.id} onClick={() => remove(j)}>Delete</button>
                        <button type="button" className="btn-quiet" onClick={() => setAsking(null)}>Keep</button>
                      </>
                    ) : (
                      <>
                        <Link to={`/schedules/${j.id}/edit`} className="btn-quiet row-edit">Edit</Link>
                        <button type="button" className="btn-quiet" onClick={() => setAsking(j.id)}>Delete</button>
                      </>
                    )}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p role="status" className="table-note">{note || `Times are shown in ${TIME_ZONE}.`}</p>
      {problem && <div className="table-note"><ErrorText>{problem}</ErrorText></div>}
    </>
  );
}
