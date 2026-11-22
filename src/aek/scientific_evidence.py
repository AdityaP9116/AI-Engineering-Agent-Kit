"""Current evidence checks alongside immutable research reviews."""

from aek import research_corpus as corpus
from aek import scientific_records as science
from aek.core import get


class EvidenceReview:
    """Check local artifacts once for one phase and one command."""

    def __init__(self, root, conn, phase):
        self.root = root
        self.conn = conn
        self.phase = phase
        self.document_states = {}
        self.checks = {}

    def record(self, key):
        return get(self.conn, "research", f"{self.phase}/{key}")

    def _source_issue(self, source, citation=None):
        if source is None or source["kind"] != "source":
            return "source-unavailable"
        state = science.required_status(self.conn, source)
        if state not in science.CITABLE_STATES:
            return state
        bibliography = source.get("bibliography", {})
        if bibliography.get("access") == "restricted":
            return "source-restricted"
        if citation is not None:
            if bibliography.get("access") == "abstract-only" and citation.get("coverage") != "abstract":
                return "source-coverage-restricted"
            if bibliography.get("version", citation["version"]) != citation["version"]:
                return "source-version-changed"
            if source["reference"] != citation["reference"]:
                return "source-reference-changed"
            if citation.get("source_status_at_review") == "metadata-verified" and state != "metadata-verified":
                return "source-verification-unavailable"
        return None

    def passage(self, passage, source):
        """Annotate an excerpt whose current artifact bytes have already been checked."""
        issue = self._source_issue(source, passage)
        return passage | {
            "source_citation_state": science.required_status(self.conn, source),
            "evidence_freshness": {
                "state": "historical-only" if issue else "current",
                "issues": [{"source": source["id"], "reason": issue}] if issue else [],
            },
        }

    def _document_issue(self, citation):
        key = citation["document"]
        row = get(self.conn, corpus.DOCUMENT, f"{self.phase}/{key}")
        if row is None:
            return "document-unavailable"
        if (row["source"], row["version"], row["extract"]["sha256"]) != (
            citation["source"], citation["version"], citation["sha256"],
        ):
            return "document-version-changed"
        if key not in self.document_states:
            self.document_states[key] = corpus.document_freshness(self.root, row)
        state = self.document_states[key]
        if state != "current":
            return f"document-{state}"
        location = citation["location"]
        if not any(part["location"] == location and citation["text"] in part["text"] for part in row["passages"]):
            return "excerpt-unavailable"
        return None

    def _finding(self, row):
        issues = []
        cited_sources = set()
        for citation in row.get("scientific", {}).get("citations", []):
            source = citation["source"]
            cited_sources.add(source)
            source_issue = self._source_issue(self.record(source), citation)
            if source_issue:
                issues.append({"source": source, "reason": source_issue})
            document_issue = self._document_issue(citation)
            if document_issue:
                issues.append({"document": citation["document"], "reason": document_issue})
        for key in row["evidence"]:
            if key in cited_sources:
                continue
            linked = self.record(key)
            if linked is None:
                issues.append({"record": key, "reason": "evidence-unavailable"})
            elif linked["kind"] == "source":
                if reason := self._source_issue(linked):
                    issues.append({"source": key, "reason": reason})
            elif (state := self.check(linked)) and state["state"] == "historical-only":
                issues.append({"record": key, "reason": "linked-evidence-historical"})
        return issues

    def _result(self, row):
        evidence = row["verification"]
        state = corpus.artifact_freshness(self.root, evidence["artifact"])
        if state != "current":
            return [{"record": row["id"], "reason": f"result-artifact-{state}"}]
        prior = evidence.get("reproduces")
        if prior:
            previous = self.record(prior)
            state = self.check(previous) if previous else None
            if not state or state["state"] != "current":
                return [{"record": prior, "reason": "prior-result-historical"}]
        return []

    def check(self, row):
        key = row["id"]
        if key not in self.checks:
            if row["kind"] == "finding":
                issues, reviewed = self._finding(row), "scientific" in row
            elif row["kind"] == "result" and "verification" in row:
                issues, reviewed = self._result(row), True
            elif row["kind"] == "source":
                reason = self._source_issue(row)
                issues, reviewed = ([{"source": key, "reason": reason}] if reason else []), False
            else:
                issues, reviewed = [], False
            state = "historical-only" if issues else "current"
            self.checks[key] = {"state": state, "issues": issues} if reviewed or issues else None
        return self.checks[key]

    def annotate(self, row):
        state = self.check(row)
        return row | {"evidence_freshness": state} if state else row
