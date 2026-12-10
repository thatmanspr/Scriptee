"""Filesystem fault cases around the real screenplay publication boundary."""

import os
from pathlib import Path

import pytest

import document_state
import editor
import recovery
from test_backups import existing, sandbox


@pytest.mark.parametrize("interference", ["replace", "remove"])
def test_external_edit_during_staging_is_preserved(sandbox, monkeypatch, interference):
    ed, path = existing(sandbox)
    original = recovery.preserve_file_mode

    def change_at_staging(stream, temporary, mode):
        original(stream, temporary, mode)
        if temporary.parent == path.parent:
            if interference == "replace":
                path.write_bytes(b"An external edit.")
            else:
                path.unlink()

    with monkeypatch.context() as fault:
        fault.setattr(recovery, "preserve_file_mode", change_at_staging)
        assert not ed.save()
    assert ed.dirty
    if interference == "replace":
        assert path.read_bytes() == b"An external edit."
    else:
        assert not path.exists()
    assert not document_state.pending_path(recovery.recovery_path_for(path)).exists()
    destination = sandbox / "Separate.fountain"
    assert ed.save(str(destination)) and destination.read_bytes() == b"Replacement.\n"


def test_external_metadata_change_after_publication_is_preserved(sandbox, monkeypatch):
    ed, path = existing(sandbox)
    slot = recovery.recovery_path_for(path)
    new_flags = {1: {"heading": "INT. HALL", "comment": "External note."}}
    original = editor.atomic_write_text

    def change_after_publish(target, *args, **kwargs):
        original(target, *args, **kwargs)
        if target == path:
            document_state.save_state(slot, new_flags, "White", [], [])

    monkeypatch.setattr(editor, "atomic_write_text", change_after_publish)
    assert not ed.save() and ed.dirty
    assert path.read_bytes() == b"Replacement.\n"
    assert document_state.load_state(slot)["flags"] == {"1": new_flags[1]}
    assert document_state.reconcile_pending(path, slot) == "conflict"


def test_maximum_length_filename_can_be_published(sandbox):
    if not hasattr(os, "pathconf"):
        pytest.skip("requires a filesystem component-length query")
    length = os.pathconf(sandbox, "PC_NAME_MAX")
    suffix = ".fountain"
    target = sandbox / ("a" * (length - len(suffix)) + suffix)
    recovery.atomic_write_bytes(target, b"Saved.", exclusive=True)
    assert target.read_bytes() == b"Saved."


def test_new_destination_cannot_follow_dangling_symlink(sandbox):
    target = sandbox / "New.fountain"
    referent = sandbox / "Missing.fountain"
    try:
        target.symlink_to(referent)
    except (NotImplementedError, OSError):
        pytest.skip("symlinks unavailable in this test environment")
    with pytest.raises(FileExistsError):
        recovery.atomic_write_bytes(target, b"Saved.", exclusive=True)
    assert target.is_symlink() and not referent.exists()


def test_failed_journal_cleanup_reports_committed_save_and_replays(sandbox, monkeypatch):
    ed, path = existing(sandbox)
    slot = recovery.recovery_path_for(path)
    journal = document_state.pending_path(slot)
    original_unlink = Path.unlink

    def deny_cleanup(target, *args, **kwargs):
        if target == journal:
            raise PermissionError("journal cleanup denied")
        return original_unlink(target, *args, **kwargs)

    with monkeypatch.context() as fault:
        fault.setattr(Path, "unlink", deny_cleanup)
        assert ed.save() and not ed.dirty
        assert "journal" in ed.status.lower()
    assert path.read_bytes() == b"Replacement.\n"
    assert journal.exists() and document_state.reconcile_pending(path, slot) == "replayed"
    assert not journal.exists()


def test_legacy_flag_keys_cannot_alias_each_other():
    flag = {"heading": "INT. HALL", "comment": "Keep both comments."}
    state = document_state.make_state({"1": flag, "01": flag}, "White", [], [])
    assert not document_state.valid_state(state)
    state["flags"].pop("1")
    assert document_state.valid_state(state)


def test_duplicate_json_keys_are_retained_as_invalid_sidecar(sandbox):
    ed, path = existing(sandbox)
    slot = recovery.recovery_path_for(path)
    sidecar = slot.with_suffix(".state.json")
    sidecar.parent.mkdir(parents=True)
    source = b'{"schema":1,"flags":{"1":{"heading":"H","comment":"A"},"1":{"heading":"H","comment":"B"}},"revision":{"color":"White","baseline":[],"history":[]}}'
    sidecar.write_bytes(source)
    assert document_state.load_state(slot) == {}
    assert not ed.save() and path.read_bytes() == b"Original.\r\n"
    assert sidecar.read_bytes() == source
