#!/usr/bin/env bash
# User-local staged install; never changes system Python or uses sudo.
set -euo pipefail
src="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python="${PYTHON:-python3}"
prerequisites() {
    printf 'Scriptee: %s\n' "$1" >&2
    printf 'Requires Python 3.11+ with curses, venv and pip. Install missing prerequisites, then rerun ./install.sh.\n' >&2
    local distro=""
    if [[ -r /etc/os-release ]]; then
        distro="$(sed -n 's/^ID=//p' /etc/os-release | tr -d '\"' | head -n1)"
    fi
    case "$distro" in
        arch|manjaro|endeavouros) echo 'Arch: sudo pacman -S --needed python python-pip ncurses' >&2 ;;
        ubuntu|debian|linuxmint|pop) echo 'Debian/Ubuntu: sudo apt install python3 python3-venv python3-pip (Python must be 3.11 or newer)' >&2 ;;
        fedora) echo 'Fedora: sudo dnf install python3 python3-pip' >&2 ;;
        *) echo 'Install Python 3.11+, its curses and venv/ensurepip modules using your distribution package manager.' >&2 ;;
    esac
    exit 1
}
command -v "$python" >/dev/null 2>&1 || prerequisites "Python interpreter not found: $python"
"$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || prerequisites 'Python 3.11 or newer is required.'
"$python" -c 'import curses' >/dev/null 2>&1 || prerequisites 'Python curses support is missing.'
if [[ "${SCRIPTEE_OFFLINE:-0}" != 1 ]]; then
    "$python" -c 'import venv, ensurepip' >/dev/null 2>&1 || prerequisites 'Python venv or ensurepip is missing.'
else
    "$python" -c 'import reportlab' >/dev/null 2>&1 || prerequisites 'Offline mode requires ReportLab in the selected Python environment.'
fi
root="${SCRIPTEE_HOME:-$HOME/.local/lib/scriptee}"
bin="${SCRIPTEE_BIN:-$HOME/.local/bin}"
mkdir -p "$root" "$bin" || { echo 'Scriptee: cannot create installation directories.' >&2; exit 1; }
stage="$(mktemp -d "$root/release.XXXXXXXX")"
launcher=""
cleanup() { rm -rf -- "$stage"; if [[ -n "$launcher" ]]; then rm -f -- "$launcher"; fi; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Package metadata is the single runtime-module manifest. Never copy test modules.
"$python" - "$src" "$stage" <<'PY'
import pathlib, shutil, sys, tomllib
src, stage = map(pathlib.Path, sys.argv[1:])
with (src / 'pyproject.toml').open('rb') as stream:
    modules = tomllib.load(stream)['tool']['setuptools']['py-modules']
for module in modules:
    shutil.copy2(src / (module + '.py'), stage)
for name in ('LICENSE', 'README.md', 'REFERENCE.md', 'CHEATSHEET.md', 'CHANGELOG.md', 'RELEASE_NOTES.md', 'config.toml'):
    shutil.copy2(src / name, stage)
shutil.copytree(src / 'scriptee_fonts', stage / 'scriptee_fonts')
if (src / 'fonts').is_dir():
    shutil.copytree(src / 'fonts', stage / 'fonts')
PY
if [[ "${SCRIPTEE_OFFLINE:-0}" == 1 ]]; then
    runtime="$("$python" -c 'import sys; print(sys.executable)')"
else
    "$python" -m venv "$stage/venv" || prerequisites 'Could not create the private virtual environment.'
    "$stage/venv/bin/python" -m pip install -r "$src/requirements.txt" || { echo 'Scriptee: dependency installation failed. Check connectivity or use SCRIPTEE_OFFLINE=1 with an interpreter that already has dependencies. Existing installation is unchanged.' >&2; exit 1; }
    runtime="$stage/venv/bin/python"
fi
"$runtime" -c 'import curses, reportlab'
# The help/version path is intentionally dependency-light; also verify runtime imports.
(cd "$stage" && "$runtime" -c 'import scriptee, app, pdf_export')
"$runtime" "$stage/scriptee.py" --version
launcher="$(mktemp "$bin/.scriptee.XXXXXXXX")"
printf '#!/usr/bin/env bash\nexec %q %q "$@"\n' "$runtime" "$stage/scriptee.py" > "$launcher"
chmod 755 "$launcher"
mv -f -- "$launcher" "$bin/scriptee"
trap - EXIT INT TERM
printf 'Installed: %s/scriptee\nIf needed, add %s to PATH. For Fish: fish_add_path "%s"\n' "$bin" "$bin" "$bin"
