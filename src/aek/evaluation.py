"""Repeatable local behavior scenarios with simulated external systems."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import UUID

from aek import installation, knowledge, notion, plan_yes, research, routing, workflow
from aek.core import Error, Store, require_public_text, settings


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
    preview = plan_yes.approve(root, conn, settings(root)["project"]["id"], key)
    plan_yes.approve(root, conn, settings(root)["project"]["id"], key, approver="fixture owner", approval=preview["digest"])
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


def skill_selection(candidate, canonical, cases, relevance):
    """Compare deterministic metadata selection with and without a candidate."""
    if not isinstance(cases, list) or not 2 <= len(cases) <= 20:
        raise Error("Provide two to twenty comparable skill evaluation cases")
    goals, checked = set(), []
    started = perf_counter()
    for case in cases:
        if not isinstance(case, dict) or set(case) != {"task", "expected_activate"}:
            raise Error("Each case requires a task and expected_activate")
        prompt, expected = case["task"], case["expected_activate"]
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 400 or type(expected) is not bool:
            raise Error("Skill evaluation requires a bounded task and boolean activation expectation")
        require_public_text(prompt, "Skill evaluation task")
        goals.add(expected)
        baseline = min(canonical, key=lambda row: (-relevance(prompt, row), row["id"]), default=None)
        baseline_score = relevance(prompt, baseline) if baseline else 0
        selected = relevance(prompt, candidate)
        activates = selected > baseline_score and selected >= 2
        baseline_bytes = baseline["instruction_bytes"] if baseline_score >= 2 else 0
        with_skill = candidate["instruction_bytes"] if activates else baseline_bytes
        checked.append({
            "task": prompt, "expected_activate": expected, "matched": activates,
            "passed": expected == activates, "without_candidate": baseline["id"] if baseline_score >= 2 else None,
            "without_selected_bytes": baseline_bytes, "with_selected_bytes": with_skill,
            "estimated_context_tokens_without": (baseline_bytes + 3) // 4,
            "estimated_context_tokens_with": (with_skill + 3) // 4,
        })
    if goals != {True, False}:
        raise Error("Include both activation and non-activation cases")
    return {
        "passed": candidate["installable"] and all(row["passed"] for row in checked),
        "provenance": "deterministic metadata selection and static inspection",
        "behavioral_verification": "unverified",
        "cases": checked, "static_findings": len(candidate["findings"]),
        "selection_tool_calls": 0, "selection_elapsed_ms": round((perf_counter() - started) * 1000, 3),
        "provider_input_tokens": None,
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
