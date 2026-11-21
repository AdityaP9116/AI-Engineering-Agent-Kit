"""Repeatable local behavior scenarios with simulated external systems."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from aek import installation, knowledge, notion, research, routing, workflow
from aek.core import Error, Store, settings


def _start(conn, root):
    key = "kernel"
    workflow.create(conn, key, "Diagnose kernel output mismatch", ["matches reference"], {"category": "debugging"})
    workflow.advance(conn, root, key, "understand", {"scope": "Odd feature dimensions"})
    workflow.advance(conn, root, key, "diagnose", {
        "observation": "Odd columns fail", "hypothesis": "Tail indexing",
        "experiment": "Compare widths 32 and 33", "result": "Only width 33 diverges",
        "evidence": "git:fixtures/kernel-width.log",
    })
    workflow.advance(conn, root, key, "plan", {"steps": ["Fix the tail mask"]})
    return workflow.advance(conn, root, key, "execute", {
        "summary": "Applied a simulated tail fix", "artifacts": ["git:fixtures/tail.patch"],
    })


def cuda(root, store):
    with store.transaction() as conn:
        _start(conn, root)
        workflow.advance(conn, root, "kernel", "verify", {
            "results": {"matches reference": {"passed": True, "evidence": "simulated reference check"}},
        })
        workflow.advance(conn, root, "kernel", "review", {
            "reviewer": "fixture", "disposition": "accepted", "evidence": "Reviewed boundary sizes",
        })
        knowledge.handoff(conn, "kernel-handoff", {
            "task_id": "kernel", "objective": "Fix CUDA tail masking", "next_action": "Benchmark on a GPU",
            "tests": ["Simulated reference result"],
        })
        result = workflow.advance(conn, root, "kernel", "record", {
            "handoff": "kernel-handoff", "summary": "Recorded evidence",
        })
    return {"passed": result["stage"] == "COMPLETE", "iterations": result["attempt"], "verification": "simulated"}


def nmr(root, store):
    with store.transaction() as conn:
        key = "nmr"
        research.new_phase(conn, key, {
            "objective": "Review low-field NMR measurement feasibility",
            "questions": ["How might temperature drift affect baseline stability?"],
        })
        research.add_item(conn, key, "source", "fixture", {
            "title": "Synthetic methods fixture", "reference": "git:fixtures/nmr-protocol.md",
            "method": "Protocol comparison", "limitations": "Synthetic evidence",
        })
        research.advance(conn, key, {"next_action": "Record candidate mechanisms"})
        research.add_item(conn, key, "hypothesis", "drift", {
            "claim": "Temperature drift could affect repeatability",
            "prediction": "Repeat scans drift with temperature", "falsifier": "Stable repeated baseline",
        })
        research.add_item(conn, key, "finding", "expectation", {
            "claim": "A drift control would support interpretation", "basis": "theory",
            "confidence": "low", "limitations": "Fixture only", "evidence": ["fixture"],
        })
        research.advance(conn, key, {"next_action": "Evaluate prerequisites"})
        research.advance(conn, key, {
            "next_action": "Synthesize evidence", "experiment_disposition": "No laboratory measurements in fixture",
        })
        phase = research.advance(conn, key, {
            "next_action": "Plan a separately authorized laboratory phase", "synthesis": "Study drift controls",
            "limitations": "No observed measurements", "confidence": "low", "evidence": ["expectation"],
        })
        research.new_phase(conn, "nmr-followup", {
            "objective": "Plan drift controls", "questions": ["Which controls are practical?"], "previous": key,
        })
    return {"passed": phase["stage"] == "COMPLETE", "verification": "theoretical fixture only"}


class PortfolioFixture:
    parent = str(UUID(int=1))
    child = str(UUID(int=2))

    def __init__(self):
        self.calls = 0
        self.created = None

    def page(self, key):
        self.calls += 1
        if key == self.parent:
            return {"id": key, "url": f"https://www.notion.so/{key}"}
        if key == self.child and self.created is not None:
            return self.created
        raise Error("Page unavailable in fixture")

    def create(self, parent, title, children):
        self.calls += 1
        self.created = {
            "id": self.child, "url": f"https://www.notion.so/{self.child}",
            "parent": {"page_id": parent},
            "properties": {"title": {"type": "title", "title": notion.rich_text(title)}},
            "sections": sum(item["type"] == "heading_2" for item in children),
        }
        return self.created


def portfolio(root, store):
    gateway = PortfolioFixture()
    first = notion.create_portfolio(store, "fixture", gateway.parent, gateway, approve=True)
    second = notion.create_portfolio(store, "fixture", gateway.parent, gateway, approve=True)
    files = installation.init(root)["files"]
    return {
        "passed": first == second and all(state == "unchanged" for state in files.values())
        and gateway.created["sections"] == 9 and gateway.calls == 3,
        "tool_calls": gateway.calls, "verification": "simulated Notion",
    }


def handoff_context(root, store):
    with store.transaction() as conn:
        knowledge.handoff(conn, "resume", {
            "objective": "Resume tail-mask investigation", "completed": ["Reproduced off-by-one"],
            "sources": ["git:fixtures/tail-mask.log"], "next_action": "Check width 33",
        })
        for index in range(35):
            knowledge.knowledge(conn, f"other-{index}", {
                "kind": "knowledge", "title": f"Unrelated benchmark record {index}",
                "summary": "Synthetic historical context. " * 65,
            })
        brief = knowledge.brief(settings(root), conn, "tail mask")
    log = root / "fixture.log"
    log.write_text("starting a synthetic compile step\n" * 1000 + "error: invalid tail mask\n", encoding="utf-8")
    full = log.stat().st_size
    excerpt = json.dumps(knowledge.summarize(root, "fixture.log"), ensure_ascii=False).encode()
    return {
        "passed": len(brief["records"]) == 1 and b"invalid tail mask" in excerpt and len(excerpt) < full,
        "context_tokens_estimate": brief["selected_tokens_estimate"],
        "raw_log_bytes": full, "summary_json_bytes": len(excerpt), "verification": "local fixture",
    }


def failed_attempt(root, store):
    with store.transaction() as conn:
        _start(conn, root)
        result = workflow.advance(conn, root, "kernel", "verify", {
            "results": {"matches reference": {"passed": False, "evidence": "width 33 remains wrong"}},
        })
        bypass_blocked = False
        try:
            workflow.advance(conn, root, "kernel", "execute", {"summary": "Blind retry"})
        except Error:
            bypass_blocked = True
    return {"passed": result["stage"] == "DIAGNOSE_OR_RESEARCH" and bypass_blocked, "iterations": 1}


def premium(root, store):
    models = [
        {
            "id": "fixture-premium", "provider": "openai", "tier": "FRONTIER",
            "efforts": ["high"], "context": 8000, "tools": [], "available": True,
            "billing": "additional",
        },
        {
            "id": "fixture-standard", "provider": "openai", "tier": "STANDARD",
            "efforts": ["medium"], "context": 8000, "tools": [], "available": True,
            "billing": "included",
        },
    ]
    choice = routing.recommend({"category": "research", "complexity": 3}, models, "deep-research")
    return {
        "passed": choice["model"] == "fixture-standard" and choice["blocked_model"] == "fixture-premium",
        "route": choice, "tool_calls": 0,
    }


def run_evaluation() -> dict:
    output = {}
    scenarios = {
        "cuda-debugging": cuda, "nmr-research": nmr, "portfolio-init": portfolio,
        "handoff-context": handoff_context, "failed-verification": failed_attempt,
        "premium-gate": premium,
    }
    with TemporaryDirectory(prefix="aek-eval-") as directory:
        for name, check in scenarios.items():
            root = Path(directory) / name
            root.mkdir()
            installation.init(root, key="fixture", name="AEK evaluation fixture")
            output[name] = check(root, Store(root)) | {"measured_provider_tokens": None, "delegations": 0}
    return {"passed": all(row["passed"] for row in output.values()), "scenarios": output}
