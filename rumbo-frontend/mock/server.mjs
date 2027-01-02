// A stand-in for the Rumbo backend, following the API reference. Sample data only, kept in memory.
// Run it with `npm run mock` to see the pages without your real server. Never deploy it.
//   MOCK_EXTRAS=0  leaves out the optional draft fields that aren't in the API reference
//   MOCK_EMPTY=1   starts with a brand new account
import http from 'node:http';

const PORT = Number(process.env.PORT || 8000);
const EXTRAS = process.env.MOCK_EXTRAS !== '0';
const EMPTY = process.env.MOCK_EMPTY === '1';

const pad = (n) => String(n).padStart(2, '0');
const wall = () => new Date(Date.now() + 5.5 * 36e5); // India time held in the UTC fields
const stamp = (d) => d.toISOString().slice(0, 19);
const ago = (days, h, m) => { const d = wall(); return stamp(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - days, h, m))); };
const DAYS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'];

function nextRuns(cron, n = 3) {
  const m = cron.match(/^(\d+) (\d+) \* \* (\S+)$/);
  if (!m) return [1, 2, 3].map((i) => stamp(new Date(wall().getTime() + i * 6 * 36e5)));
  const ok = (d) => m[3] === '*' || (m[3] === 'mon-fri' ? d.getUTCDay() % 6 !== 0 : m[3].split(',').includes(DAYS[d.getUTCDay()]));
  const now = wall();
  const out = [];
  for (let i = 0; out.length < n && i < 30; i++) {
    const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + i, +m[2], +m[1]));
    if (d > now && ok(d)) out.push(stamp(d));
  }
  return out;
}

let nextId = 100;
const id = () => nextId++;
const user = { id: 1, name: 'Sample User', email: 'sample@example.com' };
const src = (title, author) => ({ source_post_title: title, source_post_author: author, source_post_url: 'https://example.com/post' });
const extra = (o) => (EXTRAS ? o : {});

let drafts = EMPTY ? [] : [
  { id: 1, type: 'note', status: 'needs_review', source: 'pipeline', created_at: ago(0, 7, 3), angle_used: 'Latency changes what users ask for', ...src('Small models, boring wins', 'Tomás Rey'), ...extra({ relevance_score: 0.84 }), content: 'We swapped a large model for a small one to save money. The surprise was behaviour: once replies came back in under a second, people started asking shorter, messier questions.\n\nSpeed changed the input, not just the output.' },
  { id: 2, type: 'note', status: 'needs_review', source: 'user_draft', created_at: ago(1, 21, 41), angle_used: null, ...extra({ keyword: 'Agent memory' }), content: 'Most agent memory problems are really filing problems. The model can recall plenty. It just has no idea which of the forty things it saved still matters.' },
  { id: 3, type: 'note', status: 'approved', source: 'pipeline', created_at: ago(1, 7, 3), angle_used: 'Support tickets make a better test set', ...src('Stop benchmarking on other people’s data', 'Priya Venkat'), ...extra({ relevance_score: 0.88 }), content: 'The best eval set I have used came from our support inbox. Thirty real complaints, pasted in as they were written. No public benchmark ever caught as much.' },
  { id: 4, type: 'post', status: 'needs_review', source: 'user_draft', created_at: ago(1, 22, 15), angle_used: null, ...extra({ keyword: 'Evals for small teams' }), content: '# The eval set nobody owned\n\nFour months after launch, our eval scores were perfect and our users were unhappy.\n\nBoth were true because the tests had stopped describing the product. We had rewritten the prompts most weeks. Nobody had rewritten the tests. Every run came back green, and every green run made us a little less likely to look.\n\nThe fix was not a better framework. We gave one person the eval set and one rule: before you add a case, delete one. That forced a conversation about what still mattered, every single week.\n\nThe set is smaller now, about sixty cases. Scores went down the first week, which was the most useful thing they had done all year.\n\nIf your evals have been green for a month, open the file and read ten cases out loud. See how many describe something you still ship.' },
  { id: 5, type: 'post', status: 'approved', source: 'user_draft', created_at: ago(4, 20, 20), angle_used: null, ...extra({ keyword: 'SQLite for AI side projects', edited: true }), content: '# You probably don’t need a vector database yet\n\nI spent a weekend choosing a vector database for a project with three thousand documents. Then I ran the same queries through SQLite full-text search and closed the comparison tab.\n\nExact names, error codes and product terms all came back faster and more accurately. Vague questions were worse, and that was the useful part. It told me which queries needed embeddings, and it was fewer than half.\n\nStart with the database you already have. Write down the queries it gets wrong. When that list is long enough to annoy you, you will know what to buy.' },
  { id: 6, type: 'comment', status: 'needs_review', source: 'pipeline', created_at: ago(0, 7, 3), angle_used: 'Who owns the eval set once the launch team moves on', ...src('Your evals are a product decision', 'Mara Lindqvist'), ...extra({ relevance_score: 0.91, key_argument: 'Choosing what to test is choosing what the product is.' }), content: 'The part I keep running into is ownership. We wrote a solid eval set for launch, then nobody touched it for four months while the prompts changed weekly. The scores stayed green because the tests were describing a product we no longer shipped.' },
  { id: 7, type: 'comment', status: 'needs_review', source: 'pipeline', created_at: ago(0, 7, 2), angle_used: 'Reviewers need example outputs, not only the diff', ...src('Prompt files belong in code review', 'Jonah Feld'), ...extra({ relevance_score: 0.72, key_argument: 'Prompts change behaviour, so they deserve the same scrutiny as code.' }), content: 'Agreed, with one addition. A prompt diff on its own is almost impossible to review. We started attaching five before-and-after outputs to every change and the review comments got useful overnight.' },
  { id: 8, type: 'comment', status: 'approved', source: 'pipeline', created_at: ago(1, 7, 2), angle_used: 'Plain SQL covers more retrieval than people expect', ...src('The case against another vector database', 'Ines Okafor'), ...extra({ relevance_score: 0.78, edited: true, key_argument: 'Teams add a vector store before they have a retrieval problem.' }), content: 'I ran SQLite full-text search against our embeddings for a week. For a few thousand documents it won on exact names and lost on vague questions. That told me which queries needed vectors, and it was fewer than half.' },
];
const run = (rid, days, n, status, errors = []) => ({ id: rid, started_at: ago(days, 7, 0), finished_at: ago(days, 7, 4), status, posts_found: 10, notes_found: 5, drafts_generated: n, errors_list: errors, sources_failed_list: [] });
const runs = EMPTY ? [] : [
  run(6, 0, 3, 'success'), run(5, 1, 4, 'success'),
  run(4, 3, 2, 'quota_exceeded', ['OpenAI stopped accepting requests after 2 drafts. Check your billing limit, then run again.']),
  run(3, 4, 6, 'success'),
  run(2, 5, 0, 'discovery_failed', ['Substack timed out during the keyword search. Nothing was saved, so it is safe to run again.']),
  run(1, 6, 3, 'success'),
];
const entry = (identifier, type, display_name = '') => ({ id: id(), type, identifier, display_name, active: true });
const word = (keyword) => ({ id: id(), keyword, active: true });
let watchlists = EMPTY ? [] : [
  { id: 1, name: 'AI Leaders', created_at: ago(9, 9, 0), entries: [entry('sama', 'user', 'Sam Altman'), entry('benedictevans', 'user', 'Benedict Evans'), entry('stratechery', 'publication', 'Stratechery')] },
  { id: 2, name: 'Product writers', created_at: ago(9, 9, 0), entries: [entry('writer-one', 'user'), entry('writer-two', 'user'), entry('publication-one', 'publication'), entry('publication-two', 'publication')] },
];
let keywordLists = EMPTY ? [] : [
  { id: 1, name: 'My Topics', created_at: ago(9, 9, 0), keywords: ['LLM', 'product-led growth', 'AI agents'].map(word) },
  { id: 2, name: 'Startup pricing', created_at: ago(9, 9, 0), keywords: ['pricing', 'packaging', 'free trials', 'churn'].map(word) },
];
let jobs = EMPTY ? [] : [
  { id: 1, name: 'Morning digest', cron_expr: '0 7 * * *', enabled: true, watchlist_id: 1, keyword_list_id: 1, last_run_at: ago(0, 7, 0), last_run_status: 'success', created_at: ago(9, 9, 0) },
  { id: 2, name: 'Weekday pricing watch', cron_expr: '30 18 * * mon-fri', enabled: true, watchlist_id: 2, keyword_list_id: 2, last_run_at: ago(1, 18, 30), last_run_status: 'quota_exceeded', created_at: ago(9, 9, 0) },
  { id: 3, name: 'Weekend catch-up', cron_expr: '0 10 * * sat,sun', enabled: false, watchlist_id: 2, keyword_list_id: 1, last_run_at: null, last_run_status: null, created_at: ago(9, 9, 0) },
];

class Fail extends Error { constructor(status, detail) { super(); Object.assign(this, { status, detail }); } }
const find = (list, value, what) => list.find((x) => x.id === Number(value)) ?? (() => { throw new Fail(404, `${what} not found`); })();
const check = (fields) => { const bad = Object.fromEntries(Object.entries(fields).filter(([, v]) => v)); if (Object.keys(bad).length) throw new Fail(422, bad); };
const handleOf = (h = '') => h.trim().replace(/^@/, '');

function saveJob(b, job) {
  const [h, m] = (b.run_time || '0:0').split(':').map(Number);
  const cron = b.repeat === 'custom' ? b.cron_expr : `${m} ${h} * * ${b.repeat === 'daily' ? '*' : b.repeat === 'weekdays' ? 'mon-fri' : b.days.join(',')}`;
  check({ name: !b.name?.trim() && 'Name is required.', cron_expr: (cron.trim().split(/\s+/).length !== 5 || !/^[\d*,/a-z\s-]+$/i.test(cron) || !cron.split(' ').at(-1)) && 'Invalid cron expression.' });
  find(watchlists, b.watchlist_id, 'Watchlist'); find(keywordLists, b.keyword_list_id, 'Keyword list');
  return Object.assign(job, { name: b.name.trim(), cron_expr: cron, watchlist_id: b.watchlist_id, keyword_list_id: b.keyword_list_id });
}
const usedBy = (key, value) => { if (jobs.some((j) => j.enabled && j[key] === Number(value))) throw new Fail(409, 'This list is used by an active schedule.'); };

const routes = {
  'GET /auth/me': () => ({ user }),
  'POST /auth/logout': () => ({ ok: true }),
  'GET /api/drafts': () => {
    const by = (s) => drafts.filter((d) => d.status === s).map((d) => ({ word_count: d.content.split(/\s+/).length, ...d }));
    return { pending: by('needs_review'), approved: by('approved'), counts: { needs_review: by('needs_review').length, approved: by('approved').length, rejected: by('rejected').length }, last_run: runs[0] ?? null };
  },
  'POST /api/drafts/:id/approve': (p, b) => { Object.assign(find(drafts, p, 'Draft'), { status: 'approved' }, b.content && { content: b.content }); return { ok: true }; },
  'POST /api/drafts/:id/reject': (p) => { find(drafts, p, 'Draft').status = 'rejected'; return { ok: true }; },
  'PATCH /api/drafts/:id': (p, b) => { find(drafts, p, 'Draft').content = b.content; return { ok: true }; },
  'POST /api/polish': (p, b) => (/\bfail\b/.test(b.rough_draft) ? { result: null, error: 'The model is busy. Try again in a minute.' } : { result: 'Most agent memory problems are really filing problems. The model can recall plenty. It just has no idea which of the forty things it saved still matters.', error: null }),
  'POST /api/polish/save': (p, b) => { const d = { id: id(), type: b.draft_type ?? 'note', status: 'needs_review', source: 'user_draft', created_at: stamp(wall()), angle_used: null, ...extra({ keyword: b.keyword }), content: b.content }; drafts.unshift(d); return [201, { draft_id: d.id }]; },
  'GET /api/runs': () => ({ runs }),
  'GET /api/schedules': () => ({ jobs, watchlists: watchlists.map((w) => ({ id: w.id, name: w.name })), keyword_lists: keywordLists.map((k) => ({ id: k.id, name: k.name })), first_visit: !watchlists.length || !keywordLists.length }),
  'POST /api/schedules': (p, b) => { const job = saveJob(b, { id: id(), enabled: true, last_run_at: null, last_run_status: null, created_at: stamp(wall()) }); jobs.push(job); return [201, { job }]; },
  'GET /api/schedules/:id': (p) => { const job = find(jobs, p, 'Schedule'); return { job, next_runs: nextRuns(job.cron_expr) }; },
  'PUT /api/schedules/:id': (p, b) => ({ job: saveJob(b, find(jobs, p, 'Schedule')) }),
  'DELETE /api/schedules/:id': (p) => { find(jobs, p, 'Schedule'); jobs = jobs.filter((j) => j.id !== Number(p)); return { ok: true }; },
  'POST /api/schedules/:id/enable': (p) => { find(jobs, p, 'Schedule').enabled = true; return { ok: true }; },
  'POST /api/schedules/:id/disable': (p) => { find(jobs, p, 'Schedule').enabled = false; return { ok: true }; },
  'GET /api/watchlists': () => ({ watchlists: watchlists.map(({ entries, ...w }) => ({ ...w, entry_count: entries.length })) }),
  'POST /api/watchlists': (p, b) => { check({ name: !b.name?.trim() && 'Name is required.', handle: !handleOf(b.handle) && 'Handle is required.' }); const w = { id: id(), name: b.name.trim(), created_at: stamp(wall()), entries: [entry(handleOf(b.handle), b.entry_type, b.display_name)] }; watchlists.push(w); return [201, { watchlist: w }]; },
  'GET /api/watchlists/:id': (p) => ({ watchlist: find(watchlists, p, 'Watchlist') }),
  'DELETE /api/watchlists/:id': (p) => { find(watchlists, p, 'Watchlist'); usedBy('watchlist_id', p); watchlists = watchlists.filter((w) => w.id !== Number(p)); return { ok: true }; },
  'POST /api/watchlists/:id/entries': (p, b) => { const w = find(watchlists, p, 'Watchlist'); check({ handle: handleOf(b.handle) === 'broken' && 'This account doesn’t exist on Substack.' }); w.entries.push(entry(handleOf(b.handle), b.entry_type, b.display_name)); return [201, { watchlist: w }]; },
  'DELETE /api/watchlists/:id/entries/:id': (p, b, e) => { const w = find(watchlists, p, 'Watchlist'); find(w.entries, e, 'Entry'); w.entries = w.entries.filter((x) => x.id !== Number(e)); return { ok: true }; },
  'GET /api/keyword-lists': () => ({ keyword_lists: keywordLists.map(({ keywords, ...k }) => ({ ...k, keyword_count: keywords.length })) }),
  'POST /api/keyword-lists': (p, b) => { check({ name: !b.name?.trim() && 'Name is required.', keywords: !b.keywords?.length && 'Add at least one keyword.' }); const k = { id: id(), name: b.name.trim(), created_at: stamp(wall()), keywords: b.keywords.map(word) }; keywordLists.push(k); return [201, { keyword_list: k }]; },
  'GET /api/keyword-lists/:id': (p) => ({ keyword_list: find(keywordLists, p, 'Keyword list') }),
  'DELETE /api/keyword-lists/:id': (p) => { find(keywordLists, p, 'Keyword list'); usedBy('keyword_list_id', p); keywordLists = keywordLists.filter((k) => k.id !== Number(p)); return { ok: true }; },
  'POST /api/keyword-lists/:id/keywords': (p, b) => { const k = find(keywordLists, p, 'Keyword list'); k.keywords.push(...b.keywords.map(word)); return [201, { keyword_list: k }]; },
  'DELETE /api/keyword-lists/:id/keywords/:id': (p, b, e) => { const k = find(keywordLists, p, 'Keyword list'); find(k.keywords, e, 'Keyword'); k.keywords = k.keywords.filter((x) => x.id !== Number(e)); return { ok: true }; },
};

http.createServer(async (req, res) => {
  const send = (status, body, headers = {}) => { res.writeHead(status, { 'Content-Type': 'application/json', ...headers }); res.end(JSON.stringify(body)); };
  try {
    let raw = '';
    for await (const chunk of req) raw += chunk;
    const body = raw ? JSON.parse(raw) : {};
    const path = req.url.split('?')[0];
    const key = `${req.method} ${path}`;
    const cookie = (value, age) => ({ 'Set-Cookie': `access_token=${value}; HttpOnly; Path=/; SameSite=Lax; Max-Age=${age}` });
    if (key === 'POST /auth/login') {
      if (/wrong/.test(body.password)) throw new Fail(401, 'Invalid email or password.');
      return send(200, { user }, cookie('mock', body.remember_me ? 2592000 : 3600));
    }
    if (key === 'POST /auth/register') {
      if (body.email === 'taken@example.com') throw new Fail(409, 'Email already registered.');
      Object.assign(user, { name: body.name, email: body.email });
      return send(201, { user }, cookie('mock', 3600));
    }
    if (!/access_token=mock/.test(req.headers.cookie ?? '')) throw new Fail(401, 'Not authenticated');
    const handler = routes[key.replace(/\/\d+(?=\/|$)/g, '/:id')];
    if (!handler) throw new Fail(404, 'Not found');
    const [first, second] = path.match(/\d+/g) ?? [];
    const out = handler(first, body, second);
    if (key === 'POST /auth/logout') return send(200, out, cookie('', 0));
    return Array.isArray(out) ? send(...out) : send(200, out);
  } catch (e) {
    return e instanceof Fail ? send(e.status, { detail: e.detail }) : (console.error(e), send(500, { detail: 'Mock server error' }));
  }
}).listen(PORT, '127.0.0.1', () => console.log(`Mock Rumbo API on http://127.0.0.1:${PORT}. Log in with any email and password.`));
