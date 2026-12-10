"""Ownership and integration regressions for the live editor buffer."""
import config
import pytest

from app import open_and_run
from editor import Editor
from fountain import from_fountain
from screenplay_buffer import ScreenplayBuffer, ScreenplayElement
from test_backups import sandbox
from test_scriptee import _FakeStdscr, _make_editor


def test_editor_owns_duplicate_input_elements_and_nested_fields():
    original = {"type": "action", "text": "First.", "annotations": ["[[camera]]"]}
    source = [original, original]
    ed = _make_editor(buffer=source)

    ed.handle_normal(ord("x"))
    ed.buffer[0]["annotations"].append("[[second note]]")

    assert ed.buffer[0]["text"] == "irst."
    assert ed.buffer[1] == {"type": "action", "text": "First.", "annotations": ["[[camera]]"]}
    assert original == ed.buffer[1]
    source.clear()
    assert len(ed.buffer) == 2


def test_structural_mutations_keep_owned_typed_elements():
    line = {"type": "action", "text": "First.", "annotations": ["[[camera]]"]}
    buffer = ScreenplayBuffer([line])
    buffer.append(line)
    buffer.insert(1, line)
    buffer[0] = line
    buffer[1:2] = [line]
    buffer += [line]
    buffer *= 2
    buffer.reverse()
    assert len(buffer) == 8
    assert all(isinstance(element, ScreenplayElement) for element in buffer)
    buffer[0].kind = "dialogue"
    buffer[0].text = "Done."
    buffer[0]["annotations"].clear()
    assert all(element == line for element in buffer[1:])
    assert buffer[0] == {"type": "dialogue", "text": "Done.", "annotations": []}

    before = list(buffer)
    with pytest.raises(TypeError):
        buffer.extend([line, None])
    with pytest.raises(ValueError):
        buffer[::2] = [line]
    assert all(left is right for left, right in zip(buffer, before, strict=True))


def test_insert_split_undo_redo_and_reopen_keep_typed_elements(sandbox, monkeypatch):
    path = sandbox / "script.fountain"
    source = "\ufeffAri stops.— Then nothing.\r\n"
    path.write_bytes(source.encode("utf-8"))
    metadata, imported = from_fountain(source, preserve_source=True)
    monkeypatch.setattr(Editor, "setup_colors", lambda self: None)
    screen = _FakeStdscr()
    ed = Editor(screen, config.DEFAULT_CONFIG, metadata, imported, str(path))
    ed.cx = 10
    ed.handle_insert(10)
    assert [line.text for line in ed.buffer] == ["Ari stops.", "— Then nothing."]
    ed.undo()
    assert ed.buffer[0].text == "Ari stops.— Then nothing."
    ed.redo()
    assert ed.save()

    monkeypatch.setattr(Editor, "run", lambda self: self)
    reopened = open_and_run(screen, config.DEFAULT_CONFIG, str(path), readonly=True)
    assert all(isinstance(line, ScreenplayElement) for line in reopened.buffer)
    assert [line.text for line in reopened.buffer if line.text] == ["Ari stops.", "— Then nothing."]
    reopened.handle_insert(ord("x"))
    assert not reopened.dirty
