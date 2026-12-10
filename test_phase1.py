"""Independent regression tests for the first engineering increment."""
import copy
import os
import subprocess
import sys
from pathlib import Path
import pytest
import scriptee as s
from test_scriptee import _make_editor

@pytest.mark.parametrize('overrides,path,expected', [
    ({'behavior': {'autosave_interval_secs': 0}}, ('behavior','autosave_interval_secs'), 15),
    ({'behavior': {'max_undo_steps': -1}}, ('behavior','max_undo_steps'), 50),
    ({'general': {'cover_page': 'false'}}, ('general','cover_page'), True),
    ({'format': {'pdf': {'font_size': 0}}}, ('format','pdf','font_size'), 12),
    ({'format': {'wrap_width': {'action': 0}}}, ('format','wrap_width','action'), 60),
    ({'keybinds': {'move_left': 'Left'}}, ('keybinds','move_left'), 'h'),
    ({'colors': {'action': 'ultraviolet'}}, ('colors','action'), 'white'),
    ({'format': {'pdf': {'top_margin_in': float('nan')}}}, ('format','pdf','top_margin_in'), 1.0),
    ({'format': {'pdf': {'left_edge_in': 8.0}}}, ('format','pdf','left_edge_in'), 1.5),
    ({'keybinds': {'move_left': 'j'}}, ('keybinds','move_left'), 'h'),
])
def test_config_rejects_invalid_values(overrides,path,expected):
    cfg, issues = s.config.validated_config(overrides)
    assert issues
    for part in path: cfg=cfg[part]
    assert cfg == expected

def test_config_preserves_valid_customization():
    user={'keybinds':{'move_left':'j','move_down':'h'},'character_export':{'aliases':{'JOHN':['Jack']}},'behavior':{'autosave_interval_secs':7},'format':{'pdf':{'left_edge_in':2}}}
    before=copy.deepcopy(user)
    cfg,issues=s.config.validated_config(user)
    assert not issues and user==before
    assert cfg['keybinds']['move_left']=='j' and cfg['character_export']['aliases']=={'JOHN':['Jack']}
    assert cfg['format']['pdf']['left_edge_in']==2

def test_invalid_toml_warns_and_preserves_file(tmp_path,monkeypatch):
    path=tmp_path/'config.toml'; path.write_text('[broken')
    monkeypatch.setattr(s.config,'CONFIG_PATH',path)
    with pytest.warns(RuntimeWarning): cfg=s.load_config()
    assert cfg == s.config.validated_config({}, professional_pdf=True)[0]
    assert path.read_text() == '[broken'

def test_metadata_failure_retains_recovery_and_blocks_quit(tmp_path,monkeypatch):
    ed=_make_editor(save_dir=tmp_path,buffer=[{'type':'action','text':'New.'}])
    ed.recovery_path=tmp_path/'original.swp'; ed.recovery_path.write_text('Recovery')
    monkeypatch.setattr(s.config,'RECOVERY_DIR',tmp_path/'recoveries')
    monkeypatch.setattr(s.recovery,'RECENT_FILES_PATH',tmp_path/'recent.txt')
    monkeypatch.setattr(s.editor,'save_state',lambda *a: (_ for _ in ()).throw(OSError('disk full')))
    assert ed.execute_command('wq '+str(tmp_path/'script.fountain')) is None
    assert ed.dirty and ed.recovery_path.parent==tmp_path/'recoveries'
    assert (tmp_path/'original.swp').read_text()=='Recovery'
    assert 'New.' in (tmp_path/'script.fountain').read_text()
    assert ed.execute_command('q') is None

def test_cli_check_config(tmp_path):
    env=dict(os.environ,SCRIPTEE_CONFIG_HOME=str(tmp_path))
    command=[sys.executable,str(Path(__file__).with_name('scriptee.py')),'--check-config']
    assert subprocess.run(command,env=env,capture_output=True).returncode==0
    (tmp_path/'config.toml').write_text('[behavior]\nautosave_interval_secs=0\n')
    result=subprocess.run(command,env=env,capture_output=True,text=True)
    assert result.returncode==1 and 'autosave_interval_secs' in result.stderr
