"""Named registers, terminal key macros and an isolated clipboard provider."""

import sys

import pytest

import config
from test_scriptee import _make_editor


def type_keys(ed, text):
    for char in text:
        ed.dispatch_key(ord(char))


def test_recorded_insert_replays_as_ordinary_undoable_edit():
    ed = _make_editor(buffer=[{"type": "action", "text": "waits."}])
    type_keys(ed, ":macro record opening\riAri \x1b:macro stop\r")
    assert ed.buffer[0].text == "Ari waits."
    assert ed.macros["opening"] == tuple(map(ord, "iAri \x1b"))
    ed.undo()
    ed.cx = 0
    type_keys(ed, ":macro play opening\r")
    assert ed.buffer[0].text == "Ari waits." and ed.mode == "NORMAL"
    ed.undo()
    assert ed.buffer[0].text == "waits."
    ed.readonly = True
    type_keys(ed, ":macro play opening\r")
    assert ed.buffer[0].text == "waits." and ed.readonly


def test_recording_rejects_save_and_does_not_exit_editor():
    ed = _make_editor()
    type_keys(ed, ":macro record trial\r")
    assert all(ed.dispatch_key(ord(key)) is None for key in ":q!\r")
    assert "Finish the macro" in ed.status
    type_keys(ed, ":macro stop\r:macro play trial\r")
    assert ed.mode == "NORMAL" and ed.status.startswith("Finish the macro")


def test_register_and_clipboard_round_trip_uses_configured_offline_commands(tmp_path):
    clipboard = tmp_path / "clipboard.fountain"
    cfg, diagnostics = config.validated_config({
        "clipboard": {
            "copy": [sys.executable, "-c", "from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(sys.stdin.buffer.read())", str(clipboard)],
            "paste": [sys.executable, "-c", "from pathlib import Path; import sys; sys.stdout.buffer.write(Path(sys.argv[1]).read_bytes())", str(clipboard)],
        },
    })
    assert not diagnostics
    ed = _make_editor(buffer=[{"type": "action", "text": "Élodie waits."}])
    ed.cfg = cfg
    type_keys(ed, "yy:register save cue\r")
    ed.register["text"] = "Only the scratch register changed."
    ed.readonly = True
    ed.execute_command("clipboard copy cue")
    assert clipboard.read_bytes() == "Élodie waits.\n".encode()
    ed.execute_command("clipboard paste")
    assert "Read-only" in ed.status and len(ed.buffer) == 1
    ed.readonly = False
    ed.execute_command("clipboard paste")
    assert [line.text for line in ed.buffer] == ["Élodie waits.", "Élodie waits."]
    assert ed.buffer[0].element_id != ed.buffer[1].element_id
    ed.undo()
    assert len(ed.buffer) == 1
    ed.execute_command("register use cue")
    assert ed.register["text"] == "Élodie waits."
    clipboard.write_bytes(b"Title: A complete draft\n\nScene text.\n")
    ed.execute_command("clipboard paste")
    assert "title page" in ed.status and len(ed.buffer) == 1


@pytest.mark.parametrize("provider", [["does-not-exist-scriptee"], [sys.executable, "-c", "raise SystemExit(9)"]])
def test_provider_failure_does_not_edit_buffer(provider):
    ed = _make_editor()
    ed.cfg["clipboard"] = {"paste": provider}
    ed.execute_command("clipboard paste")
    assert "Clipboard failed" in ed.status and not ed.dirty
