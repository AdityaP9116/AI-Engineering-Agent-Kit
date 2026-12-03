INSERT INTO verification_runs (id, owner, title, status, evidence) VALUES
    ('VR-101', 'Atlas', 'Database migration rehearsal', 'pass', 'Synthetic schema replay completed with all checks passing.'),
    ('VR-102', 'Atlas', 'API contract compatibility', 'fail', 'Synthetic comparison found a response field mismatch.'),
    ('VR-103', 'Atlas', 'Artifact checksum verification', 'running', 'Synthetic artifact checks are in progress.'),
    ('VR-104', 'Atlas', 'Rollback recovery drill', 'queued', 'Synthetic rollback evidence will appear after the drill.'),
    ('VR-105', 'Atlas', 'Worker configuration validation', 'pass', 'Synthetic configuration matched the expected values.'),
    ('VR-106', 'Atlas', 'Dependency manifest audit', 'queued', 'Synthetic manifest is ready for review.'),
    ('VR-107', 'Atlas', 'Ingestion retry behavior', 'pass', 'Synthetic retry recovered on the second attempt.'),
    ('VR-108', 'Atlas', 'Long-running job cancellation and cleanup', 'fail', 'Synthetic cleanup left one pending job.'),
    ('VR-201', 'Beacon', 'Snapshot restore check', 'queued', 'Synthetic restore is queued.'),
    ('VR-202', 'Beacon', 'Task retry verification', 'running', 'Synthetic task retry is in progress.')
ON CONFLICT (id) DO NOTHING;
