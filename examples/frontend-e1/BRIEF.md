# Engineering Verification Queue

Build a compact dashboard for an engineer scanning verification work, narrowing the queue, and reading the evidence for one run. Deliver `index.html`, `style.css`, and `app.js` in the assigned output directory. Open directly from disk. Use plain HTML, CSS and JS, local system fonts, no dependencies, and no network. Use these eight synthetic records. Treat the order below as the default order.

| ID | Check | Status | Owner | Evidence |
| --- | --- | --- | --- | --- |
| V-081 | Firmware boot smoke | Pass | Lin | Cold boot completed in 1.8 s. |
| V-082 | Sensor calibration | Fail | Reyes | Channel 4 exceeded tolerance by 0.3°. |
| V-083 | Export schema | Running | Shah | 14 of 20 fixtures completed. |
| V-084 | Thermal soak | Queued | Kim | Waiting for chamber availability. |
| V-085 | Interrupted checkpoint recovery with a partially written manifest | Fail | Rowan | Retry left a temporary manifest behind. |
| V-086 | Build reproducibility | Pass | Shah | Two build digests match. |
| V-087 | Alert acknowledgement | Queued | Lin | Browser fixture ready. |
| V-088 | Timestamp ordering | Pass | Reyes | No out-of-order events in the fixture. |

Show full-queue counts by status. Combine a status filter with case-insensitive substring search across ID, check and owner. Start with V-081 selected. Show its full check, status, owner and evidence in a detail area. When filtering hides the selection, clear it and let the user select a visible record.

Provide reproducible states via URL hash. `#loading` shows a stable loading state, `#empty` simulates an empty data source, and `#error` shows an actionable error with a Retry control that restores the default queue. A search with no matches has a clear reset path. Use semantic controls, visible keyboard focus, status text and appropriate announcements for dynamic state changes. The queue, controls and detail must be usable at 320 and 1440 CSS px.

Include a short `EVIDENCE.md` with checks run, outcomes, screenshots where available, and unverified checks. Keep the design and implementation decisions within the assigned session and directory.
