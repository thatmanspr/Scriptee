"""Scene flags bind to a specific heading even when other headings are equal."""

from copy import deepcopy

import config
import editor
import pytest
from document_state import load_state, pending_path, valid_state
from test_backups import sandbox
from test_identity_fidelity import open_editor
from test_recovery_bundles import open_recovered
from test_scriptee import _make_editor


def test_duplicate_flag_follows_survivor_when_earlier_scene_is_deleted(sandbox, monkeypatch):
    path = sandbox / "draft.fountain"
    path.write_bytes(b".INT. STATION - NIGHT  \n\nINT. STATION - NIGHT\n\nAri waits.\n")
    ed = open_editor(path, monkeypatch)
    ed.do_flags("flag", "2 Check the second scene")
    for key in "dd":
        ed.handle_normal(ord(key))
    ed.cy = 1
    ed.do_flags("flags", "1")
    assert ed.cy == 0 and ed.status == "Scene 1: Check the second scene"
    assert ed.save()

    reopened = open_editor(path, monkeypatch)
    reopened.cy = 1
    reopened.do_flags("flags", "1")
    assert reopened.cy == 0 and reopened.status == "Scene 1: Check the second scene"


def test_flagged_deleted_duplicate_is_missing_until_undo():
    line = {"type": "heading", "text": "INT. STATION - NIGHT"}
    ed = _make_editor(buffer=[line, line])
    ed.do_flags("flag", "1 Check first")
    for key in "dd":
        ed.handle_normal(ord(key))
    ed.do_flags("flags", "1")
    assert "missing" in ed.status.lower()
    ed.undo()
    ed.cy = 1
    ed.do_flags("flags", "1")
    assert ed.cy == 0 and ed.status == "Scene 1: Check first"
    ed.redo()
    ed.do_flags("flags", "1")
    assert "missing" in ed.status.lower()


def test_external_edit_cannot_retarget_identity_flag_to_equal_heading(sandbox, monkeypatch):
    path = sandbox / "draft.fountain"
    path.write_bytes(b".INT. STATION - NIGHT  \n\nINT. STATION - NIGHT\n\nAri waits.\n")
    ed = open_editor(path, monkeypatch)
    ed.do_flags("flag", "1 Check first")
    path.write_bytes(b"INT. STATION - NIGHT\n\nAri waits.\n")
    reopened = open_editor(path, monkeypatch)
    reopened.cy = 1
    reopened.do_flags("flags", "1")
    assert reopened.cy == 1 and "missing" in reopened.status.lower()
    assert any(flag["comment"] == "Check first" for flag in reopened.flags.values())


def test_recovered_copy_keeps_intended_duplicate_flag(sandbox, monkeypatch):
    path = sandbox / "draft.fountain"
    path.write_bytes(b".INT. STATION - NIGHT  \n\nINT. STATION - NIGHT\n\nAri waits.\n")
    ed = open_editor(path, monkeypatch)
    ed.do_flags("flag", "2 Keep second")
    for key in "dd":
        ed.handle_normal(ord(key))
    ed.maybe_autosave()
    recovered = open_recovered(path, monkeypatch)
    recovered.do_flags("flags", "1")
    assert recovered.cy == 0 and recovered.status == "Scene 1: Keep second"


def test_renamed_heading_keeps_its_flag():
    ed = _make_editor(buffer=[{"type": "heading", "text": "INT. STATION - NIGHT"},
                              {"type": "action", "text": "Ari waits."}])
    ed.do_flags("flag", "1 Check this")
    ed.snapshot()
    ed.buffer[0].text = "INT. STATION - DAWN"
    ed.touch()
    ed.cy = 1
    ed.do_flags("flags", "1")
    assert ed.cy == 0 and ed.status == "Scene 1: Check this"


def test_reopening_a_saved_missing_flag_can_find_it_after_undo(sandbox, monkeypatch):
    cfg = deepcopy(config.DEFAULT_CONFIG)
    cfg["behavior"]["persistent_undo"] = True
    path = sandbox / "draft.fountain"
    path.write_bytes(b".INT. STATION - NIGHT  \n\nINT. STATION - NIGHT\n\nAri waits.\n")
    ed = open_editor(path, monkeypatch, cfg=cfg)
    ed.do_flags("flag", "1 Verify this")
    for key in "dd":
        ed.handle_normal(ord(key))
    assert ed.save()
    reopened = open_editor(path, monkeypatch, cfg=cfg)
    reopened.do_flags("flags", "1")
    assert "missing" in reopened.status.lower()
    reopened.undo()
    reopened.cy = 1
    reopened.do_flags("flags", "1")
    assert reopened.cy == 0 and reopened.status == "Scene 1: Verify this"


def test_failed_flag_sidecar_publication_replays_matching_anchor(sandbox, monkeypatch):
    path = sandbox / "draft.fountain"
    path.write_bytes(b".INT. STATION - NIGHT  \n\nINT. STATION - NIGHT\n\nAri waits.\n")
    ed = open_editor(path, monkeypatch)
    ed.do_flags("flag", "2 Keep second")
    for key in "dd":
        ed.handle_normal(ord(key))

    def fail(*args, **kwargs):
        raise OSError("metadata write failed")

    with monkeypatch.context() as fault:
        fault.setattr(editor, "save_state", fail)
        assert not ed.save()
    assert pending_path(ed.recovery_path).exists()
    reopened = open_editor(path, monkeypatch)
    assert not pending_path(ed.recovery_path).exists()
    reopened.cy = 1
    reopened.do_flags("flags", "1")
    assert reopened.cy == 0 and reopened.status == "Scene 1: Keep second"
    assert load_state(ed.recovery_path)["schema"] == 2


@pytest.mark.parametrize("key,bad", [("element_id", "fake"), ("scene", True), ("source_signature", "fake")])
def test_malformed_anchor_is_rejected(key, bad):
    data = {"schema": 2,
            "flags": {"1": {"element_id": "a" * 32, "scene": 1, "source_signature": "b" * 64,
                            "heading": "INT. STATION - NIGHT", "comment": "Check"}},
            "revision": {"color": "White", "baseline": [], "history": []}}
    assert valid_state(data)
    data["flags"]["1"][key] = bad
    assert not valid_state(data)
