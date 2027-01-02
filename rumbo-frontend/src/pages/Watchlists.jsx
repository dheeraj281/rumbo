import { useState } from 'react';
import { useLocation } from 'react-router-dom';
import { api } from '../api.js';
import ListsPage from '../components/ListsPage.jsx';
import { ErrorText } from '../components/ui.jsx';
import { parseHandle } from '../lib/text.js';

const BAD_HANDLE = 'Enter a handle like @stratechery or a Substack link.';
const same = (a, b) => a.toLowerCase() === b.toLowerCase();

// The row of boxes for one account. read() checks it and returns the account, or shows why it can't.
function useAccountForm(existing) {
  const [form, setForm] = useState({ entry_type: 'user', handle: '', display_name: '' });
  const [error, setError] = useState('');
  const set = (patch) => { setForm((f) => ({ ...f, ...patch })); setError(''); };
  const read = () => {
    const parsed = parseHandle(form.handle);
    if (!parsed) { setError(BAD_HANDLE); return null; }
    if (existing.some((e) => same(e.identifier, parsed.handle))) { setError(`@${parsed.handle} is already in this list.`); return null; }
    return { handle: parsed.handle, entry_type: form.entry_type, display_name: form.display_name.trim() };
  };
  const setHandle = (handle) => { const type = parseHandle(handle)?.type; set({ handle, ...(type && { entry_type: type }) }); };
  const clear = () => set({ handle: '', display_name: '' });
  return { form, error, setError, set, setHandle, read, clear };
}

function AccountForm({ account, add, busy }) {
  const { form, set, setHandle, error } = account;
  return (
    <>
      <h2 className="items-title">Accounts to read</h2>
      <p className="items-intro">Rumbo checks these accounts for new posts and notes each time a schedule runs.</p>
      <form className="add-row" noValidate onSubmit={(e) => { e.preventDefault(); add(); }}>
        <div className="add-type"><label htmlFor="type">Type</label>
          <select id="type" className="control wide" value={form.entry_type} onChange={(e) => set({ entry_type: e.target.value })}><option value="user">Person</option><option value="publication">Publication</option></select></div>
        <div className="add-handle"><label htmlFor="handle">Handle or Substack link</label>
          <input id="handle" type="text" autoCapitalize="none" autoComplete="off" className="control wide" placeholder="@stratechery" value={form.handle} onChange={(e) => setHandle(e.target.value)} /></div>
        <div className="add-display"><label htmlFor="display">Display name</label>
          <input id="display" type="text" autoComplete="off" className="control wide" placeholder="Optional" value={form.display_name} onChange={(e) => set({ display_name: e.target.value })} /></div>
        <button type="submit" className="btn btn-strong tall" disabled={busy}>Add account</button>
      </form>
      <ErrorText>{error}</ErrorText>
    </>
  );
}

function Accounts({ items, remove, busy }) {
  if (!items.length) return <p className="no-items">No accounts yet. Add at least one so Rumbo has something to read.</p>;
  return (
    <div className="scroll-x accounts">
      <table className="table accounts-table">
        <thead><tr><th scope="col">Account</th><th scope="col">Handle</th><th scope="col">Type</th><th scope="col">Action</th></tr></thead>
        <tbody>
          {items.map((i) => {
            const label = i.display_name || i.identifier;
            return (
              <tr key={i.id ?? i.identifier}>
                <th scope="row">{label}</th><td>@{i.identifier}</td><td className="muted">{i.type === 'user' ? 'Person' : 'Publication'}</td>
                <td><button type="button" className="btn-quiet" aria-label={`Remove ${label}`} disabled={busy} onClick={() => remove(i)}>Remove</button></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const asItem = (a) => ({ identifier: a.handle, type: a.entry_type, display_name: a.display_name });
const asBody = (i) => ({ handle: i.identifier, entry_type: i.type, display_name: i.display_name });

function NewItems({ name, nameMissing, nameError, cancel, created }) {
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(false);
  const account = useAccountForm(items);
  const add = () => { const a = account.read(); if (a) { setItems([...items, asItem(a)]); account.clear(); } };

  async function create() {
    let all = items;
    if (!name) nameMissing();
    if (account.form.handle.trim()) { // typed but not added yet: include it
      const a = account.read();
      if (!a) return;
      all = [...items, asItem(a)];
      setItems(all);
      account.clear();
    }
    if (!all.length) account.setError('Add at least one account.');
    if (!name || !all.length) return;
    setBusy(true);
    let list;
    try {
      list = (await api.createWatchlist({ name, ...asBody(all[0]) })).watchlist;
    } catch (e) {
      if (e.fields.name) nameError(e.fields.name);
      if (e.fields.handle || !e.fields.name) account.setError(e.fields.handle || e.message);
      setBusy(false);
      return;
    }
    // The API creates a list with one account, so the others are added one by one.
    const failed = [];
    for (const i of all.slice(1)) {
      try { list = (await api.addAccount(list.id, asBody(i))).watchlist; } catch { failed.push(`@${i.identifier}`); }
    }
    created({ id: list.id, name: list.name, count: list.entries.length }, failed.length ? `The list was created, but these accounts couldn’t be added: ${failed.join(', ')}. Try them again.` : '');
  }

  return (
    <>
      <AccountForm account={account} add={add} busy={busy} />
      <Accounts items={items} busy={busy} remove={(i) => setItems(items.filter((x) => x !== i))} />
      <div className="list-footer">
        <button type="button" className="btn btn-primary tall" disabled={busy} onClick={create}>{busy ? 'Creating…' : 'Create watchlist'}</button>
        <button type="button" className="btn-quiet tall" disabled={busy} onClick={cancel}>Cancel</button>
      </div>
    </>
  );
}

function SavedItems({ list, onItems }) {
  const { state } = useLocation();
  const [busy, setBusy] = useState(false);
  const account = useAccountForm(list.items);
  async function run(action) {
    setBusy(true);
    try { await action(); } catch (e) { account.setError(e.fields?.handle || e.message); }
    setBusy(false);
  }
  const add = () => {
    const a = account.read();
    if (a) run(async () => { onItems((await api.addAccount(list.id, a)).watchlist.entries); account.clear(); });
  };
  const remove = (i) => run(async () => { await api.removeAccount(list.id, i.id); onItems(list.items.filter((x) => x.id !== i.id)); });
  return (
    <>
      {state?.notice && <p role="alert" className="error">{state.notice}</p>}
      <AccountForm account={account} add={add} busy={busy} />
      <Accounts items={list.items} remove={remove} busy={busy} />
    </>
  );
}

async function loadLists() {
  const [w, s] = await Promise.all([api.watchlists(), api.schedules()]);
  return { lists: w.watchlists.map((l) => ({ id: l.id, name: l.name, count: l.entry_count })), jobs: s.jobs.map((j) => ({ name: j.name, listId: j.watchlist_id })) };
}
const loadList = async (id) => { const { watchlist: w } = await api.watchlist(id); return { id: w.id, name: w.name, items: w.entries }; };

export default function Watchlists({ isNew = false }) {
  return <ListsPage title="Watchlists" noun="watchlist" unit="account" path="/watchlists" example="AI Leaders" isNew={isNew} loadLists={loadLists} loadList={loadList} removeList={api.deleteWatchlist} NewItems={NewItems} SavedItems={SavedItems} />;
}
