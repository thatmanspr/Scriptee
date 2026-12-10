# Contributing to Scriptee

Use Python 3.11+ with curses. Work in an isolated environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Keep changes focused. Add regression tests for defects, particularly save, recovery, parser, identity, undo and pagination behavior. Do not use real writing files as destructive fixtures. Record OS, Python version, terminal and reproducible steps in bug reports. Include actual versus expected behavior, and a minimal synthetic Fountain fixture when possible. Never submit private screenplays or credentials.

Performance workloads are in `benchmarks/`; see BENCHMARKS.md. PDF raster verification requires Poppler and the recorded rasterizer version. Native platform claims require actual platform tests, not just CI definitions.

By contributing, ensure you have rights to the submitted work and respect the project's GPLv3 licensing and third-party attribution. Retain the bundled font license. See LICENSE.
