# Phase F qualification

The exact Phase E candidate is `88d8465307160e6f1e2e9bdaa0608fc43a56a3db`
(AEK 1.1.0) on `aek-v2/integration-c1`. The branch was clean at intake.
Artifacts came from a Git archive of that commit. The Phase F harness and
report are local review changes and were excluded from those artifacts.

## Independent rerun on the development laptop

The results below supplement the retained restricted-sandbox run. The
candidate application and CLI source at the tested Phase E checkpoint were
unchanged during closeout; only the demo smoke harness and qualification
materials changed.

| Check | Result |
| --- | --- |
| Full suite, Ubuntu/WSL CPython 3.12.3 | 358 passed, 6 skipped, no failures. Pytest used a disposable directory outside the Git checkout. |
| Level 2 evaluation, Ubuntu/WSL | 9 verified; public synthetic cases. |
| Declared build backend | Direct wheel build from the candidate sdist succeeded with uv-build 0.12.6. Its hash differs from the wheel produced by the initial offline uv 0.13.6 build. |
| Native Windows CPython 3.11.9 | Exact same initial candidate wheel installed offline and reported 1.1.0; current/previous fixture smoke and 8 write-free upgrade previews passed. Interruption/recovery and rollback restored two managed files and preserved two private fixture records. |
| Live demo smoke, Windows and Ubuntu/WSL | Passed after changing only the smoke harness to capture server logs without pipe backpressure. The earlier Windows capacity-loop timeout reproduced before the correction. |
| Browser, Chromium 159 on WSL | Verified keyboard submission, reload persistence, validation and draft retention, offline recovery, and no horizontal overflow at 320 CSS px. Not a screen-reader or 200% zoom qualification. |

No live native reviewer correlation, real downstream upgrades, optional plugin
activation or release approval was exercised. The cross-platform fixture results
are not a full native Windows test-matrix result.

## Capability matrix (original restricted-sandbox run)

| Capability | Disposition | Evidence and limit |
| --- | --- | --- |
| WSL build and clean offline install | Tested | CPython 3.12.3, Git 2.43.0 and uv 0.13.6. Built wheel and sdist. Unpacked the sdist, built a byte-identical wheel, and installed both wheels in separate empty venvs with `--offline --no-index`. Both launchers reported 1.1.0. The installed package has zero base dependencies. |
| Declared build backend | Unverified | uv 0.13.6 used its built-in backend and warned that its version was outside `uv-build>=0.12.6,<0.13`. Direct isolated wheel build from the archive with an empty cache could not resolve that backend offline. Repeat with an approved uv 0.12.x toolchain and a staged compatible backend wheel. |
| Profile installation and isolation | Tested | Four fresh projects per lane under source and installed Python. Each write-free init preview, install and validation passed. The full-stack profile appeared only with explicit selection. |
| Research, verification and kernels | Fixture-only | Local chronology source and review passed in both lanes. Both ran the six legacy eval scenarios, including simulated CUDA, theoretical NMR and failed verification. Physical hardware, GPU results and real scientific conclusions remain outside this evidence. |
| Codebase learning | Fixture-only | Source and installed commands read a tracked synthetic Python file through `intelligence understand` with a line reference and unchanged private record rows. Three source-learning tests also exercise evidence and read-only behavior. |
| Optional-tool conflict and fallback | Fixture-only | The 25 intelligence tests exercised native Git fallback, Graphify failure paths, Serena config conflicts and preflight failure, and unavailable Notion reads. Workflow tests exercised OpenSpec authorization drift and rejection of an incompatible version using a command fixture. In this sandbox Git was usable and Graphify, Serena, OpenSpec and native Linux Node were absent from PATH. The Windows npm wrapper was visible. Historical upstream versions in the compatibility guide retain their original scopes. |
| Migration, interruption, rollback and private state | Fixture-only | Installed 1.0.1 initialized the project. The 1.1.0 preview proposed zero changes. The harness then seeded two missing managed files, rejected a wrong digest, exited 75 after one real publication, checked the pending journal, replayed the same approval, and restored the missing-file state with a separately previewed rollback. Project TOML and two non-framework record rows survived byte-for-byte. |
| Synthetic portfolio | Fixture-only | Four independent managed upgrade previews per lane, eight total, all with empty changes and adoptions. No portfolio upgrade was applied. A separate combined registration preview was refused because the sandbox's ancestor `/tmp/.git` marker makes the disposable management home ineligible. |
| Full-stack HTTP, persistence and markup | Tested | This sandbox passed the stream smoke. It checks API, restart persistence, limits, markup and logs. HTML/CSS/JS totaled 4,392 bytes, and handler p95 was 0.34 ms over 20 sequential one-record reads. The Dot independently passed real WSL loopback and opt-in profile checks according to the Phase E handoff. This sandbox's live run failed at IPv4 socket creation with EPERM before bind. |
| Browser journey and assistive technology | Unverified | Stream markup assertions cover landmarks, labels, viewport and live-region roles. No native Linux browser executable was found on PATH. Windows browsers are present, but the Windows interop probe failed in WSL before PowerShell could run. The local socket restriction also prevented a usable demo URL. Rendering, keyboard, zoom, offline recovery and screen-reader behavior still need direct evidence. |
| Clean native Windows comparison | Unverified | `powershell.exe -NoProfile -NonInteractive -Command '$PSVersionTable.PSVersion'` returned `UtilBindVsockAnyPort:307: socket failed 1`. Windows wheels, native paths, separate management state and browser behavior require the Dot or another eligible native shell. |
| Live host Phase C lifecycle | Unverified | An eligible host still needs to correlate task, assignment, exact packet, independent session, returned review and parent reconciliation against a matched baseline. |
| Optional add-ons | Outside scope | Activation requires separate review of versions, licenses, dependencies, credentials and host behavior. |
| Release authorization | Outside scope | The report supplies local evidence for a separate operator decision. |

## Build identities

| Artifact | SHA-256 |
| --- | --- |
| Candidate wheel, also reproduced from the unpacked sdist | `160555988545eb65977c44af4b59ea11ceafe617cee25d755133f36ba99d4bf5` |
| Candidate sdist | `1348cd8912e0202c81be94e3dad653d62dba0d365ab994d425583d8a9435bc16` |
| Migration wheel from local v1.0.1 commit `4aab7294c76aa5ed297443473e2f481d056821bd` | `15c497c232586a412c1139d18f19e7558e45b8cfc358850f9df92566c7798aa0` |

The initial run retained its synthetic inputs, build outputs, test logs and
handoff list in its disposable evidence directory.

## Suite results

Executed `python3 -m pytest -ra` from both archives using their own
`PYTHONPATH=ARCHIVE/src` plus the provisioned cached pytest 9.2.0,
Hypothesis 6.170.17 and their dependencies. Both full runs inherited the
provisioned `AEK_TEST_CLI` override for the manual reviewer packet test.
That one test was subsequently rerun from each archive with the override unset
and passed both times.

| Archive | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Phase E candidate | 336 | 22 | 6 |
| Phase D parent `4a06f0deb3518d865166b4eb56710340ef160c81` | 335 | 22 | 6 |

The failed test IDs and skip messages match exactly. The failures comprise 11
central-management tests, 10 comprehensive-evaluation tests and one
installation registry test. The management and trial setup guards reject the
sandbox-created `/tmp/.git` ancestor. The six skips comprise one pinned Graphify
test, one Serena and Python LSP test, and four opt-in Ubuntu user-systemd probes.
See `pytest.log` and `baseline-pytest.log` for complete failure output.

- `ruff check` with provisioned Ruff 0.17.6 passed on the clean archive and the local harness.
- `PYTHONPATH=src python3 -m aek eval run` passed all six scenarios on the candidate.
- `PYTHONPATH=src python3 -m aek eval run --suite all --level 2` reported nine
  setup failures on each archive with the same message, “Choose a temporary
  directory outside active project checkouts.”
- `python3 examples/team-board/smoke.py --streams` passed. The same command
  without `--streams` hit the socket barrier.

The offline build used `uv --no-cache build --offline --no-config --out-dir DIST SOURCE`.
The clean install used `uv --no-cache pip install --offline --no-index --no-config --python VENV_PYTHON WHEEL`.

## Reproduce on an eligible host

Use an empty native directory outside all Git worktrees for archives, build
outputs, temporary projects and AEK home. Use a separate directory per OS. Verify
the candidate commit and archive it from this branch. On Windows, run the
following from a native PowerShell session using a provisioned Python 3.12, uv
and Git. Set `$work` to the empty native directory.

```powershell
$head = '88d8465307160e6f1e2e9bdaa0608fc43a56a3db'
git archive --format=tar -o "$work/candidate.tar" $head
git archive --format=tar -o "$work/previous.tar" 4aab7294c76aa5ed297443473e2f481d056821bd
New-Item -ItemType Directory "$work/candidate", "$work/previous", "$work/portfolio"
tar -xf "$work/candidate.tar" -C "$work/candidate"
tar -xf "$work/previous.tar" -C "$work/previous"
$env:AEK_HOME = "$work/management"
$env:TEMP = $work
$env:TMP = $work
$env:UV_CACHE_DIR = "$work/approved-cache"
$env:UV_PYTHON_DOWNLOADS = 'never'
uv build --offline --out-dir "$work/dist" "$work/candidate"
uv build --offline --wheel --out-dir "$work/previous-dist" "$work/previous"
uv venv --offline --python 3.12 "$work/current-env"
uv venv --offline --python 3.12 "$work/previous-env"
$current = "$work/current-env/Scripts/python.exe"
$previous = "$work/previous-env/Scripts/python.exe"
$wheel = (Get-ChildItem "$work/dist/*.whl").FullName
$oldWheel = (Get-ChildItem "$work/previous-dist/*.whl").FullName
$sdist = (Get-ChildItem "$work/dist/*.tar.gz").FullName
Get-FileHash $wheel, $oldWheel, $sdist -Algorithm SHA256
uv pip install --offline --no-index --python $current $wheel
uv pip install --offline --no-index --python $previous $oldWheel
& "$work/current-env/Scripts/aek.exe" --version
& $current examples/phase_f_qualification.py "$work/candidate" $current $previous --work-parent $work
git -C "$work/portfolio" init
& $current -m aek --root "$work/portfolio" init --profile full-stack --register --no-notion-mcp --dry-run
Push-Location "$work/candidate"
uv run --offline --locked --extra dev ruff check
uv run --offline --locked --extra dev pytest -ra
uv run --offline --locked --extra dev aek eval run
uv run --offline --locked --extra dev aek eval run --suite all --level 2
& $current examples/team-board/smoke.py
Pop-Location
```

Use the reviewed harness from the Phase F worktree, as shown before entering
the archived directory. On WSL use the same archive/build/test sequence with
`bin/python` and `bin/aek`, native WSL paths, and `TMPDIR` pointing outside
Git worktrees. Stage only approved locked runtimes and dependencies before
going offline. Check the declared backend with
`uv build --offline --wheel --out-dir PATH_TO_OUTPUT PATH_TO_SDIST`. Use a
temporary backend cache or an approved local wheelhouse as needed. Record
hashes and any differences alongside the output from each OS.

On both hosts run `python examples/team-board/app.py --data-dir BOARD_DATA --port 0`
from the archive with an empty disposable `BOARD_DATA`. Open the printed
loopback URL in a provisioned browser with a fresh local profile. Follow the
[documented journey](../../examples/team-board/README.md#run-the-journey)
and capture reload and restart persistence, validation and draft retention,
keyboard-only focus and submission, 320 CSS px and 200% zoom, and offline
recovery. Record browser and platform versions. Check status and error
announcements with an available screen reader and name the screen reader
separately from the browser.
