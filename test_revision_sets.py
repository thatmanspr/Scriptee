"""Persistent named revision baselines and independent numbered branches."""

from copy import deepcopy
from pathlib import Path

import config
from document_state import load_state, valid_state
from recovery import read_snapshot, recovery_path_for
from test_backups import sandbox
from test_identity_fidelity import open_editor


def test_revision_sets_restore_both_baselines_after_reopen(sandbox, monkeypatch):
    path = sandbox / "Original.fountain"
    path.write_bytes(b"INT. HALL - DAY\n\nThe door remains closed.\n")
    cfg = deepcopy(config.DEFAULT_CONFIG)
    cfg["behavior"]["persistent_undo"] = True
    ed = open_editor(path, monkeypatch, cfg=cfg)
    ed.execute_command("revision Blue")
    ed.snapshot()
    ed.buffer[1].text = "The door opens."
    ed.touch()
    ed.execute_command("revset new camera")
    assert ed.revision_color == "White" and not ed.revised_line_indices()
    ed.execute_command("revision Pink")
    ed.execute_command("revset use main")
    assert ed.revision_color == "Blue" and ed.revised_line_indices() == {1}
    ed.undo()
    assert ed.active_revision_set == "camera" and ed.revision_color == "Pink" and not ed.revised_line_indices()
    ed.redo()
    assert ed.active_revision_set == "main"
    assert ed.save(), ed.status
    state = load_state(recovery_path_for(path))
    assert state["schema"] == 3
    assert state["revision"]["sets"]["camera"]["color"] == "Pink"

    reopened = open_editor(path, monkeypatch, cfg=cfg)
    assert reopened.active_revision_set == "main" and reopened.revised_line_indices() == {1}
    reopened.undo()
    assert reopened.active_revision_set == "camera" and reopened.revision_color == "Pink"
    reopened.redo()
    assert reopened.active_revision_set == "main" and reopened.revised_line_indices() == {1}
    reopened.execute_command("revset use camera")
    assert reopened.revision_color == "Pink" and not reopened.revised_line_indices()


def test_branch_inherits_sets_and_leaves_parent_unchanged(sandbox, monkeypatch):
    path = sandbox / "Main.fountain"
    path.write_bytes(b"Title: Main\r\n\r\nINT. HALL - DAY\r\n")
    ed = open_editor(path, monkeypatch)
    ed.execute_command("revision Blue")
    ed.execute_command("revset new alternate")
    assert ed.save(), ed.status
    parent_fountain = path.read_bytes()
    parent_state = load_state(recovery_path_for(path))
    ed.execute_command("version branch Night pass")
    branch = Path(ed.filepath)
    assert branch != path and branch.exists(), ed.status
    assert path.read_bytes() == parent_fountain
    ed = open_editor(branch, monkeypatch)
    assert ed.metadata["Version Parent"] == "Main.fountain"
    assert ed.metadata["Version Branch"] == "Night pass"
    assert ed.active_revision_set == "alternate"
    ed.execute_command("revision Pink")
    assert ed.save() and load_state(recovery_path_for(path)) == parent_state


def test_revision_set_autosave_and_readonly(sandbox, monkeypatch):
    path = sandbox / "Crash.fountain"
    path.write_bytes(b"INT. HALL - DAY\n")
    ed = open_editor(path, monkeypatch)
    ed.execute_command("revision Blue")
    ed.execute_command("revset new lighting")
    ed.last_autosave = float("-inf")
    ed.maybe_autosave()
    state = read_snapshot(ed.session_slot)["state"]
    assert state["revision"]["active"] == "lighting"
    assert state["revision"]["sets"]["main"]["color"] == "Blue"
    ed.readonly = True
    current = ed.undo_current
    ed.execute_command("revset use main")
    assert ed.undo_current is current and "Read-only" in ed.status

    malformed = deepcopy(state)
    malformed["revision"]["sets"]["lighting"] = malformed["revision"]["sets"]["main"]
    assert not valid_state(malformed)
    malformed = deepcopy(state)
    malformed["revision"]["sets"]["main"]["baseline"] = [{"type": "action", "text": 5}]
    assert not valid_state(malformed)
