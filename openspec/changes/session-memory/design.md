## Decisions

Native agent working context stays in its host. AEK stores episodic records with an explicit untrusted-evidence label in its existing private Store. Existing AEK knowledge and handoffs remain the reviewed engineering layer. Notion V2 remains the durable, separately authorized layer.

The local implementation has fixed-size structured intake, project and Git identity checks, explicit approved policy, bounded status and search, and deterministic summaries. An opt-in workflow capture path emits allowlisted lifecycle facts without prompts, tool arguments, raw command output or background collection. External MCP records enter only through a reviewed portable envelope. No upstream database, host configuration or credentials are read by this adapter.

Records have exact content fingerprints. The store aggregates repeated observations within a session, preserves supersession links and flags Git revision mismatch. Session summaries reference observations and record a reviewed outcome. Policy changes bind the previous policy, deletion previews bind exact records, and knowledge promotion binds the current Git revision and reviewed evidence. Notion receives records only through its existing workflow.

Cross-environment transfer uses explicit export and reimport into a separate native checkout. Related-project search requires an explicit source and a matching source allowlist. Expired or newly excluded data stays out of retrieval and can be removed with an approved retention operation. Logical deletion covers the selected local records and dependent summaries. Exports and backups are external to that operation.

## Verification

Use identical offline scenarios with and without episodic retrieval. Record recall, unrelated results, latency, estimated context and storage. Verify identity isolation, approval freshness, idempotency, interrupted batches, current Git evidence, exclusion, retention and safe fallback on Windows and Ubuntu. Test generated adapters without requiring native model execution.
