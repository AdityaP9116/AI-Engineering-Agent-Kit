import React, { useEffect, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';

import { listRuns, saveStatus, type Identity } from './api.ts';
import type { Run, Status } from './contract.generated.ts';
import { filterRuns, labels, statuses, summarize } from './queue.ts';

type LoadState =
  | { phase: 'loading' | 'error' }
  | { phase: 'ready'; runs: Run[] };

function StatusPill({ status }: { status: Status }) {
  return <span className={`status-pill ${status}`}>{labels[status]}</span>;
}

function Detail({
  run, identity, onSaved, backToRun,
}: {
  run: Run;
  identity: Identity;
  onSaved: (run: Run) => void;
  backToRun: () => void;
}) {
  const [status, setStatus] = useState(run.status);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState('');
  const [failed, setFailed] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setFeedback('');
    setFailed(false);
    try {
      onSaved(await saveStatus(identity, run.id, { status }));
      setFeedback('Status saved.');
    } catch {
      setFailed(true);
      setFeedback('Could not save the status. Try again.');
    } finally {
      setSaving(false);
    }
  }

  return <>
    <div className="detail-title">
      <p className="run-id">{run.id}</p>
      <h3>{run.title}</h3>
    </div>
    <dl className="detail-metadata">
      <div><dt>Status</dt><dd><StatusPill status={run.status} /></dd></div>
      <div><dt>Owner</dt><dd>{run.owner}</dd></div>
    </dl>
    <section className="evidence" aria-labelledby="evidence-heading">
      <h4 id="evidence-heading">Evidence</h4>
      <p>{run.evidence}</p>
    </section>
    <form className="field update-form" onSubmit={submit}>
      <label htmlFor="new-status">Update status</label>
      <select id="new-status" value={status} disabled={saving} onChange={event => {
        setStatus(event.target.value as Status);
        setFeedback('');
      }}>
        {statuses.map(value => <option key={value} value={value}>{labels[value]}</option>)}
      </select>
      <button type="submit" className="action" disabled={saving || status === run.status}>
        {saving ? 'Saving…' : 'Save status'}
      </button>
      <p role={failed ? 'alert' : 'status'}>{feedback}</p>
    </form>
    <button type="button" className="action back-to-run" onClick={backToRun}>
      Back to selected run
    </button>
  </>;
}

function Queue({ identity }: { identity: Identity }) {
  const [load, setLoad] = useState<LoadState>({ phase: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  const [selection, setSelection] = useState('');
  const detail = useRef<HTMLHeadingElement>(null);
  const selectedButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    listRuns(identity, controller.signal).then(runs => {
      if (!controller.signal.aborted) setLoad({ phase: 'ready', runs });
    }).catch(() => {
      if (!controller.signal.aborted) setLoad({ phase: 'error' });
    });
    return () => controller.abort();
  }, [identity, attempt]);

  const runs = load.phase === 'ready' ? load.runs : [];
  const visible = filterRuns(runs, query, status);
  const totals = summarize(runs);
  const selected = visible.find(run => run.id === selection);

  function updateRows(updated: Run) {
    setLoad(previous => previous.phase === 'ready' ? {
      phase: 'ready',
      runs: previous.runs.map(run => run.id === updated.id ? updated : run),
    } : previous);
    // A new status can remove the edited row from the current filter.
    setStatus(current => current === status && current !== updated.status ? '' : current);
  }

  return <main className="shell">
    <header className="page-intro">
      <h1>Verification queue</h1>
      <p>Review check outcomes and update the status of your runs.</p>
    </header>
    <section aria-labelledby="summary-heading">
      <h2 id="summary-heading" className="visually-hidden">Full queue status totals</h2>
      <dl className="summary">
        {statuses.map(value => <div className={`summary-item ${value}`} key={value}>
          <dt>{labels[value]}</dt><dd>{load.phase === 'ready' ? totals[value] : '—'}</dd>
        </div>)}
      </dl>
    </section>
    <div className="panels">
      <section className="panel queue-panel" aria-labelledby="queue-heading">
        <div className="queue-toolbar">
          <div className="queue-heading">
            <h2 id="queue-heading">Checks</h2>
            <p className="result-count" role="status">
              {load.phase === 'ready' ? `${visible.length} of ${runs.length} runs` : ''}
            </p>
          </div>
          <div className="filters" role="group" aria-label="Filter checks">
            <div className="field">
              <label htmlFor="search">Search</label>
              <div className="search-field">
                <span className="search-icon" aria-hidden="true" />
                <input id="search" type="search" placeholder="Run ID, check, or owner"
                  disabled={load.phase !== 'ready'} value={query}
                  onChange={event => setQuery(event.target.value)} />
              </div>
            </div>
            <div className="field">
              <label htmlFor="status-filter">Status</label>
              <select id="status-filter" disabled={load.phase !== 'ready'} value={status}
                onChange={event => setStatus(event.target.value)}>
                <option value="">All statuses</option>
                {statuses.map(value => <option key={value} value={value}>{labels[value]}</option>)}
              </select>
            </div>
          </div>
        </div>
        {visible.length > 0 ? <>
          <div className="queue-grid queue-columns" aria-hidden="true">
            <span>Run ID</span><span>Check</span><span>Status</span><span>Owner</span>
          </div>
          <ul className="queue-list" role="list">
            {visible.map(run => <li key={run.id}>
              <button className="run-row queue-grid" type="button"
                ref={run.id === selection ? selectedButton : null}
                aria-pressed={run.id === selection} aria-controls="run-detail"
                onClick={() => {
                  setSelection(run.id);
                  if (matchMedia('(max-width: 790px)').matches) detail.current?.focus();
                }}>
                <span className="run-id">{run.id}</span>
                <span className="run-check">{run.title}</span>
                <StatusPill status={run.status} />
                <span className="run-owner">{run.owner}</span>
                <span className="row-chevron" aria-hidden="true" />
              </button>
            </li>)}
          </ul>
        </> : <div className="queue-state">
          {load.phase === 'loading' ? <h3 role="status">Loading checks…</h3>
            : load.phase === 'error' ? <>
              <h3 role="alert">Could not load checks</h3>
              <button type="button" className="action" onClick={() => {
                setLoad({ phase: 'loading' });
                setAttempt(previous => previous + 1);
              }}>Retry</button>
            </> : runs.length === 0 ? <h3>No runs in this queue</h3>
              : <>
                <h3>No matching runs</h3>
                <button type="button" className="action" onClick={() => {
                  setQuery('');
                  setStatus('');
                }}>Reset filters</button>
              </>}
        </div>}
      </section>
      <section className="panel detail-panel" id="run-detail" aria-labelledby="detail-heading">
        <h2 id="detail-heading" tabIndex={-1} ref={detail}>Run details</h2>
        {selected ? <Detail key={selected.id} run={selected} identity={identity}
          onSaved={updateRows} backToRun={() => selectedButton.current?.focus()} />
          : <p className="detail-placeholder">Select a run to view its evidence.</p>}
      </section>
    </div>
  </main>;
}

function App() {
  const [identity, setIdentity] = useState<Identity>('atlas');
  return <>
    <header className="masthead">
      <div className="shell masthead-inner">
        <span className="workspace"><span className="workspace-mark" aria-hidden="true" />
          Engineering
        </span>
        <div className="field fixture-control">
          <label htmlFor="identity">Local test identity</label>
          <select id="identity" value={identity}
            onChange={event => setIdentity(event.target.value as Identity)}>
            <option value="atlas">Atlas</option>
            <option value="beacon">Beacon</option>
          </select>
        </div>
      </div>
    </header>
    <Queue key={identity} identity={identity} />
  </>;
}

createRoot(document.getElementById('root')!).render(<App />);
