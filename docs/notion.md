# Notion portfolios

For relational databases and selective queries, use [Notion Knowledge System V2](notion-v2.md). This guide covers the original portfolio and shared authentication.

A portfolio contains nine sections covering dashboard, research, design, engineering, experiments, roadmap, decisions, progress and deliverables. Initialization can work fully offline. A stored link or failed request is never reported as a verified remote write.

## Hosted MCP for agents

Use your native host's Notion connector, or generate the supported remote server entry with `aek init --notion-mcp`. For existing project configuration, set `notion_mcp = true` in `.aek/project.toml` after reviewing the existing host files, then run dry-run. The project endpoint is `https://mcp.notion.com/mcp`. Codex uses `.codex/config.toml` in a trusted project. Run `codex mcp login notion` from the checkout. Claude uses project `.mcp.json`. Open `/mcp` and authorize Notion. Workspace access and tool availability come from the authenticated host. [Official Notion MCP setup](https://developers.notion.com/guides/mcp/get-started-with-mcp), [Claude Code MCP scope](https://code.claude.com/docs/en/mcp).

Use the project-context and knowledge-sync skills to search the authorized portfolio first, consult source links selectively and review any write. For existing databases, inspect the actual schema in MCP before proposing a change.

## Optional CLI REST connection

Create an integration with only the necessary read or insert capabilities and share only the selected parent page with it. Expose the token as `AEK_NOTION_TOKEN` to the current shell through your approved secret manager. Keep it out of input JSON, project files, command history and logs. This token is separate from the hosted OAuth connection.

Link a portfolio you already own.

```sh
aek notion link YOUR_EXISTING_PAGE_URL
aek notion link YOUR_EXISTING_PAGE_URL --verify
aek notion status
```

Create a managed portfolio by approving a specific parent. Run `aek new-project --notion-parent YOUR_PARENT_PAGE_ID --approve-write` to combine local initialization and portfolio creation. For a project that is already initialized, use the following commands.

```sh
aek notion create --parent YOUR_PARENT_PAGE_ID --approve-write
aek notion brief research
aek notion brief "test evidence" --page YOUR_DIRECT_CHILD_PAGE_ID
aek research show YOUR_PHASE_ID
aek notion publish phase YOUR_PHASE_ID --approve-write
aek notion status
```

Publication makes a versioned child page inside a portfolio created by AEK. Changes to the local phase or handoff yield a new revision. A linked existing portfolio can be read. CLI publishing and automatic restructuring are unavailable on manually linked pages. The reader returns budgeted first-level excerpts from the portfolio or a direct child, with edit times and a pagination cap. Fetch original source links before relying on technical claims.

A pending receipt means AEK attempted a create and cannot prove if it succeeded. Find the exact page with the pending title under the recorded parent in Notion, then run `aek notion reconcile OPERATION_ID EXISTING_PAGE_URL`. It will verify both title and parent before recording the remote ID. If there is no matching page, investigate before intentionally initiating a replacement. AEK does not replay ambiguous writes. Keep the local receipts when moving or restoring a project.
