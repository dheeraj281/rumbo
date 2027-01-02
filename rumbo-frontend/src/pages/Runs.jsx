import { api } from '../api.js';
import { Failed, Loading, PageHeader, RunStatus, useTitle } from '../components/ui.jsx';
import { plural } from '../lib/text.js';
import { when } from '../lib/time.js';
import { useLoad } from '../lib/useLoad.js';

const asText = (e) => (typeof e === 'string' ? e : e?.message || e?.error || JSON.stringify(e));

function details(run) {
  const errors = (run.errors_list ?? []).map(asText);
  const failed = (run.sources_failed_list ?? []).map(asText);
  if (failed.length) errors.push(`Couldn’t read: ${failed.join(', ')}.`);
  return errors.join(' ');
}

export default function Runs() {
  useTitle('Run history');
  const { data, error, reload } = useLoad(async () => (await api.runs()).runs, []);
  return (
    <>
      <PageHeader title="Run history">{data?.length > 0 && <span className="muted">Last {plural(data.length, 'run')}</span>}</PageHeader>
      {error ? <Failed error={error} retry={reload} /> : !data ? <Loading /> : !data.length ? (
        <div className="empty inset"><div>No runs yet</div><p>Runs appear here once the pipeline has started, by hand or on a schedule.</p></div>
      ) : (
        <div className="scroll-x">
          <table className="table runs-table">
            <thead><tr><th scope="col">Started</th><th scope="col">Drafts</th><th scope="col">Result</th><th scope="col">Details</th></tr></thead>
            <tbody>
              {data.map((r) => {
                const text = details(r);
                return <tr key={r.id}><th scope="row">{when(r.started_at)}</th><td>{r.drafts_generated}</td><td><RunStatus status={r.status || 'running'} /></td><td className={text ? '' : 'muted'}>{text || 'No errors'}</td></tr>;
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
