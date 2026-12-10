"""Regression probes for the fork's data integrity and production features."""
import copy
import curses
from pathlib import Path
import pytest
import scriptee as s
from document_state import load_state
from test_scriptee import _make_editor, _FakeWChStdscr

@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setattr(s.config, 'RECOVERY_DIR', tmp_path / 'recovery')
    monkeypatch.setattr(s.config, 'CONFIG_DIR', tmp_path / 'config')
    monkeypatch.setattr(s.recovery, 'RECENT_FILES_PATH', tmp_path / 'config' / 'recent.txt')

@pytest.mark.parametrize('kind,text', [('action','!Bang'), ('action','@home'), ('action','SUPER: Two years later'), ('character','MONTAGE'), ('character','INT. HOUSE'), ('character','CUT TO:'), ('shot','CLOSE UP')])
def test_element_roundtrip(kind,text):
    _, result = s.from_fountain(s.to_fountain({}, [{'type':kind,'text':text}]))
    assert result[0]['type'] == kind
    assert result[0]['text'] == text

@pytest.mark.parametrize('text',['INT. HOUSE - DAY','@home','(literal dialogue)','# hashtag','===','> CUT TO:','!Bang'])
def test_reserved_dialogue_roundtrip(text):
    buffer = [{'type':'character','text':'JOHN'}, {'type':'dialogue','text':text}]
    _, result = s.from_fountain(s.to_fountain({},buffer))
    assert result == buffer

def test_annotations_and_pagebreaks_survive():
    text = '# Act One\n\nINT. ROOM - DAY\n\n= A synopsis\n\nHe [[inline note]] waits.\n\n/*\nold material\n*/\n\n===\n\nEXT. STREET - DAY\n'
    metadata, buffer = s.from_fountain(text)
    saved = s.to_fountain(metadata,buffer)
    for snippet in ('# Act One','= A synopsis','He [[inline note]] waits.','/*\nold material\n*/','==='):
        assert snippet in saved
    _, again = s.from_fountain(saved)
    assert [x['type'] for x in again] == [x['type'] for x in buffer]
    assert s.paginate_buffer(buffer)[1] == 2

def test_inline_note_survives_edit():
    metadata, buffer = s.from_fountain('He [[do not lose]] waits.\n')
    buffer[0]['text'] = 'She waits.'
    assert '[[do not lose]]' in s.to_fountain(metadata,buffer)

def test_recovery_keys_do_not_collide(tmp_path):
    assert s.recovery_key_for_path(tmp_path/'a-b.fountain') != s.recovery_key_for_path(tmp_path/'a_b.fountain')

def test_new_version_exclusive_write(tmp_path):
    path=tmp_path/'draft.fountain'; path.write_text('original')
    with pytest.raises(FileExistsError): s.atomic_write_text(path,'other',exclusive=True)
    assert path.read_text()=='original'
    assert not list(tmp_path.glob('.*.tmp*'))

def test_version_glob_and_bad_utf8(tmp_path):
    a=tmp_path/'Film [A].fountain'; b=tmp_path/'Film [A]_v2.fountain'
    a.write_text('one'); b.write_bytes(b'\xff')
    assert s.next_version_number(a)==3
    assert s.label_for_version_file(b)==''

def test_readonly_cannot_save(tmp_path):
    p=tmp_path/'a.fountain'; p.write_text('original')
    ed=_make_editor(buffer=[{'type':'action','text':'new'}]); ed.filepath=str(p); ed.readonly=True
    assert ed.save() is False
    assert ed.execute_command('wq') is None
    assert p.read_text()=='original'

def test_save_failure_does_not_quit(tmp_path,monkeypatch):
    ed=_make_editor(save_dir=tmp_path); ed.dirty=True
    def fail(*args,**kwargs): raise OSError('disk full')
    monkeypatch.setattr(s.editor,'atomic_write_text',fail)
    assert ed.execute_command('wq') is None
    assert ed.dirty and 'disk full' in ed.status

def test_open_refuses_unsaved(tmp_path,monkeypatch):
    ed=_make_editor(); ed.dirty=True
    monkeypatch.setattr(s.editor,'open_file_screen',lambda *_: pytest.fail('must not open picker'))
    assert ed.execute_command('o') is None
    assert 'Unsaved' in ed.status

def test_external_change_protection(tmp_path):
    p=tmp_path/'draft.fountain'; p.write_text('original')
    ed=_make_editor(buffer=[{'type':'action','text':'mine'}]); ed.filepath=str(p); ed.disk_signature=ed.file_signature(p)
    p.write_text('external'); assert ed.save() is False; assert p.read_text()=='external'

def test_save_as_cannot_clobber(tmp_path):
    p=tmp_path/'draft.fountain'; p.write_text('original')
    ed=_make_editor(); assert ed.save(str(p)) is False; assert p.read_text()=='original'

def test_deletion_revision_marks():
    ed=_make_editor(buffer=[{'type':'action','text':'A.'},{'type':'action','text':'B.'}]); ed.lock_revision('Blue')
    del ed.buffer[0]; ed.touch(); assert ed.revised_line_indices()=={0}

def test_dual_revision_marks():
    ed=_make_editor(buffer=[{'type':'character','text':'JOHN'}]); ed.lock_revision('Blue')
    ed.buffer[0]['dual']=True; ed.touch(); assert ed.revised_line_indices()=={0}

def test_revision_baseline_and_flags_persist(tmp_path,monkeypatch):
    monkeypatch.setattr(s.Editor,'setup_colors',lambda self: None)
    path=tmp_path/'draft.fountain'; buffer=[{'type':'heading','text':'INT. ROOM - DAY'},{'type':'action','text':'Old.'}]
    ed=s.Editor(None,copy.deepcopy(s.DEFAULT_CONFIG),{},buffer,None)
    ed.execute_command('flag 1 rewrite'); ed.lock_revision('Blue'); ed.buffer[1]['text']='New.'; ed.touch()
    assert ed.save(str(path))
    metadata, buf=s.from_fountain(path.read_text()); reopened=s.Editor(None,copy.deepcopy(s.DEFAULT_CONFIG),metadata,buf,str(path))
    assert reopened.revised_line_indices()=={1}
    assert reopened.flags[1]['comment']=='rewrite'
    reopened.execute_command('flags 1'); assert reopened.cy==0
    reopened.do_version_new('Branch')
    assert load_state(reopened.recovery_path)['flags']['1']['comment']=='rewrite'
    reopened.execute_command('unflag 1'); assert not reopened.flags

def test_legacy_flag_drift_does_not_jump():
    ed=_make_editor(buffer=[{'type':'heading','text':'INT. ROOM - DAY'},{'type':'action','text':'Wait.'}])
    ed.flags = {1: {'heading': 'INT. ROOM - DAY', 'comment': 'check'}}
    ed.buffer[0]['text']='EXT. STREET - DAY'; ed.cy=1; ed.touch(); ed.execute_command('flags 1')
    assert ed.cy==1 and 'shifted' in ed.status

def test_autosave_checked_for_continuous_input(monkeypatch):
    ed=_make_editor(); keys=iter([ord('x'),ord('x'),ord('x')]); calls=[]
    monkeypatch.setattr(curses,'curs_set',lambda *_:None)
    monkeypatch.setattr(ed.stdscr,'timeout',lambda *_:None,raising=False)
    monkeypatch.setattr(ed,'render',lambda:None)
    monkeypatch.setattr(s.editor,'read_key',lambda *_:next(keys))
    monkeypatch.setattr(ed,'maybe_autosave',lambda:calls.append(1))
    monkeypatch.setattr(ed,'handle_normal',lambda _: 'QUIT' if len(calls)==3 else None)
    ed.run(); assert len(calls)==3

def test_unicode_key_collision():
    character=chr(curses.KEY_DOWN)
    screen=_FakeWChStdscr([character,curses.KEY_DOWN]); code=s.read_key(screen)
    assert code!=curses.KEY_DOWN and s.is_printable_char(code)
    assert s.ui_helpers.key_character(code)==character
    assert s.read_key(screen)==curses.KEY_DOWN

def test_pdf_cannot_overwrite_screenplay(tmp_path):
    path=tmp_path/'draft.fountain'; path.write_text('original')
    with pytest.raises(ValueError): s.export_pdf(path,{},[{'type':'action','text':'New.'}])
    assert path.read_text()=='original'

def test_multiline_metadata_and_unknown_body():
    m,b=s.from_fountain('Title: Test\nContact:\n    first\n    second\n\nSUPER: Two years later\n')
    assert m['Contact']=='\nfirst\nsecond' and b[0]['type']=='action'
    assert s.from_fountain(s.to_fountain(m,b))[0]==m

def test_pdf_notes_hidden_and_forced_break(tmp_path):
    from pypdf import PdfReader
    _, buf = s.from_fountain('INT. ROOM - DAY\n\nHe [[private note]] waits.\n\n[[private standalone]]\n\n===\n\nEXT. ROAD - DAY\n\nShe leaves.\n')
    path = tmp_path/'script.pdf'; s.export_pdf(path, {}, buf, cover_page=False)
    pdf=PdfReader(str(path)); assert len(pdf.pages)==s.paginate_buffer(buf)[1]==2
    assert 'private' not in ''.join(page.extract_text() for page in pdf.pages)
    assert 'She leaves.' in ' '.join(pdf.pages[1].extract_text().split())

def test_pdf_symlink_cannot_overwrite_screenplay(tmp_path):
    target=tmp_path/'draft.fountain'; target.write_text('original')
    alias=tmp_path/'draft.pdf'
    try:
        alias.symlink_to(target)
    except OSError as exc:
        if getattr(exc, 'winerror', None) != 1314:
            raise
        pytest.skip('Windows runner lacks symbolic-link privilege')
    with pytest.raises(ValueError): s.export_pdf(alias, {}, [{'type':'action','text':'new'}])
    assert target.read_text()=='original'

def test_cover_preserves_unprompted_metadata(monkeypatch):
    monkeypatch.setattr(curses,'curs_set',lambda *_:None)
    cfg=copy.deepcopy(s.DEFAULT_CONFIG); cfg['prompts']['fields']=['Title']
    result=s.new_file_metadata(_FakeWChStdscr([10]),cfg,initial={'Title':'Draft','Revision':'Blue','Version Label':'Test'})
    assert result=={'Title':'Draft','Revision':'Blue','Version Label':'Test'}
