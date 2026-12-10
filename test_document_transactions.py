"""Undo the active document state without applying stale or unrelated metadata."""

from copy import deepcopy
import json

import config
import recovery
from document_state import load_state
from test_backups import sandbox
from test_identity_fidelity import open_editor
from test_recovery_bundles import open_recovered
from test_scriptee import _make_editor


def test_scene_flag_create_replace_and_remove_are_undoable():
    ed = _make_editor(buffer=[{"type": "heading", "text": "INT. STATION - NIGHT"}])
    ed.do_flags("flag", "1 First")
    ed.do_flags("flag", "1 Clarified")
    ed.do_flags("unflag", "1")
    assert not ed.flags
    ed.undo()
    assert ed.flags[1]["comment"] == "Clarified"
    ed.undo()
    assert ed.flags[1]["comment"] == "First"
    ed.undo()
    assert not ed.flags
    ed.redo()
    assert ed.flags[1]["comment"] == "First"


def test_revision_lock_and_off_restore_title_baseline_and_history():
    ed = _make_editor(buffer=[{"type": "action", "text": "Ari waits."}])
    ed.lock_revision("Blue")
    ed.snapshot()
    ed.buffer[0].text = "Ari leaves."
    ed.touch()
    ed.do_revision("off")
    assert ed.revision_color == "White" and "Revision" not in ed.metadata
    ed.undo()
    assert ed.metadata["Revision"] == ed.revision_color == "Blue"
    assert ed.revision_baseline[0]["text"] == "Ari waits."
    assert ed.revised_line_indices() == {0} and ed.revision_history[0]["color"] == "Blue"
    ed.undo()
    assert ed.buffer[0].text == "Ari waits." and ed.revision_color == "Blue"
    ed.undo()
    assert ed.revision_color == "White" and "Revision" not in ed.metadata and not ed.revision_history


def test_matching_history_reopens_title_flags_and_revision(sandbox, monkeypatch):
    path = sandbox / "draft.fountain"
    path.write_bytes(b"Title: Sample\n\nINT. STATION - NIGHT\n\nAri waits.\n")
    cfg = deepcopy(config.DEFAULT_CONFIG)
    cfg["behavior"]["persistent_undo"] = True
    ed = open_editor(path, monkeypatch, cfg=cfg)
    ed.do_flags("flag", "1 Verify")
    ed.lock_revision("Blue")
    assert ed.save()
    reopened = open_editor(path, monkeypatch, cfg=cfg)
    reopened.undo()
    assert reopened.revision_color == "White" and reopened.flags[1]["comment"] == "Verify"
    reopened.undo()
    assert not reopened.flags
    reopened.redo()
    reopened.redo()
    assert reopened.revision_color == "Blue" and reopened.flags[1]["comment"] == "Verify"


def test_stale_flag_patch_does_not_switch_title_or_body():
    ed = _make_editor(buffer=[{"type": "heading", "text": "INT. STATION - NIGHT"}])
    first = ed.undo_current
    ed.do_flags("flag", "1 Planned")
    ed._update_cover_fields({"Title": "Next"})
    ed.snapshot()
    ed.buffer[0].text = "INT. STATION - DAWN"
    ed.touch()
    active = ed.undo_current
    ed.flags[1]["comment"] = "Changed outside history"
    assert not ed._load_undo_node(first)
    assert ed.undo_current is active
    assert ed.metadata["Title"] == "Next"
    assert ed.buffer[0].text == "INT. STATION - DAWN"


def test_undone_flag_recovers_as_private_state(sandbox, monkeypatch):
    path = sandbox / "draft.fountain"
    original = b"INT. STATION - NIGHT\n\nAri waits.\n"
    path.write_bytes(original)
    ed = open_editor(path, monkeypatch)
    ed.do_flags("flag", "1 Published")
    ed.undo()
    ed.maybe_autosave()
    assert load_state(ed.recovery_path)["flags"]
    assert recovery.read_snapshot(ed.session_slot)["state"]["flags"] == {}
    recovered = open_recovered(path, monkeypatch)
    assert recovered.flags == {} and recovered.recovery_copy_requires_save_as
    assert path.read_bytes() == original


def test_corrupt_inactive_production_history_does_not_replace_live_state(sandbox, monkeypatch):
    path = sandbox / "draft.fountain"
    path.write_bytes(b"INT. STATION - NIGHT\n\nAri waits.\n")
    cfg = deepcopy(config.DEFAULT_CONFIG)
    cfg["behavior"]["persistent_undo"] = True
    ed = open_editor(path, monkeypatch, cfg=cfg)
    ed.do_flags("flag", "1 Old branch")
    ed.undo()
    ed.do_flags("flag", "1 Active branch")
    assert ed.save()
    history_path = ed.recovery_path.with_suffix(".history.json")
    payload = json.loads(history_path.read_text(encoding="utf-8"))
    payload["nodes"][1]["production_patch"][1]["1"] = {"heading": "Bad old branch", "comment": "Bad base"}
    damaged = json.dumps(payload).encode()
    history_path.write_bytes(damaged)
    reopened = open_editor(path, monkeypatch, cfg=cfg)
    assert reopened.flags[1]["comment"] == "Active branch" and reopened._undo_node_count == 1
    assert "Saved undo history ignored" in reopened.status
    assert history_path.read_bytes() == damaged
