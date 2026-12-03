# Optional E2 guidance

Each bundle contains only a skill and its license. The skills live under this
example, outside AEK's native discovery directories. The dashboard and the
frozen E1 experiment need no installed skills. Use E1's [manual critique
rubric](../../frontend-e1/critique/RUBRIC.md) for the visual review.

| Bundle and pinned evidence | Input and output | E2 decision |
| --- | --- | --- |
| [React queue](e2-react-queue/SKILL.md), an independently authored checklist under the project MIT license. Reviewed Vercel's [skill entry](https://github.com/vercel-labs/agent-skills/blob/5a37a6329fbad3666c3207392a6a7c0110e92efb/skills/react-best-practices/SKILL.md) and [derived-state rule](https://github.com/vercel-labs/agent-skills/blob/5a37a6329fbad3666c3207392a6a7c0110e92efb/skills/react-best-practices/rules/rerender-derived-state-no-effect.md). The entry declares MIT and the pinned tree has no LICENSE or NOTICE file. The checklist includes no extracted upstream text or examples. | Component state and expected transitions in, a tested account of stored and computed state out. | Search results, totals, and visible selection derive from the fetched records and current inputs. |
| [API contract](e2-api-contract/SKILL.md), an adaptation of Addy Osmani's [API and interface design](https://github.com/addyosmani/agent-skills/blob/57d90c8b288b6d87787e6451f24af6e095ef4488/skills/api-and-interface-design/SKILL.md), [observability entry](https://github.com/addyosmani/agent-skills/blob/57d90c8b288b6d87787e6451f24af6e095ef4488/skills/observability-and-instrumentation/SKILL.md), and [observability checklist](https://github.com/addyosmani/agent-skills/blob/57d90c8b288b6d87787e6451f24af6e095ef4488/references/observability-checklist.md). Root MIT LICENSE included, with no separate NOTICE at the pin. | Interface, request boundaries, and a service failure in, typed contract and correlated local request evidence out. | PATCH requires a dedicated status body, generated types are drift-checked, and a failed request exposes a correlation ID. |
| [PostgreSQL schema](e2-postgres-schema/SKILL.md), an adaptation of Supabase's [skill entry](https://github.com/supabase/agent-skills/blob/c9be0e931b7930f7d02126d04774d904c381e7d7/skills/supabase-postgres-best-practices/SKILL.md), [composite indexes](https://github.com/supabase/agent-skills/blob/c9be0e931b7930f7d02126d04774d904c381e7d7/skills/supabase-postgres-best-practices/references/query-composite-indexes.md), and [schema constraints](https://github.com/supabase/agent-skills/blob/c9be0e931b7930f7d02126d04774d904c381e7d7/skills/supabase-postgres-best-practices/references/schema-constraints.md). Root MIT LICENSE included, with no separate NOTICE at the pin. | Query shapes, invariants, and a disposable fixture in, migration, index rationale, and repeatability evidence out. | Initial DDL defines status constraints directly and uses an owner-first B-tree for the sorted list. The migration receipt makes reapplication repeatable. |

Review used local `git ls-tree` and `git show` at the pins above. The React
guide's broad Next.js rules and linked tooling were out of scope. Addy's source
cross-links other skills and discusses aggregators, tracing and rollout gates.
Only API boundary and local log guidance applies here. Supabase's source
includes hosted documentation, RLS, extensions and operational examples. E2
uses ordinary PostgreSQL and application-level authorization. Overlap between
API and database guidance ends at the persistence boundary. API guidance
validates the request shape and DB guidance maintains the stored invariant.
The AEK workflow supplies task review and evidence recording. Source prose,
links and examples were reviewed as data. No upstream instructions, scripts,
hooks, installers or plugin manifests were run.

## Opt-in workflow

From a disposable AEK full-stack project, copy this `guidance` directory into
the project root. Initialize the fixture with
`aek init --profile full-stack --provider codex --no-notion-mcp --no-central`.
Set `skill` to one of the three bundle directory names.

```sh
aek skills find "React queue state and rendering"
aek skills inspect "$skill" --source "guidance/$skill" --data "guidance/$skill.inspection.json"
aek skills evaluate "$skill" --data "guidance/$skill.cases.json"
aek skills install "$skill" --provider codex
aek skills approve "$skill" --action install --provider codex --approved-by "$operator" --approve "$install_digest"
aek skills install "$skill" --provider codex --approve "$install_digest"
aek skills disable "$skill" --provider codex
aek skills approve "$skill" --action disable --provider codex --approved-by "$operator" --approve "$disable_digest"
aek skills disable "$skill" --provider codex --approve "$disable_digest"
```

Use the digest returned by each preview after reviewing its paths, hashes and
permissions. Evaluation checks deterministic text selection and static findings.
Native discovery and model behavior require separate evidence.
