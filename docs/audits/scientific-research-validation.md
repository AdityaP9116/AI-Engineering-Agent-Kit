# Scientific research validation

Phase 6 began at merged main `d3da3f6649e3f26cbb496a47dd1c140f30c8e2a6`. The unchanged baseline passed 133 Windows tests and 135 Ubuntu tests. The living roadmap calls for narrow scientific integrations that retain the existing research lifecycle. [Issue #3](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/issues/3)

## Pinned contracts and adoption

| Candidate | Pinned contract | Phase 6 decision |
|---|---|---|
| PaperQA | v2026.08.12, `57e89f7223b0960d5ee5ea048c69e3c47e088572`, Apache-2.0 | Review selected evidence imports using an exact local version and passage. Standalone runtime remains deferred. |
| Open Deep Research | `1b7d2e80db9faa586165c60e09096dbbfd483a64`, MIT, no stable GitHub release returned | Adopt question clarification, reviewed briefs, bounded iterative evidence gathering and synthesized results. Use AEK's existing roles and gates. |
| Scientific Agent Skills | v2.72.0, `526ebce143bc326f44471554e33d66a19c840360`, MIT repository, citation-management skill 2.3 | Review one candidate through Phase 4, keep the smaller canonical AEK evidence skill. |

PaperQA exposes document indexing and query interfaces, citation-bearing retrieval, an inference-based answer workflow, default OpenAI embeddings and LiteLLM-backed provider settings. It documents local model servers and local embeddings. Its document read capability and local file handling can be separated from model execution. Indexing features that embed or summarize text need approved data, model settings, storage and compute. No official route for the user's Codex or Claude Code subscription was verified. Neither a PaperQA process nor its model or embedding settings were exercised. A live pilot requires an approved isolated runtime, known compatible provider or local endpoint, and explicit data and resource limits. [Pinned PaperQA docs](https://github.com/Future-House/paper-qa/blob/57e89f7223b0960d5ee5ea048c69e3c47e088572/README.md)

Open Deep Research's repository describes a LangGraph runtime with clarification, supervisor and researcher stages, iterative search, compression and final synthesis. It uses configurable models for those operations and defaults to Tavily for search. Native search and MCP are supported through its configuration. AEK retains its own plan, specialist limits and workflows. A standalone evaluation would need an isolated Python environment and separately approved inference and search credentials or local equivalents. [Pinned runtime](https://github.com/langchain-ai/open_deep_research/tree/1b7d2e80db9faa586165c60e09096dbbfd483a64)

The citation-management bundle declares Python 3.9+, `requests`, optional `scholarly`, browser/command permissions and several public metadata endpoints. Its pinned tree includes executable helpers and optional environment credentials. Read-only Git inspection found scripts for Crossref/DOI, OpenAlex, arXiv, PubMed and Google Scholar. Phase 4 `skills inspect` returned a potential-credential finding before storing a portable approval. The pilot recorded the candidate through `skills register`. No script ran, no global configuration changed and no skill was installed. The narrower metadata and exact-evidence commands cover the immediate capability gap. [Pinned skill](https://github.com/K-Dense-AI/scientific-agent-skills/tree/526ebce143bc326f44471554e33d66a19c840360/skills/citation-management)

## Scholarly services

| Service | Reviewed boundary | Decision |
|---|---|---|
| Crossref | Public JSON metadata and exact DOI lookup without a key. Polite and Metadata Plus pools have separate contact or authentication and rate limits. The documented public list rate is one request per second, with a single concurrent request. | Initial adapter. Each request has an exact approval, one bounded request and a receipt. Serialize operator requests and review rate-limit failures. |
| OpenAlex | Public metadata and small unauthenticated use. A verified key is needed for larger budgets and cursor paging. Higher service tiers have separate costs. | Review and import selected metadata manually. |
| Semantic Scholar | Academic Graph JSON with paper identifiers and key-based access tiers. Subject to provider quotas and API terms. | Manual reviewed ingestion. |
| arXiv | Versioned scholarly identifiers, Atom metadata and per-article access. Legacy API terms specify one request per three seconds and one connection. | Manual versioned intake. |
| PubMed and Europe PMC | E-utilities and REST metadata, with separate key limits or full-text rights. Availability of an abstract gives no permission to ingest restricted full text. | Manual intake only. No clinical data, health queries or private datasets in the pilot. |

[Crossref authentication and rate limits](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication), [OpenAlex authentication](https://help.openalex.org/api/authentication/), [Semantic Scholar API](https://api.semanticscholar.org/api-docs), [arXiv API terms](https://info.arxiv.org/help/api/tou.html), [NCBI E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25497/), [Europe PMC service](https://europepmc.org/RestfulWebService)

## Live public pilot

The disposable Windows project investigated memory passes in GPU prefix scan. It ran existing AEK context retrieval, approved a focused plan, and sent the generic public query `GPU prefix scan` through the real adapter. Crossref returned three candidates under receipt `c89ea64cc15e07cb77a4ac0784bf6e4708b0a337c76e75e54d535bbd5c53ffa9`. Its exact lookup of the public Eurographics DOI `10.2312/eggh/eggh07/097-106` returned HTTP 404. The pilot retained the publisher metadata manually and issued no retry on that request. In a separate citation check, an exact lookup of Crossref-discovered `10.1109/mcsoc.2015.15` matched the registered title and publication year 2015. That source reached `metadata-verified` under receipt `5eed3b4552761b9c47cec26e737edf3b497bf9c387f32e6d8794e60b6c9edfc1`. [Eurographics publisher record](https://doi.org/10.2312/eggh/eggh07/097-106), [IEEE DOI](https://doi.org/10.1109/mcsoc.2015.15)

The reviewed corpus indexed a short excerpt from GPU Gems 3 chapter 39 and one from NVIDIA technical report NVR-2016-002. Both locations resolved to `section-1.1` in separate extracts. Their SHA-256 values began `688eacbba6ce` and `9204c90849cd`. The chapter describes a two-phase tree scan, and the report describes a single-pass method. AEK recorded two source-reported findings and a comparison limitation based on differing hardware and study conditions. No numeric GPU ranking was inferred. [GPU Gems chapter](https://developer.nvidia.com/gpugems/gpugems3/part-vi-gpu-computing/chapter-39-parallel-prefix-sum-scan-cuda), [NVIDIA report](https://research.nvidia.com/sites/default/files/pubs/2016-03_Single-pass-Parallel-Prefix/nvr-2016-002.pdf)

The hypothesis predicted that two CPU reference implementations produce the same six-element exclusive scan. The manifest pinned exact synthetic inputs, Git commit `53b5f700668d279a83458d77375cf46499a226c5`, runtime, verification and failure criteria. The experiment compared sequential slice sums against standard-library accumulation, found zero mismatched positions, and stored a numerically verified JSON artifact. The phase reached `COMPLETE` with the two citations and CPU result. A regression separately exercised the approved OpenSpec handoff and environment recommendation. No GPU experiment ran and no independently reproduced outcome was claimed in the live pilot.

The live pilot made three public Crossref attempts total, two successful. Data stayed in the disposable local project. No token-bearing request, model call, embedding, native agent session, external PaperQA workflow or Notion write occurred.

## Offline comparison and compatibility

The controlled two-query fixture used the same phase, files and terms on each path. The baseline read existing phase records and project context. The extended path also searched the bounded corpus. Timing below is the in-process median over 50 executions of each query, using the same read-only fixture and working tree. Results measure deterministic retrieval only. Run `uv run --locked pytest -q -s tests/test_scientific_research.py::test_comparative_retrieval_fixture` to reproduce recall, index and reuse reporting.

| Metric | Baseline | Scientific evidence layer |
|---|---:|---:|
| Exact relevant locations | 0/2 | 2/2 |
| Unrelated passages returned | 0 | 0 |
| Median Windows retrieval | 0.021 ms | 0.923 ms |
| Median Ubuntu retrieval | 0.028 ms | 0.272 ms |
| Median estimated Windows selected context | — | 99.5 tokens |
| Source extract / serialized index | — | 113 / 864 bytes |
| External requests | 0 | 0 |

A Windows fixture measured 317 ms for the index preview and application through the CLI and 251 ms when reusing it, including CLI parsing, local file verification and Store access. These timings characterize a small warm fixture. The tests also check citation mismatch, unsupported claims, contradictions, incomparable conditions, planned numerical tolerances, distinct reproduction provenance, provider fixtures and existing Notion projections. Run-time model quality, broad corpus scale, native skill activation and GPU performance were unmeasured.

| Host | Verified in Phase 6 |
|---|---|
| Windows + Codex adapter | Native Python CLI, actual public Crossref requests and evidence pilot, generated skill fixture |
| Ubuntu/WSL + Codex adapter | Native Python CLI and generated skill fixture |
| Windows and Ubuntu/WSL + Claude Code adapter | Generated adapter and cross-platform CLI fixtures. Live Claude Code requires a native installation and authentication. |

The published package adds no dependency. Reviewed PDF extracts were tested with a synthetic page-mapping fixture. Direct PDF parsing stays external because compressed page streams can exceed the raw file size by a large margin. Additional live checks need a reviewed extractor or approved PaperQA runtime with scoped data and compute access. The AEK adapter preserves source coverage, path exclusions, byte limits and version hashes without launching those tools. [Extraction memory notes](https://pypdf.readthedocs.io/en/stable/user/extract-text.html)

## Automated verification

| Check | Windows, CPython 3.14.7 | Ubuntu/WSL, CPython 3.12.3 |
|---|---|---|
| `uv run --locked --offline --no-sync pytest -q -ra --tb=short` | 141 passed, 4 skipped | 143 passed, 2 skipped |
| `uv run --locked --offline --no-sync ruff check` | Passed | Passed |
| `uv run --locked --offline --no-sync aek eval run` | 6 scenarios passed | 6 scenarios passed |
| `uv build --offline` | Wheel and source distribution built | Wheel and source distribution built |
| `aek openspec check scientific-research` and `openspec validate scientific-research --strict` | Passed with OpenSpec 2.1.1 | Shared specification validated on Windows |

Both suites skipped the two opt-in Graphify and Serena live cases. Windows also skipped two symlink tests under the process's permissions. Ubuntu exercised those tests and built both artifacts, with the same existing uv invocation advisory. The Ubuntu environment has no native OpenSpec runtime. Regular CI uses no research credentials, GPU, native agent, external model or live Notion service.

## Final evidence-integrity hardening for PR #8

The hardening started at `eec533e2fd4081be2cf4fe08fb96a08fc80fbf09`. The original CLI completed synthesis after an approved extract changed or disappeared and after supporting citation metadata became mismatched or retracted. With the existing manifest shape, verification also accepted changed implementation under the same HEAD and accepted reproductions after the prior numeric artifact was edited or deleted.

- Scientific search, phase display and synthesis now compute current evidence status separately from saved reviews, source references, excerpts and hashes. The checks cover approved document bytes and locations, publication and citation status, and linked result evidence. New completion requires resolution or a per-record limitation for historical-only evidence. A completed synthesis retains its completion snapshot and flags affected evidence when displayed later.
- Planning and numeric verification check staged and working-tree changes in the declared tracked scope. With no declared implementation scope, they check tracked worktree changes. Exact declared output paths can change. The tests exercised dirty implementation, configuration and inputs with unchanged HEAD, Git index flags, tracked output changes and edits outside an explicitly scoped experiment.
- The numeric artifact reference must name the file actually checked. Reproduction compares the prior file against its recorded hash before accepting the new result. Legacy records and saved reviews remain readable. The audit separates operator-reported execution from AEK's Git, hash, unit and tolerance checks.
- The original public pilot and comparative measurements remain documented above. The hardening used local fixtures and made zero research-runtime, model, embedding or live Notion calls.

| Final hardening check | Windows, CPython 3.14.7 | Ubuntu/WSL, CPython 3.12.3 |
|---|---|---|
| `uv run --locked --offline --no-sync pytest -q -ra --tb=short` | 155 passed, 4 skipped | 157 passed, 2 skipped |
| `uv run --locked --offline --no-sync ruff check` | Passed | Passed |
| `uv run --locked --offline --no-sync aek eval run` | 6 passed | 6 passed |
| `uv build --offline` | Wheel and source distribution built | Wheel and source distribution built |
| `aek openspec check scientific-research` and `openspec validate scientific-research --strict` | Passed with OpenSpec 2.1.1 | Shared specification validated through Windows |

The full run included 14 new regression cases. Both hosts skipped the opt-in Graphify and Serena checks. Windows also skipped two symlink tests under the process's permissions. Ubuntu exercised both symlink tests and built both artifacts with the existing uv invocation advisory.
