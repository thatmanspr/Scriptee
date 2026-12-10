"""Independent regression tests for pre-save backups and conflict handling."""
import hashlib
from pathlib import Path
import pytest
import config
import recovery
import editor
from test_scriptee import _make_editor

@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'CONFIG_DIR', tmp_path / 'config')
    monkeypatch.setattr(config, 'RECOVERY_DIR', tmp_path / 'recovery')
    monkeypatch.setattr(recovery, 'RECENT_FILES_PATH', tmp_path / 'recent.txt')
    return tmp_path


def existing(root, raw=b'Original.\r\n'):
    p = root / 'film.fountain'
    p.write_bytes(raw)
    ed = _make_editor(buffer=[{'type':'action','text':'Replacement.'}])
    ed.filepath = str(p)
    ed.disk_signature = hashlib.sha256(raw).hexdigest()
    ed.dirty = True
    return ed, p


def test_backup_preserves_exact_original_bytes(sandbox):
    ed,p = existing(sandbox)
    assert ed.save()
    copies = list(recovery.backup_directory(p).glob('*.fountain'))
    assert len(copies)==1 and copies[0].read_bytes()==b'Original.\r\n'
    assert b'Replacement.' in p.read_bytes()
    assert ed.save()
    assert list(recovery.backup_directory(p).glob('*.fountain'))==copies


def test_backup_retention_and_unrelated_file(sandbox):
    ed,p = existing(sandbox)
    ed.cfg['behavior']['backup_count']=2
    assert ed.save()
    unrelated = recovery.backup_directory(p)/'manual.fountain'
    unrelated.write_text('keep')
    for text in ['Second.', 'Third.', 'Fourth.']:
        ed.buffer[0]['text']=text
        assert ed.save()
    copies = [f for f in unrelated.parent.glob('*.fountain') if f!=unrelated]
    assert len(copies)==2 and unrelated.read_text()=='keep'
    assert {f.read_text().strip() for f in copies}=={'Second.', 'Third.'}


def test_backup_disabled(sandbox):
    ed,p=existing(sandbox)
    ed.cfg['behavior']['backup_count']=0
    assert ed.save() and not recovery.backup_directory(p).exists()


def test_backup_failure_blocks_save(sandbox, monkeypatch):
    ed,p=existing(sandbox)
    def fail(*args): raise OSError('backup disk full')
    monkeypatch.setattr(editor,'backup_previous',fail)
    assert ed.save() is False and ed.dirty
    assert p.read_bytes()==b'Original.\r\n' and 'backup disk full' in ed.status


def test_external_change_during_backup(sandbox, monkeypatch):
    ed,p=existing(sandbox)
    original=editor.backup_previous
    def race(*args):
        original(*args)
        p.write_bytes(b'External change')
    monkeypatch.setattr(editor,'backup_previous',race)
    assert ed.save() is False and p.read_bytes()==b'External change'


def test_new_file_has_no_backup(sandbox):
    ed=_make_editor(save_dir=sandbox)
    p=sandbox/'new.fountain'
    assert ed.save(str(p)) and not recovery.backup_directory(p).exists()


@pytest.mark.parametrize('count,valid',[(0,True),(1000,True),(-1,False),(1001,False),(True,False)])
def test_backup_config(count,valid):
    cfg,issues=config.validated_config({'behavior':{'backup_count':count}})
    assert (not issues)==valid
    assert cfg['behavior']['backup_count']==(count if valid else 20)
