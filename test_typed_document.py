"""Contracts shared by the live editor, storage and mapping interfaces."""

import json

import pytest

from screenplay_buffer import ScreenplayBuffer
from test_scriptee import _make_editor


@pytest.mark.parametrize("fields", [
    {"type": "unrecognized", "text": "First."},
    {"type": "action"},
    {"type": "action", "text": None},
    {"type": "action", "text": "First.", "centered": 1},
    {"type": "action", "text": "First.", "annotations": [False]},
])
def test_invalid_element_cannot_replace_a_live_position(fields):
    buffer = ScreenplayBuffer([{"type": "action", "text": "Original."}])
    original = buffer[0]
    with pytest.raises(ValueError):
        buffer[:] = [{"type": "action", "text": "Valid."}, fields]
    assert len(buffer) == 1 and buffer[0] is original


def test_required_fields_and_batch_updates_are_atomic():
    line = _make_editor().buffer[0]
    with pytest.raises(ValueError):
        line.update(text="Allowed.", dual=1)
    assert line.text == ""
    with pytest.raises(ValueError):
        line.pop("text")
    with pytest.raises(ValueError):
        del line["type"]
    assert line == {"type": "action", "text": ""}


def test_editor_kind_changes_remain_json_and_source_compatible():
    from screenplay_buffer import ElementKind, ScreenplayDocument

    ed = _make_editor(buffer=[{"type": "action", "text": "INT. STATION - NIGHT"}])
    ed.execute_command(ed.cfg["keybinds"]["heading"])
    assert isinstance(ed.document, ScreenplayDocument) and ed.document.buffer is ed.buffer
    assert ed.buffer[0].kind is ElementKind.HEADING
    assert json.loads(json.dumps(ed.buffer)) == [{"type": "heading", "text": "INT. STATION - NIGHT"}]
    ed.undo()
    assert ed.buffer[0].kind is ElementKind.ACTION
