---
name: e2-react-queue
description: Use for React state and rendering decisions in a small fetched queue with search, filters, and selection.
license: MIT
---

## Inputs

The component's fetched data, editable inputs, selection key, and expected load states.

## Review

1. Identify which values come from the server and which capture a user choice.
2. Compute matching rows, totals, and visible selection from those inputs while rendering. Test that a filter change updates them together.
3. Exercise an identity change during a pending request and verify the old response cannot populate the new queue.
4. Report the state you store, what you calculate from it, and which transitions you checked.

## Example

E2 stores fetched runs, search, status, and the selected run ID. It calculates totals and matching rows in `web/src/queue.ts` and derives the visible selection in `web/src/main.tsx`. This checklist is independently authored. Its React state decision draws on Vercel's attributed reference in the E2 guidance notes.
