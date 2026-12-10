"""Real child-process contention and termination tests (no timing sleeps)."""
import subprocess
import queue
import threading
import sys
from pathlib import Path
import pytest
import document_state as ds
from document_lock import document_lock, DocumentBusy
import recovery
from test_backups import sandbox, existing

ROOT = Path(__file__).resolve().parent


def child(code, *args):
    return subprocess.Popen([sys.executable, '-u', '-c', code, *map(str,args)],
                            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)


@pytest.mark.parametrize('publish', [False, True])
def test_killed_writer_releases_lock_and_recovers(tmp_path, publish):
    path = tmp_path/'film.fountain'; path.write_bytes(b'old')
    slot = tmp_path/'recovery'/'film.swp'
    proc = child('''import sys
from pathlib import Path
from document_lock import document_lock
from document_state import prepare_pending
from recovery import atomic_write_bytes
p,s=map(Path,sys.argv[1:3])
with document_lock(s):
    prepare_pending(p,s,b'new',{1:{'heading':'H','comment':'C'}},'White',[],[])
    if sys.argv[3]=='True': atomic_write_bytes(p,b'new')
    print('ready',flush=True)
    sys.stdin.readline()
''', path, slot, publish)
    try:
        ready = queue.Queue()
        threading.Thread(target=lambda: ready.put(proc.stdout.readline()), daemon=True).start()
        assert ready.get(timeout=15).strip() == 'ready'
        with pytest.raises(DocumentBusy):
            with document_lock(slot):
                pytest.fail('active writer lock was bypassed')
        assert ds.pending_path(slot).exists()
    finally:
        proc.kill(); proc.communicate(timeout=10)
    with document_lock(slot):
        assert ds.reconcile_pending(path,slot)==('replayed' if publish else 'aborted')
    assert path.read_bytes()==(b'new' if publish else b'old')
    assert bool(ds.load_state(slot))==publish


def test_busy_editor_save_preserves_original(sandbox):
    ed,p=existing(sandbox); slot=recovery.recovery_path_for(p)
    with document_lock(slot):
        assert not ed.save()
        assert 'busy' in ed.status.lower()
        assert p.read_bytes()==b'Original.\r\n'
    assert ed.save()


def test_lock_is_released_on_exception(tmp_path):
    slot=tmp_path/'a.swp'
    with pytest.raises(RuntimeError):
        with document_lock(slot):
            raise RuntimeError('interruption')
    with document_lock(slot):
        assert slot.with_suffix('.lock').exists()


def test_separate_documents_do_not_block(tmp_path):
    with document_lock(tmp_path/'a.swp'), document_lock(tmp_path/'b.swp'):
        pass


def test_stale_writer_cannot_publish_after_first_save(sandbox):
    first,p=existing(sandbox); second,_=existing(sandbox)
    assert first.save()
    second.buffer[0]['text']='Other.'
    assert not second.save()
    assert b'Replacement.' in p.read_bytes()


def test_boolean_schema_journal_is_not_replayed(tmp_path):
    import json
    p=tmp_path/'film.fountain'; p.write_bytes(b'old'); slot=tmp_path/'film.swp'
    ds.prepare_pending(p,slot,b'new',{},'White',[],[])
    journal=ds.pending_path(slot); data=json.loads(journal.read_text()); data['schema']=True
    journal.write_text(json.dumps(data))
    assert ds.reconcile_pending(p,slot)=='conflict' and journal.exists()


def test_busy_version_does_not_publish(sandbox):
    from versions import version_path_for, next_version_number
    ed,p=existing(sandbox)
    target=version_path_for(p,next_version_number(p))
    with document_lock(recovery.recovery_path_for(target)):
        ed.do_version_new('Second')
        assert 'busy' in ed.status.lower()
        assert not target.exists() and ed.filepath==str(p)
    ed.do_version_new('Second')
    assert target.exists()
