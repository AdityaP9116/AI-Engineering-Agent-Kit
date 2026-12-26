"""What `aek init` installs tells an agent who decides, before AEK refuses it."""

import json
import re
from pathlib import Path

import pytest
from plans import owner_approves
from test_superpowers_optional import old_project

from aek import installation, workflow
from aek.cli import parser
from aek.core import settings
from aek.knowledge import handoff

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = [f"{folder}engineering-workflow/SKILL.md"
            for folder in ("src/aek/assets/skills/", ".agents/skills/aek-", ".claude/skills/aek-")]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["AGENTS.md", "src/aek/assets/AGENTS.md", *WORKFLOW])
def test_an_agent_learns_who_decides_before_it_is_refused(name):
    text = read(name)
    for words in ("aek workflow approve", "aek check set", "aek check run", "aek agent join", "aek note", "--small",
                  "aek merge", "separate verifier", "wait for the owner's yes"):
        assert words in text, words


def test_the_steps_come_in_the_order_that_aek_accepts():
    text = read(WORKFLOW[0])
    places = [text.index(words) for words in ("aek check set TASK", "aek workflow approve TASK", "aek agent join TASK --seat lead",
                                              "aek agent join TASK --seat verifier", "check run TASK --commit", "aek merge TASK", "aek workflow step TASK record")]
    assert places == sorted(places)


def test_every_command_it_names_exists():
    names = {name for action in parser()._actions if getattr(action, "choices", None) for name in action.choices}
    for name in ("AGENTS.md", WORKFLOW[0], "src/aek/assets/skills/systematic-debugging/SKILL.md",
                 "src/aek/assets/skills/session-handoff/SKILL.md"):
        used = set(re.findall(r"aek (?:--root \S+ )?([a-z]+)", read(name))) - {"workflow"}
        assert used <= names, used - names


def test_a_small_job_goes_through_with_the_json_it_shows(project):
    root, store = project
    shown = {event: json.loads(text) for event, text in re.findall(r"^- (\w+): `(\{.*?\})`", read(WORKFLOW[0]), re.MULTILINE)}
    shown["verify"]["results"] = {"works": shown["verify"]["results"]["CRITERION"]}
    with store.transaction() as conn:
        workflow.create(conn, "job", "Do it", ["works"], {})
        for event in ("understand", "diagnose", "plan", "execute", "verify", "review"):
            if event == "execute":
                owner_approves(root, conn, "job")
            workflow.advance(conn, root, "job", event, shown[event])
        handoff(conn, "id", {"task_id": "job", "objective": "Do it", "next_action": "None"}, root=root)
        assert workflow.advance(conn, root, "job", "record", shown["record"] | {"handoff": "id"})["stage"] == "COMPLETE"


def test_debugging_sends_the_fix_to_a_task_that_takes_code():
    text = read("src/aek/assets/skills/systematic-debugging/SKILL.md")
    assert "takes no code" in text and "without a module" in text


def test_the_copies_in_this_repository_match_what_is_installed():
    assert read("AGENTS.md") == installation.asset("AGENTS.md")
    for name in ("engineering-workflow", "systematic-debugging", "session-handoff"):
        for folder in (".agents", ".claude"):
            assert read(f"{folder}/skills/aek-{name}/SKILL.md") == installation.asset(f"skills/{name}/SKILL.md")


def without_the_owner(text):
    """AGENTS.md as the version before this one wrote it."""
    return re.sub(r"The owner approves.*?\n\n", "", text, flags=re.DOTALL)


def test_init_and_upgrade_know_the_previous_instructions(project):
    root, _ = project
    path = root / "AGENTS.md"
    now = path.read_text(encoding="utf-8")
    before = without_the_owner(now)
    assert before != now and before in installation.prior_agents(now)
    path.write_text(before, encoding="utf-8", newline="\n")
    paths = installation.adapter_files(settings(root)["project"])
    assert installation.status(root, paths)["AGENTS.md"] == "unchanged"
    path.write_text(now, encoding="utf-8", newline="\n")
    old_project(root)
    oldest = path.read_text(encoding="utf-8")
    assert "The owner approves" not in oldest and oldest in installation.prior_agents(now)


@pytest.mark.parametrize("name", ["engineering-workflow", "systematic-debugging", "session-handoff"])
def test_the_previous_skills_are_recognized(name):
    key = f"aek-{name}"
    current = installation.hashlib.sha256(installation.asset(f"skills/{name}/SKILL.md").encode()).hexdigest()
    assert installation.BEFORE_APPROVALS[key] in installation.recognized_skill_hashes(key)
    assert installation.BEFORE_APPROVALS[key] != current
