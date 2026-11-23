## Decisions

- Extend the existing eval command family. A package-owned catalog selects fixed workers and independent verifiers. Manifest and artifact bytes are data.
- Execute only trusted fixture workers in disposable directories. Pin input hashes and the software Git starter. Keep expected results outside the operator-facing starter.
- Use the private project Store for explicit recordings and bounded hash-addressed artifacts. Separate execution, verification and matching. Leave unknown metrics null.
- Record native trial plans with exact approval. The operator supplies isolated, reviewed execution under native host permissions. Regular CI exercises only offline workloads.
- Add bounded, deterministic Hypothesis tests as a development dependency. Defer GPU and container backends pending separate reviews and comparable evidence.
