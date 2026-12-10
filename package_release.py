#!/usr/bin/env python3
"""Build a deterministic runtime-only ZIP from the declared module manifest."""
import argparse
from pathlib import Path
import stat
import tomllib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent

def build(output):
    with (ROOT / 'pyproject.toml').open('rb') as f:
        metadata = tomllib.load(f)
    version = metadata['project']['version']
    files = [m + '.py' for m in metadata['tool']['setuptools']['py-modules']]
    files += ['install.sh', 'pyproject.toml', 'requirements.txt', 'config.toml', 'LICENSE', 'README.md', 'REFERENCE.md', 'CHEATSHEET.md', 'CHANGELOG.md', 'RELEASE_NOTES.md', 'PORTABILITY.md']
    files += [str(p.relative_to(ROOT)) for p in (ROOT / 'scriptee_fonts').rglob('*') if p.is_file() and '__pycache__' not in p.parts]
    with ZipFile(output, 'w', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(set(files)):
            item = ZipInfo(f'Scriptee-{version}/{name}', (2026, 12, 10, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (stat.S_IFREG | (0o755 if name == 'install.sh' else 0o644)) << 16
            archive.writestr(item, (ROOT / name).read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('Archive integrity check failed')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    build(parser.parse_args().output)
