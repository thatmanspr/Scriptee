import json
import pytest
import document_state as ds
import recovery
import config
import editor
from test_scriptee import _make_editor

@pytest.fixture
def slot(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'RECOVERY_DIR', tmp_path/'recovery')
    monkeypatch.setattr(config, 'CONFIG_DIR', tmp_path/'config')
    monkeypatch.setattr(recovery, 'RECENT_FILES_PATH', tmp_path/'recent.txt')
    return recovery.recovery_path_for(tmp_path/'film.fountain')

@pytest.mark.parametrize('bad', [[], {'schema':99}, {'schema':True}, {'schema':1,'flags':{'²':{'heading':'H','comment':'C'}}}, {'schema':1,'revision':{'color':'Blue','baseline':[{'type':'action','text':7}], 'history':[]}}, {'schema':1,'revision':{'color':'Blue','baseline':[{'type':'action','text':'x','dual':[]}], 'history':[]}}])
def test_invalid_state_is_not_used(slot,bad):
    p=slot.with_suffix('.state.json'); p.parent.mkdir(parents=True); p.write_text(json.dumps(bad))
    assert ds.load_state(slot)=={}
    assert json.loads(p.read_text())==bad

def test_metadata_replays_after_publication(tmp_path,slot,monkeypatch):
    p=tmp_path/'film.fountain'; ed=_make_editor(buffer=[{'type':'action','text':'New.'}]); ed.flags={1:{'heading':'H','comment':'C'}}
    with monkeypatch.context() as m:
        m.setattr(editor,'save_state',lambda *a: (_ for _ in ()).throw(OSError('disk full')))
        assert not ed.save(str(p))
    assert ds.reconcile_pending(p,slot)=='replayed'
    assert ds.load_state(slot)['flags']['1']['comment']=='C'
    assert ds.reconcile_pending(p,slot)=='none'

def test_interrupted_before_publication(tmp_path,slot):
    p=tmp_path/'film.fountain'; p.write_bytes(b'old')
    ds.prepare_pending(p,slot,b'new',{},'White',[],[])
    assert ds.reconcile_pending(p,slot)=='aborted'
    assert p.read_bytes()==b'old' and ds.load_state(slot)=={}

def test_external_change_never_replayed(tmp_path,slot):
    p=tmp_path/'film.fountain'; p.write_bytes(b'old')
    ds.prepare_pending(p,slot,b'new',{},'White',[],[])
    p.write_bytes(b'external')
    assert ds.reconcile_pending(p,slot)=='conflict'
    assert ds.pending_path(slot).exists() and p.read_bytes()==b'external'

def test_newer_metadata_not_overwritten(tmp_path,slot):
    p=tmp_path/'film.fountain'; p.write_bytes(b'old')
    ds.prepare_pending(p,slot,b'new',{},'White',[],[])
    p.write_bytes(b'new')
    ds.save_state(slot,{1:{'heading':'H','comment':'newer'}},'White',[],[])
    assert ds.reconcile_pending(p,slot)=='conflict'
    assert ds.load_state(slot)['flags']['1']['comment']=='newer'

def test_version_metadata_replays(tmp_path,slot,monkeypatch):
    p=tmp_path/'film.fountain'; p.write_text('Original.')
    ed=_make_editor(buffer=[{'type':'action','text':'New.'}]); ed.filepath=str(p); ed.flags={1:{'heading':'H','comment':'C'}}
    with monkeypatch.context() as m:
        m.setattr(editor,'save_state',lambda *a: (_ for _ in ()).throw(OSError('disk full')))
        ed.do_version_new('Second')
    from pathlib import Path
    target=Path(ed.filepath)
    assert target!=p and p.read_text()=='Original.'
    assert ds.reconcile_pending(target,ed.recovery_path)=='replayed'
    assert ds.load_state(ed.recovery_path)['flags']['1']['comment']=='C'


def test_invalid_json_journal_preserved(tmp_path,slot):
    p=tmp_path/'film.fountain'; journal=ds.pending_path(slot)
    journal.parent.mkdir(parents=True); journal.write_text('{invalid')
    assert ds.reconcile_pending(p,slot)=='conflict'
    assert journal.read_text()=='{invalid'

def test_corrupt_metadata_not_overwritten(slot):
    p=slot.with_suffix('.state.json'); p.parent.mkdir(parents=True); p.write_text('{broken')
    with pytest.raises(ValueError, match='metadata'):
        ds.save_state(slot,{},'White',[],[])
    assert p.read_text()=='{broken'

def test_unknown_schema_blocks_save(tmp_path,slot):
    p=tmp_path/'film.fountain'; p.write_text('Original.')
    sidecar=slot.with_suffix('.state.json'); sidecar.parent.mkdir(parents=True); sidecar.write_text('{"schema":2}')
    with pytest.raises(ValueError, match='metadata'):
        ds.prepare_pending(p,slot,b'new',{},'White',[],[])
    assert sidecar.read_text()=='{"schema":2}' and p.read_text()=='Original.'

def test_successful_save_removes_journal(tmp_path,slot):
    p=tmp_path/'film.fountain'
    ed=_make_editor(buffer=[{'type':'action','text':'New.'}])
    assert ed.save(str(p))
    assert not ds.pending_path(slot).exists()
    assert ds.load_state(slot)['schema']==1


def test_malformed_state_blocks_editor_save_without_overwrite(tmp_path,slot):
    p=tmp_path/'film.fountain'; p.write_text('Original.')
    ed=_make_editor(buffer=[{'type':'action','text':'New.'}]); ed.filepath=str(p); ed.disk_signature=ed.file_signature(p); ed.dirty=True
    sidecar=slot.with_suffix('.state.json'); sidecar.parent.mkdir(parents=True); sidecar.write_text('[]')
    assert not ed.save() and ed.dirty
    assert p.read_text()=='Original.' and sidecar.read_text()=='[]'
