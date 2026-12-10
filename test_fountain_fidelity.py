"""Source fidelity tests use authored Fountain and actual editor publication."""
import copy
import pytest
import config
import recovery
import app
from editor import Editor
from fountain import from_fountain, to_fountain
from test_backups import sandbox


@pytest.mark.parametrize('source', [
    '\ufeffTitle:   A Film\r\nAuthor:  Writer\r\n\r\nINT. ROOM - DAY\r\n\r\nHe waits.  \r\n\r\n',
    '\n\n!An action.\n\n@Alice\nHello.\n\n> CUT TO:  \n',
    'Title: Film\n    continued\nCustom field: keep\n\n# Act 1\n\n= summary\n\n/*\nold scene\n*/\n\n===\n\nHe waits.',
    'Title: X\r\rINT. ROOM - DAY\r\rHe waits.\r',
    'Title: X\nTitle: Y\n\n\n',
    '', '\n\n', '\ufeff',
])
def test_unchanged_import_is_exact(source):
    meta, buf = from_fountain(source, preserve_source=True)
    assert to_fountain(meta, buf) == source


@pytest.mark.parametrize('newline', ['\n', '\r\n', '\r'])
def test_text_patch_preserves_other_source(newline):
    source = '\ufeff' + newline.join(['Title:   Film', '', '# Act I', '', 'INT. ROOM - DAY', '', '  He waits.  ', '', '/*', 'discarded scene', '*/', '', '@Alice', 'Hello.', '', '===', ''])
    meta, buf = from_fountain(source, preserve_source=True)
    next(line for line in buf if line['text'] == 'He waits.')['text'] = 'She waits.'
    assert to_fountain(meta, buf) == source.replace('He waits.', 'She waits.')


def test_multiple_patches_and_duplicate_lines():
    source = 'INT. ROOM - DAY\n\nHe waits.\n\nHe waits.\n\nHe waits.\n'
    meta, buf = from_fountain(source, preserve_source=True)
    buf[1]['text'] = 'First.'
    buf[3]['text'] = 'Last.'
    assert to_fountain(meta, buf) == 'INT. ROOM - DAY\n\nFirst.\n\nHe waits.\n\nLast.\n'


def test_patch_that_changes_parse_classification_is_rejected():
    meta, buf = from_fountain('He waits.\n', preserve_source=True)
    buf[0]['text'] = 'INT. HOUSE - DAY'
    saved = to_fountain(meta, buf)
    assert saved.startswith('!')
    assert from_fountain(saved)[1] == buf


def test_structural_change_falls_back_and_preserves_notes():
    meta, buf = from_fountain('He waits. [[keep me]]\n\n===\n', preserve_source=True)
    buf.insert(0, {'type':'action', 'text':'She enters.'})
    saved = to_fountain(meta, buf)
    assert '[[keep me]]' in saved and '===' in saved and 'She enters.' in saved


def test_centered_annotation_does_not_restore_old_formatting():
    meta, buf = from_fountain('> THE END < [[note]]\n', preserve_source=True)
    del buf[0]['centered']
    saved = to_fountain(meta, buf)
    assert '[[note]]' in saved
    assert not from_fountain(saved)[1][0].get('centered')


@pytest.fixture
def opened(sandbox, monkeypatch):
    monkeypatch.setattr(Editor, 'setup_colors', lambda self: None)
    monkeypatch.setattr(Editor, 'run', lambda self: self)
    class Screen:
        def clear(self): pass
    source = b'\xef\xbb\xbfTitle:   Film\r\n\r\nINT. ROOM - DAY\r\n\r\nHe waits.  \r\n\r\n'
    path = sandbox / 'film.fountain'
    path.write_bytes(source)
    ed = app.open_and_run(Screen(), copy.deepcopy(config.DEFAULT_CONFIG), str(path))
    return ed, path, source


def test_editor_unchanged_save_preserves_bytes_and_avoids_backup(opened):
    ed, path, source = opened
    assert ed.save()
    assert path.read_bytes() == source
    assert not recovery.backup_directory(path).exists()


def test_editor_patch_autosave_and_explicit_save(opened):
    ed, path, source = opened
    ed.buffer[1]['text'] = 'She waits.'
    ed.touch()
    ed.last_autosave = -10000
    ed.maybe_autosave()
    expected = source.replace(b'He waits.', b'She waits.')
    assert recovery.read_snapshot(ed.session_slot)['text'].encode('utf-8') == expected
    assert ed.save()
    assert path.read_bytes() == expected
    backups = list(recovery.backup_directory(path).glob('*.fountain'))
    assert len(backups) == 1 and backups[0].read_bytes() == source


def test_undo_restores_verbatim_source(opened):
    ed, path, source = opened
    ed.snapshot()
    ed.buffer[1]['text'] = 'She waits.'
    ed.touch()
    ed.undo()
    assert ed.save() and path.read_bytes() == source

@pytest.mark.parametrize('newline', ['\r\n', '\r'])
def test_structural_fallback_preserves_uniform_newlines_and_bom(newline):
    meta, buf = from_fountain('\ufeffHe waits.' + newline, preserve_source=True)
    buf.append({'type':'action','text':'She enters.'})
    saved = to_fountain(meta, buf)
    assert saved.startswith('\ufeff')
    assert saved.count(newline) == 3
    assert '\n' not in saved.replace(newline, '')
    assert from_fountain(saved)[1] == buf
