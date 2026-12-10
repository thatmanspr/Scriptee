"""Independent regression probes from the dev20 review."""
import copy
import random
import pytest
import config
import editor
from editor import Editor
from editor_history import EditorHistory
from editor_renderer import EditorRenderer
from source_document import SourceDocument, SourceSpan
from fountain import from_fountain, to_fountain
from test_backups import sandbox


@pytest.mark.parametrize('uptime', [0.0, 0.1, 14.9])
def test_first_autosave_on_fresh_boot(sandbox, monkeypatch, uptime):
    monkeypatch.setattr(Editor, 'setup_colors', lambda self: None)
    monkeypatch.setattr(editor.time, 'monotonic', lambda: uptime)
    monkeypatch.setattr(config, 'AUTOSAVE_INTERVAL', 15)
    ed = Editor(None, copy.deepcopy(config.DEFAULT_CONFIG), {},
                [{'type':'action','text':'First edit.'}], None)
    ed.dirty = True
    ed.maybe_autosave()
    assert ed.session_slot.exists()
    before = ed.session_slot.read_bytes()
    ed.buffer[0]['text'] = 'Second edit.'
    ed.maybe_autosave()
    assert ed.session_slot.read_bytes() == before
    monkeypatch.setattr(editor.time, 'monotonic', lambda: uptime + 15.001)
    ed.maybe_autosave()
    assert b'Second edit.' in ed.session_slot.read_bytes()


def test_page_count_on_fresh_boot(sandbox, monkeypatch):
    monkeypatch.setattr(Editor, 'setup_colors', lambda self: None)
    monkeypatch.setattr(editor.time, 'monotonic', lambda: 0.0)
    ed = Editor(None, copy.deepcopy(config.DEFAULT_CONFIG), {},
                [{'type':'action','text':'word ' * 5000}], None)
    assert ed.page_estimate() > 1


def test_controller_extraction():
    assert Editor.render is EditorRenderer.render
    assert Editor.undo is EditorHistory.undo
    assert Editor.redo is EditorHistory.redo


@pytest.mark.parametrize('prefix', ['', '\ufeff'])
@pytest.mark.parametrize('sep', ['\n', '\r\n', '\r'])
def test_source_index_real_document(prefix, sep):
    source = prefix + sep.join(['Title: Test', '', '.Flashback', '', '  She waits.  ', '', '[[First', 'Second]]', ''])
    meta, buffer = from_fountain(source, preserve_source=True)
    spans = meta.source_document.spans
    assert len(spans) == len(buffer)
    assert [span.extract(source) for span in spans] == ['.Flashback', '  She waits.  ', '[[First', 'Second]]']
    buffer[1]['text'] = 'He waits.'
    assert to_fountain(meta, buffer) == source.replace('She waits.', 'He waits.')


def test_source_index_invalid_bounds():
    assert SourceDocument.from_normalized('abc', [(0,3), None, (-1,2),(2,1),(0,4)]).spans == (SourceSpan(0,3),None,None,None,None)
    assert SourceDocument.from_normalized('\ufeff\ufeffabc', [(0,3), (0,4)]).spans == (SourceSpan(2,5), None)


def test_source_index_randomized_reference():
    rng = random.Random(416)
    for _ in range(200):
        tokens = [rng.choice(['a','b','é','\r','\n','\r\n']) for _ in range(rng.randrange(1,100))]
        text = rng.choice(['','\ufeff']) + ''.join(tokens)
        pos = int(text.startswith('\ufeff'))
        offsets = [pos]
        while pos < len(text):
            pos += 2 if text.startswith('\r\n',pos) else 1
            offsets.append(pos)
        spans = [tuple(sorted(rng.sample(range(len(offsets)),2))) for _ in range(10)]
        actual = SourceDocument.from_normalized(text, spans).spans
        assert actual == tuple(SourceSpan(offsets[a],offsets[b]) for a,b in spans)
