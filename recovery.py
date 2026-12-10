"""Autosave / crash recovery: atomic writes, recovery-file path mapping,
cursor-position sidecar files, and the recent-files list.

Reads config.RECOVERY_DIR, config.CONFIG_DIR, and config.MAX_RECENT_FILES
via qualified `config.NAME` access (not `from config import NAME`) since
all three are reassigned at runtime -- RECOVERY_DIR/CONFIG_DIR only ever
by tests (monkeypatch.setattr(config, ...)), MAX_RECENT_FILES also by
config.apply_runtime_config(). A bare import would copy the value at
import time and miss any later reassignment.
"""

import os
import json
import hashlib
import tempfile
import stat
import uuid
import re
from datetime import datetime, timezone
from pathlib import Path

import config
from platform_support import preserve_file_mode
from screenplay_buffer import ScreenplayBuffer, ScreenplayElement, valid_element, valid_element_ids


def strict_json_loads(raw):
    """Reject ambiguous keys and non-JSON numeric values in private state."""
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON object key")
            result[key] = value
        return result

    def invalid_number(value):
        raise ValueError(f"Invalid JSON number {value}")

    return json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid_number)


def atomic_write_text(path, text, *, exclusive=False, before_publish=None):
    atomic_write_bytes(path, text.encode("utf-8"), exclusive=exclusive,
                       before_publish=before_publish)


def atomic_write_bytes(path, data, *, exclusive=False, before_publish=None):
    """Write bytes using a unique sibling temporary file, then publish it.

    Exclusive publication uses a hard link so a concurrent creator cannot
    be overwritten. Directory fsync is best effort on unsupported systems.
    """
    path = Path(path).expanduser()
    path = path.parent.resolve() / path.name if exclusive else path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".scriptee.tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            if not exclusive and path.exists():
                preserve_file_mode(stream, tmp, stat.S_IMODE(path.stat().st_mode))
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if before_publish is not None:
            before_publish()
        if exclusive:
            os.link(tmp, path)
        else:
            os.replace(tmp, path)
        try:
            dfd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except OSError:
            pass
    finally:
        tmp.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# Autosave / crash recovery
# --------------------------------------------------------------------------

def recovery_key_for_path(path):
    """Stable, filesystem-safe recovery filename derived from a real
    screenplay path, so re-opening the same file always maps to the same
    recovery slot."""
    resolved = os.path.normcase(str(Path(path).expanduser().resolve()))
    key = hashlib.sha256(os.fsencode(resolved)).hexdigest()
    return f"{key}.swp"


def recovery_path_for(path):
    return config.RECOVERY_DIR / recovery_key_for_path(path)


def session_recovery_path(slot):
    """A private autosave slot; never shared by distinct editor sessions."""
    return slot.with_name(f"{slot.stem}.session-{uuid.uuid4().hex}.bundle.json")


def is_bundle(path):
    return path.name.endswith('.bundle.json')


def write_snapshot(path, text, state, cursor, base_signature, *, element_ids=None):
    """Publish text, metadata and cursor together, or leave the old bundle intact."""
    from document_state import valid_state
    if not valid_state(state):
        raise ValueError('Invalid recovery metadata')
    data = {'schema': 1, 'text': text, 'state': state,
            'cursor': list(cursor), 'base_signature': base_signature}
    if element_ids is not None:
        if not valid_element_ids(element_ids):
            raise ValueError('Invalid recovery element IDs')
        data['element_ids'] = element_ids
    atomic_write_text(path, json.dumps(data, ensure_ascii=False))


def write_raw_snapshot(path, metadata, buffer, state, cursor, base_signature):
    """Emergency recovery when an in-progress model cannot round-trip as Fountain."""
    from document_state import clean_buffer, valid_state
    from fountain import SourceMetadata
    data = {'schema': 2, 'text': None, 'metadata': dict(metadata), 'buffer': clean_buffer(buffer),
            'source': metadata.original if isinstance(metadata, SourceMetadata) else None,
            'state': state, 'cursor': list(cursor), 'base_signature': base_signature}
    if not valid_state(state) or not valid_raw_model(data):
        raise ValueError('Invalid emergency recovery model')
    if isinstance(buffer, ScreenplayBuffer):
        ids = [element.element_id for element in buffer]
        if not valid_element_ids(ids, len(buffer)):
            raise ValueError('Invalid recovery element IDs')
        data['element_ids'] = ids
    if isinstance(metadata, SourceMetadata) and metadata.original_element_ids is not None:
        data['source_element_ids'] = list(metadata.original_element_ids)
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, allow_nan=False))


def valid_raw_model(data):
    meta, lines = data.get('metadata'), data.get('buffer')
    return (isinstance(meta, dict) and all(isinstance(k, str) and isinstance(v, str) for k,v in meta.items())
            and isinstance(lines, list) and bool(lines)
            and all(valid_element(line) for line in lines)
            and 'source' in data and (data['source'] is None or isinstance(data['source'], str)))


def snapshot_document(snapshot, title_keys=()):
    from fountain import from_fountain
    if snapshot.get('schema') != 2:
        metadata, buffer = from_fountain(snapshot['text'], title_keys, preserve_source=True)
    else:
        buffer = snapshot['buffer']
        metadata = dict(snapshot['metadata'])
        if snapshot['source'] is not None:
            metadata, original_buffer = from_fountain(snapshot['source'], title_keys, preserve_source=True)
            metadata.clear()
            metadata.update(snapshot['metadata'])
            if 'source_element_ids' in snapshot:
                ids = snapshot['source_element_ids']
                if not valid_element_ids(ids, len(original_buffer)):
                    raise ValueError('Recovery source IDs do not match the source')
                metadata.original_element_ids = tuple(ids)
    if 'element_ids' in snapshot:
        ids = snapshot['element_ids']
        if not valid_element_ids(ids, len(buffer)):
            raise ValueError('Recovery element IDs do not match the buffer')
        buffer = ScreenplayBuffer.restore([ScreenplayElement.from_mapping(line, element_id=value)
                                          for line, value in zip(buffer, ids)])
    return metadata, buffer


def read_snapshot(path):
    """Read a single generation of a bundle, or a legacy split snapshot."""
    from document_state import load_state, valid_state
    if not is_bundle(path):
        return {'text': path.read_text(encoding='utf-8'), 'state': load_state(path),
                'cursor': None, 'base_signature': None}
    try:
        data = strict_json_loads(path.read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or type(data.get('schema')) is not int
                or data['schema'] not in (1, 2)
                or (data['schema'] == 1 and not isinstance(data.get('text'), str))
                or (data['schema'] == 2 and (data.get('text') is not None or not valid_raw_model(data)))
                or not valid_state(data.get('state'))):
            raise ValueError('Invalid recovery bundle')
        cursor = data.get('cursor')
        sig = data.get('base_signature')
        if (not isinstance(cursor, list) or len(cursor) != 2
                or any(type(v) is not int or v < 0 for v in cursor)
                or 'base_signature' not in data
                or (sig is not None and (not isinstance(sig, str) or not re.fullmatch(r'[0-9a-f]{64}', sig)))):
            raise ValueError('Invalid recovery bundle fields')
        for field in ('element_ids', 'source_element_ids'):
            if field in data and not valid_element_ids(data[field]):
                raise ValueError('Invalid recovery element IDs')
        if 'source_element_ids' in data and (data['schema'] != 2 or data['source'] is None):
            raise ValueError('Unexpected recovery source IDs')
        return data
    except RecursionError as exc:
        raise ValueError('Invalid recovery bundle nesting') from exc


def legacy_recovery_path(path, directory=None):
    """Old pre-hash slots are ambiguous: only offer them explicitly as copies."""
    resolved = str(Path(path).expanduser().resolve())
    key = re.sub(r'[^A-Za-z0-9]+', '_', resolved).strip('_')
    return (config.RECOVERY_DIR if directory is None else directory) / f'{key}.swp'


def alternate_recovery_dirs():
    """Known historical locations; never move or delete their contents.

    An explicit configuration home isolates installations, including recovery.
    """
    if os.environ.get('SCRIPTEE_CONFIG_HOME'):
        return []
    home = Path.home()
    roots = [home / '.config', home / 'Library' / 'Application Support',
             Path(os.environ.get('APPDATA') or home / 'AppData' / 'Roaming')]
    xdg = os.environ.get('XDG_CONFIG_HOME')
    if xdg and Path(xdg).is_absolute():
        roots.append(Path(xdg))
    candidates = {root / name / 'recovery' for root in roots
                  for name in ('scriptee', 'Scriptee', 'scripty2', 'Scripty2')}
    active = config.RECOVERY_DIR.resolve()
    return sorted({p.resolve() for p in candidates if p.is_dir() and p.resolve() != active})


def named_recovery_candidates(path, saved_bytes=None):
    """Offer old installations' snapshots as copies, with no destructive migration."""
    slot = recovery_path_for(path)
    candidates = recovery_candidates(slot, saved_bytes, legacy_recovery_path(path))
    for directory in alternate_recovery_dirs():
        # Do not compare old metadata to the active installation's shared state.
        candidates.extend(recovery_candidates(directory / slot.name, None,
                                              legacy_recovery_path(path, directory)))
    def timestamp(candidate):
        try:
            return candidate.stat().st_mtime_ns
        except OSError:
            return -1
    return sorted(set(candidates), key=lambda p: (timestamp(p), str(p)), reverse=True)


def recovery_candidates(slot, saved_bytes=None, legacy=None):
    """Return divergent snapshots newest first; never delete unreadable data."""
    from document_state import load_state
    candidates = []
    paths = [slot, *slot.parent.glob(f'{slot.stem}.session-*.swp'),
             *slot.parent.glob(f'{slot.stem}.session-*.bundle.json')]
    if legacy is not None and legacy != slot:
        paths.append(legacy)
    for path in paths:
        try:
            if path.is_symlink() or not path.is_file():
                continue
            if saved_bytes is not None:
                if is_bundle(path):
                    snap = read_snapshot(path)
                    if (snap.get('schema') != 2 and snap['text'].encode('utf-8') == saved_bytes
                            and snap['state'] == load_state(slot)):
                        continue
                elif path.read_bytes() == saved_bytes:
                    private_state = path.with_suffix('.state.json')
                    shared_state = slot.with_suffix('.state.json')
                    if not private_state.exists() or (shared_state.exists() and private_state.read_bytes() == shared_state.read_bytes()):
                        continue
            candidates.append((path.stat().st_mtime_ns, path))
        except (ValueError, UnicodeError):
            # Let the open workflow report corruption rather than hiding it.
            try:
                candidates.append((path.stat().st_mtime_ns, path))
            except OSError:
                pass
        except OSError:
            continue
    return [path for _, path in sorted(candidates, reverse=True)]


def load_cursor_pos(recovery_path, buffer):
    """Reads back the cy,cx written by Editor.save_cursor_pos(), clamped to
    the given buffer's actual bounds (the buffer may have changed size
    since the position was saved, e.g. someone hand-edited the .fountain
    file). Falls back to (0, 0) -- the very top -- if there's no sidecar,
    it's corrupt, or the recovery slot itself doesn't apply here."""
    try:
        raw = cursor_pos_path_for(recovery_path).read_text(encoding="utf-8").strip()
        cy_str, cx_str = raw.split(",")
        cy, cx = int(cy_str), int(cx_str)
    except (OSError, ValueError):
        return 0, 0
    if not buffer:
        return 0, 0
    cy = max(0, min(cy, len(buffer) - 1))
    cx = max(0, min(cx, len(buffer[cy]["text"])))
    return cy, cx


def cursor_pos_path_for(recovery_path):
    """Sidecar file next to a .swp recovery slot that remembers where the
    cursor was, so reopening a script (whether via real crash recovery or
    just opening a file you worked on yesterday) picks up where you left
    off instead of always landing on line 1. Kept out of the actual
    .fountain content -- that file needs to stay clean/portable, openable
    in other Fountain tools -- so this rides alongside it in the same
    recovery slot instead."""
    return recovery_path.with_suffix(".pos")


def new_untitled_recovery_path():
    config.RECOVERY_DIR.mkdir(parents=True, exist_ok=True)
    return config.RECOVERY_DIR / f"untitled-{uuid.uuid4().hex[:8]}.swp"


RECENT_FILES_PATH = config.CONFIG_DIR / "recent.txt"
# config.MAX_RECENT_FILES itself is defined near the top of the file (with
# AUTOSAVE_INTERVAL) and overwritten from cfg["behavior"] by
# apply_runtime_config() -- not redefined here.


def load_recent_files():
    """Most-recently-opened screenplay paths, newest first. Used to widen
    the '[o] Open'/':o' picker beyond save_dir -- a file opened via
    `scriptee some/where/else.fountain` (or typed in with the picker's "e"
    prompt) doesn't necessarily live under save_dir, so the plain glob in
    open_file_screen() would never show it again."""
    try:
        lines = RECENT_FILES_PATH.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return []
    return [ln for ln in lines if ln.strip()]


def record_recent_file(path):
    """Push `path` to the front of the recent-files list (see
    load_recent_files()), deduplicated, capped at config.MAX_RECENT_FILES. Best
    effort -- if this fails for any reason, the picker just falls back to
    save_dir only, same as before this existed."""
    try:
        resolved = os.path.normcase(str(Path(path).expanduser().resolve()))
    except OSError:
        resolved = str(Path(path).expanduser())
    existing = [p for p in load_recent_files() if p != resolved]
    existing.insert(0, resolved)
    try:
        config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        atomic_write_text(RECENT_FILES_PATH, "\n".join(existing[:config.MAX_RECENT_FILES]) + "\n")
    except OSError:
        pass


def find_orphan_recoveries():
    """Recovery files for documents that were never saved to a real path
    before the session ended (crash, killed terminal, etc.) -- these can't
    be keyed to a real file, so they're offered separately at startup.
    Newest first."""
    orphans = []
    directories = [config.RECOVERY_DIR, *alternate_recovery_dirs()]
    paths = {p for directory in directories for pattern in ("untitled-*.swp", "untitled-*.bundle.json")
             for p in directory.glob(pattern)}
    for path in paths:
        try:
            if path.is_file() and not path.is_symlink():
                orphans.append((path.stat().st_mtime_ns, path))
        except OSError:
            continue
    return [path for _, path in sorted(orphans, reverse=True)]




def backup_directory(path):
    """Private per-path backup directory, separate from recovery snapshots."""
    return config.CONFIG_DIR / "backups" / Path(recovery_key_for_path(path)).stem


def backup_previous(path, data, count):
    """Publish exact previous bytes before replacing an existing screenplay.

    A backup failure propagates; retention cleanup is best effort and never
    removes files outside the recognized backup naming convention.
    """
    if count == 0:
        return None
    directory = backup_directory(path)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = directory / f"{stamp}-{uuid.uuid4().hex}.fountain"
    atomic_write_bytes(target, data, exclusive=True)
    try:
        entries = sorted((p for p in directory.iterdir()
                          if re.fullmatch(r"[0-9]{8}T[0-9]{12}Z-[0-9a-f]{32}\.fountain", p.name)
                          and p.is_file() and not p.is_symlink()), reverse=True)
        for old in entries[count:]:
            try:
                old.unlink(missing_ok=True)
            except OSError:
                pass
    except OSError:
        pass
    return target
