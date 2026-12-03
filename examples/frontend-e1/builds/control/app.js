(function () {
  "use strict";

  const runs = [
    { id: "V-081", check: "Firmware boot smoke", status: "Pass", owner: "Lin", evidence: "Cold boot completed in 1.8 s." },
    { id: "V-082", check: "Sensor calibration", status: "Fail", owner: "Reyes", evidence: "Channel 4 exceeded tolerance by 0.3°." },
    { id: "V-083", check: "Export schema", status: "Running", owner: "Shah", evidence: "14 of 20 fixtures completed." },
    { id: "V-084", check: "Thermal soak", status: "Queued", owner: "Kim", evidence: "Waiting for chamber availability." },
    { id: "V-085", check: "Interrupted checkpoint recovery with a partially written manifest", status: "Fail", owner: "Rowan", evidence: "Retry left a temporary manifest behind." },
    { id: "V-086", check: "Build reproducibility", status: "Pass", owner: "Shah", evidence: "Two build digests match." },
    { id: "V-087", check: "Alert acknowledgement", status: "Queued", owner: "Lin", evidence: "Browser fixture ready." },
    { id: "V-088", check: "Timestamp ordering", status: "Pass", owner: "Reyes", evidence: "No out-of-order events in the fixture." }
  ];

  const messages = {
    loading: { icon: "…", title: "Loading verification runs", description: "Waiting for queue data." },
    empty: { icon: "–", title: "No verification runs yet", description: "The queue is empty. Runs will appear here when checks are added." },
    error: { icon: "!", title: "Couldn’t load the queue", description: "Retry to reload the demo verification runs.", action: "Retry" },
    noMatches: { icon: "?", title: "No matching runs", description: "Try a different search or clear the filters to see all runs.", action: "Clear filters" }
  };

  function get(id) {
    return document.getElementById(id);
  }

  const search = get("search");
  const statusFilter = get("status-filter");
  const table = get("queue-table");
  const rows = get("queue-rows");
  const messagePanel = get("queue-message");
  const messageAction = get("message-action");
  const detail = get("run-detail");
  const detailCheck = get("detail-check");
  const placeholder = get("detail-placeholder");
  const announcement = get("announcement");
  const stackedLayout = window.matchMedia("(max-width: 57rem)");
  const queueTotal = get("queue-total");
  const resultsCount = get("results-count");

  // Preserve the selection only while its record remains visible.
  const state = { source: "ready", selected: null };

  function updateOverview(sourceRuns) {
    ["Pass", "Fail", "Running", "Queued"].forEach(function (status) {
      const count = sourceRuns.filter(function (run) { return run.status === status; }).length;
      get("count-" + status.toLowerCase()).textContent = state.source === "ready" || state.source === "empty" ? count : "–";
    });

    const totals = { loading: "Loading", error: "Unavailable" };
    queueTotal.textContent = totals[state.source] || sourceRuns.length + " total runs";
  }

  function getVisibleRuns(sourceRuns) {
    const query = search.value.trim().toLowerCase();
    const status = statusFilter.value;
    return sourceRuns.filter(function (run) {
      return (!status || run.status === status) && [run.id, run.check, run.owner].some(function (value) {
        return value.toLowerCase().includes(query);
      });
    });
  }

  function renderRows(visibleRuns) {
    rows.textContent = "";

    visibleRuns.forEach(function (run) {
      const row = rows.insertRow();
      const id = row.insertCell();
      const check = row.insertCell();
      const status = row.insertCell();
      const owner = row.insertCell();
      const button = document.createElement("button");
      const pill = document.createElement("span");

      id.className = "run-id";
      id.textContent = run.id;
      button.className = "run-button";
      button.type = "button";
      button.dataset.run = run.id;
      button.textContent = run.check;
      button.setAttribute("aria-label", run.check + ", " + run.id);
      button.setAttribute("aria-controls", "run-detail");
      check.appendChild(button);
      pill.className = "status-pill " + run.status.toLowerCase();
      pill.textContent = run.status;
      status.appendChild(pill);
      owner.className = "owner";
      owner.textContent = run.owner;

      button.addEventListener("click", function () {
        state.selected = run;
        renderSelection();
        announcement.textContent = run.id + " selected. " + run.status + ". Owner " + run.owner + ".";
        if (stackedLayout.matches) detailCheck.focus();
      });
    });
  }

  function renderSelection() {
    const run = state.selected;
    rows.querySelectorAll(".run-button").forEach(function (button) {
      const selected = Boolean(run && button.dataset.run === run.id);
      button.closest("tr").classList.toggle("is-selected", selected);
      if (selected) {
        button.setAttribute("aria-current", "true");
      } else {
        button.removeAttribute("aria-current");
      }
    });

    detail.hidden = !run;
    placeholder.hidden = Boolean(run);
    if (!run) {
      const prompts = {
        ready: "Select a visible run to inspect its evidence.",
        empty: "Run details appear when checks are added."
      };
      placeholder.textContent = prompts[state.source] || "Run details appear when the queue is available.";
      return;
    }

    get("detail-id").textContent = run.id;
    detailCheck.textContent = run.check;
    const status = get("detail-status");
    status.className = "status-pill " + run.status.toLowerCase();
    status.textContent = run.status;
    get("detail-owner").textContent = run.owner;
    get("detail-evidence").textContent = run.evidence;
  }

  function renderQueue() {
    const ready = state.source === "ready";
    const sourceRuns = ready ? runs : [];
    const visibleRuns = getVisibleRuns(sourceRuns);
    const selectionCleared = Boolean(state.selected && !visibleRuns.includes(state.selected));
    if (selectionCleared) state.selected = null;

    updateOverview(sourceRuns);
    renderRows(visibleRuns);
    renderSelection();

    search.disabled = !ready;
    statusFilter.disabled = !ready;
    table.hidden = visibleRuns.length === 0;
    const message = ready ? messages.noMatches : messages[state.source];
    messagePanel.hidden = !table.hidden;
    get("message-icon").textContent = message.icon;
    get("message-title").textContent = message.title;
    get("message-description").textContent = message.description;
    messageAction.hidden = !message.action;
    messageAction.textContent = message.action || "";

    const countText = visibleRuns.length + " of " + sourceRuns.length + " shown";
    resultsCount.textContent = ready || state.source === "empty" ? countText : "";
    const summary = ready && visibleRuns.length ? countText + "." : message.title + ". " + message.description;
    announcement.textContent = summary + (selectionCleared ? " Selection cleared." : "");
  }

  function applyHash() {
    const source = window.location.hash.slice(1);
    state.source = ["loading", "empty", "error"].includes(source) ? source : "ready";
    search.value = "";
    statusFilter.value = "";
    state.selected = state.source === "ready" ? runs[0] : null;
    renderQueue();
  }

  messageAction.addEventListener("click", function () {
    if (state.source === "error") {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
      applyHash();
      rows.querySelector('[aria-current="true"]').focus();
    } else {
      search.value = "";
      statusFilter.value = "";
      renderQueue();
      search.focus();
    }
  });

  get("back-to-runs").addEventListener("click", function () {
    rows.querySelector('[aria-current="true"]').focus();
  });
  search.addEventListener("input", renderQueue);
  statusFilter.addEventListener("change", renderQueue);
  window.addEventListener("hashchange", applyHash);
  applyHash();
}());
