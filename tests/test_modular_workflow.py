import subprocess

import pytest

from aek import installation, knowledge, workflow
from aek import workflow_modules as modules
from aek.core import Error, Store, settings


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True, timeout=20)


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()
    git(root, "init", "-q")
    installation.init(root)
    (root / "code.py").write_bytes(b"value = 1\n")
    git(root, "add", ".")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "base")
    return root


def new(conn, root, key, module, data=None, change=None):
    contract = modules.create_contract(root, conn, settings(root)["project"]["id"], module, None, data or {})
    return workflow.create(conn, key, "Fixture", ["correct"], {}, change, contract=contract)


def prepare(conn, root, key):
    workflow.advance(conn, root, key, "understand", {"scope": "Fixture"})
    workflow.advance(conn, root, key, "diagnose", {
        "observation": "Baseline", "hypothesis": "Fixture", "experiment": "Read evidence",
        "result": "Observed", "evidence": "git:code.py",
    })
    return workflow.advance(conn, root, key, "plan", {"steps": ["Check fixture"]})


def make_spec(root):
    folder = root / "openspec/changes/example"
    (folder / "specs/example").mkdir(parents=True)
    for name in ("proposal.md", "design.md", "tasks.md", "specs/example/spec.md"):
        (folder / name).write_text("Reviewed fixture\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "spec")
    return folder


def test_stale_spec_and_out_of_scope_staging_are_refused(project):
    folder = make_spec(project)
    with Store(project).transaction() as conn:
        workflow.approve_plan(conn, project, "example", "reviewer")
        new(conn, project, "implementation", "implementation", {
            "files": ["code.py"], "depth": "comprehensive", "resources": "maximum",
        }, change="example")
        prepare(conn, project, "implementation")
        (project / "code.py").write_bytes(b"value = 2\n")
        draft = {"summary": "Changed value", "outputs": ["knowledge:result"]}
        knowledge.knowledge(conn, "result", {"kind": "knowledge", "title": "Result", "summary": "Fixture"})
        (folder / "design.md").write_text("Unreviewed edit\n", encoding="utf-8")
        with pytest.raises(Error, match="changed since approval"):
            workflow.advance(conn, project, "implementation", "execute", draft)
        (folder / "design.md").write_text("Reviewed fixture\n", encoding="utf-8")
        (project / "outside.py").write_bytes(b"value = 1\n")
        git(project, "add", "outside.py")
        (project / "outside.py").unlink()
        with pytest.raises(Error, match="approved file scope"):
            workflow.advance(conn, project, "implementation", "execute", draft)


def test_changed_artifact_and_incomplete_dependency_block_plan(project):
    with Store(project).transaction() as conn:
        knowledge.knowledge(conn, "decision", {"kind": "knowledge", "title": "Title", "summary": "First"})
        new(conn, project, "research", "research")
        new(conn, project, "planning", "planning", {"inputs": ["knowledge:decision"], "dependencies": ["research"]})
        with pytest.raises(Error, match="Dependency is incomplete"):
            prepare(conn, project, "planning")


def test_read_only_workflow_preserves_scope_and_failed_criterion(project):
    with Store(project).transaction() as conn:
        with pytest.raises(Error, match="exact writable file scope"):
            new(conn, project, "bad", "verification", {"files": ["code.py"], "depth": "comprehensive"})
        new(conn, project, "review", "verification", {"depth": "comprehensive", "resources": "maximum"})
        knowledge.knowledge(conn, "report", {"kind": "knowledge", "title": "Report", "summary": "Missing result"})
        prepare(conn, project, "review")
        with pytest.raises(Error, match="Use execute for scoped implementation"):
            workflow.advance(conn, project, "review", "execute", {})
        workflow.advance(conn, project, "review", "submit", {"summary": "Fixture", "outputs": ["knowledge:report"]})
        failed = workflow.advance(conn, project, "review", "verify", {
            "results": {"correct": {"passed": False, "evidence": "Missing result"}},
        })
        assert failed["stage"] == "DIAGNOSE_OR_RESEARCH"
        with pytest.raises(Error, match="cannot run"):
            workflow.advance(conn, project, "review", "next", {})


def test_superseding_input_requires_fresh_contract(project):
    from aek.core import put, required

    with Store(project).transaction() as conn:
        knowledge.knowledge(conn, "decision", {"kind": "knowledge", "title": "Title", "summary": "First"})
        new(conn, project, "planning", "planning", {"inputs": ["knowledge:decision"]})
        before = required(conn, "knowledge", "decision")
        put(conn, "knowledge", "decision", before | {"summary": "New content"}, replace=True)
        with pytest.raises(Error, match="Artifact changed since selection"):
            prepare(conn, project, "planning")
