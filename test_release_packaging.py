"""Verify a curated release can run independently of development files."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile
import pytest
from package_release import build

ROOT = Path(__file__).resolve().parent


def test_runtime_archive(tmp_path):
    archive = tmp_path / 'release.zip'
    build(archive)
    with ZipFile(archive) as z:
        assert z.testzip() is None
        names = z.namelist()
        assert not any(Path(name).name.startswith('test_') or '.codex' in name or 'docs/development' in name for name in names)
        assert any(name.endswith('scriptee_fonts/OFL.txt') for name in names)
        z.extractall(tmp_path)
    src = tmp_path / 'Scriptee-3.0.1'
    env = {**os.environ, 'SCRIPTEE_CONFIG_HOME': str(tmp_path / 'config')}
    proc = subprocess.run([sys.executable, '-S', str(src / 'scriptee.py'), '--version'], env=env, cwd=tmp_path, capture_output=True, text=True, check=True)
    assert proc.stdout.strip() == 'Scriptee 3.0.1'


@pytest.mark.skipif(sys.platform != 'linux' or not shutil.which('bash'), reason='Linux installer')
def test_release_install_and_failed_upgrade(tmp_path):
    archive = tmp_path / 'release.zip'
    build(archive)
    with ZipFile(archive) as z:
        z.extractall(tmp_path)
    src = tmp_path / 'Scriptee-3.0.1'
    env = {**os.environ, 'PYTHON': sys.executable, 'SCRIPTEE_OFFLINE': '1', 'HOME': str(tmp_path),
           'SCRIPTEE_HOME': str(tmp_path / 'runtime'), 'SCRIPTEE_BIN': str(tmp_path / 'bin'),
           'SCRIPTEE_CONFIG_HOME': str(tmp_path / 'config')}
    subprocess.run(['bash', str(src / 'install.sh')], cwd=tmp_path, env=env, check=True, capture_output=True, timeout=30)
    launcher = tmp_path / 'bin/scriptee'
    before = launcher.read_bytes()
    assert not list((tmp_path / 'runtime').rglob('test_*.py'))
    p = subprocess.run(['bash', str(src / 'install.sh')], cwd=tmp_path, env={**env,'PYTHON':'nonexistent-python'}, capture_output=True, text=True, timeout=15)
    assert p.returncode != 0 and 'Python interpreter not found' in p.stderr
    assert launcher.read_bytes() == before
    p = subprocess.run([str(launcher), '--version'], env=env, cwd=tmp_path, capture_output=True, text=True, check=True)
    assert p.stdout.strip() == 'Scriptee 3.0.1'
    script = tmp_path / 'sample.fountain'
    script.write_text('INT. ROOM - DAY\n\nA lamp flickers.\n')
    pdf = tmp_path / 'sample.pdf'
    subprocess.run([str(launcher),'--export-pdf',str(pdf),str(script)],env=env,cwd=tmp_path,check=True,capture_output=True,timeout=20)
    assert pdf.read_bytes().startswith(b'%PDF-')
