import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { joinWords } from '../lib/schedule.js';
import { plural } from '../lib/text.js';
import { useLoad } from '../lib/useLoad.js';
import { ErrorText, Failed, Loading, PageHeader, useTitle } from './ui.jsx';

// Watchlists and keyword lists share this page: lists on the left, one list's details on the right.
export default function ListsPage({ title, noun, unit, path, example, isNew, loadLists, loadList, removeList, NewItems, SavedItems }) {
  useTitle(isNew ? `New ${noun}` : title);
  const { id } = useParams();
  const overview = useLoad(loadLists, []);
  const { data, error, reload, setData } = overview;
  const selected = isNew || !data ? null : id ? Number(id) : data.lists[0]?.id ?? null;
  const setCount = (listId, count) => setData((d) => ({ ...d, lists: d.lists.map((l) => (l.id === listId ? { ...l, count } : l)) }));
  const [draftName, setDraftName] = useState('');

  return (
    <>
      <PageHeader title={title}><Link to={`${path}/new`} className="btn btn-primary">New {noun}</Link></PageHeader>
      {error ? <Failed error={error} retry={reload} /> : !data ? <Loading /> : (
        <div className="split">
          <section aria-label={`Your ${title.toLowerCase()}`} className="list-nav">
            {isNew && <div className="list-item selected"><span>{draftName.trim() || `New ${noun}`}</span><span>Not saved yet</span></div>}
            {data.lists.map((l) => (
              <Link key={l.id} to={`${path}/${l.id}`} className={`list-item ${l.id === selected ? 'selected' : ''}`} aria-current={l.id === selected ? 'true' : undefined}>
                <span>{l.name}</span><span>{plural(l.count, unit)}</span>
              </Link>
            ))}
            {!isNew && !data.lists.length && <p>No {title.toLowerCase()} yet.</p>}
          </section>
          <section aria-label="Details" className="list-detail">
            {isNew ? <NewList {...{ noun, unit, path, example, NewItems }} name={draftName} setName={setDraftName} added={(list) => setData((d) => ({ ...d, lists: [...d.lists, list] }))} />
              : selected ? <SavedList key={selected} {...{ id: selected, path, loadList, removeList, SavedItems, setCount }} jobs={data.jobs} removed={() => setData((d) => ({ ...d, lists: d.lists.filter((l) => l.id !== selected) }))} />
              : <p className="muted">Create a {noun} to get started.</p>}
          </section>
        </div>
      )}
    </>
  );
}

function NewList({ noun, path, example, NewItems, name, setName, added }) {
  const navigate = useNavigate();
  const [error, setError] = useState('');
  return (
    <div className="list-body">
      <label htmlFor="list-name">Name</label>
      <input id="list-name" type="text" className="control wide list-name" placeholder={example} value={name} onChange={(e) => { setName(e.target.value); setError(''); }} />
      <ErrorText>{error}</ErrorText>
      <NewItems
        noun={noun}
        name={name.trim()}
        nameMissing={() => setError('Give this list a name.')}
        nameError={setError}
        cancel={() => { setName(''); navigate(path); }}
        created={(list, notice) => { added(list); setName(''); navigate(`${path}/${list.id}`, { state: { notice } }); }}
      />
    </div>
  );
}

function SavedList({ id, path, loadList, removeList, SavedItems, setCount, jobs, removed }) {
  const navigate = useNavigate();
  const { data: list, error, reload, setData } = useLoad(() => loadList(id), [id]);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  if (error) return <Failed error={error} retry={reload} />;
  if (!list) return <Loading />;

  const users = jobs.filter((j) => j.listId === id).map((j) => j.name);
  async function remove() {
    if (!asking) return setAsking(true);
    setBusy(true);
    try { await removeList(id); removed(); navigate(path, { replace: true }); } catch (e) {
      setProblem(e.status === 409 ? 'A schedule uses this list. Change that schedule first, then delete the list.' : e.message);
      setAsking(false);
      setBusy(false);
    }
  }
  return (
    <div className="list-body">
      <div className="list-label">Name</div>
      <h2 className="list-title">{list.name}</h2>
      <SavedItems list={list} onItems={(items) => { setData((l) => ({ ...l, items })); setCount(id, items.length); }} />
      <div className="list-footer">
        <span className="muted">{users.length ? `Used by ${joinWords(users)}. To delete this list, change ${users.length > 1 ? 'those schedules' : 'that schedule'} first.` : 'Not used by any schedule.'}</span>
        {!users.length && <button type="button" className="btn-danger" disabled={busy} onClick={remove}>{asking ? 'Confirm delete' : 'Delete list'}</button>}
      </div>
      <ErrorText>{problem}</ErrorText>
    </div>
  );
}
