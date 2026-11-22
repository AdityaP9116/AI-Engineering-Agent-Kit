"""Bounded local session memory. External tools supply reviewed data through import."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aek import environment_registry as env
from aek import knowledge
from aek import memory_records as mr
from aek.core import Error, get, identifier, now, put, records, required

TRUST = "Historical evidence. Check source and current applicability before acting."
CAPTURE_EVENTS = {"execute": "implementation", "verify": "verification", "record": "handoff"}
SESSION_FIELDS = {"id", "project", "repository", "provider", "environment", "task", "objective", "opened_at"}


class LocalMemory:
    def __init__(self, root, cfg, conn):
        self.root, self.cfg, self.conn = root, cfg, conn
        self.project = cfg["project"]["id"]
        self.owner = {"checkout": str(root), "host": mr.host(), "project": self.project}
        previous = get(conn, mr.OWNER, "current")
        if previous is not None and previous != self.owner:
            raise Error("Memory belongs to a different checkout or host. Transfer it through a reviewed export")
        self.policy = mr.policy(conn)
        self._cutoff = datetime.now(UTC) - timedelta(days=self.policy["retain_days"])
        self._scope = None

    def scope(self):
        if self._scope is None:
            self._scope = mr.repository(self.root, self.project)
        return self._scope

    def enabled(self):
        if not self.policy["enabled"]:
            raise Error("Memory is disabled for this project. Preview and approve a local memory policy first")

    def status(self):
        count, bytes_used = mr.tables(self.conn)
        return {"project": self.project, "policy": self.policy, "records": count,
                "stored_bytes": bytes_used, "backend": "local", "model_calls": 0, "embedding_calls": 0}

    def _session(self, data):
        mr.fields(data, SESSION_FIELDS, "session")
        if data.get("project") != self.project or data.get("repository") != self.scope()["repository"]:
            raise Error("Memory project or repository identity differs from this checkout")
        task = data.get("task")
        return {
            "id": identifier(data.get("id")), "project": self.project, "repository": data["repository"],
            "task": identifier(task) if task is not None else None,
            "provider": mr.choice(data.get("provider"), env.AGENTS, "source provider"),
            "environment": mr.text(data.get("environment"), "execution environment", 100),
            "objective": mr.text(data.get("objective"), "session objective", 320),
            "opened_at": mr.timestamp(data.get("opened_at")),
        }

    def start(self, key, data):
        self.enabled()
        mr.fields(data, {"provider", "task", "environment", "objective"}, "session start")
        mr.choice(data.get("provider"), self.cfg["project"]["providers"], "project provider")
        scope = self.scope()
        task = identifier(data["task"]) if data.get("task") is not None else None
        if task is not None:
            required(self.conn, "workflow", task)
            if any(row["task"] == task and row["state"] == "active" for row in records(self.conn, mr.SESSION)):
                raise Error("Finish the active memory session for this workflow before creating another")
        requested = data.get("environment")
        environment = mr.host()
        if requested is not None:
            target = required(self.conn, env.KIND, identifier(requested))
            if (
                not env.fresh(target) or f"{target['os']}-{target['kind']}" != environment
                or target["repository"]["identity"] != scope["repository"]
                or Path(target["repository"]["path"]) != self.root
            ):
                raise Error("Select a fresh registered environment for this checkout")
            environment = f"{environment}/{requested}"
        value = self._session(data | scope_ids(scope) | {"id": key, "environment": environment, "opened_at": now()})
        prior = get(self.conn, mr.SESSION, value["id"])
        if prior is not None:
            raise Error("Memory session ID already exists. Use resume or select a new ID")
        return mr.bounded_put(self.conn, self.policy, mr.SESSION, value["id"], value | {"state": "active"})

    def sessions(self):
        self.enabled()
        rows = [row for row in records(self.conn, mr.SESSION) if self._visible_session(row)]
        return {"sessions": sorted(rows, key=lambda row: (row["opened_at"], row["id"]), reverse=True)[:32],
                "total": len(rows), "trust": TRUST}

    def _visible_session(self, row):
        return self.retained(row["opened_at"]) and row["repository"] == self.scope()["repository"]

    def retained(self, at):
        return datetime.fromisoformat(at) >= self._cutoff

    def session(self, key):
        self.enabled()
        row = required(self.conn, mr.SESSION, identifier(key))
        if not self._visible_session(row):
            raise Error("Memory session has expired or belongs to a different Git repository")
        return row

    def resume(self, key, query):
        session = self.session(key)
        task = get(self.conn, "workflow", session["task"]) if session["task"] else None
        return {
            "session": session, "git": self.scope(), "snapshot": knowledge.brief(self.cfg, self.conn, level=1),
            "workflow": {k: task[k] for k in ("id", "stage", "criteria", "change")} if task else None,
            "summary_refs": [{"id": row["id"], "outcome": row["data"]["outcome"]}
                             for row in records(self.conn, mr.SUMMARY) if row["session"] == key
                             and self.retained(row["closed_at"])],
            "context": self.context(query or session["objective"], session=key),
        }

    def _check_import_dependencies(self, rows):
        ids = {row["id"] for row in rows}
        for row in rows:
            for key in row["supersedes"]:
                if key in ids:
                    continue
                prior = get(self.conn, mr.OBSERVATION, key)
                if prior is None or scope_ids(prior) != scope_ids(row):
                    raise Error(f"Observation {row['id']} requires superseded observation {key}. "
                                "Include it in the reviewed import or import it first")

    def _store_observations(self, rows):
        counts = {"new": 0, "aggregated": 0, "unchanged": 0}
        for row in rows:
            key = row["id"]
            prior = get(self.conn, mr.OBSERVATION, key)
            dates = sorted(set(row["events"]) | set(prior["events"] if prior else ()))
            if len(dates) > mr.BATCH:
                raise Error("Repeated-event limit reached for this observation")
            updated = row | {"events": dates}
            if prior and prior.get("superseded"):
                updated["superseded"] = True
            if updated == prior:
                counts["unchanged"] += 1
                continue
            mr.bounded_put(self.conn, self.policy, mr.OBSERVATION, key, updated, previous=prior)
            counts["aggregated" if prior else "new"] += 1
        return counts

    def import_data(self, data, approval):
        self.enabled()
        mr.fields(data, {"schema", "reviewed_by", "session", "sessions", "observations", "summaries"}, "memory import")
        if type(data.get("schema")) is not int or data["schema"] != 1:
            raise Error("Unsupported memory import schema")
        reviewer = mr.text(data.get("reviewed_by"), "import reviewer", 100)
        observations = mr.items(data.get("observations", []), mr.BATCH, "observations")
        pending_sessions, summaries = {}, []
        portable = "sessions" in data
        if portable:
            if "session" in data:
                raise Error("Use either an existing session ID or a portable session list")
            for identity in mr.items(data["sessions"], mr.BATCH, "portable sessions"):
                row = self._session(identity)
                if not self.retained(row["opened_at"]):
                    raise Error("Portable session exceeds the current retention period")
                prior = get(self.conn, mr.SESSION, row["id"])
                if prior and row != session_identity(prior):
                    raise Error("Portable session ID conflicts with an existing session")
                if row["id"] in pending_sessions:
                    raise Error("Duplicate portable session ID")
                pending_sessions[row["id"]] = row
            rows = [self._portable_row(item, pending_sessions) for item in observations]
            for item in mr.items(data.get("summaries", []), mr.BATCH, "summaries"):
                mr.fields(item, {"session", "data", "closed_at", "id"}, "portable summary")
                key = identifier(item.get("session"))
                if key not in pending_sessions:
                    raise Error("Portable summaries require their source session")
                closed_at = mr.timestamp(item.get("closed_at"))
                if not self.retained(closed_at):
                    raise Error("Portable summary exceeds the current retention period. Export a fresh selection")
                normalized = self._summary(pending_sessions[key], item.get("data"), closed_at)
                if normalized["id"] != item.get("id"):
                    raise Error("Portable summary fingerprint differs from its content")
                summaries.append(normalized)
        else:
            if "summaries" in data:
                raise Error("Summaries are imported only with a portable session")
            session = self.session(data.get("session"))
            if session["state"] != "active":
                raise Error("Use an active local session for reviewed manual observations")
            scope = self.scope() | {"observed_at": session["opened_at"]}
            rows = [mr.observation(self.root, self.policy, session, scope, item) for item in observations]
            if any(row["source"]["backend"] == "aek-workflow" for row in rows):
                raise Error("AEK workflow event provenance is assigned by automatic capture")
        if not rows and not summaries:
            raise Error("Select reviewed observations or summaries to import")
        if any(not all(self.retained(at) for at in row["events"]) for row in rows):
            raise Error("Observation exceeds the current retention period")
        self._check_import_dependencies(rows)
        content = {"rows": rows, "sessions": pending_sessions, "summaries": summaries}
        preview = mr.manifest("import", self.project, repository=self.scope()["repository"], policy=self.policy,
                              reviewed_by=reviewer, selection=mr.digest(content), ids=[row["id"] for row in rows],
                              summaries=[row["id"] for row in summaries])
        if approval is None:
            return preview
        mr.approve(preview, approval)
        for key, session in pending_sessions.items():
            if not get(self.conn, mr.SESSION, key):
                mr.bounded_put(self.conn, self.policy, mr.SESSION, key, session | {"state": "imported"})
        result = self._store_observations(rows)
        for summary in summaries:
            self._store_summary(summary)
        return preview | result

    def _portable_row(self, data, sessions):
        if not isinstance(data, dict):
            raise Error("Use portable observation objects")
        data = dict(data)
        superseded = data.pop("superseded", False)
        if type(superseded) is not bool:
            raise Error("Portable supersession flag must be a boolean")
        key = identifier(data.get("session"))
        if key not in sessions:
            raise Error("Portable observations require their source session")
        dates = sorted({mr.timestamp(at) for at in mr.items(data.get("events"), mr.BATCH, "event timestamps")})
        if not dates:
            raise Error("A portable observation requires an event timestamp")
        scope = {"observed_at": dates[0]}
        meta = {"id", "events", "session", "project", "repository", "provider", "environment", "task"}
        row = mr.observation(self.root, self.policy, sessions[key], scope,
                             {name: value for name, value in data.items() if name not in meta})
        row["events"] = dates
        if row != data:
            raise Error("Portable observation metadata or fingerprint differs from its content")
        row["events"] = [at for at in dates if self.retained(at)]
        if not row["events"]:
            raise Error(f"Observation {row['id']} has no retained events. Export a fresh selection")
        if superseded:
            row["superseded"] = True
        return row

    def _summary(self, session, data, closed_at):
        mr.fields(data, {"outcome", "completed", "findings", "failed_attempts", "verification",
                         "remaining", "commits", "next_action", "observations"}, "summary")
        outcome = mr.choice(data.get("outcome"), ("completed", "interrupted"), "session outcome")
        refs = sorted({mr.fingerprint(key) for key in mr.items(data.get("observations", []), 12, "observation IDs")})
        lists = ("completed", "findings", "failed_attempts", "verification", "remaining")
        summary = {field: [mr.text(value, field, 260) for value in mr.items(data.get(field, []), 6, field)]
                   for field in lists}
        commits = [mr.source_ref(self.root, f"git:{commit}", self.policy)
                   for commit in mr.items(data.get("commits", []), 6, "commits")]
        if outcome == "completed" and not summary["verification"]:
            raise Error("A completed session summary requires an explicit verification report")
        summary |= {"outcome": outcome, "commits": [ref[4:] for ref in commits], "observations": refs,
                    "next_action": mr.text(data.get("next_action"), "next action", 240)}
        return {"id": mr.digest({"session": session["id"], "data": summary}), "data": summary,
                "session": session["id"], "closed_at": closed_at}

    def _store_summary(self, summary):
        for key in summary["data"]["observations"]:
            row = self.observation(key)
            if row["session"] != summary["session"]:
                raise Error("Summary references must belong to the same session")
        prior = get(self.conn, mr.SUMMARY, summary["id"])
        if prior:
            return prior
        if any(row["session"] == summary["session"] for row in records(self.conn, mr.SUMMARY)):
            raise Error("Session summary conflicts with an existing recorded outcome")
        return mr.bounded_put(self.conn, self.policy, mr.SUMMARY, summary["id"], summary)

    def summarize(self, key, data):
        session = self.session(key)
        value = self._summary(session, data, now())
        if session["state"] != "active":
            previous = get(self.conn, mr.SUMMARY, value["id"])
            if previous:
                return previous
            raise Error("This session is closed. Start a new session instead of rewriting its outcome")
        if (session["task"] and value["data"]["outcome"] == "completed"
            and required(self.conn, "workflow", session["task"])["stage"] != "COMPLETE"):
            raise Error("Finish the linked workflow or record an interrupted session")
        result = self._store_summary(value)
        mr.bounded_put(self.conn, self.policy, mr.SESSION, key,
                       session | {"state": "closed", "outcome": value["data"]["outcome"]}, previous=session)
        return result

    def _eligible(self, row):
        if row["project"] != self.project or row["repository"] != self.scope()["repository"]:
            return False
        session = get(self.conn, mr.SESSION, row["session"])
        if not session or not self._visible_session(session):
            return False
        if (
            row["category"] not in self.policy["categories"] or not self.retained(row["events"][-1])
            or row["source"]["backend"] == "claude-mem" and not self.policy["allow_claude_mem_import"]
        ):
            return False
        try:
            for path in row["files"]:
                mr.safe_ref(self.root, path, self.policy)
            for ref in row["evidence"]:
                mr.source_ref(self.root, ref, self.policy)
        except (Error, OSError):
            return False
        return True

    def visible(self):
        self.enabled()
        return [row for row in records(self.conn, mr.OBSERVATION) if self._eligible(row)]

    def observation(self, key):
        self.enabled()
        row = required(self.conn, mr.OBSERVATION, mr.fingerprint(key))
        if not self._eligible(row):
            raise Error("Observation is expired, excluded or outside the active repository")
        return row

    def freshness(self, row, superseded):
        if row["id"] in superseded:
            return "superseded"
        if row["verification"] in {"contradicted", "rejected"}:
            return row["verification"]
        if row["revision"] != self.scope()["revision"]:
            return "stale-revision"
        if row["files"] and self._dirty(row["files"]):
            return "working-tree-changed"
        return "current-revision"

    def _dirty(self, paths):
        try:
            return bool(env.git(self.root, "--literal-pathspecs", "status", "--porcelain=v1", "-z",
                                "--no-renames", "--untracked-files=all", "--", *paths))
        except (Error, OSError):
            return True

    def show(self, key):
        row = self.observation(key)
        return row | {"freshness": self.freshness(row, self._superseded()), "occurrences": len(row["events"]),
                      "retention_days": self.policy["retain_days"], "trust": TRUST}

    def _superseded(self):
        repository = self.scope()["repository"]
        superseded = set()
        for row in records(self.conn, mr.OBSERVATION):
            if row["repository"] == repository and row["project"] == self.project:
                superseded.update(row["supersedes"])
                if row.get("superseded"):
                    superseded.add(row["id"])
        return superseded

    def ranked(self, query, *, session=None, task=None, file=None, symbol=None, category=None,
               revision=None, since=None, limit=10):
        self.enabled()
        if query:
            mr.text(query, "search query", 320)
        terms = set(knowledge.WORDS.findall(query.casefold()))
        rows = self.visible()
        superseded = self._superseded()
        filters = {"session": session, "task": task, "category": category, "revision": revision}
        before = mr.timestamp(since) if since is not None else None
        scored = []
        for row in rows:
            if any(value is not None and row[field] != value for field, value in filters.items()):
                continue
            if (file and file not in row["files"]) or (symbol and symbol not in row["symbols"]):
                continue
            if before and row["events"][-1] < before:
                continue
            terms_in_row = set(knowledge.WORDS.findall(" ".join(
                (row["summary"], row["category"], *row["files"], *row["symbols"]),
            ).casefold()))
            score = len(terms & terms_in_row)
            if score or not terms:
                scored.append((score, row))
        scored.sort(key=lambda entry: (entry[0], entry[1]["events"][-1], entry[1]["id"]), reverse=True)
        return [(score, self._reference(row, superseded)) for score, row in scored[:limit]]

    def _reference(self, row, superseded):
        return {key: row[key] for key in ("id", "project", "session", "category", "verification")} | {
            "observed_at": row["events"][-1], "occurrences": len(row["events"]),
            "excerpt": row["summary"][:160], "freshness": self.freshness(row, superseded),
        }

    def context(self, query, *, budget=None, session=None):
        brief = knowledge.brief(self.cfg, self.conn, query, budget=budget)
        remaining = max(0, brief["budget_estimate"] - brief["selected_tokens_estimate"])
        episodes = select([result for _, result in self.ranked(query, session=session, limit=10)], remaining, 10)
        return brief | {"episodes": episodes, "episodic_tokens_estimate": knowledge.estimated_tokens(episodes) if episodes else 0,
                        "episodic_trust": TRUST}

    def export(self, ids, session, reviewer):
        self.enabled()
        reviewer = mr.text(reviewer, "export reviewer", 100)
        if bool(ids) == bool(session):
            raise Error("Select explicit observation IDs or one session for export")
        rows = [self.observation(key) for key in dict.fromkeys(ids)] if ids else [
            row for row in self.visible() if row["session"] == session
        ]
        mr.items(rows, mr.BATCH, "selected export rows")
        selected = {row["id"] for row in rows}
        superseded = self._superseded() if rows else set()
        portable = []
        for row in rows:
            for key in row["supersedes"]:
                if key in selected:
                    continue
                prior = get(self.conn, mr.OBSERVATION, key)
                if prior is None or not self._eligible(prior):
                    raise Error(f"Cannot export observation {row['id']}: dependency {key} is missing, expired, "
                                "or excluded. Select observations with available dependencies")
                raise Error(f"Observation {row['id']} requires superseded observation {key}. "
                            "Use --id for each record and review the complete selection")
            item = row | {"events": [at for at in row["events"] if self.retained(at)]}
            if row["id"] in superseded:
                item["superseded"] = True
            portable.append(item)
        summaries = [row for row in records(self.conn, mr.SUMMARY) if row["session"] == session
                     and self.retained(row["closed_at"])
                     and set(row["data"]["observations"]) <= selected]
        used = sorted({row["session"] for row in rows + summaries})
        if not used:
            raise Error("No eligible observations or summaries matched the export")
        return {"schema": 1, "reviewed_by": reviewer, "observations": portable, "summaries": summaries,
                "sessions": [session_identity(self.session(key)) for key in used]}

    def deletion(self, ids, session, expired, approval):
        if sum(bool(value) for value in (ids, session, expired)) != 1:
            raise Error("Select observation or summary IDs, one session, or expired records")
        known = self.scope()["repository"]
        sessions = {row["id"]: row for row in records(self.conn, mr.SESSION) if row["repository"] == known}
        observations = {row["id"]: row for row in records(self.conn, mr.OBSERVATION)
                        if row["repository"] == known and row["project"] == self.project}
        summaries = {row["id"]: row for row in records(self.conn, mr.SUMMARY) if row["session"] in sessions}
        if session and session not in sessions:
            raise Error("Unknown session in this repository")
        if any(mr.fingerprint(key) not in observations and key not in summaries for key in ids):
            raise Error("Unknown observation or summary in this repository")
        session_ids = {session} if session else {
            key for key, row in sessions.items() if expired and not self.retained(row["opened_at"])
        }
        observations_to_remove = {
            key: row for key, row in observations.items()
            if key in ids or row["session"] in session_ids or (expired and not self.retained(row["events"][-1]))
        }
        summaries_to_remove = {
            key: row for key, row in summaries.items()
            if key in ids or row["session"] in session_ids or set(row["data"]["observations"]) & observations_to_remove.keys()
            or (expired and not self.retained(row["closed_at"]))
        }
        choices = {mr.SESSION: {key: sessions[key] for key in session_ids},
                   mr.OBSERVATION: observations_to_remove, mr.SUMMARY: summaries_to_remove}
        preserve = {
            key: observations[key] for row in observations_to_remove.values() for key in row["supersedes"]
            if key in observations and key not in observations_to_remove and not observations[key].get("superseded")
        }
        preview = mr.manifest("delete", self.project, repository=known,
                              selection=mr.digest({"delete": choices, "preserve": preserve}),
                              records={kind: sorted(rows) for kind, rows in choices.items()},
                              preserve_supersession=sorted(preserve))
        if approval is not None:
            mr.approve(preview, approval)
            for kind, selected in choices.items():
                self.conn.executemany("DELETE FROM records WHERE kind=? AND id=?", [(kind, key) for key in selected])
            # Keep only a flag on each surviving predecessor. No deleted content or successor ID is copied.
            for key, row in preserve.items():
                put(self.conn, mr.OBSERVATION, key, row | {"superseded": True}, replace=True)
        return preview | {"applied": approval is not None}

    def promote(self, key, data, approval):
        row = self.show(key)
        if row["freshness"] != "current-revision":
            raise Error("Review and record current evidence before promoting historical observations")
        mr.fields(data, {"id", "record", "reviewed_by"}, "promotion")
        target = identifier(data.get("id"))
        reviewer = mr.text(data.get("reviewed_by"), "promotion reviewer", 100)
        value = dict(mr.fields(data.get("record"), {"kind", "title", "summary", "sources", "confidence", "basis",
                                                   "alternatives", "reversal_conditions", "method", "baseline",
                                                   "metric", "conditions", "safety_constraints", "result"},
                               "promoted knowledge"))
        kind = mr.choice(value.get("kind"), ("knowledge", "finding", "decision", "experiment"), "knowledge kind")
        value["title"] = mr.text(value.get("title"), "reviewed title", 180)
        value["summary"] = mr.text(value.get("summary"), "reviewed claim", 480)
        for field in knowledge.RECORD_FIELDS[kind]:
            value[field] = mr.text(value.get(field), field, 400)
        if kind == "experiment":
            value["result"] = mr.text(value.get("result"), "observed result", 400)
        refs = [mr.source_ref(self.root, ref, self.policy)
                for ref in mr.items(value.get("sources", []), 8, "reviewed sources")]
        if not refs or not all(self._verifiable(ref) for ref in refs):
            raise Error("Promotion requires existing validated AEK evidence or a clean current Git artifact")
        signature = normalized(value["summary"])
        for known in records(self.conn, "knowledge"):
            if known["id"] == target or normalized(known["summary"]) == signature:
                raise Error("An equivalent knowledge record or the requested knowledge ID already exists")
        value |= {"status": "validated", "sources": list(dict.fromkeys([*refs, f"aek:memory/{key}"]))}
        if kind == "decision":
            value["approved_by"] = reviewer
        # Check existing knowledge schema in a disposable transaction scope even for previews.
        self.conn.execute("SAVEPOINT memory_promotion")
        try:
            knowledge.knowledge(self.conn, target, value)
        finally:
            self.conn.execute("ROLLBACK TO memory_promotion")
            self.conn.execute("RELEASE memory_promotion")
        preview = mr.manifest("promote", self.project, repository=row["repository"], revision=row["revision"],
                              observation=key, reviewed_by=reviewer, target=target, record=value)
        if approval is None:
            return preview
        mr.approve(preview, approval)
        return knowledge.knowledge(self.conn, target, value)

    def _verifiable(self, ref):
        if ref.startswith("aek:knowledge/"):
            row = get(self.conn, "knowledge", identifier(ref.removeprefix("aek:knowledge/")))
            return bool(row and row["status"] == "validated")
        if ref.startswith("git:"):
            revision, sep, path = ref[4:].partition("#")
            if not sep or revision != self.scope()["revision"] or self._dirty([path]):
                return False
            tree = env.git(self.root, "--literal-pathspecs", "ls-tree", "-z", revision, "--", path)
            return tree.startswith(("100644 blob ", "100755 blob "))
        return False


def scope_ids(scope):
    return {key: scope[key] for key in ("project", "repository")}


def session_identity(row):
    return {name: row[name] for name in SESSION_FIELDS}


def normalized(text):
    return " ".join(text.casefold().split())


def select(rows, budget, limit):
    selected, cost = [], 0
    for row in rows:
        tokens = knowledge.estimated_tokens(row)
        # Bound the serialized array, including separators.
        if cost + tokens + 2 <= budget:
            selected.append(row)
            cost += tokens + 1
        if len(selected) == limit:
            break
    return selected


def capture_workflow(root, cfg, store, action, workflow):
    """Called after the engineering transaction commits. Copy fixed facts only."""
    if action not in CAPTURE_EVENTS:
        return
    try:
        if not mr.native(root):
            return
        with store.transaction(write=False) as conn:
            if not mr.policy(conn)["capture"]:
                return
        with store.transaction() as conn:
            backend = LocalMemory(root, cfg, conn)
            category = CAPTURE_EVENTS[action]
            if action == "verify" and workflow["stage"] != "REVIEW":
                category = "verification-failure"
            if not backend.policy["enabled"] or not backend.policy["capture"] or category not in backend.policy["categories"]:
                return
            matches = [row for row in records(conn, mr.SESSION) if row["state"] == "active"
                       and row["task"] == workflow["id"] and row["environment"].split("/")[0] == mr.host()]
            if len(matches) != 1:
                return
            session = backend.session(matches[0]["id"])
            event = workflow["history"][-1]
            if event["event"] != action:
                return
            facts = {"execute": "Implementation recorded.", "record": "Reviewed workflow handoff recorded.",
                     "verify": "Workflow verification passed." if category == "verification"
                     else "Workflow verification failed. Review recorded diagnostic evidence."}
            ref = f"aek:workflow/{workflow['id']}"
            row = mr.observation(root, backend.policy, session, backend.scope() | {"observed_at": event["at"]}, {
                "category": category, "summary": facts[action], "evidence": [ref],
                "source": {"backend": "aek-workflow"},
            })
            backend._store_observations([row])
    except (Error, OSError, sqlite3.Error):
        # The workflow already committed; optional capture cannot change its outcome.
        return {"state": "skipped", "reason": "Memory capture was unavailable or outside the approved budget"}
    return {"state": "recorded", "id": row["id"]}
