import copy
import json
import pytest
from history import materialize
from history_store import encode, decode, save_history, load_history
from test_scriptee import _make_editor
from config import validated_config


def branched():
    ed = _make_editor(buffer=[{'type':'action','text':'original'}])
    for text in ('first','second'):
        ed.snapshot(); ed.buffer[0]['text']=text; ed.touch()
    ed.undo(); ed.snapshot(); ed.buffer[0]['text']='alternate'; ed.touch()
    return ed


def test_roundtrip_branches(tmp_path):
    ed = branched(); slot = tmp_path/'script.swp'
    save_history(slot,ed.undo_root,ed.undo_current,'hash',ed.buffer)
    root,current,count = load_history(slot,'hash',ed.buffer)
    assert count==4
    assert materialize(current)==ed.buffer
    assert [materialize(n)[0]['text'] for n in root['children'][0]['children']]==['second','alternate']
    assert root['children'][0]['_last_child'] is current


@pytest.mark.parametrize('change', ['signature','schema','parent','cursor','patch','redo','current','buffer'])
def test_rejects_invalid_history(change):
    ed=branched(); data=encode(ed.undo_root,ed.undo_current,'hash'); buf=copy.deepcopy(ed.buffer)
    if change=='signature': data['signature']='wrong'
    elif change=='schema': data['schema']=True
    elif change=='parent': data['nodes'][1]['parent']=1
    elif change=='cursor': data['nodes'][1]['cy']=True
    elif change=='patch': data['nodes'][2]['patch'][1][0]['text']='wrong'
    elif change=='redo': data['nodes'][0]['last']=0
    elif change=='current': data['current']=True
    elif change=='buffer': buf[0]['text']='wrong'
    with pytest.raises(ValueError): decode(data,'hash',buf)


def test_opt_in_restore_and_undo(tmp_path):
    old=branched(); old.recovery_path=tmp_path/'script.swp'; old.disk_signature='hash'
    old.cfg['behavior']['persistent_undo']=True; old.persist_saved_history()
    new=_make_editor(buffer=copy.deepcopy(old.buffer)); new.recovery_path=old.recovery_path; new.disk_signature='hash'
    new.cfg['behavior']['persistent_undo']=True; new.restore_saved_history()
    new.undo(); assert new.buffer[0]['text']=='first'
    new.redo(); assert new.buffer[0]['text']=='alternate'
    new.snapshot(); new.buffer[0]['text']='later'; new.touch(); new.undo(); assert new.buffer[0]['text']=='alternate'


def test_disabled_does_not_write(tmp_path):
    ed=branched(); ed.recovery_path=tmp_path/'script.swp'; ed.disk_signature='hash'
    ed.persist_saved_history(); assert not list(tmp_path.iterdir())


def test_failed_history_write_warns(tmp_path,monkeypatch):
    import editor
    ed=branched(); ed.recovery_path=tmp_path/'script.swp'; ed.disk_signature='hash'; ed.cfg['behavior']['persistent_undo']=True
    def fail(*args): raise OSError('disk full')
    monkeypatch.setattr(editor,'save_history',fail)
    ed.persist_saved_history(); assert 'undo history not saved' in ed.status
    assert ed.buffer[0]['text']=='alternate'


def test_config_boolean():
    for value in (True,False):
        cfg,issues=validated_config({'behavior':{'persistent_undo':value}})
        assert cfg['behavior']['persistent_undo'] is value and not issues


def test_corrupt_history_ignored(tmp_path):
    ed=branched(); ed.recovery_path=tmp_path/'script.swp'; ed.disk_signature='hash'; ed.cfg['behavior']['persistent_undo']=True
    path=ed.recovery_path.with_suffix('.history.json'); path.write_text('{broken')
    current=ed.undo_current; ed.restore_saved_history()
    assert ed.undo_current is current and 'ignored' in ed.status and path.read_text()=='{broken'

from test_backups import sandbox
from test_session_recovery import sessions


def test_real_save_reopen(sessions):
    p, make = sessions
    ed=make(); ed.cfg['behavior']['persistent_undo']=True
    ed.snapshot(); ed.buffer[1]['text']='First.'; ed.touch()
    ed.snapshot(); ed.buffer[1]['text']='Second.'; ed.touch()
    assert ed.save()
    new=make(); new.buffer[1]['text']='Second.'; new.cfg['behavior']['persistent_undo']=True
    new.restore_saved_history(); assert new._undo_node_count==3
    new.undo(); assert new.buffer[1]['text']=='First.'
    new.undo(); assert new.buffer[1]['text']=='Original.'


def test_real_save_history_failure(sessions, monkeypatch):
    import editor
    p,make=sessions; ed=make(); ed.cfg['behavior']['persistent_undo']=True
    ed.snapshot(); ed.buffer[1]['text']='Saved.'; ed.touch()
    def fail(*args): raise OSError('disk full')
    monkeypatch.setattr(editor,'save_history',fail)
    assert ed.save() and not ed.dirty and 'Saved.' in p.read_text()
    assert 'undo history not saved' in ed.status


def test_materialize_isolated_root_and_unchanged_elements():
    ed=branched(); root=materialize(ed.undo_root); root[0]['text']='mutated'
    assert materialize(ed.undo_root)[0]['text']=='original'


def test_rejects_empty_or_unknown_buffer():
    ed=branched(); data=encode(ed.undo_root,ed.undo_current,'hash')
    data['nodes'][0]['buffer'][0]['type']='unknown'
    with pytest.raises(ValueError): decode(data,'hash',ed.buffer)
    data=encode(ed.undo_root,ed.undo_current,'hash'); data['nodes'][0]['buffer']=[]
    with pytest.raises(ValueError): decode(data,'hash',ed.buffer)
