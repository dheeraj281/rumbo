import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import { ErrorText, PageHeader, useTitle } from '../components/ui.jsx';

export default function Polish() {
  useTitle('Polish a draft');
  const [keyword, setKeyword] = useState('');
  const [rough, setRough] = useState('');
  const [result, setResult] = useState(null);
  const [working, setWorking] = useState(''); // '', 'polish' or 'save'
  const [saved, setSaved] = useState(false);
  const [errors, setErrors] = useState({});

  async function polish(e) {
    e.preventDefault();
    const found = {};
    if (!keyword.trim()) found.keyword = 'Enter a topic or keyword.';
    if (!rough.trim()) found.rough = 'Paste your rough draft first.';
    setErrors(found);
    if (Object.keys(found).length) return;
    setWorking('polish');
    setSaved(false);
    try {
      const r = await api.polish({ draft_type: 'note', keyword: keyword.trim(), rough_draft: rough });
      if (r.error || !r.result) setErrors({ polish: r.error || 'No text came back. Try again.' });
      else setResult(r.result);
    } catch (err) {
      setErrors({ keyword: err.fields.keyword, rough: err.fields.rough_draft, polish: err.message });
    }
    setWorking('');
  }

  async function save() {
    if (!result.trim()) return setErrors({ save: 'Write something before saving.' });
    setWorking('save');
    setErrors({});
    try {
      // draft_type isn't in the API reference yet. The backend needs it to file the draft under the right tab.
      await api.savePolished({ content: result, keyword: keyword.trim(), draft_type: 'note' });
      setSaved(true);
    } catch (err) { setErrors({ save: err.message }); }
    setWorking('');
  }

  return (
    <>
      <PageHeader title="Polish a draft" />
      <form className="polish" onSubmit={polish} noValidate>
        <div className="polish-columns">
          <div>
            <label htmlFor="topic">Topic or keyword</label>
            <input id="topic" type="text" className="control" value={keyword} onChange={(e) => { setKeyword(e.target.value); setErrors({}); }} />
            <ErrorText>{errors.keyword}</ErrorText>
            <label htmlFor="rough" className="polish-rough">Rough draft</label>
            <textarea id="rough" rows={11} value={rough} onChange={(e) => { setRough(e.target.value); setErrors({}); }} />
            <ErrorText>{errors.rough}</ErrorText>
            <button type="submit" className="btn btn-primary" disabled={working !== ''}>{working === 'polish' ? 'Polishing…' : 'Polish draft'}</button>
            <ErrorText>{errors.polish}</ErrorText>
          </div>
          <div>
            <label htmlFor="polished">Polished in your voice</label>
            {working === 'polish' ? <p role="status" className="polish-busy">Rewriting in your voice…</p> : (
              <>
                <textarea id="polished" rows={14} className="polished" readOnly={result === null} placeholder="Your polished draft will appear here." value={result ?? ''} onChange={(e) => { setResult(e.target.value); setSaved(false); }} />
                {result !== null && (
                  <div className="polish-save">
                    <button type="button" className="btn" disabled={working !== '' || saved} onClick={save}>Add to review queue</button>
                    <span role="status" className="success">{saved && <>Added. <Link to="/queue">Open review queue</Link></>}</span>
                  </div>
                )}
                <ErrorText>{errors.save}</ErrorText>
              </>
            )}
          </div>
        </div>
      </form>
    </>
  );
}
