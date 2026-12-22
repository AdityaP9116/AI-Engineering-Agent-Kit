// Dependency-free view on the existing verification dashboard static surface.
// All file data is read in memory; rendering uses textContent exclusively.
const ID = /^[a-z0-9][a-z0-9-]{0,63}$/;
const LABELS = Object.freeze({
  unknown: 'Unknown', unavailable: 'Unavailable', unqualified: 'Unqualified', unverified: 'Unverified',
  historical: 'Historical', current: 'Current', stale: 'Stale', blocked: 'Blocked', verified: 'Verified',
  pending: 'Pending', intent: 'Launch reserved', running: 'Running', returned: 'Returned, not verified',
  failed: 'Failed', skipped: 'Skipped', open: 'Open', partial: 'Partial capture',
  'synthetic-fixture': 'Synthetic fixture', 'synthetic-scheduler': 'Synthetic scheduler',
  'synthetic-empty': 'Synthetic scope empty', 'synthetic-attested': 'Fixture-attested',
  'operator-attested': 'Operator-attested', 'native-reported': 'Imported native-reported',
  'provider-reported': 'Imported provider-reported', 'declared-final': 'Declared final',
  'latest-cumulative-snapshot': 'Latest cumulative snapshot', reported: 'Reported',
  'not-applicable': 'Not applicable', 'clock-unverified': 'Clock unverified', active: 'Within host deadline',
  expired: 'Host deadline elapsed', normal: 'Normal stop', cancelled: 'Canceled', deadline: 'Deadline',
  'parent-death': 'Parent loss', 'pre-ack': 'Before acknowledgment', conflicting: 'Conflicting proof',
  'insufficient-chain': 'Incomplete proof chain',
});
const COUNTERS = [
  ['total_tokens', 'Total tokens'], ['input_tokens', 'Input tokens'], ['cached_input_tokens', 'Cached input'],
  ['uncached_input_tokens', 'Uncached input'], ['cache_creation_tokens', 'Cache creation'],
  ['output_tokens', 'Output tokens'], ['reasoning_tokens', 'Reasoning'], ['tool_calls', 'Provider tool calls'],
];
const LIMIT = 512 * 1024;
const state = value => (typeof value === 'string' && Object.hasOwn(LABELS, value) ? LABELS[value] : 'Unknown');
const id = value => typeof value === 'string' && ID.test(value) ? value : 'Unknown';
const number = value => Number.isSafeInteger(value) && value >= 0 ? String(value) : 'Unavailable';
const list = (value, limit) => Array.isArray(value) ? value.slice(0, limit).filter(item => item && typeof item === 'object') : [];

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function grid(items) {
  const result = element('dl', undefined, 'monitor-grid');
  for (const [label, value] of items) {
    const cell = element('div');
    cell.append(element('dt', label), element('dd', value));
    result.append(cell);
  }
  return result;
}

function metrics(values) {
  return grid(COUNTERS.map(([key, name]) => [name, number(values?.[key])]));
}

function policies(policy) {
  const section = element('section', undefined, 'monitor-inset');
  section.append(element('h3', 'Superpowers'),
    element('p', 'Required for scoped software implementation. Policy selection is not proof of runtime use.'),
    grid([
      ['Current policy applies', policy?.applies_to_current_workflow === true ? 'Yes' : 'No for this evidence scope'],
      ['Lane', policy?.lane === 'native-superpowers' ? 'Native lane selected (runtime unverified)'
        : policy?.lane === 'degraded-offline' ? 'Degraded offline lane' : 'Unknown'],
      ['Loaded', state(policy?.loaded)], ['Invoked', state(policy?.invoked)], ['Verified', state(policy?.verified)],
    ]));
  return section;
}

function usage(summary) {
  const section = element('section', undefined, 'monitor-inset');
  section.append(element('h3', 'Workflow-only usage'), element('p', 'Imported attestations are separate from worker attempts and do not certify billing.'));
  const streams = list(summary?.streams, 48);
  if (!streams.length) section.append(element('p', 'No qualified cumulative workflow observation.'));
  if (summary?.streams_omitted) section.append(element('p', 'Some imported streams were omitted by the report limit.'));
  for (const stream of streams) {
    const row = element('section', undefined, 'monitor-attempt');
    row.append(element('h4', id(stream.stream)), element('p', `${state(stream.origin)} · ${state(stream.observation)}`),
      metrics(stream.metrics));
    section.append(row);
  }
  return section;
}

function attempt(value, historical) {
  const section = element('section', undefined, 'monitor-attempt');
  section.append(element('h4', `${historical ? 'Historical attempt' : 'Current attempt'}: ${number(value?.attempt)}`),
    grid([
      ['State', state(value?.state)], ['Freshness', state(value?.freshness)], ['Evidence', state(value?.tier)],
      ['Capture', state(value?.capture)], ['Deadline', state(value?.deadline)], ['Scope', state(value?.scope)],
      ['Stop reason', value?.cancel_reason ? state(value.cancel_reason) : 'Unavailable'],
      ['Direct child reaped', typeof value?.direct_child_reaped === 'boolean' ? (value.direct_child_reaped ? 'Yes' : 'No') : 'Unavailable'],
    ]), metrics(value?.usage));
  const extensions = list(value?.extensions, 12);
  if (extensions.length) {
    section.append(element('h5', 'Reviewed extension evidence'));
    for (const item of extensions) {
      section.append(element('p', id(item.extension)),
        grid(['selected', 'loaded', 'invoked', 'verified'].map(stage =>
          [stage[0].toUpperCase() + stage.slice(1), state(item.stages?.[stage])])),
        element('p', 'Independent native verification not observed.'));
    }
  }
  return section;
}

function graph(value) {
  const section = element('section', undefined, 'panel monitor-graph');
  section.append(element('h2', id(value.id)),
    grid([['Workflow', id(value.workflow)], ['Module', id(value.module)], ['Phase', 'Offline scheduler and fixture transport'], ['Parent stage', value.parent_stage ?? 'Unknown'], ['Graph state', state(value.state)],
      ['Freshness', state(value.freshness)], ['Capture', state(value.capture)]]));
  const capacity = element('section', undefined, 'monitor-inset');
  capacity.append(element('h3', 'Read-only slots held'));
  for (const role of ['lead', 'specialist']) {
    const item = value.capacity?.[role];
    capacity.append(element('p', `${role === 'lead' ? 'Lead' : 'Specialists'}: ${number(item?.held)} / ${number(item?.limit)} held`));
  }
  section.append(capacity, policies(value.superpowers));
  for (const node of list(value.nodes, 12)) {
    const row = element('section', undefined, 'monitor-inset');
    row.append(element('h3', id(node.id)), attempt(node.current, false));
    for (const previous of list(node.history, 3)) row.append(attempt(previous, true));
    section.append(row);
  }
  section.append(usage(value.workflow_usage));
  return section;
}

const row = (value, fields) => value && typeof value === 'object' && !Array.isArray(value) &&
  Object.keys(value).length === fields.length && fields.every(key => Object.hasOwn(value, key));
const all = (value, max, check) => Array.isArray(value) && value.length <= max && value.every(check);
const numeric = value => value === null || Number.isSafeInteger(value) && value >= 0 && value <= 1000000000000;
const validId = value => value === null || typeof value === 'string' && ID.test(value);
const enumOf = (value, names) => typeof value === 'string' && names.includes(value);
const bool = value => typeof value === 'boolean';
const capture = value => enumOf(value, ['partial', 'unavailable']);
const freshness = value => enumOf(value, ['current', 'historical', 'stale', 'unknown', 'blocked']);
const tool = value => enumOf(value, ['reported', 'unavailable']);
const metricFields = COUNTERS.map(([key]) => key);
const numericMetrics = value => row(value, metricFields) && metricFields.every(key => numeric(value[key]));
const extension = value => row(value, ['extension', 'freshness', 'stages', 'independent_native_verification']) &&
  validId(value.extension) && freshness(value.freshness) && value.independent_native_verification === 'not-observed' &&
  row(value.stages, ['selected', 'loaded', 'invoked', 'verified']) &&
  Object.values(value.stages).every(stage => enumOf(stage, [
    'unknown', 'conflicting', 'synthetic-attested', 'operator-attested', 'insufficient-chain',
  ]));
const validAttempt = value => row(value, [
  'attempt', 'state', 'freshness', 'tier', 'capture', 'usage', 'provider_tools', 'deadline', 'scope',
  'cancel_reason', 'direct_child_reaped', 'native_whole_scope_verified', 'extensions',
]) && numeric(value.attempt) &&
  enumOf(value.state, ['pending', 'intent', 'running', 'unknown', 'returned', 'verified', 'failed', 'skipped']) &&
  freshness(value.freshness) && enumOf(value.tier, ['synthetic-fixture', 'synthetic-scheduler', 'unavailable']) &&
  capture(value.capture) && numericMetrics(value.usage) && value.provider_tools === 'unavailable' &&
  enumOf(value.deadline, ['active', 'expired', 'clock-unverified', 'not-applicable']) &&
  enumOf(value.scope, ['synthetic-empty', 'unverified']) &&
  (value.cancel_reason === null || enumOf(value.cancel_reason, ['normal', 'cancelled', 'deadline', 'parent-death', 'pre-ack'])) &&
  (value.direct_child_reaped === null || bool(value.direct_child_reaped)) && value.native_whole_scope_verified === false &&
  all(value.extensions, 12, extension);
const policyCheck = value => row(value, [
  'extension', 'standard', 'applies_to_current_workflow', 'lane', 'selection', 'loaded', 'invoked', 'verified', 'note',
]) && value.extension === 'superpowers' && value.standard === 'required-for-scoped-software-implementation' &&
  bool(value.applies_to_current_workflow) &&
  (value.lane === null || enumOf(value.lane, ['native-superpowers', 'degraded-offline'])) &&
  enumOf(value.selection, ['unknown', 'recorded-policy-selection']) &&
  value.loaded === 'unknown' && value.invoked === 'unknown' && value.verified === 'unknown' &&
  value.note === 'Policy and discovery are not behavioral evidence.';
const stream = value => row(value, ['stream', 'origin', 'provenance', 'observation', 'sequence', 'metrics', 'provider_tools']) &&
  validId(value.stream) && enumOf(value.origin, ['operator-attested', 'native-reported', 'provider-reported']) &&
  value.provenance === 'imported-attestation-not-run-proof' &&
  enumOf(value.observation, ['declared-final', 'latest-cumulative-snapshot']) &&
  numeric(value.sequence) && numericMetrics(value.metrics) && tool(value.provider_tools);
const validUsage = value => row(value, [
  'scope', 'coverage', 'streams', 'excluded', 'streams_omitted', 'native_run_verified', 'billable_cost',
]) && value.scope === 'workflow-only' && capture(value.coverage) && all(value.streams, 48, stream) &&
  numeric(value.excluded) && bool(value.streams_omitted) && value.native_run_verified === false && value.billable_cost === null;
const capacity = value => row(value, ['limit', 'held', 'available']) &&
  [value.limit, value.held, value.available].every(numeric);
const validNode = value => row(value, ['id', 'role', 'required', 'active', 'current', 'history']) &&
  validId(value.id) && enumOf(value.role, ['lead', 'specialist']) && bool(value.required) && bool(value.active) &&
  validAttempt(value.current) && all(value.history, 3, validAttempt);
const validGraph = value => row(value, [
  'id', 'workflow', 'module', 'phase', 'freshness', 'parent_stage', 'state', 'capacity', 'capture', 'nodes', 'superpowers', 'workflow_usage',
]) && [value.id, value.workflow, value.module].every(validId) && value.phase === 'offline-scheduler-and-fixture-transport' &&
  freshness(value.freshness) && enumOf(value.state, ['blocked', 'verified', 'open']) &&
  (value.parent_stage === null || enumOf(value.parent_stage, [
    'UNDERSTAND', 'DIAGNOSE_OR_RESEARCH', 'PLAN', 'EXECUTE', 'VERIFY', 'REVIEW', 'RECORD', 'MODULE_COMPLETE', 'COMPLETE', 'BLOCKED',
  ])) &&
  row(value.capacity, ['lead', 'specialist']) && capacity(value.capacity.lead) && capacity(value.capacity.specialist) &&
  capture(value.capture) && all(value.nodes, 12, validNode) && policyCheck(value.superpowers) && validUsage(value.workflow_usage);
const validReport = value => row(value, [
  'schema', 'scope', 'capture', 'graphs', 'graphs_omitted', 'native_terminal', 'native_whole_scope',
  'billing', 'workflow_policy', 'workflow_usage',
]) && value.schema === 1 && value.scope === 'read-only-local-attestations' && capture(value.capture) &&
  all(value.graphs, 24, validGraph) && bool(value.graphs_omitted) && value.native_terminal === 'unqualified' &&
  value.native_whole_scope === 'unverified' && value.billing === 'unavailable' &&
  (value.workflow_policy === null || policyCheck(value.workflow_policy)) &&
  (value.workflow_usage === null || validUsage(value.workflow_usage));

function report(value) {
  if (!validReport(value)) {
    throw new TypeError('Unexpected report shape');
  }
  const fragment = document.createDocumentFragment();
  const limits = element('section', undefined, 'panel monitor-graph');
  limits.append(element('h2', 'Evidence limits'),
    grid([['Capture', state(value.capture)], ['Native terminal and usage', 'Unqualified'],
      ['Whole native scope', 'Unverified'], ['Billable cost', 'Unavailable']]),
    element('p', 'Unavailable values were not captured. A reported zero is displayed as 0.'));
  fragment.append(limits);
  const graphs = list(value.graphs, 24);
  if (!graphs.length) fragment.append(element('p', 'No scheduler graphs in this report.'));
  if (value.graphs_omitted) fragment.append(element('p', 'Graph list is truncated. Export one graph for its full report.'));
  for (const item of graphs) fragment.append(graph(item));
  if (value.workflow_policy) fragment.append(policies(value.workflow_policy));
  if (value.workflow_usage) fragment.append(usage(value.workflow_usage));
  return fragment;
}

const picker = document.querySelector('#report-file');
const feedback = document.querySelector('#report-feedback');
const content = document.querySelector('#report-content');
let request = 0;
picker.addEventListener('change', async () => {
  const ownRequest = ++request;
  content.replaceChildren();
  const file = picker.files?.[0];
  if (!file) {
    feedback.textContent = 'No report loaded.';
    return;
  }
  if (file.size > LIMIT) {
    feedback.textContent = 'This local report is too large. Select one graph.';
    return;
  }
  try {
    const view = report(JSON.parse(await file.text()));
    if (ownRequest !== request) return;
    content.replaceChildren(view);
    feedback.textContent = 'Local report loaded. Nothing was uploaded.';
  } catch {
    if (ownRequest !== request) return;
    feedback.textContent = 'This file is not a supported monitoring report.';
  }
});
