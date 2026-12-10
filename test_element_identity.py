"""Identity contracts across live editing and persisted undo."""
from copy import deepcopy

import pytest

from test_scriptee import _make_editor


def identities(elements):
    return [element.element_id for element in elements]


def test_equal_elements_can_be_reordered_and_undone():
    line = {"type": "heading", "text": "INT. STATION - NIGHT"}
    ed = _make_editor(buffer=[line, line])
    original = identities(ed.buffer)
    assert len(set(original)) == 2
    ed.snapshot()
    ed.buffer.reverse()
    ed.touch()
    assert identities(ed.buffer) == original[::-1]
    ed.undo()
    assert identities(ed.buffer) == original
    ed.redo()
    assert identities(ed.buffer) == original[::-1]


def test_rename_split_merge_and_copy_have_distinct_identity_rules():
    ed = _make_editor(buffer=[{"type": "character", "text": "ARI"},
                              {"type": "dialogue", "text": "Wait. Stay."}])
    cue, dialogue = identities(ed.buffer)
    ed.rename_character("ARI", "RENÉ")
    assert identities(ed.buffer) == [cue, dialogue]
    ed.cy, ed.cx = 1, len("Wait.")
    ed.handle_insert(10)
    remainder = ed.buffer[2].element_id
    assert len({cue, dialogue, remainder}) == 3
    assert identities(ed.buffer) == [cue, dialogue, remainder]
    ed.snapshot()
    ed.cx = 0
    ed.handle_insert(127)
    assert identities(ed.buffer) == [cue, dialogue]
    ed.undo()
    assert identities(ed.buffer) == [cue, dialogue, remainder]

    ed.mode = "NORMAL"
    ed.cy = 0
    for key in "yyp":
        ed.handle_normal(ord(key))
    pasted = ed.buffer[1].element_id
    assert pasted not in {cue, dialogue, remainder}
    ed.undo()
    assert identities(ed.buffer) == [cue, dialogue, remainder]
    ed.redo()
    assert identities(ed.buffer) == [cue, pasted, dialogue, remainder]


def test_saved_identity_reopens_and_survives_branching(tmp_path):
    from history_store import load_history

    ed = _make_editor(buffer=[{"type": "heading", "text": "INT. STATION - NIGHT"}] * 2)
    original = identities(ed.buffer)
    ed.cfg["behavior"]["persistent_undo"] = True
    ed.recovery_path = tmp_path / "script.swp"
    ed.disk_signature = "fingerprint"
    ed.snapshot()
    ed.buffer.reverse()
    ed.touch()
    ed.persist_saved_history()

    reopened = _make_editor(buffer=deepcopy(list(ed.buffer)))
    reopened.cfg["behavior"]["persistent_undo"] = True
    reopened.recovery_path = ed.recovery_path
    reopened.disk_signature = ed.disk_signature
    reopened.restore_saved_history()
    assert identities(reopened.buffer) == original[::-1]
    reopened.undo()
    assert identities(reopened.buffer) == original
    reopened.snapshot()
    reopened.buffer[1].text = "INT. STATION - DAWN"
    reopened.touch()
    reopened.persist_saved_history()
    root, _, count = load_history(ed.recovery_path, ed.disk_signature, reopened.buffer)
    assert count == 3 and len(root["children"]) == 2


def test_saved_history_rejects_duplicate_ids_even_in_an_inactive_branch():
    from history_store import decode, encode

    ed = _make_editor(buffer=[{"type": "action", "text": "Wait."}])
    ed.snapshot()
    ed.insert_blank_line()
    ed.undo()
    data = encode(ed.undo_root, ed.undo_current, "fingerprint")
    data["nodes"][1]["element_ids"][1][0] = data["nodes"][0]["element_ids"][0]
    with pytest.raises(ValueError, match="Duplicate"):
        decode(data, "fingerprint", ed.buffer)


def test_legacy_history_keeps_branches_and_only_infers_unchanged_identities(tmp_path):
    import json
    from history_store import load_history
    from history import materialize

    first = {"type": "action", "text": "First."}
    last = {"type": "action", "text": "Last."}
    amended = {"type": "action", "text": "Amended."}
    alternate = {"type": "action", "text": "Alternate."}
    legacy = {
        "schema": 1, "signature": "fingerprint", "current": 1,
        "nodes": [
            {"buffer": [first, last], "parent": None, "cy": 0, "cx": 0, "ts": 0, "last": 1},
            {"patch": [1, [last], [amended]], "parent": 0, "cy": 1, "cx": 0, "ts": 1},
            {"patch": [1, [last], [alternate]], "parent": 0, "cy": 1, "cx": 0, "ts": 2},
        ],
    }
    slot = tmp_path / "script.swp"
    slot.with_suffix(".history.json").write_text(json.dumps(legacy), encoding="utf-8")
    root, current, count = load_history(slot, "fingerprint", [first, amended])
    root_lines = materialize(root)
    current_lines = materialize(current)
    alternate_lines = materialize(root["children"][1])
    assert count == 3 and root["_last_child"] is current
    assert alternate_lines == [first, alternate]
    assert root_lines[0].element_id == current_lines[0].element_id == alternate_lines[0].element_id
    assert len({root_lines[1].element_id, current_lines[1].element_id, alternate_lines[1].element_id}) == 3


def test_sidecar_save_refuses_equal_content_from_a_different_live_identity(tmp_path):
    from history_store import save_history

    ed = _make_editor(buffer=[{"type": "action", "text": "First."}] * 2)
    slot = tmp_path / "script.swp"
    save_history(slot, ed.undo_root, ed.undo_current, "fingerprint", ed.buffer)
    original = slot.with_suffix(".history.json").read_bytes()
    ed.buffer.reverse()
    with pytest.raises(ValueError, match="live element IDs"):
        save_history(slot, ed.undo_root, ed.undo_current, "fingerprint", ed.buffer)
    assert slot.with_suffix(".history.json").read_bytes() == original
