const BASE = import.meta.env.VITE_API_URL || '';

export class ApiError extends Error {
  constructor(message, status = 0, fields = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

let onSignedOut = () => {};
export const setSignedOutHandler = (fn) => { onSignedOut = fn; };

// FastAPI's "detail" can be a string, an object of field errors, or a list of validation errors.
function readDetail(detail) {
  if (typeof detail === 'string') return { message: detail, fields: {} };
  const fields = {};
  if (Array.isArray(detail)) {
    for (const e of detail) fields[String(e.loc?.at(-1) ?? 'form')] = String(e.msg ?? 'Invalid value').replace(/^Value error, /, '');
  } else if (detail && typeof detail === 'object') {
    for (const [k, v] of Object.entries(detail)) if (v) fields[k] = String(v);
  }
  return { message: Object.values(fields).join(' '), fields };
}

async function request(method, path, body, options = {}) {
  let res;
  try {
    res = await fetch(BASE + path, {
      method,
      credentials: 'include',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      ...options,
    });
  } catch {
    throw new ApiError('Can’t reach the Rumbo server. Check that it’s running, then try again.');
  }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { /* not JSON */ }
  if (res.ok) return data;

  // The dev server answers with an empty 5xx when the backend isn't running.
  if (res.status >= 500 && data === null) {
    throw new ApiError(text ? 'The Rumbo server hit an error. Check its log for details.' : 'Can’t reach the Rumbo server. Check that it’s running, then try again.', text ? res.status : 0);
  }
  if (res.status === 401 && !path.startsWith('/auth/')) onSignedOut();
  const { message, fields } = readDetail(data?.detail);
  throw new ApiError(message || (res.status === 429 ? 'Too many attempts. Wait a minute, then try again.' : `Something went wrong (error ${res.status}).`), res.status, fields);
}

const get = (p) => request('GET', p);
const post = (p, b, o) => request('POST', p, b, o);
const del = (p) => request('DELETE', p);

export const api = {
  me: () => get('/auth/me'),
  login: (b) => post('/auth/login', b),
  register: (b) => post('/auth/register', b),
  logout: () => post('/auth/logout'),

  drafts: () => get('/api/drafts'),
  approveDraft: (id, content) => post(`/api/drafts/${id}/approve`, { content }),
  // keepalive lets the request finish even if the tab is being closed
  rejectDraft: (id) => post(`/api/drafts/${id}/reject`, undefined, { keepalive: true }),
  saveDraft: (id, content) => request('PATCH', `/api/drafts/${id}`, { content }),

  polish: (b) => post('/api/polish', b),
  savePolished: (b) => post('/api/polish/save', b),

  runs: () => get('/api/runs'),

  schedules: () => get('/api/schedules'),
  schedule: (id) => get(`/api/schedules/${id}`),
  createSchedule: (b) => post('/api/schedules', b),
  updateSchedule: (id, b) => request('PUT', `/api/schedules/${id}`, b),
  deleteSchedule: (id) => del(`/api/schedules/${id}`),
  setScheduleOn: (id, on) => post(`/api/schedules/${id}/${on ? 'enable' : 'disable'}`),

  watchlists: () => get('/api/watchlists'),
  watchlist: (id) => get(`/api/watchlists/${id}`),
  createWatchlist: (b) => post('/api/watchlists', b),
  deleteWatchlist: (id) => del(`/api/watchlists/${id}`),
  addAccount: (id, b) => post(`/api/watchlists/${id}/entries`, b),
  removeAccount: (id, entryId) => del(`/api/watchlists/${id}/entries/${entryId}`),

  keywordLists: () => get('/api/keyword-lists'),
  keywordList: (id) => get(`/api/keyword-lists/${id}`),
  createKeywordList: (b) => post('/api/keyword-lists', b),
  deleteKeywordList: (id) => del(`/api/keyword-lists/${id}`),
  addKeywords: (id, keywords) => post(`/api/keyword-lists/${id}/keywords`, { keywords }),
  removeKeyword: (id, entryId) => del(`/api/keyword-lists/${id}/keywords/${entryId}`),
};
