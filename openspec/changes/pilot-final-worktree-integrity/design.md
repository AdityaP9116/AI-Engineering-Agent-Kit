## Context

Static reconstruction validates the submitted patch but does not observe the original trial index, worktree or protected metadata.

## Decisions

- Record the baseline repository metadata and workspace identity at preparation. Compare the stopped checkout with the independently reconstructed candidate.
- Inspect the trial index in a trusted temporary repository. Read the trial files and Git metadata as bounded data. Require a single-parent detached candidate, protected scaffold and metadata, and no unapproved files in the checkout.
- Keep build output in explicitly designated scratch outside the checkout. Record only exact exceptions. Preserve Arm D’s existing trial-local SQLite path as bounded runtime data, with hash-only evidence and its original mode. Keep the reviewer paths disjoint from the checkout and build scratch.
- Store a content-addressed inspection. Require a fresh matching inspection and recheck at verified import. Reverification uses sealed artifacts and the pinned source without the trial checkout.
- Preserve incomplete and failed outcomes with their limitations. An operator confirms subprocesses have stopped. AEK inspects the filesystem and does not attest to historical writes that were reverted.
