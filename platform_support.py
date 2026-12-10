"""Small platform policy boundary; no terminal or third-party imports."""
import os
import shutil
import subprocess
import sys
from pathlib import Path


def config_home(*, platform=None, environ=None, home=None):
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    if environ.get('SCRIPTEE_CONFIG_HOME'):
        return Path(environ['SCRIPTEE_CONFIG_HOME']).expanduser()
    legacy = home / '.config' / 'scriptee'
    # Keep existing installations intact, including on macOS.
    if legacy.exists():
        return legacy
    if platform == 'win32':
        return Path(environ.get('APPDATA') or home / 'AppData' / 'Roaming') / 'Scriptee'
    if platform == 'darwin':
        return home / 'Library' / 'Application Support' / 'Scriptee'
    xdg = environ.get('XDG_CONFIG_HOME')
    return Path(xdg) / 'scriptee' if xdg and Path(xdg).is_absolute() else legacy


def preserve_file_mode(stream, temporary_path, mode):
    """Windows Python lacks fchmod; chmod supports its limited mode bits."""
    if hasattr(os, 'fchmod'):
        os.fchmod(stream.fileno(), mode)
    else:
        os.chmod(temporary_path, mode)


def clipboard_text(settings, text=None):
    """Run an offline clipboard provider with UTF-8 stdin or stdout."""
    copying = text is not None
    command = settings.get("copy" if copying else "paste", [])
    data = text.encode("utf-8") if copying else None
    if not command:
        if sys.platform == "darwin":
            command = ["pbcopy" if copying else "pbpaste"]
        elif sys.platform == "win32":
            utf8 = "[Text.Encoding]::UTF8"
            if copying:
                script = f"[Console]::InputEncoding={utf8}; Set-Clipboard -Value ([Console]::In.ReadToEnd())"
            else:
                script = f"[Console]::OutputEncoding={utf8}; [Console]::Write((Get-Clipboard -Raw))"
            command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]
        elif os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy" if copying else "wl-paste"):
            command = ["wl-copy"] if copying else ["wl-paste", "--no-newline"]
        elif os.environ.get("DISPLAY") and shutil.which("xclip"):
            command = ["xclip", "-selection", "clipboard", "-in" if copying else "-out"]
        else:
            raise OSError("No clipboard provider found. Set clipboard.copy and clipboard.paste in config.toml.")
    command = [os.path.expanduser(command[0]), *command[1:]]
    if copying:
        subprocess.run(command, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=5, check=True)
        return None
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=True)
    return result.stdout.decode("utf-8-sig")
