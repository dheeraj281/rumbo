import { useState } from 'react';
import { api } from '../api.js';
import { Cross } from '../components/Icons.jsx';
import ListsPage from '../components/ListsPage.jsx';
import { ErrorText } from '../components/ui.jsx';

// Splits "a, b, c" and drops blanks and anything already in the list.
function newWords(text, existing) {
  const seen = new Set(existing.map((k) => k.toLowerCase()));
  return text.split(/[,\n]/).map((k) => k.trim()).filter((k) => k && !seen.has(k.toLowerCase()) && seen.add(k.toLowerCase()));
}
const problemWith = (text) => (text.trim() ? 'That keyword is already in this list.' : 'Type a keyword first.');

function Keywords({ items, text, setText, add, remove, error, busy }) {
  return (
    <>
      <h2 className="items-title">Keywords</h2>
      <p className="items-intro">Rumbo keeps posts that are relevant to these topics and skips the rest.</p>
      <form className="add-row" noValidate onSubmit={(e) => { e.preventDefault(); add(); }}>
        <div className="add-keywords"><label htmlFor="keywords">Add keywords</label>
          <input id="keywords" type="text" autoComplete="off" className="control wide" placeholder="AI agents, evals, pricing" value={text} onChange={(e) => setText(e.target.value)} /></div>
        <button type="submit" className="btn btn-strong tall" disabled={busy}>Add</button>
      </form>
      <p className="hint">Separate several keywords with commas.</p>
      <ErrorText>{error}</ErrorText>
      {items.length ? (
        <ul aria-label="Keywords in this list" className="chips">
          {items.map((i) => <li key={i.id ?? i.keyword}>{i.keyword}<button type="button" aria-label={`Remove ${i.keyword}`} disabled={busy} onClick={() => remove(i)}><Cross /></button></li>)}
        </ul>
      ) : <p className="no-items">No keywords yet. Add at least one so Rumbo knows what to keep.</p>}
    </>
  );
}

function NewItems({ name, nameMissing, nameError, cancel, created }) {
  const [items, setItems] = useState([]);
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const typed = () => newWords(text, items.map((i) => i.keyword)).map((keyword) => ({ keyword }));
  const add = () => { const more = typed(); if (!more.length) return setError(problemWith(text)); setItems([...items, ...more]); setText(''); setError(''); };

  async function create() {
    const all = [...items, ...typed()]; // includes anything typed but not added yet
    if (!name) nameMissing();
    if (!all.length) setError('Add at least one keyword.');
    if (!name || !all.length) return;
    setBusy(true);
    try {
      const { keyword_list: l } = await api.createKeywordList({ name, keywords: all.map((i) => i.keyword) });
      created({ id: l.id, name: l.name, count: l.keywords.length }, '');
    } catch (e) {
      if (e.fields.name) nameError(e.fields.name);
      if (e.fields.keywords || !e.fields.name) setError(e.fields.keywords || e.message);
      setBusy(false);
    }
  }
  return (
    <>
      <Keywords {...{ items, text, add, error, busy }} setText={(t) => { setText(t); setError(''); }} remove={(i) => setItems(items.filter((x) => x !== i))} />
      <div className="list-footer">
        <button type="button" className="btn btn-primary tall" disabled={busy} onClick={create}>{busy ? 'Creating…' : 'Create keyword list'}</button>
        <button type="button" className="btn-quiet tall" disabled={busy} onClick={cancel}>Cancel</button>
      </div>
    </>
  );
}

function SavedItems({ list, onItems }) {
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function run(action) {
    setBusy(true);
    setError('');
    try { await action(); } catch (e) { setError(e.fields?.keywords || e.message); }
    setBusy(false);
  }
  const add = () => {
    const more = newWords(text, list.items.map((i) => i.keyword));
    if (!more.length) return setError(problemWith(text));
    run(async () => { onItems((await api.addKeywords(list.id, more)).keyword_list.keywords); setText(''); });
  };
  const remove = (i) => run(async () => { await api.removeKeyword(list.id, i.id); onItems(list.items.filter((x) => x.id !== i.id)); });
  return <Keywords items={list.items} {...{ text, add, remove, error, busy }} setText={(t) => { setText(t); setError(''); }} />;
}

async function loadLists() {
  const [k, s] = await Promise.all([api.keywordLists(), api.schedules()]);
  return { lists: k.keyword_lists.map((l) => ({ id: l.id, name: l.name, count: l.keyword_count })), jobs: s.jobs.map((j) => ({ name: j.name, listId: j.keyword_list_id })) };
}
const loadList = async (id) => { const { keyword_list: l } = await api.keywordList(id); return { id: l.id, name: l.name, items: l.keywords }; };

export default function KeywordLists({ isNew = false }) {
  return <ListsPage title="Keyword lists" noun="keyword list" unit="keyword" path="/keyword-lists" example="My Topics" isNew={isNew} loadLists={loadLists} loadList={loadList} removeList={api.deleteKeywordList} NewItems={NewItems} SavedItems={SavedItems} />;
}
