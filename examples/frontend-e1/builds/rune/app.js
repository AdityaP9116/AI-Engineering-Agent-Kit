"use strict";

const records = [
  { id: "V-081", check: "Firmware boot smoke", status: "Pass", owner: "Lin", evidence: "Cold boot completed in 1.8 s." },
  { id: "V-082", check: "Sensor calibration", status: "Fail", owner: "Reyes", evidence: "Channel 4 exceeded tolerance by 0.3°." },
  { id: "V-083", check: "Export schema", status: "Running", owner: "Shah", evidence: "14 of 20 fixtures completed." },
  { id: "V-084", check: "Thermal soak", status: "Queued", owner: "Kim", evidence: "Waiting for chamber availability." },
  { id: "V-085", check: "Interrupted checkpoint recovery with a partially written manifest", status: "Fail", owner: "Rowan", evidence: "Retry left a temporary manifest behind." },
  { id: "V-086", check: "Build reproducibility", status: "Pass", owner: "Shah", evidence: "Two build digests match." },
  { id: "V-087", check: "Alert acknowledgement", status: "Queued", owner: "Lin", evidence: "Browser fixture ready." },
  { id: "V-088", check: "Timestamp ordering", status: "Pass", owner: "Reyes", evidence: "No out-of-order events in the fixture." }
];

const fixtures = new Map([
  ["#loading", {
    count: "Loading",
    title: "Loading checks",
    message: "Waiting for the verification queue."
  }],
  ["#empty", {
    count: "0 checks",
    title: "No checks in the queue",
    message: "New verification runs will appear here."
  }],
  ["#error", {
    count: "Unavailable",
    title: "Queue unavailable",
    message: "The verification checks could not be loaded. Retry to restore the queue.",
    action: "Retry"
  }]
]);

const noMatches = {
  title: "No matching checks",
  message: "Try a different search or reset both filters.",
  action: "Reset filters"
};

const byId = (id) => document.getElementById(id);
const search = byId("search");
const statusFilter = byId("status-filter");
const list = byId("queue-list");
const columns = byId("queue-columns");
const statePanel = byId("queue-state");
const stateAction = byId("queue-state-action");
const resultCount = byId("result-count");
const selectedPanel = byId("selected-run");
const detailPlaceholder = byId("detail-placeholder");
const detailHeading = byId("detail-heading");
const announcement = byId("announcement");
const stackedPanels = window.matchMedia("(max-width: 790px)");

let selected = null;
let rows = new Map();
let focusSearchAfterRetry = false;

function announce(message) {
  announcement.textContent = message;
}

function makeCell(text, className) {
  const span = document.createElement("span");
  span.className = className;
  span.textContent = text;
  return span;
}

function makeRow(record) {
  const item = document.createElement("li");
  const button = document.createElement("button");
  button.type = "button";
  button.className = "run-row queue-grid";
  button.setAttribute("aria-controls", "run-detail");
  button.setAttribute("aria-pressed", String(record === selected));

  const chevron = makeCell("", "row-chevron");
  chevron.setAttribute("aria-hidden", "true");

  button.append(
    makeCell(record.id, "run-id"),
    makeCell(record.check, "run-check"),
    makeCell(record.status, "status-pill " + record.status.toLowerCase()),
    makeCell(record.owner, "run-owner"),
    chevron
  );

  button.addEventListener("click", () => {
    if (selected) rows.get(selected).setAttribute("aria-pressed", "false");
    selected = record;
    button.setAttribute("aria-pressed", "true");
    renderDetail();

    if (stackedPanels.matches) detailHeading.focus();
    announce("Selected " + record.id + ", " + record.check + ".");
  });

  rows.set(record, button);
  item.append(button);
  return item;
}

function renderDetail() {
  selectedPanel.hidden = selected === null;
  detailPlaceholder.hidden = selected !== null;
  if (!selected) return;

  byId("detail-id").textContent = selected.id;
  byId("detail-check").textContent = selected.check;
  byId("detail-owner").textContent = selected.owner;
  byId("detail-evidence").textContent = selected.evidence;

  const status = byId("detail-status");
  status.className = "status-pill " + selected.status.toLowerCase();
  status.textContent = selected.status;
}

function renderSummary(hash) {
  const sourceUnavailable = hash === "#error" || hash === "#loading";
  const source = hash === "#empty" ? [] : records;

  for (const label of ["Pass", "Fail", "Running", "Queued"]) {
    byId("count-" + label.toLowerCase()).textContent = sourceUnavailable
      ? "—"
      : source.filter((record) => record.status === label).length;
  }
}

function renderQueueState(state) {
  statePanel.hidden = !state;
  stateAction.hidden = !state?.action;
  if (!state) return;

  byId("queue-state-title").textContent = state.title;
  byId("queue-state-message").textContent = state.message;
  stateAction.textContent = state.action || "";
}

function renderQueue() {
  const fixture = fixtures.get(window.location.hash);
  const query = search.value.trim().toLowerCase();
  const status = statusFilter.value;
  const matching = fixture ? [] : records.filter((record) => {
    const matchesStatus = !status || record.status === status;
    const matchesSearch = [record.id, record.check, record.owner].some(
      (value) => value.toLowerCase().includes(query)
    );
    return matchesStatus && matchesSearch;
  });

  const selectionCleared = selected !== null && !matching.includes(selected);
  if (selectionCleared) selected = null;

  rows = new Map();
  list.replaceChildren(...matching.map(makeRow));
  list.hidden = matching.length === 0;
  columns.hidden = list.hidden;
  const count = matching.length === records.length
    ? records.length + " checks"
    : matching.length + " of " + records.length + " checks";
  resultCount.textContent = fixture ? fixture.count : count;

  const state = fixture || (matching.length === 0 ? noMatches : null);
  renderQueueState(state);
  renderDetail();

  let message = state ? state.title + ". " + state.message : count + " shown.";
  if (selectionCleared) message += " The previous selection was cleared.";
  announce(message);
}

function resetFilters() {
  search.value = "";
  statusFilter.value = "";
}

function loadQueue() {
  const hash = window.location.hash;
  const fixtureActive = fixtures.has(hash);
  resetFilters();
  search.disabled = fixtureActive;
  statusFilter.disabled = fixtureActive;
  selected = fixtureActive ? null : records[0];
  renderSummary(hash);
  renderQueue();

  if (focusSearchAfterRetry) {
    focusSearchAfterRetry = false;
    search.focus();
  }
}

search.addEventListener("input", renderQueue);
statusFilter.addEventListener("change", renderQueue);
stateAction.addEventListener("click", () => {
  if (window.location.hash === "#error") {
    focusSearchAfterRetry = true;
    window.location.hash = "";
    return;
  }

  resetFilters();
  renderQueue();
  search.focus();
});

byId("back-to-run").addEventListener("click", () => rows.get(selected)?.focus());
window.addEventListener("hashchange", loadQueue);
loadQueue();
