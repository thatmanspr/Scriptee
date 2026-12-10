import subprocess
import sys
from pathlib import Path
import pytest
import config
from command_registry import COMMANDS, LOOKUP, command_for, requires_edit, inventory
from editor import Editor
from text_format import TYPE_LABELS
from test_scriptee import _make_editor


def test_inventory_matches_dispatcher():
    assert len(LOOKUP) == sum(1+len(c.aliases) for c in COMMANDS)
    for command in COMMANDS:
        assert callable(getattr(Editor, command.handler))
        for name in (command.name, *command.aliases):
            assert command_for(name) is command


@pytest.mark.parametrize('arg', ['new', 'n ALT', 'label A', 'new! A'])
def test_version_mutation_policy(arg):
    assert requires_edit('version',arg)

@pytest.mark.parametrize('arg', [None, 'switch', 'list!', '3!'])
def test_version_read_policy(arg):
    assert not requires_edit('version',arg)


def test_inventory_uses_configured_bindings():
    cfg = config.DEFAULT_CONFIG['keybinds'].copy()
    cfg['heading']='H'
    assert any(x.startswith(':H\t') for x in inventory(cfg,TYPE_LABELS))


def test_cli_inventory(tmp_path, monkeypatch):
    monkeypatch.setenv('SCRIPTEE_CONFIG_HOME',str(tmp_path))
    (tmp_path / 'config.toml').write_text('[command_aliases]\nmemo = "note"\n', encoding='utf-8')
    result=subprocess.run([sys.executable,str(Path(__file__).with_name('cli.py')),'--list-commands'],capture_output=True,text=True,check=True)
    assert ':w [path]' in result.stdout and ':undotree' in result.stdout and ':N\t' in result.stdout
    assert 'aliases: :memo' in result.stdout


def test_readonly_undo_tree_direct():
    ed=_make_editor(); ed.readonly=True
    ed.show_undo_tree()
    assert 'Read-only' in ed.status
