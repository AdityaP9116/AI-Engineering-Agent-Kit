import type { Run, Status } from './contract.generated.ts';

export const labels = {
  pass: 'Pass',
  fail: 'Fail',
  running: 'Running',
  queued: 'Queued',
} satisfies Record<Status, string>;

export const statuses = Object.keys(labels) as Status[];

export function summarize(runs: Run[]) {
  const totals: Record<Status, number> = { pass: 0, fail: 0, running: 0, queued: 0 };
  for (const run of runs) totals[run.status]++;
  return totals;
}

export function filterRuns(runs: Run[], query: string, status: string) {
  const search = query.trim().toLowerCase();
  return runs.filter(run =>
    (!status || run.status === status)
    && [run.id, run.title, run.owner].some(value => value.toLowerCase().includes(search)),
  );
}
