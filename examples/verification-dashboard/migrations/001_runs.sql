CREATE TABLE verification_runs (
    id text PRIMARY KEY,
    owner text NOT NULL CHECK (owner IN ('Atlas', 'Beacon')),
    title text NOT NULL CHECK (length(title) > 0),
    status text NOT NULL CHECK (status IN ('queued', 'running', 'pass', 'fail')),
    evidence text NOT NULL
);

CREATE INDEX verification_runs_owner_id ON verification_runs (owner, id);
