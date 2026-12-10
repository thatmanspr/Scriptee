import copy
import pytest
import config, recovery
from test_backups import sandbox
from test_scriptee import _make_editor
from test_session_recovery import sessions, edit
from test_recovery_bundles import open_recovered


def test_alternate_recovery_discovery_and_copy(sessions, monkeypatch):
    p, make = sessions
    ed = make(); edit(ed, 'Older installation.')
    old = p.parent / 'old' / 'recovery'; old.mkdir(parents=True)
    destination = old / ed.session_slot.name
    ed.session_slot.rename(destination)
    monkeypatch.setattr(recovery, 'alternate_recovery_dirs', lambda: [old])
    assert destination in recovery.named_recovery_candidates(p, p.read_bytes())
    restored = open_recovered(p, monkeypatch)
    assert restored.buffer[1]['text'] == 'Older installation.'
    assert not restored.save() and destination.exists()


def test_old_untitled_discovered(sandbox, monkeypatch):
    old = sandbox / 'old'; old.mkdir()
    snapshot = old / 'untitled-12345678.swp'; snapshot.write_text('Old draft.')
    monkeypatch.setattr(recovery, 'alternate_recovery_dirs', lambda: [old])
    assert snapshot in recovery.find_orphan_recoveries()


def test_explicit_config_isolation(monkeypatch, sandbox):
    monkeypatch.setenv('SCRIPTEE_CONFIG_HOME', str(sandbox))
    assert recovery.alternate_recovery_dirs() == []


def test_known_old_home(sandbox, monkeypatch):
    monkeypatch.delenv('SCRIPTEE_CONFIG_HOME', raising=False)
    monkeypatch.setattr(recovery.Path, 'home', lambda: sandbox)
    old = sandbox / '.config' / 'scripty2' / 'recovery'; old.mkdir(parents=True)
    assert old in recovery.alternate_recovery_dirs()


@pytest.mark.parametrize('method,args', [('undo',()),('redo',()),('toggle_dual_dialogue',()),('lock_revision',('Blue',)),('rename_character',('ALICE','BOB')),('insert_last_of_type',('character',)),('open_new_line',(0,'action','')),('insert_blank_line',()),('handle_tab_complete',()),('do_cover_prompt',()),('do_revision',('off',))])
def test_readonly_direct_mutations(method,args):
    ed = _make_editor(buffer=[{'type':'character','text':'ALICE'},{'type':'dialogue','text':'Hello.'}])
    ed.readonly = True
    before = copy.deepcopy(ed.buffer)
    getattr(ed,method)(*args)
    assert ed.buffer == before and ed.metadata == {} and not ed.dirty
    assert ed.revision_color == 'White' and not ed.revision_history


def test_invalid_revision_color_never_poisons_state():
    ed = _make_editor()
    ed.do_revision('Purple')
    assert ed.revision_color == 'White' and not ed.dirty
    assert 'Unknown revision' in ed.status

@pytest.mark.parametrize('binding,key', [('move_left','5'),('command','9'),('heading','w'),('action','q'),('shot','o'),('dialogue','2')])
def test_reserved_bindings_never_hide_core_commands(binding,key):
    cfg, issues = config.validated_config({'keybinds':{binding:key}})
    assert cfg['keybinds'][binding] == config.DEFAULT_CONFIG['keybinds'][binding]
    assert any('reserved key' in issue for issue in issues)


@pytest.mark.parametrize('command', ['a','h','c','d','p','s','t','rename ALICE BOB','lc','lh','lt','dual','revision Blue','revision off','undotree','w','wq','cover','flag 1 rewrite','unflag 1','note new','pagebreak','version new New','version label New'])
def test_readonly_command_mutation_matrix(command):
    ed = _make_editor(buffer=[{'type':'heading','text':'INT. ROOM - DAY'},{'type':'character','text':'ALICE'},{'type':'dialogue','text':'Hello.'}])
    ed.readonly = True; ed.flags = {}
    before = copy.deepcopy(ed.buffer)
    ed.execute_command(command)
    assert ed.buffer == before and ed.metadata == {} and not ed.flags and not ed.dirty
    assert ed.revision_color == 'White' and not ed.revision_history and ed.mode == 'NORMAL'
    assert 'Read-only' in ed.status


@pytest.mark.parametrize('action', ['insert_before','insert_after','open_below','open_above','blank_line','delete_char','delete_line','paste_after','paste_before','undo','dual_dialogue','redo'])
def test_readonly_normal_mode_matrix(action):
    ed = _make_editor(buffer=[{'type':'action','text':'Original.'}]); ed.readonly = True
    ed.register = {'type':'action','text':'Pasted.'}
    key = ed.ctrl_key(action) if action == 'redo' else ed.key(action)
    ed.handle_normal(key); ed.handle_normal(key)
    assert ed.buffer == [{'type':'action','text':'Original.'}] and not ed.dirty and ed.mode == 'NORMAL'
