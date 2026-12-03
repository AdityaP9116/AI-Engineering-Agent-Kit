# Scientific research in AEK

Use the existing research lifecycle from discovery through analysis, experiments, synthesis and completion. AEK keeps scholarly metadata, indexed passages and execution evidence in the current project's private Store. Use the seven-stage engineering workflow when an experiment requires implementation. Git remains authoritative for code and test artifacts, and Notion V2 remains the separately authorized durable layer.

## Plan and set scope

Start with `aek context brief --level 1` and `aek context brief "topic"` to check existing knowledge. Use `aek research new-phase PHASE --data .aek/local/phase.json` with an objective and questions. Review a structured plan before approving it.

```text
aek research plan PHASE --data .aek/local/research-plan.json
aek research plan PHASE --data .aek/local/research-plan.json --approve PLAN_DIGEST
aek research doctor
```

A plan accepts `motivation`, `scope`, `questions`, `search_terms`, `criteria`, `include`, `exclude`, `prior_knowledge`, `evidence_requirements`, `methods`, `uncertainties`, `comparisons`, `planned_experiments`, `deliverables`, `assumptions`, `stopping_condition`, `reviewed_by`, and optional `budget`. The stored objective comes from the phase. A revision needs a new digest and a `revision_reason`. Use a linked phase when the objective changes materially.

| Mode | Max scholarly requests | Advanced sources | Corpus documents | Context target | Plan revisions | Existing specialist limit |
|---|---:|---:|---:|---:|---:|---:|
| Economy | 3 | 6 | 3 | 1,000 tokens | 2 | 0 |
| Balanced | 6 | 16 | 8 | 1,600 tokens | 4 | 1 |
| Deep Research | 12 | 32 | 16 | 2,000 tokens | 8 | 2 |

Use the project mode and tighten individual phase limits with `budget`. The maximum extract corpus sizes are 750,000, 2,000,000 and 4,000,000 bytes respectively. Result expansion ceilings are 8, 14 and 24. Default Crossref socket timeouts are 8, 12 and 18 seconds. AEK runs at most one request per accepted preview and no automatic model or specialist calls. A pending or failed attempt consumes allowance. Completed requests reuse their recorded response.

## Record and review evidence chronology

Use `aek research add PHASE source ID --data FILE` for documentary observations and interactive research events. Keep the existing `reference` field as the pointer to the document or interaction record. Use `aek research add PHASE result ID --data FILE` for experimental measurements. Keep the existing `experiment` and `artifact` fields as the links to the phase's experiment and run output. You can add an existing local workflow's `task_id` when creating a phase to identify the producing task. A linked follow-up phase declares its own task.

Add an optional `chronology` object to the source or result payload. For example, a source observed at a specific revision could include the following.

```json
{
  "chronology": {
    "type": "documentary-observation",
    "occurred_at": "2025-02-01T14:00:00Z",
    "revision": "v2",
    "expires_at": "2025-03-01T14:00:00Z"
  }
}
```

Use `interactive-event` for an interaction and `experimental-measurement` for a recorded result. Supply the time of the observation, interaction or run in `occurred_at`, and the source or output revision in `revision`. AEK sets `recorded_at` when it accepts the record. Timestamps in `chronology` use ISO 8601 with an explicit UTC offset. Use `expires_at` when the evidence has a review deadline.

Run `aek research show PHASE --review` for the phase report or add `--item ID` to inspect one record. The report identifies missing chronology, stale dependencies and expiry, with a next action for affected records. Legacy records retain their original recording time and show unknown chronology. Current means that the applicable local checks found no issue. Operator-supplied chronology and revision remain declarations, and existing scientific checks still govern artifact and citation verification.

At expiry, affected evidence becomes historical-only in the existing freshness checks. Review the original evidence and record a new observation or measurement under a new evidence ID when refresh is warranted. For a completed phase, use a linked follow-up phase. The existing synthesis limitation path remains available when historical evidence is needed.

## Find and verify scholarly sources

Crossref is the active public adapter. It accepts a generic query or exact DOI, prints a preview first, and sends only that approved value to Crossref. Never use private research questions, internal terms, identifying data or credentials in a public query. Existing manual source intake remains the fallback for missing or cross-registered DOI metadata and for arXiv, OpenAlex, Semantic Scholar, PubMed and Europe PMC results.

```text
aek research discover PHASE --public-query "GPU prefix scan" --limit 3
aek research discover PHASE --public-query "GPU prefix scan" --limit 3 --approve REQUEST_DIGEST
aek research discover PHASE --doi 10.1109/mcsoc.2015.15
aek research discover PHASE --doi 10.1109/mcsoc.2015.15 --approve DOI_DIGEST
aek research add PHASE source SOURCE --data .aek/local/source.json
aek research citations PHASE --source SOURCE --receipt DOI_DIGEST
aek research citations PHASE --bibtex
```

Use the existing source fields `title`, `reference`, `method` and `limitations`. Optional `bibliography` tracks authors, year, venue, DOI, arXiv ID with version, PMID, canonical URL, publication type, access, review and correction status, document version, license, provenance, relevance and retrieval time. An exact existing source can be reused. Distinct explicit versions are separate records. Bibliographic matching uses persistent identifiers or conservative matching on title, ordered authors, venue and year. Keep missing data unknown. An exact DOI receipt checks the title and supplied bibliographic fields. It establishes a metadata state independently of access, methods or claim support.

## Index and retrieve evidence

Use authorized local Markdown or a UTF-8 extraction. The private project corpus indexes only explicit files inside the project. For a PDF, extract text in a reviewed isolated environment and provide both the original PDF path and a reviewed UTF-8 extract whose physical pages are separated by form feeds. AEK hashes both files and uses the supplied page mapping. It does not run a PDF parser or OCR. The guide for a reviewed external extractor should be checked before running it. [pypdf extraction constraints](https://pypdf.readthedocs.io/en/stable/user/extract-text.html)

```json
{
  "source": "scan-paper",
  "path": ".aek/local/scan-notes.txt",
  "version": "v1",
  "coverage": "excerpt",
  "access": "open",
  "reviewed_by": "Project reviewer"
}
```

For PDF adds, include `pdf` and `extraction_method`. Coverage is `abstract`, `excerpt`, or `full-text`. Indexing accepts at most 240,000 bytes per UTF-8 extract and 12,000,000 per PDF original. Add extraction warnings when layouts, formulae, scanned content or tables require inspection.

```text
aek research corpus PHASE DOCUMENT --data .aek/local/corpus-input.json
aek research corpus PHASE DOCUMENT --data .aek/local/corpus-input.json --approve CORPUS_DIGEST
aek research corpus PHASE
aek research search PHASE "memory traffic" --level 1
aek research search PHASE "memory traffic" --level 2 --year 2016 --limit 4
aek research search PHASE "limitations" --level 3 --source scan-paper --memory
aek research search PHASE "scan passes" --level 4 --document DOCUMENT
aek research evidence PHASE DOCUMENT section-1.1
```

Level 1 returns metadata and approved abstract snippets. Levels 2 and 3 return small passages or bounded expansions. Level 4 limits broader review to one selected document. Use the exact IDs such as `section-1.1` or `page-2.1` to expand a passage. Changed artifacts are reported as stale and require a new document ID. Search prioritizes validated AEK context and phase evidence. Optional same-project episodic references remain untrusted historical context. For reviewed Notion retrieval, use the existing scoped Notion command and import only authorized references or local extracts.

A finding's optional `scientific` object records a claim `type`, `reviewed_by`, `conditions`, `assumptions` and `citations`. Each citation contains `document`, `location`, an exact short `excerpt` and `relation` (`supports` or `contradicts`). Include the cited source IDs in the existing finding `evidence` list. The CLI checks exact excerpt and version. The reviewer assesses support and limitations. Keep source-reported, theoretical, comparative, observed and independently reproduced claims distinct.

`research show`, `search` and `synthesize` report `evidence_freshness` separately from the saved review. A missing or changed document, an invalidated citation, or a linked result whose recorded artifact changed can leave a finding as historical evidence only. Completing synthesis with that evidence requires a specific explanation in the `evidence_limitations` object, keyed by each affected evidence ID. You can also update the selection to cite current evidence. Completed syntheses preserve the evidence state at completion and show a warning if evidence becomes historical later.

## Compare, design and reproduce

Use `aek research compare PHASE --data .aek/local/comparison.json` with `left` and `right`. Each side records source ID, reported `value`, `unit`, and `conditions` with dataset, hardware, baseline, protocol and metric. Missing or differing conditions suppress numeric comparison. Matching comparisons preserve original values and normalize recognized time units separately.

Add hypotheses using existing claim, prediction and falsifier fields. Optional `details` can specify the mechanism, assumptions, competing explanations and boundary conditions. Add an experiment linked to the hypothesis and attach a `reproducibility` object.

```json
{
  "commit": "FULL_GIT_COMMIT",
  "implementation": ["scan.py"],
  "inputs": ["inputs.txt"],
  "configs": ["settings.toml"],
  "output_paths": ["results/scan.json"],
  "dataset": "git:FULL_GIT_COMMIT#inputs.txt",
  "runtime": "Python standard library",
  "hardware": "CPU",
  "commands": ["Run the reviewed local script"],
  "verification_commands": ["Compare the recorded numeric output"],
  "nondeterminism": "Exact integer arithmetic",
  "acceptance": "Zero differing positions",
  "failure": "Any mismatch",
  "numeric": {"expected": 0, "tolerance": 0, "unit": "positions"}
}
```

The manifest can also supply `variables`, `outputs`, `dependencies`, `repetitions`, `seeds` and a registered `environment` ID. Declare exact tracked implementation, configuration and input paths to limit the Git check to those files. If implementation paths are omitted, AEK checks tracked changes in the current worktree. Staged changes and files hidden by Git index flags fail the check. Unrelated untracked files are allowed. Exact `output_paths` may change and must be separate from the declared implementation, configuration and input paths. Use `aek research implement PHASE EXPERIMENT --data .aek/local/handoff.json` to preview a task. The input names `task`, an already approved OpenSpec `change`, `criteria`, `reviewed_by` and optional environment `requirements`. Review the environment recommendation and approve the digest to create the existing AEK workflow. Use normal workspace and delegation approvals for actual execution.

A new result with optional `verification` names `runner`, `reviewer` and `artifact_path` for a local JSON file containing `value` and `unit`. Its `artifact` reference must identify that file exactly, for example `aek:artifact/results/scan.json` for `artifact_path` of `results/scan.json`. The check compares the planned Git scope, recorded file hashes, numerical tolerance and unit. Execution remains operator-reported. A `reproduces` result needs a distinct runner and artifact, the same experiment, an unchanged prior artifact hash, and a measured value that agrees with the prior result. Existing records retain their stored provenance.

Advance the phase through the existing evidence gates. When completing synthesis, use `research_gaps` to declare basis, explicit evidence and limitations. Use `aek research synthesize PHASE` for structured JSON and a Markdown representation. A preliminary or inferred gap remains scoped to its search. Approved Notion V2 synchronization uses the existing phase, source, experiment, decision, task and handoff types. Detailed local corpus content and scientific metadata stay in AEK. Existing publication previews, receipts and conflicts apply.

## Scientific evaluation fixtures

Use `aek eval run --suite research` to execute independent local checks for citation integrity, Fourier reconstruction, synthetic mobility and NMR decay. Use the existing research commands to establish claims from reviewed real evidence. [Evaluation cases and limits](comprehensive-evaluations.md).

## External integrations and setup

- **PaperQA.** AEK supports reviewed evidence from pinned release `2026.08.12`. Normalize a selected result into the finding format with `scientific.backend` set to `paperqa` and `scientific.version` to the pin. Verify its source and excerpt against your approved local corpus. PaperQA's external indexing, embeddings, reranking and model answers require separate runtime, privacy and resource approval. The default external workflow uses inference and OpenAI embeddings. Upstream documents LiteLLM-compatible endpoints and local embeddings. A native subscription route was unverified. [Pinned PaperQA](https://github.com/Future-House/paper-qa/tree/57e89f7223b0960d5ee5ea048c69e3c47e088572)
- **Open Deep Research.** AEK adopts clarification, scoped briefs, iterative evidence collection and reviewed synthesis. The separate LangGraph stack, Tavily, and supervisor/worker models remain optional upstream capabilities. [Pinned Open Deep Research](https://github.com/langchain-ai/open_deep_research/tree/1b7d2e80db9faa586165c60e09096dbbfd483a64)
- **Scientific skills.** The canonical evidence skill generates Codex and Claude Code project adapters. The pinned external citation-management skill was reviewed without installation. Its scripts and network access overlap the narrower AEK evidence commands. [Pinned candidate](https://github.com/K-Dense-AI/scientific-agent-skills/tree/526ebce143bc326f44471554e33d66a19c840360/skills/citation-management)

Use the existing AEK installation in each Windows or Ubuntu checkout. Regular operation requires no GPU, scholarly key, PDF runtime or host agent. Inspect the audit for live checks, fixture measurements, skips and prerequisites. [Scientific research validation](audits/scientific-research-validation.md)
