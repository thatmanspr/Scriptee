"""Publication checks must catch canonical serializer failures, not just patches."""
import copy
import pytest
from fountain import from_fountain, verified_fountain, FountainFidelityError
from test_backups import sandbox, existing
from test_scriptee import _make_editor
import recovery

@pytest.mark.parametrize('text', ['Literal [[note]] in action.', '  indentation', 'Two\nlines', 'He waits. [[scripty2:dialogue]]'])
def test_unsafe_content_refused(text):
    with pytest.raises(FountainFidelityError):
        verified_fountain({}, [{'type':'action','text':text}])

def test_existing_file_not_published_on_semantic_mismatch(sandbox):
    ed, path = existing(sandbox)
    ed.buffer[0]['text'] = 'Literal [[note]] in action.'
    assert not ed.save()
    assert 'round-trip' in ed.status
    assert path.read_bytes() == b'Original.\r\n'
    assert ed.dirty
    assert not recovery.backup_directory(path).exists()

def test_autosave_keeps_previous_snapshot_on_semantic_mismatch(sandbox):
    ed, path = existing(sandbox)
    ed.recovery_path = sandbox / 'recover.swp'
    ed.recovery_path.write_text('Previous recovery.')
    ed.buffer[0]['text'] = 'Literal [[note]] in action.'
    ed.last_autosave = -10000
    ed.maybe_autosave()
    assert 'round-trip' in ed.status
    assert ed.recovery_path.read_text() == 'Previous recovery.'

@pytest.mark.parametrize('source', ['Title:   Film\n\n.First\n\n  He waits.  \n', '\ufeff.First\r\n\r\n  He waits.  \r\n'])
def test_new_title_field_preserves_body(source):
    meta, buf = from_fountain(source, preserve_source=True)
    meta['Version Label'] = 'Alternate'
    output = verified_fountain(meta, buf)
    assert '.First' in output and '  He waits.  ' in output
    assert from_fountain(output)[0]['Version Label'] == 'Alternate'
    assert output.startswith('\ufeff') == source.startswith('\ufeff')

def test_branch_preserves_imported_source(sandbox):
    source = 'Title:   Film\n\n.First\n\n  He waits.  \n'
    ed, path = existing(sandbox, source.encode())
    ed.metadata, ed.buffer = from_fountain(source, preserve_source=True)
    ed.do_version_new('Alternate')
    assert path.read_text() == source
    assert ed.filepath != str(path)
    from pathlib import Path
    assert Path(ed.filepath).read_text() == source.replace('Title:   Film', 'Title:   Film\nVersion Label: Alternate')

def test_readonly_insert_handler_refuses_mutation():
    ed = _make_editor(buffer=[{'type':'action','text':'Original.'}])
    ed.readonly = True
    ed.mode = 'INSERT'
    before = copy.deepcopy(ed.buffer)
    ed.handle_insert(ord('x'))
    assert ed.buffer == before and ed.mode == 'NORMAL'

def test_readonly_direct_flag_and_metadata_refused():
    ed = _make_editor(buffer=[{'type':'heading','text':'INT. ROOM - DAY'}])
    ed.readonly = True
    ed.flags = {}
    ed.do_flags('flag', '1 revise')
    assert ed.flags == {}
    assert not ed.persist_document_state()
