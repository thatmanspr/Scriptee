"""Validated private metadata and recoverable save intents."""
import copy
import hashlib
import json
import re
from pathlib import Path
from recovery import atomic_write_text, strict_json_loads
from screenplay_buffer import ELEMENT_KINDS, valid_element, valid_element_ids

COLORS = {'White','Blue','Pink','Yellow','Green','Goldenrod','Buff','Salmon','Cherry'}
TYPES = ELEMENT_KINDS
MAX_REVISION_SETS = 12
REVISION_SET_NAME = re.compile(r'[a-z][a-z0-9_-]{0,31}')


def clean_buffer(buffer):
    return [{k: copy.deepcopy(v) for k,v in line.items() if not k.startswith('_')} for line in buffer]


def _valid_flag(flag):
    if not isinstance(flag, dict) or not isinstance(flag.get('heading'), str) or not isinstance(flag.get('comment'), str):
        return False
    if 'element_id' not in flag:
        return not any(field in flag for field in ('scene', 'scene_heading', 'source_signature'))
    scene, signature = flag.get('scene'), flag.get('source_signature')
    return (valid_element_ids([flag['element_id']], 1)
            and isinstance(flag.get('scene_heading', ''), str)
            and (scene is None or (type(scene) is int and 1 <= scene <= 999_999_999))
            and (signature is None or (isinstance(signature, str) and re.fullmatch(r'[0-9a-f]{64}', signature) is not None)))


def _valid_revision(revision):
    if not isinstance(revision, dict):
        return False
    color, baseline, history = (revision.get(key) for key in ('color', 'baseline', 'history'))
    return (isinstance(color, str) and color in COLORS and isinstance(baseline, list)
            and all(valid_element(line) for line in baseline)
            and isinstance(history, list) and all(isinstance(entry, dict) and isinstance(entry.get('color'), str)
                    and entry['color'] in COLORS and isinstance(entry.get('date'), str) for entry in history))


def valid_state(data):
    if not isinstance(data, dict) or type(data.get('schema')) is not int or data['schema'] not in (1, 2, 3):
        return False
    flags, rev = data.get('flags'), data.get('revision')
    if not isinstance(flags, dict) or not isinstance(rev, dict):
        return False
    if not all(isinstance(k,str) and k.isascii() and k.isdigit() and len(k)<=9 and int(k)>0
               and _valid_flag(v) and (data['schema'] >= 2 or 'element_id' not in v)
               for k,v in flags.items()):
        return False
    if len({int(key) for key in flags}) != len(flags):
        return False
    anchors = [flag['element_id'] for flag in flags.values() if 'element_id' in flag]
    if len(anchors) != len(set(anchors)):
        return False
    if not _valid_revision(rev):
        return False
    if data['schema'] < 3:
        return 'sets' not in rev and 'active' not in rev
    sets, active = rev.get('sets'), rev.get('active')
    return (isinstance(active, str) and REVISION_SET_NAME.fullmatch(active) is not None
            and isinstance(sets, dict) and active not in sets and len(sets) < MAX_REVISION_SETS
            and all(isinstance(name, str) and REVISION_SET_NAME.fullmatch(name) is not None
                    and _valid_revision(item) and set(item) == {'color', 'baseline', 'history'}
                    for name, item in sets.items()))


def make_state(flags, color, baseline, history, *, active=None, sets=None):
    revision = {'color': color, 'baseline': clean_buffer(baseline) if color != 'White' or history else [],
                'history': history}
    if active is not None:
        schema = 3
        revision.update(active=active, sets=sets)
    else:
        schema = 2 if any('element_id' in flag for flag in flags.values() if isinstance(flag, dict)) else 1
    return {'schema': schema, 'flags': {str(key): flag for key, flag in flags.items()}, 'revision': revision}


def load_state_snapshot(slot):
    """Read metadata and fingerprint from the same bytes, even if invalid."""
    if slot is None:
        return {}, None
    try:
        raw = slot.with_suffix('.state.json').read_bytes()
    except FileNotFoundError:
        return {}, None
    except OSError:
        return {}, 'unreadable'
    signature = hashlib.sha256(raw).hexdigest()
    try:
        data = strict_json_loads(raw.decode('utf-8'))
        return (data if valid_state(data) else {}), signature
    except (ValueError, RecursionError):
        return {}, signature


def load_state(slot):
    return load_state_snapshot(slot)[0]


def check_existing_state(slot):
    """Refuse to replace unreadable, corrupt or newer-schema metadata."""
    path = slot.with_suffix('.state.json')
    try:
        raw = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return
    except UnicodeError as exc:
        raise ValueError(f'Unreadable metadata: {path}') from exc
    try:
        data = strict_json_loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f'Invalid metadata: {path}') from exc
    if not valid_state(data):
        raise ValueError(f'Unsupported or invalid metadata: {path}')


def save_state(slot,flags,color,baseline,history, **revision_options):
    if slot is not None:
        check_existing_state(slot)
        state = make_state(flags,color,baseline,history, **revision_options)
        if not valid_state(state):
            raise ValueError('Invalid revision/flag metadata')
        atomic_write_text(slot.with_suffix('.state.json'),json.dumps(state,ensure_ascii=False))


def digest(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def pending_path(slot):
    return slot.with_suffix('.pending.json')


def prepare_pending(path,slot,encoded,flags,color,baseline,history, **revision_options):
    check_existing_state(slot)
    state=make_state(flags,color,baseline,history, **revision_options)
    if not valid_state(state):
        raise ValueError('Invalid revision/flag state')
    data={'schema':1,'before':digest(path),'after':hashlib.sha256(encoded).hexdigest(),
          'state_before':digest(slot.with_suffix('.state.json')),'state':state}
    atomic_write_text(pending_path(slot),json.dumps(data,ensure_ascii=False),exclusive=True)
    return data['state_before']


def reconcile_pending(path,slot):
    """Never replay screenplay bytes; only finish metadata for matching content.

    Conflicts retain the journal for manual investigation. A journal for an
    unpublished screenplay is abandoned if the original content still matches.
    """
    journal=pending_path(slot)
    try:
        data=strict_json_loads(journal.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return 'none'
    except (ValueError,RecursionError):
        return 'conflict'
    def signature(value):
        return value is None or (isinstance(value,str) and len(value)==64 and all(c in '0123456789abcdef' for c in value))
    if (not isinstance(data,dict) or type(data.get('schema')) is not int or data['schema']!=1 or not all(k in data and signature(data[k]) for k in ('before','after','state_before'))
            or data['after'] is None or not valid_state(data.get('state'))):
        return 'conflict'
    current=digest(path)
    if current != data['after']:
        if current == data['before']:
            journal.unlink(missing_ok=True)
            return 'aborted'
        return 'conflict'
    state_path=slot.with_suffix('.state.json')
    if load_state(slot)!=data['state']:
        if digest(state_path)!=data['state_before']:
            return 'conflict'
        atomic_write_text(state_path,json.dumps(data['state'],ensure_ascii=False))
    journal.unlink(missing_ok=True)
    return 'replayed'
