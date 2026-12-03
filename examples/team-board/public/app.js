"use strict";

const form = document.querySelector("#request-form");
const title = document.querySelector("#title");
const save = document.querySelector("#save");
const reload = document.querySelector("#reload");
const status = document.querySelector("#status");
const error = document.querySelector("#error");
const boardState = document.querySelector("#board-state");
const list = document.querySelector("#requests");

async function request(options) {
  const response = await fetch("/api/requests", options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request could not be completed.");
  return data;
}

function setBusy(busy) {
  save.disabled = busy;
  reload.disabled = busy;
}

async function loadBoard() {
  setBusy(true);
  boardState.textContent = "Loading requests…";
  try {
    const requests = await request();
    list.replaceChildren();
    for (const item of requests) {
      const row = document.createElement("li");
      row.textContent = item.title;
      list.append(row);
    }
    boardState.textContent = requests.length ? "" : "No requests yet.";
  } catch {
    boardState.textContent = "Could not refresh the list. Choose Reload requests to retry.";
  } finally {
    setBusy(false);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const draft = title.value;
  setBusy(true);
  error.textContent = "";
  status.textContent = "Saving request…";
  try {
    await request({
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({title: draft}),
    });
  } catch (failure) {
    status.textContent = "";
    error.textContent = `${failure.message} Reload requests to check the board before retrying.`;
    setBusy(false);
    return;
  }
  if (title.value === draft) title.value = "";
  title.focus();
  status.textContent = "Request saved.";
  await loadBoard();
});

reload.addEventListener("click", loadBoard);
loadBoard();
