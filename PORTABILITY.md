# Cross-platform release contract

All three operating systems are first-class targets. Keep the core shared; isolate terminal and filesystem differences in small adapters. The native application remains a terminal program, not a GUI or WSL wrapper.

## Install
Use Python 3.11+ and an isolated environment; `python -m pip install .` exposes `scriptee`. On Windows create it with `py -3 -m venv .venv`, then use `.venv\Scripts\python.exe -m pip install .` and `.venv\Scripts\scriptee.exe`. On Linux/macOS use `python3 -m venv .venv`, `.venv/bin/python -m pip install .`, `.venv/bin/scriptee`. The legacy shell installer remains POSIX-only. No standalone binaries or installers are produced yet.

## Configuration
Explicit SCRIPTEE_CONFIG_HOME wins. Existing ~/.config/scriptee is retained. Otherwise Linux uses absolute XDG_CONFIG_HOME/scriptee or ~/.config/scriptee; macOS uses ~/Library/Application Support/Scriptee; Windows uses %APPDATA%/Scriptee (fallback ~/AppData/Roaming/Scriptee).

## Release gates
- CI: Python 3.11, 3.12, 3.13 on Linux, macOS, Windows; install package, run full test suite and CLI smoke checks.
- Real terminal: Linux terminal, macOS Terminal/iTerm2 (Apple Silicon and Intel where available), Windows Terminal/PowerShell. Verify escape timing, arrow keys, control combinations, resize, colors, long filenames, spaces, editing, undo, recovery, save/reopen, revisions and PDFs. Add actual PTY/ConPTY harnesses; matrix alone does not exercise the real console.
- Native filesystem: permissions, read-only files, NTFS/APFS/ext4, case behavior, path length, locked files, atomic publication, no-clobber, invalid filenames and crash recovery. Exclusive saves currently require hard-link support; fail safely on unsupported filesystems. Windows mode preservation is limited to its supported permission bits. Directory fsync is best effort.
- Native distribution: test pip installation and upgrades, then optional standalone artifacts on each OS/architecture. macOS Apple Silicon is a required release target. Signing/notarization and Windows installer decisions deferred.
- PDF: same fixture rendered across all platforms; embed approved fonts and validate page geometry, text extraction and visual comparison.
- Do not advertise parity until actual OS-specific acceptance tests pass. CI workflow is configured but not executed in this local Linux environment.

## Native Linux evidence at dev36

Host: Arch Linux x86-64, Linux 7.3.7-arch1-1, ext4, Python 3.14.10
and Kitty 0.51.1 on KDE Wayland. The disposable test directories lived
on ext4 beneath the checkout's virtual environment. Run the test
workflow as an ordinary user so the directory-permission fault is
meaningful.

- Installed the dev21 snapshot in a fresh virtual environment and
  upgraded the same environment through dev35 to dev36. The installed
  launchers reported the expected versions and `pip check` passed.
  Separately installed dev36 via the normal POSIX installer and using
  `SCRIPTEE_OFFLINE=1`, with isolated install paths for both.
- Ran a real Kitty session through all three dev36 launchers. The
  lifecycle verified terminal colors, 90×28 resize, arrow and Escape
  handling, Ctrl-R, common English Unicode, a long filename with spaces,
  open/read-only behavior, flags, revision marks, export and save/reopen.
- Removed directory write permission during a real save. Scriptee
  reported failure with the original file intact, then saved after
  permissions were restored and retained its 0640 file mode. Killed the
  editor after an autosave and recovered its edits into a new file.
  The original file and recovery bundle were retained.
- Ran 698 automated tests with an ext4 temporary root, including lock
  contention, backup and publication faults, and recovery. Both
  native macOS and native Windows remain unverified.

Reproduce from a checkout with the development dependencies installed:

```sh
scriptee_release_root=$(mktemp -d -p "$PWD/.venv" scriptee-release.XXXXXXXX)
mkdir "$scriptee_release_root/dev21"
git archive 7d69c70 | tar -x -C "$scriptee_release_root/dev21"
python -m venv "$scriptee_release_root/pip-env"
"$scriptee_release_root/pip-env/bin/python" -m pip install "$scriptee_release_root/dev21"
"$scriptee_release_root/pip-env/bin/scriptee" --version
"$scriptee_release_root/pip-env/bin/python" -m pip install .
"$scriptee_release_root/pip-env/bin/python" -m pip check
"$scriptee_release_root/pip-env/bin/scriptee" --version
env HOME="$scriptee_release_root" SCRIPTEE_HOME="$scriptee_release_root/lib" SCRIPTEE_BIN="$scriptee_release_root/bin" ./install.sh
env HOME="$scriptee_release_root" SCRIPTEE_OFFLINE=1 PYTHON="$PWD/.venv/bin/python" SCRIPTEE_HOME="$scriptee_release_root/offline-lib" SCRIPTEE_BIN="$scriptee_release_root/offline-bin" ./install.sh
for scriptee_launcher in "$scriptee_release_root/pip-env/bin/scriptee" "$scriptee_release_root/bin/scriptee" "$scriptee_release_root/offline-bin/scriptee"; do
    env TMPDIR="$PWD/.venv" .venv/bin/python benchmarks/linux_release_check.py "$scriptee_launcher"
done
scriptee_release_qa=$(mktemp -d -p "$PWD/.venv" scriptee-qa.XXXXXXXX)
env HOME="$scriptee_release_qa" SCRIPTEE_CONFIG_HOME="$scriptee_release_qa/config" TMPDIR="$scriptee_release_qa" .venv/bin/python -m pytest -q --basetemp "$scriptee_release_qa/pytest"
```

## Native Linux evidence at dev41

All 765 tests passed on the same Arch Linux/ext4 host in isolated CPython 3.11.18, 3.12.16, 3.13.18 and 3.14.10 environments. Dev41 passed the Kitty lifecycle through the pip, online shell and offline shell launchers. That lifecycle includes configured keys, read-only, flags, separate revision sets, numbered scenes and pages, denied publication, PDF output and killed-process recovery. Use a short ext4 `TMPDIR` such as the checkout's `.venv` for Kitty's Unix socket. macOS and Windows still require their own native runs.

## 3.0.0 Linux-first release

Verified a dev41 wheel upgrade with `pip install --no-index --no-deps`, a clean online shell installation and the offline shell installation. All three 3.0.0 launchers passed the real Kitty lifecycle on Arch Linux x86-64 and ext4. All 765 tests passed separately on CPython 3.11.18, 3.12.16, 3.13.18 and 3.14.10. The Linux checklist is complete. The native macOS and Windows checks are deferred.

## Native Linux RC1 audit

Verified on Arch Linux x86-64, ext4 and Kitty 0.51.1. The RC wheel installs four font files and their OFL without an OS font package. Clean pip, explicit replacement of the prior local 3.0.0 wheel, and the online and offline shell routes were exercised. The stored earlier configuration file validated without a rewrite. Native macOS and Windows remain deferred and unverified. CI still includes all three platforms.

## Native Linux RC2 follow-up

The RC1-to-RC2 wheel upgrade and both shell launcher paths passed the Kitty lifecycle on Arch Linux x86-64 with ext4. The workflow includes lettered insertion and inspection of the number in the saved Fountain and exported PDF. The Python 3.11–3.14 suite passed 774 tests on each version. See [VERIFICATION](docs/development/VERIFICATION.md) for commands.

## Native Linux RC3 follow-up

The shell install and RC2-to-RC3 wheel upgrade passed the native Kitty workflow on Arch Linux x86-64 with ext4. The test issued a script with Blue revision tracking, inserted a lettered scene, exported changed pages, reopened and navigated by printed labels, and recovered the draft after terminating the editor. The suite passed 786 tests on each of CPython 3.11–3.14. Native macOS and Windows validation is deferred.
