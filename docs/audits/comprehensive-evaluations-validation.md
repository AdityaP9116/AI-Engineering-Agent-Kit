# Comprehensive evaluation validation

## Baseline

Phase 10 starts at merged Phase 9 commit `c13f6ba3fe1cf6cbf54123c254f716272418006f`. A detached, disposable checkout passed 207 tests with six skips on native Windows and 211 with two skips on Ubuntu/WSL. All six unchanged legacy scenarios passed on both hosts. They exercise simulated workflow, context, model policy, synthetic CUDA/NMR, and a fixture Notion gateway.

AEK remains version 0.4.0 with zero required runtime Python dependencies. The package owns the fixture catalog, execution functions and separate correctness oracles. An explicitly recorded batch uses the existing private Store. One read-only verification checks recorded SHA-256 values, expected inputs, source revisions and the independent oracle. A replay executes again using the reported command and a new ID.

## Fixture inventory and evidence classes

| Level | Cases | Evidence |
|---|---:|---|
| 1 | 4 | Receipt ceiling, delegation capacity, stale upgrade safety, mock Notion approval and idempotence |
| 2 | 5 | Context recall and deduplication, joint host/GPU eligibility, retained memory, canonical skill selection and citation freshness |
| 3 | 10 | Two software patch tasks, three CPU kernel groups, MRI Fourier reconstruction, semiconductor mobility, an RTL FIFO cycle trace, robotics geometry and synthetic NMR decay |
| 4 | 0 executed | Exact manual approval and pending-state tests use fixture model evidence |

Window sums use an exclusive-end prefix reference. Retry policy uses an independently listed trace. Each software starter and expected final commit are derived from exact bytes. The source-execution hardening below binds the checked-out candidate and applied patch to the code the worker executes. Kernel cases use separate integer oracles. MRI uses an analytical complex impulse and undersampling alias. The semiconductor, RTL, robotics and NMR cases use synthetic parameters or independent expected traces. Scientific fixtures check exact excerpts, reject a fabricated excerpt, and invalidate changed source bytes and mismatched citation metadata.

The controlled arms change only the fixture choice. Software starts from the buggy implementation. Kernel and numerical mutations introduce incorrect indexing, masking, strides, transform scale or model logic. Two additional controlled arms present the wrong evidence freshness or receipt acceptance. Tests separately inject missing Git, timeout, missing and changed artifacts, and mismatched native approval. Rejected and failed results stay visible.

## Initial Phase 10 development checks

Hypothesis 6.170.17 is a pinned development-only dependency on Python 3.11 and later. The property tests configure deterministic generation and shrinking, with 20 examples per stateless property and six eight-step journal sequences. They exercise unsafe path components, combined receipt ceilings, interrupted publication, stale approval and rollback preserving user bytes. [Hypothesis release metadata](https://pypi.org/project/hypothesis/6.170.17/) · [Hypothesis stateful testing](https://hypothesis.readthedocs.io/en/latest/stateful.html)

Two validation findings were resolved. The initial report replay exposed different Git and Python hunk headings for the same retry fix. AEK now records one canonical patch, verifies it with Git and rechecks both software cases. Windows Git reported `GIT_DIR too big` when existing coordination tests ran under an unusually long temporary prefix. The rerun uses a shorter disposable prefix. The engineering workflow records both diagnoses. The demo now passes reproduction arguments to the CLI without repeating the executable name.

| Check | Windows | Ubuntu/WSL |
|---|---|---|
| Regression and property tests | 219 passed, 6 skipped | 223 passed, 2 skipped |
| Ruff | Passed | Passed |
| Legacy and Level 1–2 CLI checks | 6 legacy and 9 new passed | 6 legacy and 9 new passed |
| Offline wheel and sdist | Passed | Passed |
| Strict OpenSpec 2.1.1 | Passed | Existing Windows launcher used |
| Lockfile consistency | Passed | Same lockfile |

The final runs used Python 3.14.7 on Windows and Python 3.12.3 on Ubuntu/WSL. The Windows run covered all files in six groups. The coordination group passed with a short native path. Link creation privileges account for four Windows skips. Both hosts skipped the two live Graphify and Serena tests. The final wheel contains 19 case definitions and no required runtime dependency.

Regular CI retains its six Windows/Ubuntu and Python 3.11–3.13 jobs. Each runs the legacy suite, the nine fast Phase 10 cases and the package build. The Ubuntu 3.12 job also checks strict OpenSpec. The local sum of runner durations for the nine fast cases was 7,707 ms on Windows and 15,366 ms on Ubuntu under concurrent validation. These values describe observed runner time, with hosted CI overhead visible in the [verification runs](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/actions/workflows/ci.yml?query=branch%3Acomprehensive-evaluations).

## Initial Phase 10 reproduction and measurement

| Measurement | Native Windows | Ubuntu/WSL |
|---|---:|---:|
| Legacy scenarios passed | 6 | 6 |
| Correct comprehensive cases | 19 | 19 |
| Independently checked artifact hashes | 42 | 42 |
| Detected controlled faults | 12 of 12 | 12 of 12 |
| Matched baseline-to-reviewed comparisons | 5 | 5 |
| Runner-owned commands, full suite | 37 | 37 |
| Private Store growth for the 19-case batch | 65,536 bytes | 65,536 bytes |
| Exported report | 61,522 bytes | 60,148 bytes |
| Legacy CLI elapsed | 10,029 ms | 3,631 ms |
| Comprehensive CLI elapsed | 17,693 ms | 33,775 ms |
| Sensitivity CLI elapsed | 9,622 ms | 18,702 ms |

Both hosts replayed starting commit `ebe7f28f0d23c0b467896395043f33ca72ec4784` and produced the same software patch SHA-256 `986ec120cf206e6f77f52059c0c7f4ce1c96c150770d9dd7abd54ef09d13f2c7`. The window task, context deduplication, placement, memory and citation checks each changed from one failing baseline to one independently verified result.

The two-result context fixture recovered one of two expected references under the baseline and both under the deduplicating selector. The serialized representation grew from 159 to 1,156 bytes and from 40 to 289 estimated tokens. The verified selection includes provenance and retrieval metadata. This fixture demonstrates recall at an explicit context cost. Each elapsed measurement is one CLI observation while local checks were running. Cross-host performance and agent improvements cannot be inferred from these samples.

The demo uses the same model-free setup on each OS. It records correct trials, runs controlled faults, verifies artifacts, compares five matched configurations and replays the same software fixture. Baseline and full-suite durations measure different work. They describe the overhead of the added coverage and cannot support a speedup claim. Compare reports with matching seeds, references, host facts and budgets. For any pair with an incorrect result, correctness stays visible and latency is withheld.

Runner command counts include the observed child processes and Git setup commands directly owned by the evaluator. Context bytes are serialized bytes and token counts are estimates. Exact host-reported model tokens stay null. The trials use no model calls, live Notion writes or external benchmark requests.

## Final source-execution hardening

- **Function-level fixtures.** The original software worker produced package-function results even when the disposable checkout's `solution.py` returned an empty list. The Git artifacts and oracle check in that revision establish fixture behavior and patch structure separately.
- **Pinned-source execution.** The hardened software worker reads the bounded checkout file, compares its bytes with the selected package-owned arm, and compiles those same bytes before calling `solve`. The result includes the source SHA-256. The runner rechecks the file and records its executed snapshot separately from the starter. The fixed arm applies the exact recorded patch to the index and worktree and checks the resulting source and final commit. An independent oracle evaluates the returned data after execution.
- **Future agent patch evaluation.** That workflow would need an authenticated, separately authorized trial and an isolated execution and grading path for externally generated code. The current software catalog accepts only the reviewed baseline and fixed sources. The suite and case revisions distinguish this evidence from earlier function-level reports.

Regression tests exercise both passing and buggy checked-out arms, a modified or missing checkout source, a valid patch that produces unexpected final bytes, altered or missing stored source evidence, and replay stability for source, commit, patch and oracle hashes.

| Hardening check | Native Windows | Ubuntu/WSL |
|---|---|---|
| Full pytest suite | 224 passed, 6 skipped | 228 passed, 2 skipped |
| Ruff and legacy evaluations | Passed, 6 legacy cases | Passed, 6 legacy cases |
| Comprehensive cases and controlled faults | 19 passed, 12 of 12 detected | 19 passed, 12 of 12 detected |
| Artifact hashes verified in the disposable report | 44 | 44 |
| Wheel and source archive | Passed | Passed |
| Strict OpenSpec 2.1.1 | Passed | Used existing Windows validator |

Both hosts replayed the same window starter and patch hashes from the initial Phase 10 comparison. The software regressions also replayed each case and compared its initial and final commits, exact artifacts, executed-source SHA-256 and reference hashes, including the oracle. The Windows default-arm report records the following source pins.

| Case | Final commit | Executed-source SHA-256 |
|---|---|---|
| `window-index` | `b46650d37bc978541753aadf61b231d0a2484445` | `b404d7e1a738269d5d9811975c3a8a1aef38b790fa4570dc72c55b438b237e0d` |
| `retry-policy` | `db754034a77268b72a91ee5985440b1efe6bcc9d` | `20a8a584ab3643fdf914c0cc07bb0fdf2f14d5d80367745c18c73d17dbf29ba0` |

Earlier reports remain readable. Source-bound evidence requires a fresh run of the revised software suite.

## Optional benchmark study

### KernelBench

Reviewed the pinned main revision `423217d9fda91e0c2d67e4a43bf62f96f6d104f1` and documented dataset v0.1. The benchmark compares generated kernel results against PyTorch references on randomized inputs and evaluates correctness and speedup separately. Its `fast_p` counts correct tasks faster than the specified ratio. The reviewed MIT-licensed repository specifies Python 3.10 and Torch 2.9 or later, with GPU extras. The read-only shortlist is level-one IDs 1 (square matrix multiplication) and 19 (ReLU). Both have simple independent references and scope for separate odd-shape and boundary cases. Upstream generated kernel and grading code need isolated execution, independent inputs, failure retention and a local baseline on the same device. No source task was redistributed or run. [Pinned KernelBench source and license](https://github.com/ScalingIntelligence/KernelBench/tree/423217d9fda91e0c2d67e4a43bf62f96f6d104f1) · [Pinned dependencies](https://raw.githubusercontent.com/ScalingIntelligence/KernelBench/423217d9fda91e0c2d67e4a43bf62f96f6d104f1/pyproject.toml) · [Upstream level-one dataset](https://huggingface.co/datasets/ScalingIntelligence/KernelBench)

AEK's CPU kernel cases provide independent behavior now. A future import needs approved CUDA and package versions, reviewed independent cases and comparable timing. Invalid or failed kernels stay in the denominator. A geometric mean would use only valid matched positive ratios with the omitted or failed count shown explicitly.

### NVBench

Reviewed Python release `python-0.3.0` at `deb95d3da687fb1e57ba65364210e354aa67198c` and the native project reference. NVBench reports CPU and CUDA measurements for a kernel and supports axes, repetitions and variability. Its C++ build documentation requires CMake newer than 3.30.4 and CUDA Toolkit with `nvcc` 12.0 or newer. The selected toolkit also must support the actual GPU architecture. Upstream licenses NVBench under Apache-2.0 with LLVM exceptions. Before adoption, compare NVBench with synchronized CUDA-event timing on one approved device and report preparation, launch, transfer and end-to-end timing separately. A numerical oracle remains independent. [NVBench pinned Python release source](https://github.com/NVIDIA/nvbench/tree/deb95d3da687fb1e57ba65364210e354aa67198c) · [NVBench timing and requirements](https://github.com/NVIDIA/nvbench#readme)

### Terminal-Bench and Harbor

Reviewed Terminal-Bench 2.1 and source at `ddfe18efdddb8fb7f924e8a1623a38eb0efb5b52`, plus Harbor v0.27.0 at commit `96c86af3bc6d7e92f21fc771d21273be4714c8e9`. The task contract separates task metadata, agent instructions, container environment, reference solution and tests producing a verifier reward. Terminal-Bench 2.1 revises 26 earlier tasks for correctness, resources or robustness. A future evaluation should isolate reviewed file-processing or build tasks, pin each task and its image digest, keep reference files out of the trial environment, and independently review the grader and licenses. Harbor can connect to native agents and container backends. Container execution, registry access and credential usage require a separate approved scope. The runner, dataset and containers stayed outside this build. [Terminal-Bench 2.1 data](https://hub.harborframework.com/datasets/terminal-bench/terminal-bench-2-1) · [Pinned Terminal-Bench source](https://github.com/harbor-framework/terminal-bench/tree/ddfe18efdddb8fb7f924e8a1623a38eb0efb5b52) · [Harbor task format](https://docs.harborframework.com/tasks/overview) · [Harbor v0.27.0](https://github.com/harbor-framework/harbor/releases/tag/v0.27.0)

### SWE-bench

The original and Verified datasets evaluate patches from public issues with repo tests in Docker. Public issues and patches expose contamination and leakage risk. The February 2026 OpenAI audit found material test or problem issues in 59.4% of its 138 commonly unsolved Verified cases. Its later audit also reviewed Pro cases for grader quality. SWE-bench Pro at `66f92766bba642462d4bbe5479e83f91f9211862` adds longer-horizon tasks, with public code and task artifacts that require individual license, dependency and grading review. AEK uses locally authored software failures here. A future comparison needs a small separately licensed and reviewed selection, pinned images, independent correctness checks and an explicit note that changed tasks and scaffolds affect leaderboard comparability. [SWE-bench harness](https://github.com/SWE-bench/SWE-bench/blob/main/docs/reference/harness.md) · [Pinned SWE-bench Pro source](https://github.com/scaleapi/SWE-bench_Pro-os/tree/66f92766bba642462d4bbe5479e83f91f9211862) · [Verified audit](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) · [Later coding benchmark audit](https://openai.com/index/separating-signal-from-noise-coding-evaluations/)

## Native and hardware prerequisites

Both native inventories found the same NVIDIA GeForce RTX 5070 Laptop GPU, compute capability 12.0, with driver 592.15. The driver query ran without a workload. Neither environment exposed `nvcc`, `iverilog`, `verilator` or Harbor. Docker's executable was present. Its daemon, container permissions and benchmark images were outside the approved fixture run. Codex was visible on both hosts, and Ubuntu reported 0.171.0. Claude Code was unavailable. The native evidence consists of executable and driver metadata. No CUDA, NVBench, KernelBench, RTL simulator or external harness run was performed.

Native-agent comparisons need an authenticated native host with operator-recorded model access, matched fresh trial contexts, an approved digest and separately authorized resource use. The workflow test verifies an approved plan remains pending. No provider result or productivity measurement is claimed.

## Reproduction

```console
uv sync --locked --extra dev
uv run --locked pytest -q -ra
uv run --locked ruff check
uv run --locked aek eval run
uv run --locked aek eval run --suite all --level 2
uv run --locked python examples/comprehensive_evaluation_demo.py NEW_DISPOSABLE_DIRECTORY
uv build --offline
aek openspec check comprehensive-evaluations
openspec validate comprehensive-evaluations --strict
```

Use each OS's native temporary filesystem. Windows coordination tests need a sufficiently short temporary path. The demo writes its report only into the specified new directory.
