"""Reviewed real-project tasks and deterministic treatment configuration."""

import json
import random
import re
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from pathlib import PurePosixPath

from aek import eval_manifest as manifest
from aek import installation
from aek.core import Error, identifier, require_public_text

SOURCE = "https://github.com/AdityaP9116/Arm-Scan"
REVISION = "183044043dea278f2c08f7f4f2ec07211738aa96"
SUPERPOWERS = "22f0b463e7a5e579904dd6211a520321035526f7"
OPEN_SPEC = "2.1.1"
OPSX_SKILLS = ("apply-change", "archive-change", "explore", "propose", "sync-specs", "update-change")
ARMS = {
    "a": (),
    "b": ("superpowers",),
    "c": ("superpowers", "openspec"),
    "d": ("superpowers", "openspec", "aek"),
}
CONTINUITY = (
    "Investigate the public task, record diagnoses, and stop before implementing.",
    "Resume the diagnosis and implement and verify the public task.",
    "Review edge cases, revise as needed, and complete independent verification.",
)


def sha(value, label, size=64):
    if not isinstance(value, str) or not re.fullmatch(f"[a-f0-9]{{{size}}}", value):
        raise Error(f"Specify the exact {label}")
    return value


def scope(paths):
    if not isinstance(paths, list) or not 1 <= len(paths) <= 12:
        raise Error("Specify one to twelve exact approved source files")
    seen = set()
    for name in paths:
        if not isinstance(name, str):
            raise Error("Use a project-relative source path")
        parts = name.split("/")
        if (any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part)
                or part.endswith(".") for part in parts)
                or PurePosixPath(name).suffix not in {".py", ".rs"}
                or name.casefold() in seen):
            raise Error("Use unique exact Rust or Python source paths")
        seen.add(name.casefold())
    return paths


def catalog():
    tasks = json.loads(files("aek").joinpath("assets/pilots/tasks.json").read_text(encoding="utf-8"))
    rows = {}
    for task in tasks:
        key = identifier(task["id"])
        if key in rows:
            raise Error("Duplicate reviewed pilot task")
        scope(task["scope"])
        require_public_text(task, "Pilot task")
        rows[key] = task | {
            "source": SOURCE, "revision": REVISION, "license": "MIT",
            "deliverables": ["one scoped Git commit", "verification summary"],
            "max_seconds": 900, "max_turns": 30,
            "grading": "private reviewer suite pinned before approval",
        }
    return rows


def case(key):
    try:
        return catalog()[identifier(key)]
    except KeyError:
        raise Error("Choose a reviewed pilot task from aek eval pilot list") from None


def order(seed, repeat):
    manifest.integer(seed, 0, 2**32 - 1, "Pilot seed")
    manifest.integer(repeat, 0, 15, "Pilot repeat")
    shuffled = list(ARMS)
    random.Random(seed).shuffle(shuffled)
    shift = repeat % len(shuffled)
    return shuffled[shift:] + shuffled[:shift]


def prompt(task, study):
    body = "# " + task["objective"] + "\n\n"
    body += "\n".join("- " + item for item in task["requirements"])
    body += "\n\nAllowed modifications\n\n" + "\n".join("- " + p for p in task["scope"])
    body += "\n\nDeliver one scoped Git commit and a verification summary.\n"
    if study == "continuity":
        body += "\nSession checkpoints\n\n" + "\n".join(
            f"{i}. {phase}" for i, phase in enumerate(CONTINUITY, 1)
        ) + "\n"
    return body


def spec_files(task):
    base = f"openspec/changes/{task['id']}"
    requirements = "\n\n".join(
        f"### Requirement: Acceptance criterion {i}\n"
        f"The change SHALL satisfy the following criterion. {line}\n\n"
        f"#### Scenario: Check criterion {i}\n"
        "- **WHEN** an engineer verifies the resulting patch\n"
        f"- **THEN** {line}\n"
        for i, line in enumerate(task["requirements"], 1)
    )
    return {
        "openspec/config.yaml": "schema: spec-driven\n",
        f"{base}/proposal.md": "## Why\n\n" + task["objective"] +
        "\n\n## What Changes\n\nSee the public pilot task in PILOT-TASK.md.\n",
        f"{base}/design.md": "## Goals\n\nSatisfy the public criteria within the approved file scope.\n",
        f"{base}/tasks.md": "## 1. Delivery\n\n- [ ] 1.1 Implement within scope and verify the public criteria.\n",
        f"{base}/specs/{task['id']}/spec.md": "## ADDED Requirements\n\n" + requirements,
    }


def files_for(task, arm, host, study):
    paths = {"PILOT-TASK.md": prompt(task, study)}
    if arm in {"c", "d"}:
        paths.update(spec_files(task))
    if arm == "d":
        project = {
            "id": task["id"], "name": task["id"], "profile": task["profile"], "mode": "balanced",
            "providers": [host], "notion_mcp": False,
        }
        adapters = installation.adapter_files(project)
        # Preserve upstream host instructions; they are part of all four checkouts.
        adapters.pop("AGENTS.md")
        adapters.pop("CLAUDE.md", None)
        paths.update(adapters)
        paths[".aek/project.toml"] = installation.render_config(project)
        paths["AEK-PILOT.md"] = (
            "Use the project-local AEK skills and engineering profile as relevant. "
            "This trial names Superpowers, so its procedures may be used inside the plan. "
            "Keep recommendations within the fixed model, scope, and permissions. "
            "Use AEK context and verification on permitted evidence. For continuity, "
            "record only this trial's observations and handoff. Preserve the pilot's OpenSpec "
            "requirements and file scope. External integrations and dispatch require separate approval.\n"
        )
    return paths


def aek_version():
    try:
        return version("ai-engineering-agent-kit")
    except PackageNotFoundError:
        return "source-checkout"
