import { useState } from 'react';
import { api } from '../api.js';
import { joinPost, plural, safeUrl, splitPost, words } from '../lib/text.js';
import { when } from '../lib/time.js';
import { ErrorText } from './ui.jsx';

// A source title that links out when the crawled address is a normal web link.
function Source({ draft }) {
  const title = draft.source_post_title || 'the original post';
  const url = safeUrl(draft.source_post_url);
  return <>{url ? <a href={url} target="_blank" rel="noreferrer">{title}</a> : <strong>{title}</strong>}{draft.source_post_author && ` by ${draft.source_post_author}`}</>;
}

const Fact = ({ label, children }) => <div><dt>{label}</dt><dd>{children}</dd></div>;

export default function DraftCard({ draft, onChange, onReject }) {
  const isPost = draft.type === 'post';
  const isComment = draft.type === 'comment';
  const approved = draft.status === 'approved';
  const hasSource = Boolean(draft.source_post_title || safeUrl(draft.source_post_url));
  const saved = isPost ? splitPost(draft.content) : { title: '', body: draft.content };

  const [edit, setEdit] = useState(null); // { title, body } while editing
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState('');

  const paragraphs = saved.body.split('\n\n');
  const long = isPost && paragraphs.length > 2;
  const score = draft.relevance_score == null ? null : Number(draft.relevance_score);

  async function run(action) {
    setBusy(true);
    setError('');
    try { await action(); setEdit(null); } catch (e) { setError(e.message); }
    setBusy(false);
  }
  const edited = () => (isPost ? joinPost(edit.title, edit.body) : edit.body);
  const patch = (content, extra) => onChange({ content, edited: draft.edited || content !== draft.content, ...extra });

  const approve = () => run(async () => { await api.approveDraft(draft.id, draft.content); onChange({ status: 'approved' }); });
  const save = (approveToo) => {
    if (!edit.body.trim()) return setError('Write something before saving.');
    const content = edited();
    run(async () => {
      if (approveToo) await api.approveDraft(draft.id, content); else await api.saveDraft(draft.id, content);
      patch(content, approveToo ? { status: 'approved' } : {});
    });
  };
  async function copy() {
    try {
      await navigator.clipboard.writeText(saved.title ? `${saved.title}\n\n${saved.body}` : saved.body);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { setError('Your browser blocked copying. Select the text and copy it instead.'); }
  }

  return (
    <article className="draft">
      <div className="draft-main">
        <div className="tags">
          <span className={`tag ${approved ? 'tag-approved' : 'tag-review'}`}>{approved ? 'Approved' : 'Needs review'}</span>
          {draft.source && draft.source !== 'pipeline' && <span className="tag tag-mine">Your draft</span>}
          {draft.edited && <span className="tag tag-edited">Edited</span>}
        </div>
        {isComment && hasSource && (
          <div className="replying">
            <div>Replying to <Source draft={draft} /></div>
            {draft.key_argument && <div className="replying-argument">{draft.key_argument}</div>}
          </div>
        )}
        {edit ? (
          <>
            {isPost && <input type="text" className="edit-title" aria-label="Post title" value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} />}
            <textarea className="edit-body" aria-label="Draft text" rows={isPost ? 16 : 6} value={edit.body} onChange={(e) => setEdit({ ...edit, body: e.target.value })} />
            <div className="edit-count">{plural(words(edit.body), 'word')}</div>
          </>
        ) : (
          <>
            {saved.title && <h2>{saved.title}</h2>}
            <p className="draft-text">{long && !open ? paragraphs.slice(0, 2).join('\n\n') : saved.body}</p>
            {long && <button type="button" className="read-more" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Show less' : 'Read full post'}</button>}
          </>
        )}
        <div className="draft-actions">
          {edit ? (
            <>
              <button type="button" className="btn btn-primary" disabled={busy} onClick={() => save(true)}>Save and approve</button>
              <button type="button" className="btn" disabled={busy} onClick={() => save(false)}>Save</button>
              <button type="button" className="btn-quiet" disabled={busy} onClick={() => { setEdit(null); setError(''); }}>Cancel</button>
            </>
          ) : approved ? (
            <>
              <button type="button" className="btn" onClick={copy}>{copied ? 'Copied' : 'Copy text'}</button>
              <button type="button" className="btn-quiet" onClick={() => setEdit(saved)}>Edit</button>
            </>
          ) : (
            <>
              <button type="button" className="btn btn-primary" disabled={busy} onClick={approve}>Approve</button>
              <button type="button" className="btn" disabled={busy} onClick={() => setEdit(saved)}>Edit</button>
              <button type="button" className="btn-quiet" disabled={busy} onClick={() => onReject(draft.id)}>Reject</button>
            </>
          )}
        </div>
        <ErrorText>{error}</ErrorText>
      </div>
      <dl className="facts">
        {score !== null && (
          <Fact label="Relevance">{score.toFixed(2)}<span className="meter" aria-hidden="true"><span style={{ width: `${Math.min(Math.max(score, 0), 1) * 100}%` }} /></span></Fact>
        )}
        {draft.angle_used && <Fact label="Angle used">{draft.angle_used}</Fact>}
        {!isComment && hasSource && <Fact label="Inspired by"><Source draft={draft} /></Fact>}
        {draft.keyword && <Fact label="Topic">{draft.keyword}</Fact>}
        {isPost && <Fact label="Length">{plural(words(saved.body), 'word')}</Fact>}
        {draft.created_at && <Fact label="Created">{when(draft.created_at)}</Fact>}
      </dl>
    </article>
  );
}
