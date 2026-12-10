"""Visual element ranges use configured keys and ordinary document history."""

import curses
from copy import deepcopy

import config
from test_backups import sandbox
from test_identity_fidelity import open_editor
from test_scriptee import _make_editor


def test_reversed_selection_cut_undo_redo_paste_and_reopen(sandbox, monkeypatch):
    path = sandbox / "Original.fountain"
    original = b"INT. HALL - DAY\n\n  Ari waits.  \n\n  The door closes.  \n\n> CUT TO:\n"
    path.write_bytes(original)
    ed = open_editor(path, monkeypatch)
    ed.execute_command("select 3-2")
    assert list(ed.selection_bounds()) == [1, 2]
    ed.handle_selection(ed.key("delete_line"))
    assert ed.save()
    assert path.read_bytes() == b"INT. HALL - DAY\n\n> CUT TO:\n"
    ed.undo()
    assert ed.save() and path.read_bytes() == original
    ed.redo()
    ed.handle_normal(ed.key("paste_before"))
    assert [line.text for line in ed.buffer][1:3] == ["Ari waits.", "The door closes."]
    assert len({line.element_id for line in ed.buffer}) == 4
    assert ed.save(), ed.status
    reopened = open_editor(path, monkeypatch)
    assert [line.text for line in reopened.buffer] == [line.text for line in ed.buffer]


def test_readonly_selection_yank_and_remapped_navigation():
    cfg, warnings = config.validated_config({
        "command_aliases": {"mark": "select"},
        "keybinds": {"move_down": "J", "delete_line": "zx", "yank_line": "Y"},
    })
    assert not warnings
    ed = _make_editor(buffer=[{"type": "action", "text": str(i)} for i in range(3)])
    ed.cfg = cfg
    ed.readonly = True
    initial = deepcopy(ed.buffer)
    ed.execute_command("mark")
    ed.handle_selection(ord("J"))
    ed.handle_selection(curses.KEY_DOWN)
    assert list(ed.selection_bounds()) == [0, 1, 2]
    ed.handle_selection(ord("z"))
    assert ed.buffer == initial and ed.register is None and not ed.dirty
    assert ed.mode == "VISUAL" and "Read-only" in ed.status
    ed.handle_selection(ord("Y"))
    assert ed.mode == "NORMAL" and ed.register == initial and not ed.dirty
    ed.handle_normal(ed.key("paste_after"))
    assert ed.buffer == initial


def test_invalid_range_and_escape_keep_the_buffer_intact():
    ed = _make_editor(buffer=[{"type": "action", "text": "One."}])
    for command in ("select -10", "select 2-1", "select 0", "select 1-2x"):
        ed.execute_command(command)
        assert ed.mode == "NORMAL"
    ed.execute_command("select")
    ed.handle_selection(27)
    assert ed.selection_anchor is None and ed.mode == "NORMAL" and not ed.dirty
    ed.execute_command("select")
    ed.handle_selection(ed.key("delete_line"))
    assert ed.buffer == [{"type": "action", "text": ""}]
    ed.undo()
    assert ed.buffer == [{"type": "action", "text": "One."}]
