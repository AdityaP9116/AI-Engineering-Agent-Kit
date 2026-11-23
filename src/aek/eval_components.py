"""Narrow offline scenarios exercising AEK's existing component boundaries."""

from datetime import UTC, datetime, timedelta

from aek import (
    context_selection,
    coordination,
    installation,
    knowledge,
    notion,
    project_upgrade,
    research,
    scholarly,
    skill_registry,
)
from aek import environment_registry as env
from aek import memory_records as mr
from aek import research_corpus as corpus
from aek import scientific_records as science
from aek.core import Error, Store, now, put
from aek.evaluation import PortfolioFixture
from aek.memory import LocalMemory, select
from aek.scientific_evidence import EvidenceReview


def rejects(action):
    try:
        action()
    except Error:
        return True
    return False


def context(_root, arm):
    boundary = {"reference": "tail-mask", "title": "Scan tail mask", "summary": "Odd scan widths"}
    ordering = {"reference": "ordering", "title": "Scan ordering", "summary": "Prefix scan"}
    rows = [boundary, boundary.copy(), ordering, {"reference": "unrelated", "title": "Color palette"}]
    if arm == "baseline":
        values, dedup = [row["reference"] for row in rows[:2]], 0
        selected = rows[:2]
        size = knowledge.estimated_tokens(selected)
    else:
        selected, omitted = context_selection.selection([("knowledge", row) for row in rows], "scan", None,
                                                         "fixture", {}, 1, 600, 2, ())
        values = [row["source"] for row in selected]
        dedup, size = omitted["duplicate"], knowledge.estimated_tokens(selected)
    return {"references": values, "duplicates_removed": dedup, "context_tokens_estimate": size,
            "context_bytes": context_selection.selected_bytes(selected)}


def receipt(_root, arm):
    old = {"schema": 1, "id": "shared", "scope": {}, "budget": 100, "operations": 64, "used": 100}
    return {"ceiling_enforced": False if arm == "fault" else
            rejects(lambda: context_selection.check_receipt_capacity(old))}


def routes(_root, arm):
    def host(key, provider, gpu):
        return {"id": key, "project": "fixture", "os": "linux", "kind": "native", "resource_group": key,
                "verified_at": now(), "repository": {"project": "fixture", "identity": "repo", "read": True},
                "tools": {provider: {"state": "callable"}}, "gpus": gpu, "verification": {}, "declarations": {}}

    devices = [{"compute": "8.6", "total_mib": 8192, "used_mib": 0}]
    hosts = [host("cpu-codex", "codex", []), host("gpu-claude", "claude", devices)]
    options = {"provider": "codex", "gpu_compute": "8.6", "gpu_mib": 2048}
    placed = env.rank(hosts, "fixture", options, identity="repo")
    reserve = {"target": {"resource_group": "gpu-claude"}, "requirements": env.requirements({"gpu_mib": 8192})}
    occupied = env.rank(hosts, "fixture", options | {"provider": "claude"}, [reserve], "repo")
    return {"contradictory_target": "cpu-codex" if arm == "baseline" else placed["recommended"],
            "reserved_target": occupied["recommended"]}


def delegation(root, _arm):
    store = Store(root, create=True)
    spec = {"id": "specialist", "role": "specialist", "scope": ["halo.py"], "dependencies": [],
            "requirements": env.requirements({"write": True})}
    cfg = {"project": {"mode": "balanced"}}
    with store.transaction() as conn:
        coordination._guard_concurrency(conn, spec, cfg)
        put(conn, coordination.KIND, "first", spec | {"id": "first", "state": "approved"})
        denied = rejects(lambda: coordination._guard_concurrency(conn, spec, cfg))
        return {"first_eligible": True, "duplicate_blocked": denied, "active": len(coordination._allocations(conn))}


def skills(root, _arm):
    store = Store(root, create=True)
    cfg = {"project": {"id": "fixture", "profile": "general", "providers": ["codex"], "mode": "balanced"}}
    with store.transaction(write=False) as conn:
        matched = skill_registry.find(root, cfg, conn, "orchestration planning independent verification",
                                      provider="codex")
        unrelated = skill_registry.find(root, cfg, conn, "quartz seismography", provider="codex")
    return {"first": matched["groups"][0]["matches"][0]["name"],
            "unrelated": len(unrelated["groups"][0]["matches"]),
            "native_installations": len(matched["groups"][1]["matches"])}


def evidence(root, arm):
    store = Store(root, create=True)
    document = root / "method.md"
    statement = "Masked rows are skipped after the final sample."
    document.write_text("# Method\n" + statement + "\n", encoding="utf-8")
    with store.transaction() as conn:
        phase = research.new_phase(conn, "phase", {"objective": "Check synthetic metadata", "questions": ["Which rows?"]})
        source = research.add_item(conn, "phase", "source", "paper", {
            "title": "Masked trace methods", "reference": "doi:10.1234/aek-fixture",
            "method": "Local fixture review", "limitations": "Synthetic research",
            "bibliography": {"title": "Masked trace methods", "access": "open", "version": "v1"},
        })
        item = {"source": "paper", "path": "method.md", "version": "v1", "access": "open",
                "reviewed_by": "Fixture reviewer"}
        budget = {"documents": 3, "corpus_bytes": 4096}
        preview = corpus.ingest(root, conn, phase, "method", item, None, budget)
        corpus.ingest(root, conn, phase, "method", item, preview["digest"], budget)
        find = {"id": "finding", "kind": "finding", "evidence": ["paper"], "basis": "inference"}
        review = {"type": "source-reported", "reviewed_by": "Fixture reviewer", "citations": [{
            "document": "method", "location": "section-1.1", "excerpt": statement, "relation": "supports",
        }]}
        invalid = review | {"citations": [review["citations"][0] | {"excerpt": "A fabricated result."}]}
        fabricated = rejects(lambda: science.claim(root, conn, "phase", find, invalid))
        find["scientific"] = science.claim(root, conn, "phase", find, review)
        current = EvidenceReview(root, conn, "phase").check(find)
        document.write_text("# Method\nReplaced source bytes.\n", encoding="utf-8")
        replaced = EvidenceReview(root, conn, "phase").check(find)
        mismatch = {"state": "metadata-mismatch", "metadata": {}}
        put(conn, scholarly.CHECK, "phase/paper", mismatch)
        invalidated = science.required_status(conn, source)
    return {"matched": current["state"] == "current", "fabricated_rejected": fabricated,
            "replacement": "current" if arm in {"baseline", "fault"} else replaced["state"],
            "citation": invalidated}


def memory(root, arm):
    store = Store(root, create=True)
    with store.transaction() as conn:
        put(conn, mr.POLICY, "current", mr.DEFAULT | {"enabled": True, "retain_days": 7})
        backend = LocalMemory(root, {"project": {"id": "fixture"}}, conn)
        current = now()
        expired = (datetime.now(UTC) - timedelta(days=20)).isoformat()
        # Use the same retention rule used to select current observations and a tested budget filter.
        eligible = [name for name, stamp in (("new-calibration", current), ("discarded-calibration", expired))
                    if arm == "baseline" or backend.retained(stamp)]
        chosen = [row["reference"] for row in select(
            [{"reference": key} for key in eligible], 120, 2,
        )]
        return {"references": chosen, "model_calls": backend.status()["model_calls"]}


def upgrade(root, _arm):
    installation.init(root, key="fixture", providers=["codex"])
    adapter = root / ".agents/skills/aek-project-context/SKILL.md"
    adapter.unlink()
    plan = project_upgrade.run(root, "upgrade")
    original = b"Preserve this owner customization.\n"
    adapter.write_bytes(original)
    stale = rejects(lambda: project_upgrade.run(root, "upgrade", plan["digest"]))
    return {"stale_rejected": stale, "user_bytes_intact": adapter.read_bytes() == original,
            "successful_operations": len(project_upgrade.run(root, "history"))}


def notion_fixture(root, _arm):
    store = Store(root, create=True)
    with store.transaction() as conn:
        put(conn, "project", "fixture", {"id": "fixture", "name": "Synthetic fixture",
                                         "profile": "general", "mode": "balanced", "github_url": None})
    fake = PortfolioFixture()
    deny = rejects(lambda: notion.create_portfolio(store, "fixture", fake.parent, fake, approve=False))
    calls_before = fake.calls
    first = notion.create_portfolio(store, "fixture", fake.parent, fake, approve=True)
    second = notion.create_portfolio(store, "fixture", fake.parent, fake, approve=True)
    return {"unapproved_blocked": deny, "unapproved_gateway_calls": calls_before,
            "same_reference": first == second, "mock_gateway_calls": fake.calls}


CASES = {
    "context-dedup": context, "receipt-limit": receipt, "joint-routing": routes, "delegation-limit": delegation,
    "skill-activation": skills, "citation-integrity": evidence, "memory-retention": memory,
    "upgrade-safety": upgrade, "notion-approval": notion_fixture,
}
