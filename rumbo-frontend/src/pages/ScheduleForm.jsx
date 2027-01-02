import { useEffect, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { api } from '../api.js';
import { ErrorText, Failed, Loading, PageHeader, useTitle } from '../components/ui.jsx';
import { TIME_ZONE } from '../config.js';
import { DAY_KEYS, describe, fromCron, joinWords, toCron, upcoming } from '../lib/schedule.js';
import { plural } from '../lib/text.js';
import { DAYS, nextRun, parseTime } from '../lib/time.js';
import { useLoad } from '../lib/useLoad.js';

const REPEATS = { daily: 'Every day', weekdays: 'Weekdays', chosen: 'Chosen days', custom: 'Custom' };

// Shows up to five keywords in the summary sentence, then counts the rest.
const topicText = (k) => (k.length > 5 ? `${k.slice(0, 4).join(', ')} or ${k.length - 4} other topics` : joinWords(k, 'or'));

function Form({ id, job, nextRuns, watchlists, keywordLists }) {
  const navigate = useNavigate();
  const [form, setForm] = useState(() => {
    const t = job ? fromCron(job.cron_expr) : { repeat: 'daily', days: [], time: '07:00', cron: '' };
    return {
      name: job?.name ?? '', ...t, days: t.days.length ? t.days : ['mon', 'wed', 'fri'],
      watchlist: String(job?.watchlist_id ?? watchlists[0]?.id ?? ''), keywords: String(job?.keyword_list_id ?? keywordLists[0]?.id ?? ''),
    };
  });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [topics, setTopics] = useState(null);
  const set = (patch) => { setForm({ ...form, ...patch }); setErrors({}); };

  useEffect(() => {
    let current = true;
    setTopics(null);
    if (form.keywords) api.keywordList(form.keywords).then((r) => current && setTopics(r.keyword_list.keywords.map((k) => k.keyword)), () => {});
    return () => { current = false; };
  }, [form.keywords]);

  const watch = watchlists.find((w) => String(w.id) === form.watchlist);
  const words = keywordLists.find((k) => String(k.id) === form.keywords);
  const sameCustom = form.repeat === 'custom' && form.cron.trim() === job?.cron_expr;
  const runs = sameCustom ? (nextRuns ?? []).map((r) => parseTime(r, false)).filter(Boolean) : upcoming(form, 3);
  const cron = toCron(form);

  async function submit(e) {
    e.preventDefault();
    const found = {};
    if (!form.name.trim()) found.name = 'Give this schedule a name.';
    if (form.repeat === 'custom') { if (cron.split(/\s+/).length !== 5) found.when = 'A cron expression needs exactly five parts.'; }
    else if (!form.time) found.when = 'Choose a time.';
    else if (form.repeat === 'chosen' && !form.days.length) found.when = 'Choose at least one day.';
    if (!watch) found.watchlist = 'Choose a watchlist.';
    if (!words) found.keywords = 'Choose a keyword list.';
    if (Object.keys(found).length) return setErrors(found);
    const body = {
      name: form.name.trim(), repeat: form.repeat,
      run_time: form.repeat === 'custom' ? '' : form.time,
      cron_expr: form.repeat === 'custom' ? cron : '',
      days: form.repeat === 'chosen' ? DAY_KEYS.filter((d) => form.days.includes(d)) : [],
      watchlist_id: watch.id, keyword_list_id: words.id,
    };
    setBusy(true);
    try {
      await (id ? api.updateSchedule(id, body) : api.createSchedule(body));
      navigate('/schedules');
    } catch (err) {
      const f = err.fields;
      const placed = { name: f.name, when: f.cron_expr || f.run_time || f.days || f.repeat, watchlist: f.watchlist_id, keywords: f.keyword_list_id };
      setErrors({ ...placed, form: Object.values(placed).some(Boolean) ? '' : err.message });
      setBusy(false);
    }
  }

  return (
    <div className="split">
      <form onSubmit={submit} noValidate className="schedule-form"><div>
        <label htmlFor="name">Name</label>
        <input id="name" type="text" className="control wide" placeholder="Morning digest" value={form.name} onChange={(e) => set({ name: e.target.value })} />
        <ErrorText>{errors.name}</ErrorText>

        <fieldset className="how-often">
          <legend>How often</legend>
          <div className="choices">
            {Object.entries(REPEATS).map(([k, label]) => <button key={k} type="button" className="choice" aria-pressed={form.repeat === k} onClick={() => set({ repeat: k })}>{label}</button>)}
          </div>
        </fieldset>
        {form.repeat === 'chosen' && (
          <div role="group" aria-label="Days" className="days">
            {DAY_KEYS.map((d, i) => {
              const on = form.days.includes(d);
              return <button key={d} type="button" className="day" aria-pressed={on} onClick={() => set({ days: on ? form.days.filter((x) => x !== d) : [...form.days, d] })}>{DAYS[i]}</button>;
            })}
          </div>
        )}
        {form.repeat === 'custom' ? (
          <div className="time">
            <label htmlFor="cron">Cron expression</label>
            <input id="cron" type="text" className="control wide cron-input" placeholder="0 */6 * * *" value={form.cron} onChange={(e) => set({ cron: e.target.value })} />
            <p className="hint">Five parts: minute, hour, day of month, month, day of week. For example, 0 */6 * * * runs every 6 hours. Write weekdays as names, such as mon-fri.</p>
          </div>
        ) : (
          <div className="time">
            <label htmlFor="time">Time</label>
            <input id="time" type="time" className="control wide time-input" value={form.time} onChange={(e) => set({ time: e.target.value })} />
            <p className="hint">{TIME_ZONE} time</p>
          </div>
        )}
        <ErrorText>{errors.when}</ErrorText>

        <div className="pickers">
          <div>
            <label htmlFor="watchlist">Watchlist</label>
            <select id="watchlist" className="control wide" value={form.watchlist} onChange={(e) => set({ watchlist: e.target.value })}>
              {!watch && <option value={form.watchlist}>Choose a watchlist</option>}
              {watchlists.map((w) => <option key={w.id} value={w.id}>{`${w.name} (${plural(w.entry_count, 'account')})`}</option>)}
            </select>
            <ErrorText>{errors.watchlist}</ErrorText>
            <Link to="/watchlists/new" className="picker-link">Create a watchlist</Link>
          </div>
          <div>
            <label htmlFor="keywords">Keyword list</label>
            <select id="keywords" className="control wide" value={form.keywords} onChange={(e) => set({ keywords: e.target.value })}>
              {!words && <option value={form.keywords}>Choose a keyword list</option>}
              {keywordLists.map((k) => <option key={k.id} value={k.id}>{`${k.name} (${plural(k.keyword_count, 'keyword')})`}</option>)}
            </select>
            <ErrorText>{errors.keywords}</ErrorText>
            <Link to="/keyword-lists/new" className="picker-link">Create a keyword list</Link>
          </div>
        </div>
        {errors.form && <ErrorText>{errors.form}</ErrorText>}
        <div className="form-actions">
          <button type="submit" className="btn btn-primary tall" disabled={busy}>{busy ? 'Saving…' : id ? 'Save schedule' : 'Create schedule'}</button>
          <Link to="/schedules" className="btn-quiet tall">Cancel</Link>
        </div>
      </div></form>
      <aside aria-label="What this schedule does" className="outcome">
        <h2>What will happen</h2>
        <p className="outcome-text">
          {describe(form)}, Rumbo reads {watch ? `the ${watch.entry_count === 1 ? 'account' : `${watch.entry_count} accounts`} in ${watch.name}` : 'your watchlist'}, keeps posts about {topics?.length ? topicText(topics) : words?.name ?? 'your topics'}, and puts drafts in your review queue.
        </p>
        {runs.length > 0 && <><h3>Next runs</h3><ul>{runs.map((r) => <li key={r.getTime()}>{nextRun(r)}</li>)}</ul></>}
        <p className="outcome-cron">Saved as cron: <span>{cron || 'nothing yet'}</span></p>
      </aside>
    </div>
  );
}

export default function ScheduleForm() {
  const { id } = useParams();
  const title = id ? 'Edit schedule' : 'New schedule';
  useTitle(title);
  const { data, error, reload } = useLoad(async () => {
    const [w, k, s] = await Promise.all([api.watchlists(), api.keywordLists(), id ? api.schedule(id) : null]);
    return { watchlists: w.watchlists, keywordLists: k.keyword_lists, job: s?.job, nextRuns: s?.next_runs };
  }, [id]);

  if (data && !id && (!data.watchlists.length || !data.keywordLists.length)) return <Navigate to="/schedules" replace />;
  return (
    <>
      <PageHeader title={title} />
      {error ? <Failed error={error} retry={reload} /> : !data ? <Loading /> : <Form id={id} {...data} />}
    </>
  );
}
