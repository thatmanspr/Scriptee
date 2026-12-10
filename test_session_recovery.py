"""Session isolation tests use real Editor initialization, not bare stubs."""
import copy
import os
import pytest
import config
import recovery
import document_state as ds
from editor import Editor
from test_backups import sandbox

@pytest.fixture
def sessions(sandbox, monkeypatch):
    monkeypatch.setattr(Editor, 'setup_colors', lambda self: None)
    p = sandbox/'film.fountain'
    p.write_text('INT. ROOM - DAY\n\nOriginal.\n', encoding='utf-8')
    def make():
        return Editor(None, copy.deepcopy(config.DEFAULT_CONFIG), {},
                      [{'type':'heading','text':'INT. ROOM - DAY'}, {'type':'action','text':'Original.'}], str(p))
    return p, make

def edit(ed, text):
    ed.buffer[1]['text'] = text
    ed.touch()
    ed.last_autosave = -10000
    ed.maybe_autosave()

def test_independent_snapshots_and_discard(sessions):
    p, make = sessions
    a,b = make(),make()
    edit(a,'A.'); edit(b,'B.')
    assert a.session_slot != b.session_slot
    assert 'A.' in a.session_slot.read_text() and 'B.' in b.session_slot.read_text()
    a.execute_command('q!')
    assert not a.session_slot.exists() and b.session_slot.exists()
    assert b.session_slot in recovery.recovery_candidates(recovery.recovery_path_for(p),p.read_bytes())

def test_stale_editor_can_autosave_after_other_save(sessions):
    p, make = sessions
    a,b = make(),make()
    edit(a,'A.'); assert a.save()
    edit(b,'B.')
    assert 'B.' in b.session_slot.read_text()
    assert not b.save() and 'A.' in p.read_text()

def test_metadata_conflict_without_text_change(sessions):
    p,make = sessions
    a,b = make(),make()
    a.execute_command('flag 1 first')
    b.execute_command('flag 1 second')
    assert b.dirty and 'another session' in b.status
    assert not b.save()
    assert ds.load_state(a.recovery_path)['flags']['1']['comment']=='first'
    b.last_autosave=-10000; b.maybe_autosave()
    assert recovery.read_snapshot(b.session_slot)['state']['flags']['1']['comment']=='second'

def test_save_does_not_delete_other_snapshot(sessions):
    p,make=sessions
    a,b=make(),make()
    edit(a,'A.'); edit(b,'B.'); other=b.session_slot; own=a.session_slot
    assert a.save()
    assert other.exists() and not own.exists()

def test_older_and_legacy_snapshots_remain_candidates(sessions):
    p,make=sessions
    a=make(); edit(a,'Older.'); os.utime(a.session_slot,(1,1))
    legacy=recovery.recovery_path_for(p); legacy.write_text('Legacy.')
    assert set(recovery.recovery_candidates(legacy,p.read_bytes()))=={legacy,a.session_slot}

def test_metadata_only_snapshot_is_not_hidden(sessions):
    p,make=sessions
    a=make(); a.session_slot.parent.mkdir(parents=True,exist_ok=True)
    recovery.write_snapshot(a.session_slot, p.read_text(), ds.make_state({1:{'heading':'H','comment':'keep'}},'White',[],[]),(0,0),a.disk_signature)
    assert a.session_slot in recovery.recovery_candidates(a.recovery_path,p.read_bytes())

def test_same_content_metadata_snapshot_fingerprint(sessions):
    p,make=sessions
    a=make(); a.execute_command('flag 1 first')
    state,signature=ds.load_state_snapshot(a.recovery_path)
    assert state['flags']['1']['comment']=='first' and signature==a.state_signature


def test_open_recovers_copy_without_claiming_source(sessions, monkeypatch):
    import app
    p,make=sessions
    a=make(); edit(a,'Recovered.'); source=a.session_slot
    a.flags={1:{'heading':'INT. ROOM - DAY','comment':'private'}}
    a.last_autosave=-10000; a.maybe_autosave()
    monkeypatch.setattr(app,'confirm_recovery',lambda *_: True)
    monkeypatch.setattr(Editor,'run',lambda self:self)
    class Screen:
        def clear(self): pass
    b=app.open_and_run(Screen(),copy.deepcopy(config.DEFAULT_CONFIG),str(p))
    assert b.dirty and b.flags[1]['comment']=='private'
    assert b.session_slot!=source and source.exists()
    b.execute_command('q!')
    assert source.exists()
