"""Agents use Superpowers only when the task names it. It stays a supported option."""

import json
from pathlib import Path

import pytest

from aek import eval_pilot_spec, installation, project_upgrade
from aek import workflow_modules as modules
from aek.cli import main
from aek.core import Store, project_path, settings

ROOT = Path(__file__).resolve().parents[1]
OLD = "Apply Superpowers procedures inside that plan."
RULE = "Use Superpowers only when the task names it, even if it is installed."
GUIDES = [
    "AGENTS.md", "src/aek/assets/AGENTS.md",
    *(f"{folder}{name}/SKILL.md" for name in ("engineering-workflow", "systematic-debugging")
      for folder in ("src/aek/assets/skills/", ".agents/skills/aek-", ".claude/skills/aek-")),
]


def context(root, module, preferences):
    cfg = settings(root)
    contract = modules.create_contract(root, None, cfg["project"]["id"], module, None, preferences)
    task = {"id": "t", "objective": "o", "criteria": ["c"], "stage": "SCOPED", "contract": contract}
    with Store(root).transaction(write=False) as conn:
        return modules.task_context(root, cfg, conn, task)


def ready(root, module, preferences):
    return {row["name"] for row in context(root, module, preferences)["integrations"]}


@pytest.mark.parametrize("name", GUIDES)
def test_every_instruction_an_agent_reads_waits_for_the_task_to_name_it(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    assert RULE in text
    assert text.count("Superpowers") == 1


@pytest.mark.parametrize("module", ["planning", "implementation"])
def test_the_catalog_lists_it_apart_from_the_integrations_to_consider(module):
    policy = modules.catalog()["modules"][module]
    assert "superpowers" not in policy["optional_integrations"]
    assert policy["integrations_only_when_named"] == ["superpowers"]
    assert "openspec" in policy["optional_integrations"]


def test_full_leaves_it_out_and_custom_can_still_name_it(project):
    root, _ = project
    assert ready(root, "planning", {"capability": "core"}) == set()
    assert ready(root, "planning", {"capability": "full"}) == {"openspec"}
    assert ready(root, "planning", {"capability": "custom", "integrations": ["openspec"]}) == {"openspec"}
    assert ready(root, "planning", {"capability": "custom", "integrations": ["superpowers"]}) == {"superpowers"}


def old_project(root):
    """What a project that an earlier AEK set up has on disk."""
    path = root / "AGENTS.md"
    text = path.read_text(encoding="utf-8")
    text = "\n\n".join(part for part in text.split("\n\n") if not part.startswith("The owner approves"))
    start, _, rest = text.partition("Use Superpowers only")
    path.write_text(start + OLD + rest[rest.index(" After a failure"):], encoding="utf-8", newline="\n")
    assert OLD in path.read_text(encoding="utf-8")


def test_init_still_accepts_the_instructions_an_earlier_version_wrote(project):
    root, _ = project
    old_project(root)
    paths = installation.adapter_files(settings(root)["project"])
    assert installation.status(root, paths)["AGENTS.md"] == "unchanged"
    with (root / "AGENTS.md").open("a", encoding="utf-8") as handle:
        handle.write("\nMy own rule.\n")
    assert installation.status(root, paths)["AGENTS.md"] == "unchanged"
    (root / "AGENTS.md").write_text("Something else\n", encoding="utf-8")
    assert installation.status(root, paths)["AGENTS.md"] == "conflict"


def test_upgrade_replaces_the_old_instructions_but_not_an_edited_copy(project, capsys):
    root, store = project
    old_project(root)
    with store.transaction() as conn:
        conn.execute("DELETE FROM records WHERE kind=?", (project_upgrade.MANIFEST,))

    def plan():
        assert main(["--root", str(root), "upgrade", "--dry-run"]) == 0
        return json.loads(capsys.readouterr().out)["changes"]

    assert "AGENTS.md" in plan()
    path = root / "AGENTS.md"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))  # as Git may check it out on Windows
    assert "AGENTS.md" in plan()
    with project_path(root, "AGENTS.md").open("a", encoding="utf-8") as handle:
        handle.write("\nMy own rule.\n")
    assert "AGENTS.md" not in plan()


def test_a_pilot_that_compares_superpowers_names_it():
    task = {"id": "t", "profile": "general", "objective": "o", "requirements": ["r"]}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(eval_pilot_spec, "prompt", lambda *_: "")
        files = eval_pilot_spec.files_for(task, "d", "claude", None)
    assert "This trial names Superpowers" in files["AEK-PILOT.md"]


@pytest.mark.parametrize(("name", "sha"), [
    ("aek-systematic-debugging", "fc5bfd6e342605fb946eb90713946ae240714035044af287a926fa67047d8ee9"),
    ("aek-engineering-workflow", "100d4de5c674ef937ad095a7137c5727a7ec0d4f89373e5a2c00a2741711ef00"),
])
def test_the_skills_it_replaces_are_still_recognized(name, sha):
    assert sha in installation.recognized_skill_hashes(name)
