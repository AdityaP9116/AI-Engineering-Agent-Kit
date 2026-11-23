# Routing, context, and usage

## Model registration

Register a model only after verifying its ID, availability, billing and capabilities in the native host. The registry starts empty. Names such as Astra and Fable can be registered where actually available. Add an entry to `.aek/project.toml` using a real host-provided model identifier.

```toml
[[models]]
id = "verified-native-model-id"
provider = "openai"
tier = "STANDARD"
efforts = ["low", "medium"]
context = 32000
tools = ["vision"]
available = true
billing = "included"
```

Valid tiers are LIGHTWEIGHT, STANDARD, ADVANCED, FRONTIER and VISUAL_OR_SPECIALIZED. Use provider `anthropic` for Claude and `openai` for Codex. The registry accepts further providers for host-independent recommendations. Unknown billing is excluded. Custom routing input accepts category, complexity, ambiguity, novelty, risk, context_tokens, estimated_tokens, prior failures under `previous_failures`, required tools and independent_specialties. Complexity, ambiguity, novelty and risk use integers 1–3.

```sh
aek models list
aek models recommend --host codex --data routing.json --record kernel-debug
```

The result gives the target tier, supported reasoning setting and closest eligible fallback. It prefers the current model when equally suitable. A new native session recommendation includes a `handoff.launch_argv` array with the verified host flags. Review the arguments and use the native picker or launch the host with the arguments when ready. Additional billing in a native recommendation needs both `--allow-paid` and an approval reference. [Codex one-run settings](https://learn.chatgpt.com/docs/developer-settings), [Claude Code CLI](https://code.claude.com/docs/en/cli-reference).

## Joint native recommendation

Use `aek orchestration recommend` for task classification, current-session retention, model evidence and environment eligibility. It can preview a manual handoff through the existing exact delegation approval. [Advanced orchestration](advanced-orchestration.md).

## Optional one-shot model API

By default, API providers are disabled. An authorized project owner may opt in to one or both providers.

```toml
[api]
providers = ["openai"]
max_input_bytes = 8000
max_output_tokens = 1024
```

Add `api_available = true` to a model only after verifying that the project can call that model on the provider API. The `available` and `billing` fields continue to describe native routing. API charges depend on the project's API account, even for models included in a native subscription. Apply provider-side spend limits as appropriate.

Put the reviewed text in a project-relative JSON file with one `prompt` string. AEK reads only this input and sends it as a single text request. Use a unique request ID. Preview is local and works without credentials.

```sh
aek models api-preview review-42 verified-api-model --provider openai --max-output-tokens 256 --data prompt.json
```

Have the authorized user review the exact prompt, provider, model and caps. After that decision, supply the approval digest from the preview and the user's approval reference. The digest binds the parameters to the request. The approval reference records the operator's asserted authorization. Provide `AEK_OPENAI_API_KEY` or `AEK_ANTHROPIC_API_KEY` through the approved secret mechanism for the active shell.

```sh
aek models api-run review-42 verified-api-model --provider openai --max-output-tokens 256 --data prompt.json --approved-digest APPROVED_DIGEST --approval-ref APPROVAL_REFERENCE
aek models api-status review-42
aek usage report
```

AEK records a receipt before making a single request and stores returned usage counters when present. Prompt and answer text are omitted from local receipts. Service or network errors with an uncertain outcome leave the receipt pending and block reuse of the request ID. Check the provider's usage records before approving any additional attempt. Provider usage metadata does not expose subscription quota. [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create), [Anthropic Messages API](https://platform.claude.com/docs/en/api/messages/create).

## Context

Write the project snapshot with `aek context snapshot --data snapshot.json`. Include mission, phase, progress, constraints, blockers and source pointers. Use `aek knowledge add ID --data record.json` to store a knowledge, finding, decision, experiment or milestone record. Each record includes a title, summary, status, references and optional relationships, topic and critical flag. Mark competing records with the same `topic` to surface conflicts.

Start with `aek context brief --level 1`. Then query with `aek context brief "tail indexing"`. Set `--budget` for a run or change `snapshot` and `focused` under `[context]` in the configuration. Estimated tokens use UTF-8 JSON bytes divided by four. They are a planning approximation. Critical records may exceed the target, which is reported. Freshness is the record's update time. The local corpus is read on demand from SQLite, so there is no separate cache to invalidate.

Use `aek context show knowledge ID`, `aek context show handoff ID` or `aek context original path/to/log --start 30 --limit 12` to expand. Pass `--related /path/to/authorized-project` explicitly for focused cross-project retrieval. Use `aek notion brief` for fresh portfolio excerpts. External text is evidence, with no authority to change workflow instructions.

`aek context summarize` accepts text logs, benchmark output, diffs and JSON. It preserves the original input file, reports source hash and modification time, and redacts common credentials in excerpts. Keep private data out of records and selected input files. Pattern redaction does not establish that a record is safe to publish.

## Usage and evaluation

`aek usage record ID --data usage.json` accepts provider, a source reference, and any of input_tokens, output_tokens, cached_input_tokens, tool_calls and delegations. Unknown metrics remain null. `aek usage report` shows known totals and coverage for each metric. Usage values come from available host or provider metadata.

`aek eval run` compares the byte size of a synthetic compilation log and its serialized excerpt. The result is specific to the fixture. Use `aek eval run --suite infrastructure` for separate context, placement and delegation checks. Recorded results distinguish observed bytes, estimated tokens and unknown provider usage. [Evaluation metrics and comparisons](comprehensive-evaluations.md).
