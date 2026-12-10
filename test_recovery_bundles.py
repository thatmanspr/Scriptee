"""Independent recovery bundle, legacy discovery and failure regressions."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
import app
import config
import document_state as ds
import recovery
from editor import Editor
from test_session_recovery import sessions, edit
from test_backups import sandbox
from test_document_lock import child


def state(comment):
    return ds.make_state({1:{'heading':'H','comment':comment}}, 'White', [], [])


def test_snapshot_has_one_generation_and_no_sidecars(sessions):
    _, make = sessions
    ed = make(); ed.flags = {1:{'heading':'H','comment':'first'}}
    ed.cy, ed.cx = 1, 2
    edit(ed, 'First draft.')
    snap = recovery.read_snapshot(ed.session_slot)
    assert 'First draft.' in snap['text'] and snap['state'] == state('first')
    assert snap['cursor'] == [1, 2] and snap['base_signature'] == ed.disk_signature
    assert list(ed.session_slot.parent.glob('*.bundle.json')) == [ed.session_slot]
    assert not list(ed.session_slot.parent.glob('*.pos'))
    assert not list(ed.session_slot.parent.glob('*.state.json'))


def test_failed_atomic_replace_keeps_entire_previous_bundle(sessions, monkeypatch):
    _, make = sessions
    ed = make(); edit(ed, 'First.'); original = ed.session_slot.read_bytes()
    def fail(*args):
        raise OSError('simulated full disk')
    monkeypatch.setattr(recovery.os, 'replace', fail)
    ed.flags = {1:{'heading':'H','comment':'second'}}
    edit(ed, 'Second.')
    assert ed.session_slot.read_bytes() == original
    assert 'Autosave failed' in ed.status and ed.dirty
    assert not list(ed.session_slot.parent.glob('.*.tmp*'))


@pytest.mark.parametrize('bad', [True, 99, None])
def test_unsupported_bundle_schema_preserved(tmp_path, bad):
    p = tmp_path/'a.bundle.json'
    recovery.write_snapshot(p, 'First.', state('first'), (0,0), None)
    data = json.loads(p.read_text()); data['schema'] = bad
    p.write_text(json.dumps(data)); original = p.read_bytes()
    with pytest.raises(ValueError):
        recovery.read_snapshot(p)
    assert p.read_bytes() == original


@pytest.mark.parametrize('field,value', [('cursor',[True,0]), ('cursor',[-1,0]), ('cursor',[1]), ('base_signature','wrong'), ('state',{}), ('text',[])])
def test_malformed_bundle_fields(tmp_path,field,value):
    p=tmp_path/'a.bundle.json'; recovery.write_snapshot(p,'First.',state('first'),(0,0),None)
    data=json.loads(p.read_text()); data[field]=value; p.write_text(json.dumps(data))
    with pytest.raises(ValueError): recovery.read_snapshot(p)


class Screen:
    def clear(self): pass


def open_recovered(p, monkeypatch):
    monkeypatch.setattr(app,'confirm_recovery',lambda *_: True)
    monkeypatch.setattr(Editor,'run',lambda self:self)
    return app.open_and_run(Screen(),copy.deepcopy(config.DEFAULT_CONFIG),str(p))


def test_recovered_copy_never_publishes_shared_flags_or_screenplay(sessions,monkeypatch):
    p,make=sessions; a=make(); edit(a,'Recovered.')
    other=make(); other.execute_command('flag 1 newer')
    original=p.read_bytes(); shared=other.recovery_path.with_suffix('.state.json').read_bytes()
    b=open_recovered(p,monkeypatch)
    b.execute_command('flag 1 private')
    assert other.recovery_path.with_suffix('.state.json').read_bytes()==shared
    assert not b.save() and p.read_bytes()==original
    target=p.with_name('recovered.fountain'); assert b.save(str(target))
    assert 'Recovered.' in target.read_text() and not b.recovery_copy_requires_save_as
    assert ds.load_state(recovery.recovery_path_for(target))['flags']['1']['comment']=='private'


def test_prehash_legacy_recovery_is_offered_as_copy(sessions,monkeypatch):
    p,make=sessions; a=make(); legacy=recovery.legacy_recovery_path(p)
    legacy.parent.mkdir(parents=True,exist_ok=True); legacy.write_text('Legacy draft.')
    b=open_recovered(p,monkeypatch)
    assert b.dirty and any('Legacy draft.' in x['text'] for x in b.buffer)
    assert not b.save() and legacy.read_text()=='Legacy draft.'
    assert b.save(str(p.with_name('legacy-copy.fountain'))) and legacy.exists()


def test_corrupt_bundle_skipped_without_destroying_valid_older_snapshot(sessions,monkeypatch):
    p,make=sessions; a=make(); edit(a,'Good.'); b=make(); edit(b,'Bad.')
    b.session_slot.write_text('{invalid')
    c=open_recovered(p,monkeypatch)
    assert any('Good.' in x['text'] for x in c.buffer)
    assert 'Could not read' in c.status and b.session_slot.read_text()=='{invalid'


def test_untitled_bundles_discovered(sandbox,monkeypatch):
    monkeypatch.setattr(Editor,'setup_colors',lambda self:None)
    ed=Editor(None,copy.deepcopy(config.DEFAULT_CONFIG),{},[{'type':'action','text':'First.'}],None)
    ed.buffer.append({'type':'action','text':'Second.'}); ed.touch(); ed.last_autosave=-10000; ed.maybe_autosave()
    assert ed.session_slot in recovery.find_orphan_recoveries()
    assert 'Second.' in recovery.read_snapshot(ed.session_slot)['text']
    ed.execute_command('q!'); assert not ed.session_slot.exists()


def test_process_killed_during_bundle_publication(tmp_path):
    import queue, threading
    path=tmp_path/'a.bundle.json'; recovery.write_snapshot(path,'First.',state('first'),(0,0),None)
    original=path.read_bytes()
    proc=child('''import sys, os
from pathlib import Path
import recovery, document_state as ds
p=Path(sys.argv[1]); real=os.replace
def pause(*args):
    print('ready',flush=True); sys.stdin.readline(); real(*args)
recovery.os.replace=pause
recovery.write_snapshot(p,'Second.',ds.make_state({},'White',[],[]),(0,0),None)
''',path)
    try:
        ready=queue.Queue(); threading.Thread(target=lambda:ready.put(proc.stdout.readline()),daemon=True).start()
        assert ready.get(timeout=15).strip()=='ready'
        assert path.read_bytes()==original
    finally:
        proc.kill(); proc.communicate(timeout=10)
    assert path.read_bytes()==original and recovery.read_snapshot(path)['state']==state('first')


def test_legacy_without_metadata_does_not_inherit_current_flags(sessions,monkeypatch):
    p,make=sessions; ed=make(); ed.execute_command('flag 1 current')
    legacy=recovery.legacy_recovery_path(p); legacy.write_text('Legacy draft.')
    recovered=open_recovered(p,monkeypatch)
    assert recovered.flags=={} and recovered.recovery_copy_requires_save_as
    assert ds.load_state(ed.recovery_path)['flags']['1']['comment']=='current'
