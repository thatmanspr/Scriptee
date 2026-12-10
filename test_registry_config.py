"""The registered actions share dispatch, help and configuration validation."""

import config
from command_registry import inventory
from test_scriptee import _make_editor
from text_format import TYPE_LABELS


def test_configured_alias_uses_canonical_dispatch_and_readonly_policy():
    cfg, issues = config.validated_config({"command_aliases": {"memo": "note"}})
    assert not issues
    ed = _make_editor()
    ed.cfg = cfg
    ed.readonly = True
    ed.execute_command("memo On set")
    assert len(ed.buffer) == 1 and "Read-only" in ed.status
    ed.readonly = False
    ed.execute_command("memo On set")
    assert ed.buffer[1]["text"] == "[[On set]]"
    assert any(":memo" in row for row in inventory(cfg["keybinds"], TYPE_LABELS, cfg["command_aliases"]))
    assert any(":memo" in str(row) for row in ed.help_text())


def test_alias_and_chord_conflicts_keep_defaults_and_valid_overrides():
    cfg, issues = config.validated_config({
        "command_aliases": {"w": "q!", "h": "note", "invalid": "unknown", "memo": "note"},
        "keybinds": {"delete_line": "hx", "move_up": "K"},
    })
    assert cfg["command_aliases"] == {"memo": "note"}
    assert cfg["keybinds"]["delete_line"] == "d"
    assert cfg["keybinds"]["move_up"] == "K"
    assert len(issues) == 4


def test_non_repeated_chord_dispatches_and_clears_after_wrong_key():
    cfg, issues = config.validated_config({"keybinds": {"delete_line": "dz", "yank_line": "yc"}})
    assert not issues
    ed = _make_editor(buffer=[{"type": "action", "text": "First."}, {"type": "action", "text": "Second."}])
    ed.cfg = cfg
    for key in "dd":
        ed.handle_normal(ord(key))
    assert len(ed.buffer) == 2
    ed.handle_normal(ord("z"))
    assert len(ed.buffer) == 1 and ed.buffer[0]["text"] == "Second."
    for key in "dycz":
        ed.handle_normal(ord(key))
    assert len(ed.buffer) == 1 and ed.register["text"] == "Second."
