"""Only explicitly chosen draft groups are restored in one verified edit."""

import pytest

from test_backups import sandbox
from test_identity_fidelity import open_editor


def compared_editor(root, monkeypatch):
    reference = root / "older.fountain"
    current = root / "current.fountain"
    reference.write_bytes(b"Title: Earlier\n\nShe waits.\n\nINT. PLATFORM - NIGHT\n\nOld ending.\n")
    current.write_bytes(b"Title: Later\n\nShe leaves.\n\nINT. PLATFORM - NIGHT\n\nNew ending.\n")
    ed = open_editor(current, monkeypatch)
    monkeypatch.setattr(ed, "_show_readonly_rows", lambda title, rows: None)
    ed.execute_command(f"compare {reference}")
    return ed, reference, current


def test_restore_title_and_selected_body_in_one_undoable_step(sandbox, monkeypatch):
    ed, reference, current = compared_editor(sandbox, monkeypatch)
    original = current.read_bytes()
    untouched = [line.element_id for line in ed.buffer[1:]]
    ed.execute_command("restore 1,2")
    assert ed.metadata["Title"] == "Earlier"
    assert [line.text for line in ed.buffer] == ["She waits.", "INT. PLATFORM - NIGHT", "New ending."]
    assert [line.element_id for line in ed.buffer[1:]] == untouched
    assert ed.save()
    assert current.read_bytes() == b"Title: Earlier\n\nShe waits.\n\nINT. PLATFORM - NIGHT\n\nNew ending.\n"
    assert reference.read_bytes().endswith(b"Old ending.\n")
    ed.undo()
    assert ed.save() and current.read_bytes() == original
    ed.redo()
    assert ed.metadata["Title"] == "Earlier" and ed.buffer[0].text == "She waits."


@pytest.mark.parametrize("change", ["live", "source", "readonly", "invalid_selection"])
def test_restore_refuses_stale_readonly_and_invalid_states(sandbox, monkeypatch, change):
    ed, reference, current = compared_editor(sandbox, monkeypatch)
    command = "restore 2"
    if change == "live":
        ed.buffer[2].text = "An intervening edit."
        ed.touch()
    elif change == "source":
        reference.write_bytes(b"Altered reference.\n")
    elif change == "readonly":
        ed.readonly = True
    else:
        command = "restore 2,99"
    before = list(ed.buffer)
    metadata = dict(ed.metadata)
    active = ed.undo_current
    ed.execute_command(command)
    expected = {
        "live": "run :compare again", "source": "run :compare again",
        "readonly": "Read-only", "invalid_selection": "No such comparison group",
    }
    assert expected[change] in ed.status
    assert ed.buffer == before and dict(ed.metadata) == metadata
    assert ed.undo_current is active
    assert current.read_bytes().startswith(b"Title: Later\n")


def test_rejected_fountain_restore_keeps_original_history(sandbox, monkeypatch):
    ed, _, current = compared_editor(sandbox, monkeypatch)
    ed.buffer[2].text = "Unrepresentable\nbody."
    ed.touch()
    ed.execute_command(f"compare {sandbox / 'older.fountain'}")
    active = ed.undo_current
    before = current.read_bytes()
    ed.execute_command("restore 2")
    assert ed.undo_current is active and ed.buffer[0].text == "She leaves."
    assert current.read_bytes() == before and "refused" in ed.status.lower()
