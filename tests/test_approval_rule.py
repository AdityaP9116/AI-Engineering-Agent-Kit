"""Claude Code asks the owner before an agent approves a test."""

import json
import os
import re

import pytest

from aek import approval_rule, installation
from aek.approval_rule import RULES, SETTINGS
from aek.cli import main
from aek.core import Error


def ask(root):
    return json.loads((root / SETTINGS).read_text(encoding="utf-8"))["permissions"]["ask"]


def write(root, text):
    path = root / SETTINGS
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def matches(command, shell="Bash"):
    """Claude Code's documented matching: * stands for any text and the rest is literal."""
    patterns = [rule[len(shell) + 1:-1] for rule in RULES if rule.startswith(shell + "(")]
    return any(re.fullmatch(".*".join(map(re.escape, pattern.split("*"))), command, re.DOTALL) for pattern in patterns)


def test_a_new_project_gets_the_rule_and_a_second_run_changes_nothing(tmp_path):
    assert installation.init(tmp_path, dry_run=True)["files"][SETTINGS] == "create"
    assert not list(tmp_path.iterdir())
    assert installation.init(tmp_path)["files"][SETTINGS] == "created"
    assert ask(tmp_path) == list(RULES)
    assert installation.validate(tmp_path)["asks_before_test_approval"] is True
    before = (tmp_path / SETTINGS).read_bytes()
    assert installation.init(tmp_path)["files"][SETTINGS] == "unchanged"
    assert (tmp_path / SETTINGS).read_bytes() == before


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_existing_settings_keep_every_value(tmp_path, newline):
    old = {"model": "é", "hooks": {"Stop": []}, "permissions": {"allow": ["Bash(ls *)"], "ask": ["Bash(git push *)"]}}
    text = json.dumps(old, indent=4, ensure_ascii=False).replace("\n", newline)
    path = write(tmp_path, text)
    preview = installation.init(tmp_path, dry_run=True)
    assert preview["files"][SETTINGS] == "update" and path.read_bytes() == text.encode()
    shown = installation.init(tmp_path, show_file=SETTINGS)["content"]
    assert installation.init(tmp_path, approved=preview["digest"])["files"][SETTINGS] == "updated"
    raw = path.read_bytes().decode()
    assert raw == shown and raw.count("\n") == raw.count(newline) and f'{newline}    "model": "é"' in raw
    old["permissions"]["ask"] += RULES
    assert json.loads(raw) == old


@pytest.mark.parametrize("text", [
    "", "not json", "// note\n{}", "[]", '{"permissions": []}', '{"permissions": {"ask": "all"}}',
    '{"permissions": null}', '{"x": 1e400}', '{"x": 0.12345678901234567890123}', '{"model": "a", "model": "b"}', '{"x": NaN}',
])
def test_settings_aek_cannot_read_stop_setup_before_anything_is_written(tmp_path, text):
    path = write(tmp_path, text)
    assert installation.init(tmp_path, dry_run=True)["files"][SETTINGS] == "conflict"
    with pytest.raises(Error, match="nothing was installed") as error:
        installation.init(tmp_path)
    assert RULES[0] in str(error.value)
    assert path.read_text(encoding="utf-8") == text and list(tmp_path.iterdir()) == [path.parent]


def test_a_changed_file_is_not_overwritten(tmp_path):
    path = write(tmp_path, "{}")
    digest = installation.init(tmp_path, dry_run=True)["digest"]
    change = approval_rule.plan(tmp_path, {"providers": ["claude"]})
    path.write_text('{"model": "new"}', encoding="utf-8")
    with pytest.raises(Error, match="changed during installation"):
        approval_rule.apply(tmp_path, change)
    with pytest.raises(Error):
        installation.init(tmp_path, approved=digest)
    assert path.read_text(encoding="utf-8") == '{"model": "new"}'


def test_a_codex_project_gets_no_claude_settings(tmp_path):
    assert SETTINGS not in installation.init(tmp_path, providers=["codex"])["files"]
    assert not (tmp_path / ".claude").exists()
    assert installation.validate(tmp_path)["asks_before_test_approval"] is None


def test_a_project_without_the_rule_stays_valid_and_says_so(tmp_path, capsys):
    installation.init(tmp_path)
    (tmp_path / SETTINGS).unlink()
    assert main(["--root", str(tmp_path), "validate"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["valid"] is True and result["asks_before_test_approval"] is False


@pytest.mark.parametrize("shell", ["Bash", "PowerShell"])
def test_the_rule_covers_the_usual_commands_and_no_preview(shell):
    call = "check set parse-minutes --data test.json"
    for start in ("aek ", ".venv/bin/python -m aek ", '& "C:\\a b\\python.exe" -m aek --root "C:\\p" '):
        assert matches(f"{start}{call} --approve 12ab --approved-by Me", shell)
        assert matches(f"{start}{call} --approve=12ab", shell)
        assert matches(f"{start}check set --approve 12ab parse-minutes --data -", shell)
        assert not matches(start + call, shell)
    assert matches("aek merge parse --approve 12ab --approved-by Me", shell)
    assert matches('aek --root C:/x merge --commit 12ab --override "demo"', shell)
    assert not matches("aek merge parse", shell) and not matches("aek merge history", shell)
    assert not matches("aek check run parse-minutes", shell) and not matches("aek init --approve-init 12ab", shell)


def test_a_byte_order_mark_is_read_and_kept(tmp_path):
    path = write(tmp_path, '\ufeff{"x": 1.50}')
    assert installation.init(tmp_path)["files"][SETTINGS] == "updated"
    assert path.read_bytes().startswith(b"\xef\xbb\xbf{")
    assert json.loads(path.read_text(encoding="utf-8-sig"))["x"] == 1.5
    assert installation.init(tmp_path)["files"][SETTINGS] == "unchanged"


@pytest.mark.skipif(os.name == "nt", reason="Links need extra rights on Windows")
def test_linked_settings_are_read_and_never_written(tmp_path):
    root, shared = tmp_path / "repo", tmp_path / "shared.json"
    (root / ".claude").mkdir(parents=True)
    (root / SETTINGS).symlink_to(shared)
    for text in (None, "{}"):
        if text:
            shared.write_text(text)
        with pytest.raises(Error, match="nothing was installed"):
            installation.init(root)
    assert shared.read_text() == "{}"
    shared.write_text(json.dumps({"permissions": {"ask": list(RULES)}}))
    assert installation.init(root)["files"][SETTINGS] == "unchanged"
    assert installation.validate(root)["asks_before_test_approval"] is True


def test_two_setups_at_once_both_succeed(tmp_path):
    project = {"providers": ["claude"]}
    first, second = approval_rule.plan(tmp_path, project), approval_rule.plan(tmp_path, project)
    assert approval_rule.apply(tmp_path, first) == "created"
    assert approval_rule.apply(tmp_path, second) == "unchanged"


def test_a_failure_at_the_settings_leaves_no_half_install(tmp_path, monkeypatch):
    monkeypatch.setattr(installation, "publish_bytes", lambda *args, **more: (_ for _ in ()).throw(FileExistsError()))
    with pytest.raises(Error, match="changed during installation"):
        installation.init(tmp_path)
    assert not list(tmp_path.iterdir())


def test_another_conflict_leaves_the_settings_alone(tmp_path):
    path = write(tmp_path, "{}")
    (tmp_path / "AGENTS.md").write_text("Mine", encoding="utf-8")
    with pytest.raises(Error, match="Existing files differ"):
        installation.init(tmp_path)
    assert path.read_text(encoding="utf-8") == "{}"


def test_showing_unreadable_settings_offers_no_replacement(tmp_path):
    write(tmp_path, "not json")
    with pytest.raises(Error, match="nothing was installed"):
        installation.init(tmp_path, show_file=SETTINGS)
