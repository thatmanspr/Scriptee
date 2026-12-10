"""Title transactions use the usual history tree and Fountain publication."""

from copy import deepcopy

import config
import pytest

import editor
from test_backups import sandbox
from test_identity_fidelity import open_editor
from test_scriptee import _make_editor


def set_cover(ed, monkeypatch, **fields):
    monkeypatch.setattr(editor, "new_file_metadata", lambda *args, initial=None, **kwargs: fields)
    ed.do_cover_prompt()


def test_cover_and_body_undo_preserve_exact_source(sandbox, monkeypatch):
    path = sandbox / "sample.fountain"
    original = b"Title:   Original\r\nAuthor:  Ari\r\n\r\n  She waits.  \r\n"
    path.write_bytes(original)
    ed = open_editor(path, monkeypatch)
    set_cover(ed, monkeypatch, Title="New", Author="Ari")
    ed.snapshot()
    ed.buffer[0].text = "She stays."
    ed.touch()
    assert ed.save()
    assert path.read_bytes() == original.replace(b"Original", b"New").replace(b"waits", b"stays")
    ed.undo()
    assert ed.metadata["Title"] == "New" and ed.buffer[0].text == "She waits."
    ed.undo()
    assert ed.metadata["Title"] == "Original" and ed.buffer[0].text == "She waits."
    assert ed.save() and path.read_bytes() == original
    ed.redo()
    ed.redo()
    assert ed.metadata["Title"] == "New" and ed.buffer[0].text == "She stays."


def test_title_branch_switch_and_unrelated_version_fields(monkeypatch):
    ed = _make_editor()
    ed.metadata = {"Title": "Original"}
    set_cover(ed, monkeypatch, Title="Branch one")
    first = ed.undo_current
    ed.undo()
    set_cover(ed, monkeypatch, Title="Branch two")
    ed.metadata["Version Label"] = "Cut 2"
    assert ed._load_undo_node(first)
    assert ed.metadata == {"Title": "Branch one", "Version Label": "Cut 2"}


def test_stale_title_history_refuses_atomic_switch(monkeypatch):
    ed = _make_editor()
    ed.metadata = {"Title": "Original"}
    set_cover(ed, monkeypatch, Title="Draft one")
    title_node = ed.undo_current
    ed.snapshot()
    ed.buffer[0].text = "Body."
    ed.touch()
    active = ed.undo_current
    ed.metadata["Title"] = "Changed outside cover history"
    assert not ed._load_undo_node(title_node["parent"])
    assert ed.undo_current is active
    assert ed.metadata["Title"] == "Changed outside cover history"
    assert ed.buffer[0].text == "Body."


def test_title_history_survives_saved_reopen(sandbox, monkeypatch):
    path = sandbox / "sample.fountain"
    path.write_bytes(b"Title:  Original\n\nShe waits.\n")
    cfg = deepcopy(config.DEFAULT_CONFIG)
    cfg["behavior"]["persistent_undo"] = True
    ed = open_editor(path, monkeypatch, cfg=cfg)
    set_cover(ed, monkeypatch, Title="Next")
    assert ed.save()
    reopened = open_editor(path, monkeypatch, cfg=cfg)
    reopened.undo()
    assert reopened.metadata["Title"] == "Original"
    reopened.redo()
    assert reopened.metadata["Title"] == "Next"


@pytest.mark.parametrize("readonly", [True, False])
def test_readonly_or_unchanged_cover_adds_no_history(monkeypatch, readonly):
    ed = _make_editor()
    ed.readonly = readonly
    ed.metadata = {"Title": "Original"}
    root = ed.undo_current
    set_cover(ed, monkeypatch, Title="Changed" if readonly else "Original")
    assert ed.metadata == {"Title": "Original"} and not ed.dirty
    assert ed.undo_current is root and not root["children"]


def test_inactive_title_branch_is_validated_against_the_same_base(monkeypatch):
    from history_store import decode, encode

    ed = _make_editor()
    ed.metadata = {"Title": "Original"}
    set_cover(ed, monkeypatch, Title="First")
    ed.undo()
    set_cover(ed, monkeypatch, Title="Second")
    data = encode(ed.undo_root, ed.undo_current, "fingerprint")
    data["nodes"][1]["title_patch"] = [("Title", "Wrong base", "First")]
    with pytest.raises(ValueError, match="changed outside"):
        decode(data, "fingerprint", ed.buffer, ed.metadata)


def test_pruning_makes_old_title_the_new_base(monkeypatch):
    ed = _make_editor()
    ed.cfg["behavior"]["max_undo_steps"] = 2
    ed.metadata = {"Title": "Original"}
    set_cover(ed, monkeypatch, Title="New")
    set_cover(ed, monkeypatch)
    assert not ed.metadata
    assert "title_patch" not in ed.undo_root
    ed.undo()
    assert ed.metadata == {"Title": "New"}
    ed.undo()
    assert ed.metadata == {"Title": "New"}
    ed.redo()
    assert not ed.metadata
