# Advanced orchestration validation

## Baseline and approach

Phase 9 begins at `d4394c63dffc85a4afbad19257ed0e1c014dc8d3`, the merged Phase 8 baseline and AEK 0.4.0. The unchanged baseline passed 198 Windows tests with six skips and 202 Ubuntu tests with two skips. The combined policy reads the existing project Store and reuses environment verification, workload ranking, active resource claims, delegation contracts, the context budget and usage records. New records are opt-in and project-local. Package and project schema versions stay unchanged.

The task classifier uses declared or workflow-backed capability, risk and failure signals. A configured model, a callable host and operator-attested model availability each have a separate meaning. Model checks bind an exact model declaration and host observation. Freshness, configured host preference, runtime requirements, shared resources and inclusion in the provider billing policy constrain joint eligibility. A current-session recommendation can be conditional. A linked specialist needs a distinct purpose, available capacity, verified model access and a planned parent. Its handoff and result retain the existing approval and review sequence.

## Upstream study

| Option | Scope reviewed | Decision |
|---|---|---|
| LiteLLM v1.110.2 | SDK and proxy model groups, model metadata, latency and usage strategies, explicit fallbacks, proxy virtual keys, budgets, spend logs, routing and security documentation | Defer the gateway. AEK's native subscription paths require host authorization. A gateway adds a request surface, credential and log handling, endpoint-specific pricing, service deployment and protection requirements. |
| RouteLLM 0.2.0 | Matrix factorization, weighted Elo, BERT and causal model routing, threshold calibration and precomputed preference evaluations | Defer learned routing. Published model-pair calibration covers GPT-4 and Mixtral, with MT Bench, MMLU and GSM8K evaluations. Extrapolating to native engineering models would require verified comparable outcome data. |
| Native Codex and Claude Code | Model and effort selectors, manual interactive startup, status and usage views, native subagents and authentication | Retain native manual handoff and model picking. Keep provider access observations separate from CLI presence and API registration. |

LiteLLM's v1.110.2 release identifies source revision `c3cafa3` and declares Python 3.10 through 3.15. Its repository separates MIT and enterprise licensing. Upstream documents Python and Docker deployment. Native Windows and Linux gateway operation were outside this validation. The proxy can route to configured local or API deployments, and it maintains its own accounting, authentication and fallback policy. Provider API access, quotas and billing depend on the selected deployment credentials. Any deployment would need reviewed credentials handling, log retention and advisory coverage. [LiteLLM release](https://docs.litellm.ai/release_notes/v1.110.2/v1-110-2) · [Package requirements](https://github.com/BerriAI/litellm/blob/v1.110.2/pyproject.toml) · [License](https://github.com/BerriAI/litellm/blob/v1.110.2/LICENSE) · [Routing groups and strategies](https://docs.litellm.ai/docs/routing) · [Proxy request and accounting flow](https://docs.litellm.ai/docs/proxy/architecture) · [Security advisories](https://github.com/BerriAI/litellm/security/advisories)

RouteLLM is Apache-2.0. The reviewed release requires substantial ML libraries. Its weighted and matrix-factorization classifiers use external embeddings by default. The trained BERT and causal classifiers have model and runtime requirements of their own. Classifying locally would still leave the chosen inference endpoint and its costs to manage. Its Python wheel metadata alone gives no verified Windows or WSL support for a complete configuration. [RouteLLM package](https://pypi.org/project/routellm/0.2.0/) · [Upstream code and licensing](https://github.com/lm-sys/RouteLLM) · [Published paper](https://arxiv.org/abs/2406.18665)

Codex documents `/model`, `/status`, startup options, login state and subagents. The host's status can show the active model and current session token usage. Claude Code documents `--model`, `--effort`, one-session and persistent model selection, its own subagents, authentication and `/usage`. Native access and usage depend on the account and current host configuration. The package has no model picker discovery or provider-account login reader. [Codex CLI and session commands](https://developers.openai.com/codex/cli/reference) · [Codex reasoning configuration schema](https://raw.githubusercontent.com/openai/codex/rust-v0.171.0/codex-rs/core/config.schema.json) · [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Claude Code exact flags](https://code.claude.com/docs/en/cli-reference) · [Claude Code authentication](https://code.claude.com/docs/en/authentication) · [Claude Code usage](https://code.claude.com/docs/en/costs)

Both external reviews were documentation and source studies. No proxy, router package, model call, API credential or native agent startup was needed.

## Deterministic comparison

All four policies used the same 18 task descriptions, model fixtures and workload constraints. Scenarios cover deterministic file work, Python, tests, CUDA correctness and performance, MRI, semiconductor simulation, robotics, RTL, security review, independent and duplicate work, missing or stale hosts, paid options, contradictory hardware and host availability, repeated failures and an over-budget handoff.

| Metric | Phase 8 | Model-only | Joint model and environment | Joint with specialist |
|---|---:|---:|---:|---:|
| Incompatible model and environment pairs | 11 | 10 | 0 | 0 |
| Missed eligible model and environment pairs | 0 | 0 | 0 | 0 |
| Deterministic task classification matches | 18 | 18 | 18 | 18 |
| Specialist proposals | 14 | 0 | 0 | 3 |
| Unnecessary specialist proposals | 11 | 0 | 0 | 0 |
| Explanations with placement, decision and approval evidence | 0 | 0 | 18 | 18 |
| Windows median routing milliseconds | 0.074 | 0.063 | 0.821 | 0.827 |
| Ubuntu median routing milliseconds | 0.057 | 0.051 | 0.708 | 0.684 |
| External requests or model dispatches | 0 | 0 | 0 | 0 |

The Phase 8 and model-only records assume placement remains in the local checkout because those policies do not select a target. Their pair failure counts measure that assumption against synthetic constraints. Complete explanations require the joint decision and approval fields. The three eligible specialist proposals used 840 estimated context tokens in total from supplied hints. Unknown transfer sizes remain unknown. Timings are medians of one in-process call per scenario with warm Python imports. The fixture measures recommendation eligibility and protocol overhead. Actual model accuracy, productivity and savings require separately authorized trials.

## Disposable Windows and Ubuntu verification

| Observation | Windows | Ubuntu/WSL |
|---|---|---|
| Real Codex CLI discovery | Callable, 0.169.0-alpha.11.1 | Callable, 0.171.0 |
| Real Claude Code CLI discovery | Unavailable | Unavailable |
| Impossible GPU request | Blocked with missing conditions | Blocked with missing conditions |
| Linked specialist packet | 198 estimated tokens of 1,600 | 198 estimated tokens of 1,600 |
| Exact assignment approval | Incorrect digest refused, reviewed digest accepted | Incorrect digest refused, reviewed digest accepted |
| Local Python and independent arithmetic checks | 33 cases, zero mismatches | 33 cases, zero mismatches |
| Read-only review | Operator-attested execution and independently checked Git evidence | Operator-attested execution and independently checked Git evidence |

The real CLI exercised project setup, environment discovery, a conditional current-session recommendation, explicit fixture model evidence, a planned workflow, exact approval and the existing result verification gate. The specialist host and capability claims in that plan were synthetic. The local operator ran the Python fixture and a separate arithmetic check. The outcome recorded the reviewed commit and packet size. Provider usage stayed unknown. Recorded tool counts describe the fixture operations, and no model dispatch occurred. Claude Code adapters and model flags were tested through generated files and fixtures.

A separate local Codex app-server metadata probe discovered `aek-orchestration-planning` on both hosts. The probe initialized an isolated temporary `CODEX_HOME`, sent `initialize` and `initialized`, and requested `skills/list` for the disposable checkout. Both results matched the canonical SHA-256 `c4db854b93cf4b4ab9ce4675d7e04e45390ce213b24c2418589024390a6005bb` with zero parse errors and zero model calls. Both hosts warned that temporary helper aliases could not be created. Skill discovery succeeded.

An authenticated native model selection and actual specialist productivity comparison remain open. They require an installed and authenticated host for each provider, known access to the chosen model, and authorization to consume the associated subscription or API resources. The offline comparison requires none of these prerequisites.

## Automated validation

| Check | Windows, Python 3.14.7 | Ubuntu/WSL, Python 3.12.3 |
|---|---|---|
| Full pytest suite | 207 passed, 6 skipped | 211 passed, 2 skipped |
| Ruff | Passed | Passed |
| Existing AEK evaluations | 6 passed | 6 passed |
| Offline wheel and sdist | Passed | Passed |
| Strict OpenSpec 2.1.1 | Passed | Windows launcher used |
| Lockfile consistency | Passed | Same lockfile |

The first Windows run disconnected before its report. The final Windows run covered all 15 test files in five independent groups with retained test reports. The wheel contains the new canonical skill with zero required dependencies, and the source archive includes the audit and excludes private project state. The four Windows symlink cases require link creation privileges. Both platforms leave the two opt-in Graphify and Serena live tests skipped. Native Codex verification used temporary homes. Local test Store files, model records and execution observations stayed inside the disposable checkouts.

## Reproduce

```console
uv run --locked --offline ruff check
uv run --locked --offline pytest -q -ra
uv run --locked --offline aek eval run
uv run --locked --offline python examples/orchestration_comparison.py
uv run --locked --offline python examples/orchestration_local_demo.py NEW_DISPOSABLE_DIRECTORY
uv build --offline
uv run --locked --offline aek openspec check advanced-orchestration
openspec validate advanced-orchestration --strict
```

Use a native filesystem for the disposable checkout on each OS. This milestone preserves the six existing AEK evaluations.
