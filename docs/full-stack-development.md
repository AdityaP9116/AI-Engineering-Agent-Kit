# Full-stack development

Choose `full-stack` when initializing a web application project. The profile
installs a checklist through the usual AEK adapter renderer. It points to the
existing `feature-development` recipe and `delivery` module.

```sh
aek profile list
aek --root /path/to/existing-empty-directory init --profile full-stack --dry-run
aek --root /path/to/existing-empty-directory init --profile full-stack
aek --root /path/to/existing-empty-directory validate
```

The [team request board](../examples/team-board/README.md) demonstrates the
profile checklist using a synthetic journey and a disposable local database.
Its server and tests run directly with Python.

## Phase E candidate fit

This assessment uses the checked-in [candidate inventory](post-release-roadmap.md#candidate-inventory).
Candidates remain inactive. Exact upstream revisions, licensing and host
behavior were outside this local assessment.

| Candidate group | Fit for the planned journey |
| --- | --- |
| Rune and the Vercel, Addy Osmani and Supabase skill sets | Consider selected product, API, testing, database or delivery guidance if a concrete gap appears. The AEK profile and existing workflow supply this demo's acceptance and evidence model. |
| Unslop, Anthropic Frontend Design, Impeccable, shadcn/ui, Figma MCP, Storybook | Revisit for a larger component inventory, shared visual specifications or a design review. This journey uses one native form and a small stylesheet. |
| Playwright, Playwright MCP, Chrome DevTools MCP, Anthropic Webapp Testing, axe-core and Lighthouse | Browser navigation, semantic scans and rendering measurements would complement the HTTP smoke. Qualify against a provisioned browser under the existing host and approval boundaries. |
| OpenAPI, PostgreSQL, FastAPI, Node.js/TypeScript, OWASP ASVS, Docker and GitHub Actions | Consider as interface, runtime, security and delivery needs grow. The demo uses a documented JSON contract, standard-library server, SQLite and a standalone smoke command. |

## Local qualification at the Phase D checkpoint

From this source checkout, use `PYTHONPATH=src python3 -m aek` in place of the
installed `aek` command. Profile listing, a write-free preview, installation
and validation passed against fresh temporary projects. The default selected
general and the explicit devops installation kept its existing profile.

The stream smoke passed with 4,392 bytes of HTML/CSS/JS and 0.32 ms p95 across
20 sequential single-record reads. This sandbox denied IPv4 socket creation
before bind, so live TCP startup, process lifecycle and browser interaction
remain open. No browser was usable with the local demo endpoint here. The
stream smoke exercised markup, API, persistence and logging without sockets.

The nearby suite passed 38 checks with one registry fixture deselected. That
fixture also failed on the archived Phase D source because the sandbox places
a read-only `.git` marker in the temporary directory's ancestry. Phase F can
rerun the full suite and live smoke in a host with an eligible state directory,
then capture the browser checklist on Windows and Ubuntu/WSL.
