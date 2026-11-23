# Comprehensive evaluations

AEK measures protocol behavior, information selection, and executable task correctness with separate evidence. A model productivity comparison requires separately approved native trials with matched conditions.

| Level | Evidence | Where it runs |
|---|---|---|
| 1 | Deterministic AEK protocol behavior | Regular CI |
| 2 | Component choices with independent expected decisions | Regular CI |
| 3 | Outputs from trusted local engineering candidates and independent oracles | Offline on demand |
| 4 | Native coding-agent outcomes under reviewed, matched conditions | Manual protocol with explicit approval |

The six unchanged scenarios remain available through `aek eval run`. They use synthetic CUDA and NMR evidence, a mock Notion gateway, and local workflow fixtures. They establish behavior of those paths.

## Select and execute cases

```console
aek eval list
aek eval inspect strided-matmul
aek eval run --suite all --level 2
aek eval run --suite software --case window-index
aek eval run --suite kernels --case masked-reduction --seed 11
aek eval sensitivity --case window-index --case mri-fourier --case receipt-limit
```

With a suite selected, `--level` is the highest level to run, up to 3. The default arm is the reviewed correct implementation or expected protocol. A case can expose a baseline or a controlled fault. Use `--timeout` to narrow the case ceiling, and `--repeat` for up to eight independently prepared trials per case. A complete command is bounded to 48 trials. A baseline with incorrect output exits with status 1 and can still be recorded. Input and authorization errors exit with status 2.

The package catalog at `src/aek/assets/evaluations/suites.json` declares schema, suite and case versions, objective, domain, execution level, arms, required tools, artifact names, oracle, bounds and limitations. `inspect` adds accepted criteria, default input hash and reference implementation hashes. Fixture revisions are stable for an unchanged package and seed. The catalog loader validates its entire input against reviewed package-owned worker and oracle identities. Treat external benchmark files as untrusted data during any separate import review.

Software trials materialize a fresh Git starter with normalized bytes, fixed author metadata and known commit identity. Their clean input tree contains `input.json` and `solution.py`. The fixed arm applies the recorded patch to the Git index and working tree, then checks the resulting source and commit against their pins. The worker reads `solution.py`, checks it byte-for-byte against the chosen package-owned arm and executes `solve` from those same bytes. The report retains the starter as `solution.py` and the executed snapshot as `executed-solution.py`, with the worker's SHA-256 bound to the snapshot. Public initializer data is available with `aek eval inspect CASE --starter`. Use a separate checkout plus a separate grading environment for live trials. The starter contains no grader source or reference patch. Other offline cases use immutable seed-derived inputs without an artificial Git identity.

Trusted fixture workers run under the current Python tool in isolated temporary directories outside active AEK or Git checkouts. The process environment omits provider credentials and native agent settings. Software cases require Git on the outside PATH. The worker receives a case and arm enum. Untrusted manifest commands, candidate source files and external containers have no execution route through this CLI.

## Available suites

| Suite | Cases | Independent verification |
|---|---|---|
| Software | Window indexing and retry budget regression | Prefix-sum oracle and hand-calculated retry traces, scope pinned to `solution.py` |
| Kernels | Odd-size addition, ReLU reduction and scan, recurrence, padded-stride matrix multiplication, boundary masking | Separate integer references with wide values and known layout |
| Research | Citation integrity, MRI Fourier reconstruction, mobility curve, NMR decay | Exact source and freshness decisions, analytical complex impulse, synthetic mobility and decay curves |
| Hardware | RTL FIFO reset and ready behavior, robotics timestamp and frame transforms | Independent expected cycle trace and coordinate pairs |
| Infrastructure | Context deduplication, receipt ceiling, joint placement, delegation limits, skill relevance, retained history, upgrade safety, Notion approval | Explicit expected records, resource conflicts and mock gateway calls |

The numerical kernel suite runs on CPU. MRI, semiconductor, NMR and robotics fixtures use synthetic inputs. The FIFO runs a Python cycle model. Clinical evidence, physical experiments, silicon timing closure and field operation each need separate validation.

## Record, verify and compare

Use an initialized project with private local state to record results. Each ID is write-once. Use a distinct ID for an explicit retry.

```console
aek eval run --suite software --case window-index --arm baseline --record index-before
aek eval run --suite software --case window-index --record index-after
aek eval verify index-after
aek eval compare index-before index-after
aek eval report index-after
aek eval report index-after --artifact SHA256_FROM_REPORT
```

The private Store records trial identity, suite and case versions, seed, attempt, case and reference hashes, artifacts, environment, observed command count, scope, elapsed time, outcomes and limitations. Hash verification precedes the independent oracle. Deleted, changed and stale artifacts remain distinguishable from incorrect output, setup failures and timeouts. Report manifests can be redirected to JSON and reviewed before sharing. Artifact retrieval requires an exact SHA-256 listed in that evaluation. Provider timestamps, account usage, and measurement fields the runner cannot observe remain unknown.

Comparisons match case version, seed, input bytes, environment, initial revision, reference code, timeout and repetition. Arms must differ. The output keeps ineligible and unpaired trials visible. It reports per-case paired correctness and descriptive median/range for compatible successful timing pairs. It withholds timing comparisons when either paired task failed. Few repeated trials support individual and descriptive results. Statistical claims require enough matched independent repetitions, counterbalanced order and a predeclared analysis.

The context fixture holds the two-result ceiling fixed and compares a naive first-two policy with the existing deduplicating selector. The baseline is a small ablation, with all filesystem and authorization gates unchanged. Context bytes are serialized bytes. Token figures are estimates. The reported runner command count covers observed child launches and software Git setup. Some internal component actions remain unmeasured.

## Development tests and optional benchmarks

```console
uv sync --locked --extra dev
uv run --locked pytest -q tests/test_eval_properties.py tests/test_comprehensive_evaluations.py
uv run --locked python examples/comprehensive_evaluation_demo.py NEW_SCRATCH_DIRECTORY
```

Hypothesis is pinned in the development extra. Tests use bounded, deterministic examples and shrinking. They exercise unsafe path segments, receipt operation and token ceilings, and generated sequences of upgrade preview, stale approvals, interruption, resumption and rollback. The CI matrix also runs the existing regressions, legacy evaluations, Level 1 and 2 suites and builds. The OpenSpec check uses the pinned native validator on one Ubuntu job.

KernelBench, NVBench, Harbor and SWE-bench were reviewed as potential optional integrations. The current suite keeps GPU, container and authenticated runtimes separate. For future GPU experiments, pin the benchmark and toolchain, record GPU, driver, CUDA and library versions, shapes, dtypes and strides, then verify against a fresh reference before timing. Compare on the same host with recorded warm-up, repetition and synchronization. Keep kernel latency, launch overhead, transfers, build and end-to-end latency separate. See the [validation audit](audits/comprehensive-evaluations-validation.md).

## Native comparison protocol

Plan matching native baseline, focused AEK and full AEK arms. A fourth specialist arm needs a distinct objective and the existing delegation approval. Hold constant the case and seed, starter commit, model, effort, host version, tool permissions, hardware, resource limits and grader. Use separate fresh sessions and disposable checkouts for each arm. Keep hidden grading outside all of them. Counterbalance the arm order for authorized repetitions, and record failed or inconclusive attempts.

Save the exact host and experiment declaration in a project-relative JSON file. The named native model needs fresh authenticated evidence from Phase 9. Include `suite`, `case`, `arm`, `environment`, `host`, `model`, `effort`, `seed`, `timeout_seconds`, `max_turns`, `permission_profile`, `fresh_session` and `network_approved`. The specialist arm also accepts `specialist_reason` for the independent objective. Both isolation and reviewed network permission require explicit true values.

```console
aek eval native-plan trial-a --data .aek/local/native-trial.json
aek eval native-plan trial-a --data .aek/local/native-trial.json --approve EXACT_DIGEST
aek eval report trial-a
```

Approval records the reviewed configuration and leaves execution pending. Operators supply their own separately authorized native session and resource limits. Keep credentials in the host and distinguish included or additional usage. Compare actual native outcomes only after capturing provider evidence, independently reviewing the exact patch and grading it outside the trial workspace. The offline evaluator runs only packaged candidates. Authenticated native productivity remains a separate outcome.

## Troubleshooting

- Use a native temporary directory and a trusted Git executable for software cases.
- Use `aek eval inspect CASE` to resolve unsupported arms, tool requirements or case limits.
- Use `aek eval report ID` to distinguish retained failed and blocked records. Compare with an eligible matched arm.
- A changed reference version or artifact requires a fresh run with a new ID. The prior result remains visible.
