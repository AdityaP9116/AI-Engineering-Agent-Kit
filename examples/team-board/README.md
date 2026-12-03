# Team request board

A presenter creates a fictional team request, sees it in the saved list, and
reloads the page to confirm it persisted. The board starts empty. It uses Python
3.11+, SQLite and same-origin HTML, CSS and JavaScript. It runs independently of AEK.

## Run the journey

From the repository root:

```sh
board_data=$(mktemp -d)
python3 examples/team-board/app.py --data-dir "$board_data" --port 0
```

1. Open the printed `http://127.0.0.1:PORT/` URL. Check the empty state.
2. Tab to **Request title**, enter `Reserve the demo room` and activate **Add request**.
   Check the save announcement and the new list item.
3. Reload the page. Stop with Ctrl+C, start with the same command and data
   directory, then open the new printed URL. The request should still appear.
4. Enter only spaces to exercise the server validation alert. Check that the
   draft stays in the field and that a corrected request can be saved.
5. At 320 CSS pixels and at 200% zoom, check for horizontal overflow, visible
   focus, reachable controls and readable titles. Check the status and alert
   with a screen reader. In browser offline mode, try saving, restore
   connectivity, and use **Reload requests** before deciding whether to retry.

## API, data and trust

- `GET /api/requests` returns newest-first JSON with integer `id` and string `title`.
- `POST /api/requests` accepts JSON containing only `title` within a 1024-byte
  body. The server trims it and requires 1–80 printable characters.
  A successful request returns 201 with the stored record. Validation returns
  400, unsupported content returns 415, full storage returns 409, and
  temporarily unavailable storage returns 503. Errors carry an `error` string.
- SQLite stores at most 100 entries in `team-board.sqlite3` inside the chosen
  disposable directory. Use a fresh directory for a fresh board.
- The process binds IPv4 loopback and expects its exact local Host and, when
  supplied, the same Origin. There are no accounts or credentials. Anyone with
  local access to the port can read and write, and filesystem access governs the
  database file. Use synthetic titles, keep the port unforwarded, and keep the
  database outside project data. There are no outbound application requests.
- Logs contain a fixed route label, response status and elapsed milliseconds.
  They omit request bodies and arbitrary URL text. If a save outcome is
  ambiguous, reload before retrying. Each accepted POST creates an entry.

## Verification and delivery checklist

| Check | Runnable evidence or delivery prerequisite |
| --- | --- |
| API, persistence and logging | `python3 examples/team-board/smoke.py` runs the real server twice on assigned loopback ports, verifies assets, validation, capacity, restart persistence, and checks logs for status/timing and absence of the title. |
| Restricted local host | `python3 examples/team-board/smoke.py --streams` invokes the same app initialization, HTTP parser and SQLite code over in-memory streams. |
| Size and latency | Both modes check total uncompressed HTML/CSS/JS under 12 KiB and nearest-rank p95 under 250 ms for 20 sequential one-record reads. The live mode measures loopback request time. The stream mode measures handler time on the same machine. |
| Browser and accessibility | Run the journey above on a provisioned browser. Record browser, viewport, keyboard, screen reader and failure-state results. The automated markup assertions cover landmarks, labels, viewport and live-region roles. |
| CI | Add the existing AEK suite and live demo smoke as checks on an approved runner with loopback. Add browser evidence before making UI compatibility claims. |
| Deployment | For a separately approved real application, require HTTPS, authenticated identities, server-side object authorization, retention policy, controlled migrations, backups, and monitoring. Stage with synthetic fixtures and verify the same journey before promotion. |
| Rollback | Record the prior artifact and schema. Rehearse restoring a consistent database backup in a disposable environment, verify the previous version against it, then rerun the smoke and journey before resuming writes. |

CI, deployment and rollback rows are recommendations for future qualification.
