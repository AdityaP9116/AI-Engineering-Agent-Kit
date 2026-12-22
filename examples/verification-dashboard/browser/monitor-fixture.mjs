const counters = ['total_tokens', 'input_tokens', 'cached_input_tokens', 'uncached_input_tokens',
  'cache_creation_tokens', 'output_tokens', 'reasoning_tokens', 'tool_calls'];
const metric = extras => ({ ...Object.fromEntries(counters.map(key => [key, null])), ...extras });
const policy = {
  extension: 'superpowers', standard: 'required-for-scoped-software-implementation',
  applies_to_current_workflow: false, lane: null, selection: 'unknown', loaded: 'unknown', invoked: 'unknown',
  verified: 'unknown', note: 'Policy and discovery are not behavioral evidence.',
};
const workflowUsage = {
  scope: 'workflow-only', coverage: 'partial', excluded: 0, streams_omitted: false,
  native_run_verified: false, billable_cost: null,
  streams: [{
    stream: 'stream-a', origin: 'native-reported', provenance: 'imported-attestation-not-run-proof',
    observation: 'latest-cumulative-snapshot', sequence: 4, metrics: metric({ total_tokens: 18, tool_calls: 0 }),
    provider_tools: 'reported',
  }],
};
const attempt = (number, extras) => ({
  attempt: number, state: 'unknown', freshness: 'current', tier: 'synthetic-fixture',
  capture: 'unavailable', usage: metric({}), provider_tools: 'unavailable', deadline: 'active', scope: 'unverified',
  cancel_reason: null, direct_child_reaped: null, native_whole_scope_verified: false, extensions: [], ...extras,
});
export const report = {
  schema: 1, scope: 'read-only-local-attestations', capture: 'partial', graphs_omitted: false,
  native_terminal: 'unqualified', native_whole_scope: 'unverified', billing: 'unavailable', workflow_policy: null,
  workflow_usage: null,
  graphs: [{
    id: 'graph-1', workflow: 'workflow-1', module: 'planning', phase: 'offline-scheduler-and-fixture-transport',
    freshness: 'current', parent_stage: 'EXECUTE', state: 'blocked', capture: 'partial', superpowers: policy, workflow_usage: workflowUsage,
    capacity: { lead: { limit: 1, held: 0, available: 1 }, specialist: { limit: 2, held: 1, available: 1 } },
    nodes: [{ id: 'worker-1', role: 'specialist', required: true, active: true, current: attempt(2, {}),
      history: [attempt(1, { state: 'failed', freshness: 'historical', usage: metric({ total_tokens: 8 }),
        extensions: [{ extension: 'superpowers', freshness: 'historical', stages: {
          selected: 'synthetic-attested', loaded: 'synthetic-attested', invoked: 'synthetic-attested',
          verified: 'synthetic-attested',
        }, independent_native_verification: 'not-observed' }] })],
    }],
  }],
};

