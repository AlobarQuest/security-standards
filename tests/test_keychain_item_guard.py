"""The hook that keeps a session from reading a tool's own BWS token out of the Keychain."""

import json
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "keychain-item-guard.sh"


def _run(stdin: str) -> str:
    done = subprocess.run([HOOK], input=stdin, capture_output=True, text=True, timeout=10)
    assert done.returncode == 0
    return done.stdout


def _bash(command: str) -> str:
    return _run(json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))


@pytest.mark.parametrize(
    "command",
    [
        "security find-generic-password -s key-replace -w",
        "security find-generic-password -w -a BWS_ACCESS_TOKEN -s 'key-replace'",
        'TOKEN="$(/usr/bin/security find-generic-password -skey-replace -w)"; echo hi',
        "security find-generic-password -wskey-replace",
        "security \\\n  find-generic-password \\\n  -s key-replace -g",
        'S=key-replace; security find-generic-password -s "$S" -w',
        "security add-generic-password -U -s key-replace -a BWS_ACCESS_TOKEN -w x",
        "security delete-generic-password -s key-replace",
    ],
)
def test_a_keychain_command_naming_the_item_is_denied(command: str) -> None:
    answer = json.loads(_bash(command))["hookSpecificOutput"]
    assert answer["hookEventName"] == "PreToolUse"
    assert answer["permissionDecision"] == "deny"
    assert "key-replace" in answer["permissionDecisionReason"]


@pytest.mark.parametrize(
    "command",
    [
        "key-replace check",
        "uv run key-replace status",
        "grep -rn key-replace docs",
        "security find-generic-password -s Claude -a BWS_ACCESS_TOKEN -w",
        "cd .worktrees/key-replacement && security find-generic-password -s other -w",
        "security find-generic-password -s my-key-replace -w",
        "",
    ],
)
def test_any_other_command_is_allowed(command: str) -> None:
    assert _bash(command) == ""


@pytest.mark.parametrize("stdin", ["", "not json{", "[]", '{"tool_input": "text"}', "{}"])
def test_an_envelope_it_cannot_read_is_allowed(stdin: str) -> None:
    assert _run(stdin) == ""
