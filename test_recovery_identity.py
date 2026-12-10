"""Identity-bearing recovery and compatibility checks."""

import json

import app
import pytest
import recovery
from test_backups import sandbox
from test_identity_fidelity import open_editor
from test_recovery_bundles import open_recovered


@pytest.mark.parametrize("edited", ["Ari waits.", "Literal [[note]] in action.", ""])
def test_recovery_keeps_live_ids_through_duplicate_reordering(sandbox, monkeypatch, edited):
    path = sandbox / "copy.fountain"
    original = b".INT. STATION - NIGHT    \r\n\r\nINT. STATION - NIGHT\r\n\r\nOriginal.\r\n"
    path.write_bytes(original)
    writer = open_editor(path, monkeypatch)
    writer.snapshot()
    writer.buffer[2].text = edited
    writer.buffer.reverse()
    writer.touch()
    writer.maybe_autosave()
    expected_ids = [line.element_id for line in writer.buffer]
    restored = open_recovered(path, monkeypatch)
    assert [line.element_id for line in restored.buffer] == expected_ids
    assert restored.buffer[0].text == edited
    assert restored.recovery_copy_requires_save_as
    assert path.read_bytes() == original
    if edited != "Ari waits.":
        restored.snapshot()
        restored.buffer[0].text = "Ari waits."
        restored.touch()
    target = sandbox / "saved-copy.fountain"
    assert restored.save(str(target))
    assert target.read_bytes() == b"Ari waits.\r\n\r\nINT. STATION - NIGHT\r\n\r\n.INT. STATION - NIGHT    \r\n"


def test_invalid_ids_are_not_adopted_or_allowed_to_hide_an_older_copy(sandbox, monkeypatch):
    path = sandbox / "copy.fountain"
    path.write_bytes(b"Original.\n\nSecond.\n")
    older = open_editor(path, monkeypatch)
    older.snapshot()
    older.buffer[0].text = "Earlier."
    older.touch()
    older.maybe_autosave()

    monkeypatch.setattr(app, "confirm_recovery", lambda *_: False)
    newer = open_editor(path, monkeypatch)
    newer.snapshot()
    newer.buffer[0].text = "Later."
    newer.touch()
    newer.maybe_autosave()
    data = json.loads(newer.session_slot.read_text(encoding="utf-8"))
    data["element_ids"][1] = data["element_ids"][0]
    damaged = json.dumps(data).encode()
    newer.session_slot.write_bytes(damaged)
    restored = open_recovered(path, monkeypatch)
    assert restored.buffer[0].text == "Earlier."
    assert restored.buffer[0].element_id == older.buffer[0].element_id
    assert newer.session_slot.read_bytes() == damaged


def test_killed_identity_snapshot_writer_keeps_old_generation(tmp_path):
    import queue
    import threading

    from document_state import make_state
    from test_document_lock import child

    slot = tmp_path / "script.bundle.json"
    original_id = "0" * 32
    recovery.write_snapshot(slot, "Original.", make_state({}, "White", [], []),
                            (0, 0), None, element_ids=[original_id])
    before = slot.read_bytes()
    process = child("""import sys
from pathlib import Path
from document_state import make_state
import recovery
def pause(*args):
    print('ready', flush=True)
    sys.stdin.readline()
recovery.os.replace = pause
recovery.write_snapshot(Path(sys.argv[1]), 'Second.', make_state({}, 'White', [], []),
                        (0, 0), None, element_ids=['1' * 32])
""", slot)
    try:
        ready = queue.Queue()
        threading.Thread(target=lambda: ready.put(process.stdout.readline()), daemon=True).start()
        assert ready.get(timeout=15).strip() == "ready"
    finally:
        process.kill()
        process.communicate(timeout=10)
    assert slot.read_bytes() == before
    _, buffer = recovery.snapshot_document(recovery.read_snapshot(slot))
    assert buffer[0].element_id == original_id and buffer[0].text == "Original."
