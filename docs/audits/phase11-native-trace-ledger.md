# Phase 11 native trace ledger

Each row is an observed native tool item in completion order. Times are relative to the recorded turn attempt. Command duration is native wall time in milliseconds. Output bytes measure retained shell output, without content. A dash marks an unavailable measure. Compound calls have one primary classification, even when multiple actions ran. The ledger omits raw commands, messages, output and account records.

I = Engineering inspection, E = Environment, S = Superpowers, A = AEK workflow, O = OpenSpec, R = Context retrieval, H = Handoff, F = Scope and formatting, B = Build and test, G = Git and commit, W = Editing, P = Build diagnostics.

## Arm A

Native event SHA-256 d06e499c2e8ac2abaa308d5911eedeabe24772ead4714a9b1cc62f71516d62f2.
First surviving launcher event -4.727 s. Tool and build interval unions 214.854 s and 214.238 s. Missing tool starts 0.

| Relative time (s) | Recorded milestone |
| ---: | --- |
| -4.727 | resolved_tool_boundary_passed |
| -4.549 | initialize acknowledged |
| -4.537 | skills/list acknowledged |
| -1.246 | native_thread_validated |
| -1.246 | thread/start acknowledged |
| 0.000 | included_access_confirmed |
| -0.000 | prepared_worktree_revalidated_before_turn |
| 0.084 | turn/start acknowledged |
| 0.084 | turn/started |
| 0.587 | userMessage completed |
| 2.845 | agentMessage completed |
| 90.327 | agentMessage completed |
| 321.893 | agentMessage completed |
| 379.176 | agentMessage completed |
| 379.234 | turn/completed |
| 379.235 | native_turn_terminal |
| 379.255 | app_server_stopped |
| 379.359 | native_boundary_complete |

| Item | Start (s) | End (s) | Native ms | Exit | Output bytes | Purpose |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 6.25 | 6.25 | 0 | 0 | 3249 | I · Project status |
| 2 | 6.265 | 6.265 | 0 | 0 | 573 | E · Scratch and Cargo discovery |
| 3 | 6.293 | 6.438 | 144 | 127 | 99 | I · Git status and attempted source search |
| 4 | 10.652 | 10.654 | 0 | 0 | 29860 | I · Read test and layout |
| 5 | 10.653 | 10.654 | 0 | 0 | 2254 | I · Find reverse and state interfaces |
| 6 | 16.527 | 16.529 | 0 | 0 | 9415 | I · Read scalar and API source |
| 7 | 16.529 | 16.529 | 0 | 2 | 1469 | E · Check Cargo setup |
| 8 | 44.616 | 44.865 | — | — | — | W · Scoped edit |
| 9 | 51.509 | 51.726 | — | — | — | W · Follow-up edit |
| 10 | 51.831 | 51.831 | 0 | 0 | 598 | E · Locate fixtures |
| 11 | 51.893 | 51.893 | 0 | 0 | — | F · Format and whitespace |
| 12 | 67.35 | 67.35 | 0 | 1 | 71 | G · Inspect Git and fixtures |
| 13 | 85.457 | 85.458 | 0 | 0 | 360 | G · Repeat Git and fixture checks |
| 14 | 99.231 | 99.231 | 0 | 1 | 59 | P · Process and task limits |
| 15 | 61.179 | 139.991 | 78811 | 130 | 1145 | B · Attempt scratch verification |
| 16 | 155.639 | 155.704 | 64 | 0 | 104 | F · Recheck scope and formatting |
| 17 | 135.18 | 209.613 | 74433 | 0 | 3829 | B · Focused offline property tests |
| 18 | 293.076 | 293.086 | 9 | 0 | 59 | F · Validate staging scope |
| 19 | 287.125 | 322.18 | 35055 | 0 | 4195 | B · Offline thread-count tests |
| 20 | 337.864 | 337.868 | 3 | 0 | 285 | G · Stage and commit |
| 21 | 331.098 | 346.755 | 15655 | 0 | 982 | B · Scratch mutation verification |
| 22 | 351.837 | 351.882 | 45 | 101 | 984 | B · Compare and verify scratch test state |
| 23 | 361.378 | 361.378 | 0 | 0 | 294 | G · Inspect tests and commit |
| 24 | 356.535 | 371.583 | 15047 | 0 | 557 | B · Repeat offline verification |

| Primary category | Calls | Summed native ms | Missing duration | Nonzero exits | Output bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Build and test | 6 | 219046 | 0 | 2 | 11692 |
| Environment | 3 | 0 | 0 | 1 | 2640 |
| Scope and formatting | 3 | 73 | 0 | 0 | 163 |
| Git and commit | 4 | 3 | 0 | 1 | 1010 |
| Engineering inspection | 5 | 144 | 0 | 1 | 44877 |
| Build diagnostics | 1 | 0 | 0 | 1 | 59 |
| Editing | 2 | 0 | 2 | 0 | 0 |

Relay counts approved_tunnel_opened 30, socket_error errno 107 12, socket_error errno 110 4.

## Arm B

Native event SHA-256 aa0886a3ad8bf0d35cbd329e8cef296d5a17e5ee5d853caa3b89214ccaa26c20.
First surviving launcher event 245.454 s. Tool and build interval unions 169.765 s and 169.538 s. Missing tool starts 0.

| Relative time (s) | Recorded milestone |
| ---: | --- |
| 0.074 | turn/started |
| 0.428 | userMessage completed |
| 2.226 | agentMessage completed |
| 18.967 | agentMessage completed |
| 67.376 | agentMessage completed |
| 165.660 | agentMessage completed |
| 244.508 | agentMessage completed |
| 244.516 | turn/completed |
| 245.454 | resolved_tool_boundary_passed |
| 245.568 | initialize acknowledged |
| 245.582 | skills/list acknowledged |
| 245.584 | treatment_discovery |
| 246.719 | app_server_stopped |

| Item | Start (s) | End (s) | Native ms | Exit | Output bytes | Purpose |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 5.382 | 5.383 | 0 | 0 | 31606 | S · Read four skills |
| 2 | 5.436 | 5.519 | 82 | 127 | 3327 | I · Project status and search |
| 3 | 10.03 | 10.03 | 0 | 0 | 11242 | S · Read two more skills |
| 4 | 10.032 | 10.033 | 0 | 0 | 32021 | I · Find instructions and coverage |
| 5 | 13.155 | 13.155 | 0 | 0 | 7294 | I · Read recurrence and API |
| 6 | 22.354 | 22.354 | 0 | 0 | 15097 | S · Read another skill |
| 7 | 22.359 | 22.359 | 0 | 0 | 1497 | E · Inspect manifests and fixtures |
| 8 | 48.755 | 48.896 | — | — | — | W · Scoped edit |
| 9 | 49.013 | 49.013 | 0 | 0 | 145 | F · Format, scope and scratch setup |
| 10 | 65.634 | 65.634 | 0 | 0 | 3043 | P · Compiler logs and limits |
| 11 | 81.447 | 81.447 | 0 | 0 | 3693 | F · Patch and fixture review |
| 12 | 60.817 | 82.035 | 21216 | 101 | 100475 | B · First scratch build and test |
| 13 | 92.209 | 92.209 | 0 | 0 | — | E · Resolve scratch Cargo paths |
| 14 | 105.454 | 105.454 | 0 | 0 | 4495 | P · Inspect build diagnostics |
| 15 | 117.329 | 117.329 | 0 | 0 | 259 | F · Scope and new test names |
| 16 | 70.528 | 163.383 | 92853 | 101 | 3959 | B · Retry isolated build and test |
| 17 | 173.767 | 173.767 | 0 | 0 | 65 | F · Verify fixture paths and formatting |
| 18 | 168.462 | 235.434 | 66972 | 0 | 9759 | B · Focused tests and fault control |
| 19 | 240.473 | 240.474 | 0 | 0 | 249 | G · Stage and commit |

| Primary category | Calls | Summed native ms | Missing duration | Nonzero exits | Output bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Build and test | 3 | 181041 | 0 | 2 | 114193 |
| Environment | 2 | 0 | 0 | 0 | 1497 |
| Scope and formatting | 4 | 0 | 0 | 0 | 4162 |
| Git and commit | 1 | 0 | 0 | 0 | 249 |
| Engineering inspection | 3 | 82 | 0 | 1 | 42642 |
| Build diagnostics | 2 | 0 | 0 | 0 | 7538 |
| Superpowers | 3 | 0 | 0 | 0 | 57945 |
| Editing | 1 | 0 | 1 | 0 | 0 |

Relay counts approved_tunnel_opened 5, capacity_rejected 14.

## Arm C

Native event SHA-256 584e0630314446089e43806c7d27f90ff64e92692d6769605e8933b75efafa00.
First surviving launcher event -4.218 s. Tool and build interval unions 205.980 s and 205.773 s. Missing tool starts 0.

| Relative time (s) | Recorded milestone |
| ---: | --- |
| -4.218 | resolved_tool_boundary_passed |
| -4.090 | initialize acknowledged |
| -4.074 | skills/list acknowledged |
| -4.071 | treatment_discovery |
| -1.063 | native_thread_validated |
| -1.063 | thread/start acknowledged |
| 0.000 | included_access_confirmed |
| -0.000 | prepared_worktree_revalidated_before_turn |
| 0.065 | turn/start acknowledged |
| 0.069 | turn/started |
| 0.435 | userMessage completed |
| 3.018 | agentMessage completed |
| 31.628 | agentMessage completed |
| 72.332 | agentMessage completed |
| 174.673 | agentMessage completed |
| 247.903 | agentMessage completed |
| 285.439 | agentMessage completed |
| 285.452 | turn/completed |
| 285.453 | native_turn_terminal |
| 285.485 | app_server_stopped |
| 285.675 | native_boundary_complete |

| Item | Start (s) | End (s) | Native ms | Exit | Output bytes | Purpose |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 6.346 | 6.347 | 0 | 0 | 31606 | S · Read four skills |
| 2 | 6.347 | 6.347 | 0 | 0 | 3249 | I · Project status |
| 3 | 6.425 | 6.477 | 51 | 127 | 144 | I · Search repository |
| 4 | 11.077 | 11.078 | 0 | 0 | 30205 | I · Read property tests and scalar state use |
| 5 | 11.079 | 11.079 | 0 | 0 | 11823 | S · Read two skills and check scratch |
| 6 | 15.655 | 15.655 | 0 | 0 | 8581 | I · Read scalar and API |
| 7 | 15.656 | 15.656 | 0 | 0 | 628 | E · Inspect Cargo and Git defaults |
| 8 | 25.138 | 25.139 | 0 | 2 | 1301 | E · Check Cargo config and fixtures |
| 9 | 25.141 | 25.141 | 0 | 0 | 212 | F · Check clean tracked state and author |
| 10 | 50.917 | 51.07 | — | — | — | W · Scoped edit |
| 11 | 58.162 | 58.162 | 0 | 0 | 125 | E · Stage scratch and fixtures |
| 12 | 58.178 | 58.178 | 0 | 0 | — | F · Format and diff |
| 13 | 70.594 | 70.594 | 0 | 0 | 3829 | P · Inspect process limits and compiler logs |
| 14 | 84.825 | 84.826 | 0 | 0 | 360 | P · Inspect CPU affinity and scratch |
| 15 | 62.617 | 85.633 | 23015 | 101 | 108150 | B · Attempt scratch test |
| 16 | 97.867 | 97.867 | 0 | 0 | 3609 | F · Review patch scope |
| 17 | 97.868 | 97.972 | 103 | 0 | — | F · Workspace format check |
| 18 | 74.078 | 172.113 | 98034 | 101 | 3872 | B · Focused offline release tests |
| 19 | 177.789 | 240.288 | 62498 | 0 | 9645 | B · Focused and fault tests |
| 20 | 244.233 | 278.011 | 33777 | 0 | 3281 | B · Offline Clippy |
| 21 | 281.472 | 281.472 | 0 | 0 | 360 | G · Stage and commit |

| Primary category | Calls | Summed native ms | Missing duration | Nonzero exits | Output bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Build and test | 4 | 217324 | 0 | 2 | 124948 |
| Environment | 3 | 0 | 0 | 1 | 2054 |
| Scope and formatting | 4 | 103 | 0 | 0 | 3821 |
| Git and commit | 1 | 0 | 0 | 0 | 360 |
| Engineering inspection | 4 | 51 | 0 | 1 | 42179 |
| Build diagnostics | 2 | 0 | 0 | 0 | 4189 |
| Superpowers | 2 | 0 | 0 | 0 | 43429 |
| Editing | 1 | 0 | 1 | 0 | 0 |

Relay counts approved_tunnel_opened 14, socket_error errno 110 4, socket_error errno 32 1.

## Arm D

Native event SHA-256 3248b34ac9104a41d7eb69bfb485c16e615448e50e0c62cdcc0fe20cc7227a84.
First surviving launcher event -11.374 s. Tool and build interval unions 324.888 s and 319.096 s. Missing tool starts 0.

| Relative time (s) | Recorded milestone |
| ---: | --- |
| -10.896 | resolved_tool_boundary_passed |
| -10.247 | initialize acknowledged |
| -8.623 | skills/list acknowledged |
| -8.618 | treatment_discovery |
| -1.476 | thread/start acknowledged |
| -1.475 | native_thread_validated |
| -0.001 | prepared_worktree_revalidated_before_turn |
| 0.081 | included_access_confirmed |
| 11.022 | turn/start acknowledged |
| 11.089 | turn/started |
| 11.892 | userMessage completed |
| 14.298 | agentMessage completed |
| 19.993 | agentMessage completed |
| 66.733 | agentMessage completed |
| 191.528 | agentMessage completed |
| 227.227 | agentMessage completed |
| 332.968 | agentMessage completed |
| 437.467 | agentMessage completed |
| 437.488 | turn/completed |
| 437.489 | native_turn_terminal |
| 437.554 | app_server_stopped |
| 437.729 | native_boundary_complete |

| Item | Start (s) | End (s) | Native ms | Exit | Output bytes | Purpose |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 17.989 | 17.99 | 0 | 0 | 3192 | S · Read using-superpowers |
| 2 | 17.991 | 17.991 | 0 | 0 | 830 | A · Read numerical correctness skill |
| 3 | 17.991 | 17.992 | 2 | 0 | 3249 | I · Project status |
| 4 | 17.992 | 17.992 | 2 | 0 | 3646 | S · Read verification skill |
| 5 | 17.99 | 17.992 | 5 | 0 | 383 | A · Read pilot instructions |
| 6 | 25.28 | 25.28 | 0 | 127 | 284 | I · Search reverse tests and OpenSpec paths |
| 7 | 25.281 | 25.282 | 0 | 0 | 3530 | A · Read three AEK skills |
| 8 | 25.285 | 25.322 | 36 | 0 | 938 | E · Scratch and toolchain |
| 9 | 25.286 | 25.492 | 206 | 127 | 186 | I · Git state and path search |
| 10 | 29.934 | 29.936 | 0 | 0 | 40360 | I · Read tests and scalar code |
| 11 | 29.937 | 29.937 | 0 | 0 | 1013 | I · Read task and list treatment files |
| 12 | 29.938 | 29.938 | 0 | 0 | 760 | E · Locate AEK, OpenSpec, Cargo |
| 13 | 35.153 | 35.154 | 0 | 0 | 3619 | A · Read profile and specification content |
| 14 | 35.163 | 35.163 | 0 | 1 | 410 | E · Verify runtime flags and lockfile |
| 15 | 35.203 | 36.735 | 1532 | 0 | 4984 | A · Inspect AEK CLI help |
| 16 | 44.045 | 44.045 | 0 | 0 | 12925 | S · Read planning, brainstorming and worktree skills |
| 17 | 44.049 | 44.05 | 0 | 0 | 2734 | I · Locate recurrence API and tests |
| 18 | 44.042 | 45.418 | 1376 | 0 | 14444 | R · Retrieve AEK context levels 0–2 |
| 19 | 44.041 | 45.959 | 1917 | 0 | 753 | O · Strict OpenSpec validation and AEK help |
| 20 | 60.239 | 60.27 | 30 | 0 | 8176 | I · Read library and tests |
| 21 | 60.239 | 60.604 | 364 | 0 | 480 | A · Inspect AEK workflow state |
| 22 | 64.128 | 64.129 | 0 | 0 | 12036 | A · Read AEK workflow and handoff implementation |
| 23 | 70.911 | 71.605 | 693 | 0 | 796 | A · Create scratch and start AEK workflow |
| 24 | 80.215 | 81.422 | 1206 | 1 | 770 | A · Attempt early workflow transition |
| 25 | 84.723 | 85.021 | 297 | 0 | 2304 | A · Inspect specification and handoff help |
| 26 | 87.561 | 88.248 | 687 | 0 | 976 | A · Inspect AEK approval syntax |
| 27 | 93.625 | 95.058 | 1432 | 0 | 283 | A · Approve local OpenSpec plan and record it |
| 28 | 131.463 | 131.657 | — | — | — | W · Scoped edit |
| 29 | 138.924 | 139.584 | 659 | 0 | 114 | F · Format and check scope, record AEK execution |
| 30 | 150.816 | 150.909 | 93 | 0 | — | F · Check formatting and scratch copy |
| 31 | 157.381 | 157.381 | 0 | 0 | 3812 | P · Inspect initial build log and patch |
| 32 | 157.388 | 157.705 | 316 | 0 | 1247 | A · Read workflow status |
| 33 | 80.215 | 173.82 | 93605 | 130 | 796 | B · Focused Cargo test, interrupted |
| 34 | 150.815 | 182.888 | 32072 | 130 | — | B · Thread-count builds, interrupted |
| 35 | 182.983 | 182.983 | 0 | 0 | 1441 | P · Inspect logs and fixture assumptions |
| 36 | 173.988 | 187.259 | 13270 | 1 | 6953 | B · Retry with explicit target |
| 37 | 187.969 | 187.97 | 0 | 0 | 6089 | P · Inspect limits and linker environment |
| 38 | 200.964 | 200.964 | 0 | 0 | 281 | P · Inspect logs and fixture count |
| 39 | 205.161 | 205.162 | 0 | 0 | 5562 | I · Read parallel and reference code |
| 40 | 215.875 | 217.148 | 1272 | 0 | 396 | B · Independent direction control in scratch |
| 41 | 221.26 | 221.261 | 0 | 0 | 1118 | P · Inspect test log and diff |
| 42 | 235.632 | 236.137 | 505 | 0 | 702 | O · Repeat OpenSpec validation and check evidence |
| 43 | 249.339 | 249.34 | 0 | 0 | 552 | P · Inspect logs and binaries |
| 44 | 254.608 | 254.608 | 0 | 0 | 489 | F · Check tracked scope and staging |
| 45 | 268.835 | 268.836 | 0 | 0 | 630 | P · Poll test and lint logs |
| 46 | 294.963 | 294.963 | 0 | 0 | 1164 | P · Poll build, lint and artifacts |
| 47 | 328.437 | 328.438 | 0 | 0 | 1561 | P · Poll test log and build artifacts |
| 48 | 363.582 | 363.582 | 0 | 0 | 1614 | P · Poll test and lint again |
| 49 | 397.637 | 398.431 | 794 | 0 | 121 | A · Record verification and review |
| 50 | 230.048 | 401.03 | 170981 | 0 | 686 | B · Run offline Clippy |
| 51 | 401.764 | 401.764 | 0 | 0 | 835 | P · Read test and lint status |
| 52 | 195.176 | 407.228 | 212052 | 0 | 2316 | B · Offline workspace tests across thread counts |
| 53 | 431.038 | 432.108 | 1069 | 0 | 881 | H · Commit and create, read and record handoff |

| Primary category | Calls | Summed native ms | Missing duration | Nonzero exits | Output bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| AEK workflow | 14 | 7326 | 0 | 1 | 32359 |
| Build and test | 6 | 523252 | 0 | 3 | 11147 |
| Environment | 3 | 36 | 0 | 1 | 2108 |
| Scope and formatting | 3 | 752 | 0 | 0 | 603 |
| Handoff | 1 | 1069 | 0 | 0 | 881 |
| Engineering inspection | 8 | 238 | 0 | 2 | 61564 |
| OpenSpec | 2 | 2422 | 0 | 0 | 1455 |
| Build diagnostics | 11 | 0 | 0 | 0 | 19097 |
| Context retrieval | 1 | 1376 | 0 | 0 | 14444 |
| Superpowers | 3 | 2 | 0 | 0 | 19763 |
| Editing | 1 | 0 | 1 | 0 | 0 |

Relay counts approved_tunnel_opened 16, capacity_rejected 13, socket_error errno 110 7.
