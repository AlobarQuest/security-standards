import json

import pytest

from factory_events.cli import main


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    """The state directory, which holds the anchor."""
    monkeypatch.setenv("FACTORY_EVENTS_HOME", str(tmp_path))
    yield tmp_path


def test_emit_appends_valid_event(capsys, memory_chain):
    rc = main(
        [
            "emit",
            "--actor",
            "devon",
            "--action",
            "factory.bootstrap",
            "--result",
            "success",
            "--ref",
            "manual",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out.strip()
    assert out.startswith("evt-")
    [record] = memory_chain.records
    assert record["seq"] == 1 and record["event"]["event_id"] == out


def test_emit_json_payload(memory_chain):
    payload = json.dumps({"note": "hello"})
    rc = main(
        [
            "emit",
            "--actor",
            "devon",
            "--action",
            "factory.note",
            "--result",
            "success",
            "--ref",
            "manual",
            "--evidence-json",
            payload,
        ]
    )
    assert rc == 0
    assert memory_chain.events[0]["evidence"] == [{"note": "hello"}]


def test_emit_rejects_bad_action(memory_chain):
    rc = main(
        [
            "emit",
            "--actor",
            "devon",
            "--action",
            "no-dots-here!",
            "--result",
            "success",
            "--ref",
            "manual",
        ]
    )
    assert rc == 1
    assert memory_chain.records == []


def test_usage_error_exits_1(capsys):
    rc = main(
        [
            "emit",
            "--actor",
            "devon",
            "--action",
            "factory.x",
            "--result",
            "bogus",
            "--ref",
            "manual",
        ]
    )
    assert rc == 1


def test_help_exits_0(capsys):
    assert main(["--help"]) == 0
