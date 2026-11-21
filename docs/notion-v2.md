# Notion Knowledge System V2

V2 keeps your AEK project ID and portfolio mapping. It adds an `AEK Knowledge V2 [PROJECT_ID]` child page containing six Notion databases. The child page can live under a new AEK portfolio or a portfolio you already maintain. Existing headings, pages, legacy publications, and user properties remain available.

| Database | Local records | Same-project relations |
|---|---|---|
| Research Phases | Research phase ID | Previous phase ID is shown as text |
| Sources | Research source as `PHASE/ID` | Phase |
| Experiments | Research experiment as `PHASE/ID`, or a knowledge experiment ID | Phase, sources |
| Architecture Decisions | Knowledge decision ID or research decision as `PHASE/ID` | Phase, sources, experiments |
| Tasks | Workflow ID or milestone ID | Phase, decisions |
| Agent Handoffs | Handoff ID | Phase, tasks, decisions, sources |

Each row has an AEK key, project ID, status, summary, details, citations, and local update date. AEK sends the update date in UTC at minute precision to match Notion's stored value. Additional fields include source URL, experiment result, reversal condition, task owner, or next action, depending on the row type. AEK supplies relations from the local record's phase, task, and direct research evidence when present.

## Inspect or link offline

Run these commands from the initialized project.

```sh
aek notion schema
aek notion status
aek notion sync phase YOUR_PHASE_ID --dry-run
```

The schema, status and sync preview work offline. To run the full V2 lifecycle against a simulated Notion workspace, use `uv run --locked --extra dev pytest tests/test_notion_v2.py` from the AEK source checkout. They show what AEK would send without authenticating to Notion. `aek notion link EXISTING_PORTFOLIO_URL` records an offline portfolio link. Use `--verify` if you want to verify the link with an authorized Notion connection. Linking alone creates no remote content.

## Provision a portfolio

Create or select an internal Notion integration with permission to read, insert and update content. Share only the parent or existing portfolio selected for this project with the integration. Set `AEK_NOTION_TOKEN` via your secret manager in the shell running AEK. Keep it out of Git and out of CLI input JSON. Use read-only access for a shell that performs retrieval only.

To create and structure a new portfolio under a specific parent:

```sh
aek notion setup --parent YOUR_PARENT_PAGE_ID --approve-write
```

To add V2 under an existing portfolio:

```sh
aek notion setup --portfolio YOUR_EXISTING_PORTFOLIO_URL --approve-write
```

If the project already has a linked portfolio, run `aek notion setup --approve-write` to provision or verify the databases there. AEK checks the exact parent and ownership markers before reusing a page or database. It stops on an unexpected schema, data source or multiple matches, leaving the resources for you to review in Notion.

## Publish and retrieve

Start with a phase, then sync its sources and experiments before decisions that depend on them. Sync tasks before handoffs that refer to them. Supply additional related record keys in project-relative JSON using `--data`. Run the dry-run first to inspect fields and references.

```sh
aek notion sync phase YOUR_PHASE_ID --approve-write
aek notion sync source YOUR_PHASE_ID/YOUR_SOURCE_ID --approve-write
aek notion sync experiment YOUR_PHASE_ID/YOUR_EXPERIMENT_ID --approve-write
aek notion sync decision YOUR_DECISION_ID --approve-write
aek notion sync task YOUR_WORKFLOW_ID --approve-write
aek notion sync handoff YOUR_HANDOFF_ID --approve-write

aek notion query source --key YOUR_PHASE_ID/YOUR_SOURCE_ID --include-details
aek notion query experiment --status observed --text "simulation" --limit 5
aek notion query handoff --limit 1 --include-details
```

The query matches project, key, status, or text in Notion and requests a bounded set of properties. It returns the latest local update dates first. Use the record URL, citations, and relation links to read original material. For agents, authorize the official Notion MCP separately, and restrict searches to the registered portfolio or the V2 child and database IDs in `aek notion status`. CLI setup and sync use the REST integration. [Official Notion MCP setup](https://developers.notion.com/guides/mcp/get-started-with-mcp), [Notion data-source queries](https://developers.notion.com/reference/query-a-data-source).

## Cross-project links

List same-project references by kind and key. AEK will resolve them within the current project's compatible databases. For a different project, name the project ID and explicitly select its initialized checkout. The integration must be able to read that project's verified V2 portfolio, and the target row must already be synced. AEK saves its verified page URL as a link on the current row.

```json
{
  "references": [
    {"kind": "phase", "key": "design"},
    {"project": "prior-study", "kind": "source", "key": "baseline/paper"}
  ]
}
```

```sh
aek notion sync handoff YOUR_HANDOFF_ID --data references.json --related /path/to/prior-study --dry-run
aek notion sync handoff YOUR_HANDOFF_ID --data references.json --related /path/to/prior-study --approve-write
```

The dry-run lists references without resolving them remotely. The live command checks every selected target before the write.

## Conflicts and recovery

A row with identical managed values is returned unchanged. Updates require the current values to match the last verified local receipt. If someone edited a managed field in Notion, inspect the row and bring the local record and the intended remote values into agreement before syncing. AEK updates only the managed properties. Keep independent notes in the page body or additional properties.

After a timeout or ambiguous error, inspect `aek notion status` and the selected portfolio. Rerun the same approved setup or sync to reconcile a matching remote resource or exact row values. A confirmed rejection lets you correct the cause and try again. If a pending create has no visible match, keep the receipt and investigate the outcome in Notion. AEK blocks replay while the result is unknown. Store the local receipts with the project's private state.

Notion's REST interface does not provide a unique constraint on the AEK row key or an atomic compare-and-swap for updates. Use one writer per portfolio during provisioning and avoid concurrent changes to managed properties. AEK serializes attempts that share a local store and detects conflicts visible before each write.

For first live verification, authorize a disposable parent. Confirm the six databases and their relations in Notion, rerun setup, then sync and query a sample record twice. Verify an existing portfolio separately by selecting a test portfolio with user-created content and checking that its content is preserved.

The legacy `notion create`, `link`, `brief`, `publish`, and `reconcile` commands remain available. See [legacy portfolio and authentication setup](notion.md).
