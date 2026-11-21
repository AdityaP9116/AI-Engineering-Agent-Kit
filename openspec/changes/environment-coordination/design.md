## Decisions

Discovery collects bounded local observations. Paths and tool versions are separate from host registration, runtime verification, and manual declarations. An operator-supplied group ID identifies the shared Windows/WSL resources without recording machine names or persistent OS identifiers. An explicitly registered snapshot is an attested observation with a timestamp and expiry. Remote execution is out of scope.

Use the private project Store and the existing workflow and handoff record types. The model router continues to recommend providers and tiers. The environment router applies hard constraints before ranking and checks shared resource allocations independently of the provider.

Use native Git worktrees in a separate directory on the target OS. Bind approvals to exact repository identity, base revision, path, scope and task. Disable Git hooks and external filters for checkout. Retain the branch through cleanup and refuse any worktree with dirty or ignored files. Git metadata remains authoritative for workspace ownership and returned changes.

Preview a manual native launch with the working directory and a compact, source-linked handoff. Execution, evidence return, review and approval are explicit attestations. AEK inspects Git commits and scope before review. A copy returned to the primary Store must match the original approval and a locally available Git commit. The parent workflow retains its existing verification gates.
