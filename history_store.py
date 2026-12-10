"""Bounded, optional persistence for the branching undo history."""
import json
import math
import re
from document_state import valid_state
from history import BufferSplice, ProductionPatch, TitlePatch, materialize, move_history_fields, semantic_line
from recovery import atomic_write_text, strict_json_loads, valid_raw_model
from screenplay_buffer import ScreenplayElement

MAX_BYTES = 16 * 1024 * 1024
MAX_NODES = 1000


def _lines(value):
    if not isinstance(value, list) or (value and not valid_raw_model({'metadata': {}, 'buffer': value, 'source': None})):
        raise ValueError('Invalid history lines')
    return value


def _with_ids(lines, ids):
    if (not isinstance(ids, list) or len(ids) != len(lines)
            or any(not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{32}", value) is None for value in ids)):
        raise ValueError('Invalid history element IDs')
    return [ScreenplayElement.from_mapping(line, element_id=value) for line, value in zip(lines, ids)]


def _step(patch, active, active_ids, *, reverse=False):
    result = patch.apply(active, reverse=reverse)
    removed, inserted = (patch.inserted, patch.removed) if reverse else (patch.removed, patch.inserted)
    active_ids.difference_update(line.element_id for line in removed)
    for line in inserted:
        if line.element_id in active_ids:
            raise ValueError('Duplicate history element ID')
        active_ids.add(line.element_id)
    return result


def _decode_title_patch(changes):
    if not isinstance(changes, list) or not changes:
        raise ValueError('Invalid title history patch')
    seen = set()
    for change in changes:
        if not isinstance(change, (list, tuple)) or len(change) != 3:
            raise ValueError('Invalid title history change')
        key, before, after = change
        if (not isinstance(key, str) or not key or key in seen or before == after
                or any(value is not None and not isinstance(value, str) for value in (before, after))):
            raise ValueError('Invalid title history change')
        seen.add(key)
    return TitlePatch(tuple(tuple(change) for change in changes))


def _decode_production_patch(data):
    if not isinstance(data, list) or len(data) != 3 or data[0] not in ('flags', 'revision'):
        raise ValueError('Invalid production history patch')
    field, before, after = data
    for contents in (before, after):
        state = {'schema': 2, 'flags': {}, 'revision': {'color': 'White', 'baseline': [], 'history': []}}
        state[field] = contents
        if field == 'revision' and isinstance(contents, dict) and ('sets' in contents or 'active' in contents):
            state['schema'] = 3
        if not valid_state(state):
            raise ValueError('Invalid production history values')
    if before == after:
        raise ValueError('Empty production history patch')
    return ProductionPatch(field, before, after)


def encode(root, current, signature):
    nodes, indexes, stack = [], {}, [(root, None)]
    schema = 2
    while stack:
        node, parent = stack.pop()
        if len(nodes) >= MAX_NODES or id(node) in indexes:
            raise ValueError('History exceeds node limit or contains a cycle')
        indexes[id(node)] = len(nodes)
        entry = {k: node[k] for k in ('cy', 'cx', 'ts')}
        entry['parent'] = parent
        if parent is None:
            entry['buffer'] = [semantic_line(x) for x in node['buffer']]
            entry['element_ids'] = [line.element_id for line in node['buffer']]
        else:
            p = node['patch']
            entry['patch'] = [p.start, [semantic_line(x) for x in p.removed],
                              [semantic_line(x) for x in p.inserted]]
            entry['element_ids'] = [[line.element_id for line in p.removed],
                                    [line.element_id for line in p.inserted]]
            if title_patch := node.get('title_patch'):
                entry['title_patch'] = list(title_patch.changes)
                schema = max(schema, 3)
            if production_patch := node.get('production_patch'):
                entry['production_patch'] = [production_patch.field, production_patch.before, production_patch.after]
                schema = 4
        nodes.append(entry)
        stack.extend((child, indexes[id(node)]) for child in reversed(node['children']))
    stack = [root]
    while stack:
        node = stack.pop()
        last = node.get('_last_child')
        if last is not None and any(last is x for x in node['children']):
            nodes[indexes[id(node)]]['last'] = indexes[id(last)]
        stack.extend(node['children'])
    return {'schema': schema, 'signature': signature, 'current': indexes[id(current)], 'nodes': nodes}


def decode(data, signature, buffer, metadata=None, production=None, *, require_identity=False):
    if not isinstance(data, dict) or type(data.get('schema')) is not int or data['schema'] not in (1, 2, 3, 4) or data.get('signature') != signature:
        raise ValueError('History schema or screenplay fingerprint mismatch')
    legacy = data['schema'] == 1
    entries = data.get('nodes')
    current = data.get('current')
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_NODES or type(current) is not int or not 0 <= current < len(entries):
        raise ValueError('Invalid history index')
    nodes = []
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError('Invalid history node')
        parent = entry.get('parent')
        if (i == 0 and parent is not None) or (i > 0 and (type(parent) is not int or not 0 <= parent < i)):
            raise ValueError('Invalid history parent')
        cy, cx, ts = (entry.get(k) for k in ('cy','cx','ts'))
        if any(type(v) is not int or v < 0 for v in (cy,cx)) or type(ts) not in (int,float) or not math.isfinite(ts):
            raise ValueError('Invalid history cursor or timestamp')
        node = dict(cy=cy,cx=cx,ts=ts,parent=None if i == 0 else nodes[parent],children=[])
        if 'title_patch' in entry:
            if i == 0 or data['schema'] < 3:
                raise ValueError('Unexpected title history patch')
            node['title_patch'] = _decode_title_patch(entry['title_patch'])
        if 'production_patch' in entry:
            if i == 0 or data['schema'] != 4:
                raise ValueError('Unexpected production history patch')
            node['production_patch'] = _decode_production_patch(entry['production_patch'])
        if i == 0:
            fields = _lines(entry.get('buffer'))
            node['buffer'] = ([ScreenplayElement.from_mapping(line) for line in fields] if legacy
                              else _with_ids(fields, entry.get('element_ids')))
        else:
            patch = entry.get('patch')
            if not isinstance(patch,list) or len(patch)!=3 or type(patch[0]) is not int or patch[0]<0:
                raise ValueError('Invalid history patch')
            removed, inserted = _lines(patch[1]), _lines(patch[2])
            if not legacy:
                ids = entry.get('element_ids')
                if not isinstance(ids, list) or len(ids) != 2:
                    raise ValueError('Invalid history patch IDs')
                removed, inserted = _with_ids(removed, ids[0]), _with_ids(inserted, ids[1])
            node['patch'] = BufferSplice(patch[0], tuple(removed), tuple(inserted))
            nodes[parent]['children'].append(node)
        nodes.append(node)
    for node, entry in zip(nodes, entries):
        if 'last' in entry:
            last = entry['last']
            if type(last) is not int or not 0 <= last < len(nodes) or not any(nodes[last] is x for x in node['children']):
                raise ValueError('Invalid redo target')
            node['_last_child'] = nodes[last]
    # Validate every branch, using reversible DFS rather than retaining every full buffer.
    active = nodes[0]['buffer']
    active_titles = {}
    active_production = {}
    if data['schema'] >= 3:
        if metadata is None:
            raise ValueError('Title history requires matching document metadata')
        active_titles = move_history_fields(metadata, nodes[current], nodes[0], 'title_patch')
    if data['schema'] == 4:
        if production is None:
            raise ValueError('Production history requires matching document state')
        current_buffer = materialize(nodes[current])
        remap = {live.element_id: saved.element_id for live, saved in zip(buffer, current_buffer)}
        flags = {}
        for slot, values in production['flags'].items():
            flag = dict(values)
            if flag.get('element_id') in remap:
                flag['element_id'] = remap[flag['element_id']]
            flags[slot] = flag
        active_production = move_history_fields({**production, 'flags': flags},
                                                nodes[current], nodes[0], 'production_patch')
    active_ids = {line.element_id for line in active}
    if len(active_ids) != len(active):
        raise ValueError('Duplicate history element ID')
    stack = [(nodes[0],False)]
    while stack:
        node, leaving = stack.pop()
        if leaving:
            if node is not nodes[0]:
                active = _step(node['patch'], active, active_ids, reverse=True)
                if title_patch := node.get('title_patch'):
                    title_patch.apply(active_titles, reverse=True)
                if production_patch := node.get('production_patch'):
                    production_patch.apply(active_production, reverse=True)
            continue
        if node is not nodes[0]:
            patch = node['patch']
            if legacy:
                prior = active[patch.start:patch.start + len(patch.removed)]
                if len(prior) != len(patch.removed):
                    raise ValueError('History splice does not match its base')
                removed = tuple(ScreenplayElement.from_mapping(line, element_id=old.element_id)
                                for line, old in zip(patch.removed, prior))
                inserted = tuple(ScreenplayElement.from_mapping(line) for line in patch.inserted)
                patch = node['patch'] = BufferSplice(patch.start, removed, inserted)
            active = _step(patch, active, active_ids)
            if title_patch := node.get('title_patch'):
                title_patch.apply(active_titles)
            if production_patch := node.get('production_patch'):
                production_patch.apply(active_production)
        if not active:
            raise ValueError('Empty history buffer')
        node['line_count'] = len(active)
        if node is nodes[current]:
            if active != [semantic_line(x) for x in buffer]:
                raise ValueError('History does not match opened buffer')
            if require_identity and any(previous.element_id != live.element_id
                                        for previous, live in zip(active, buffer)):
                raise ValueError('History does not match live element IDs')
        stack.append((node,True))
        stack.extend((child,False) for child in reversed(node['children']))
    return nodes[0], nodes[current], len(nodes)


def save_history(slot, root, current, signature, buffer, metadata=None, production=None):
    data = encode(root,current,signature)
    decode(data, signature, buffer, metadata, production, require_identity=True)
    text = json.dumps(data,ensure_ascii=False,allow_nan=False)
    if len(text.encode('utf-8')) > MAX_BYTES:
        raise ValueError('History exceeds storage limit')
    atomic_write_text(slot.with_suffix('.history.json'),text)


def load_history(slot, signature, buffer, metadata=None, production=None):
    with slot.with_suffix('.history.json').open('rb') as stream:
        raw = stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError('History exceeds storage limit')
    return decode(strict_json_loads(raw), signature, buffer, metadata, production)
