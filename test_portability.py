import os
import stat
from pathlib import Path
import pytest
from platform_support import config_home
from recovery import atomic_write_bytes

@pytest.mark.parametrize('platform,expected', [
    ('linux', '.config/scriptee'), ('darwin', 'Library/Application Support/Scriptee'),
    ('win32', 'AppData/Roaming/Scriptee')])
def test_platform_config_default(tmp_path, platform, expected):
    assert config_home(platform=platform, environ={}, home=tmp_path) == tmp_path / expected

@pytest.mark.parametrize('platform', ['linux', 'darwin', 'win32'])
def test_legacy_and_explicit_config(tmp_path, platform):
    legacy=tmp_path/'.config/scriptee'; legacy.mkdir(parents=True)
    assert config_home(platform=platform, environ={}, home=tmp_path)==legacy
    assert config_home(platform=platform,environ={'SCRIPTEE_CONFIG_HOME':str(tmp_path/'override')},home=tmp_path)==tmp_path/'override'

def test_environment_config_paths(tmp_path):
    assert config_home(platform='win32',environ={'APPDATA':str(tmp_path/'roaming')},home=tmp_path)==tmp_path/'roaming/Scriptee'
    assert config_home(platform='linux',environ={'XDG_CONFIG_HOME':str(tmp_path/'xdg')},home=tmp_path)==tmp_path/'xdg/scriptee'
    assert config_home(platform='linux',environ={'XDG_CONFIG_HOME':'relative'},home=tmp_path)==tmp_path/'.config/scriptee'

def test_overwrite_without_posix_fchmod(tmp_path, monkeypatch):
    path=tmp_path/'draft.fountain'; path.write_bytes(b'old')
    monkeypatch.delattr(os,'fchmod',raising=False)
    atomic_write_bytes(path,b'new')
    assert path.read_bytes()==b'new'

def test_exclusive_write_never_clobbers(tmp_path):
    path=tmp_path/'draft.fountain'; path.write_bytes(b'old')
    with pytest.raises(FileExistsError): atomic_write_bytes(path,b'new',exclusive=True)
    assert path.read_bytes()==b'old'
    assert list(tmp_path.iterdir())==[path]
