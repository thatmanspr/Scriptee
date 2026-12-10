import json
import pytest
import recovery
from test_backups import sandbox
from test_session_recovery import sessions, edit
from test_recovery_bundles import open_recovered

@pytest.mark.parametrize('text', ['Literal [[note]] in action.', 'Two\nlines', '  indentation'])
def test_emergency_recovery(sessions, monkeypatch, text):
    p, make = sessions
    ed = make(); edit(ed, text)
    snap = recovery.read_snapshot(ed.session_slot)
    assert snap['schema'] == 2 and snap['buffer'] == ed.buffer
    assert ed.session_slot in recovery.recovery_candidates(ed.recovery_path, p.read_bytes())
    restored = open_recovered(p, monkeypatch)
    assert restored.buffer == ed.buffer and restored.recovery_copy_requires_save_as
    assert not restored.save()
    assert 'Original.' in p.read_text()

def test_emergency_snapshot_replaced_by_normal(sessions):
    _, make = sessions
    ed = make(); edit(ed, 'Literal [[note]] in action.')
    edit(ed, 'Repaired.')
    assert recovery.read_snapshot(ed.session_slot)['schema'] == 1

def test_invalid_emergency_model_rejected(sessions):
    _, make = sessions
    ed = make(); edit(ed, 'Literal [[note]] in action.')
    data = json.loads(ed.session_slot.read_text()); data['buffer'][0]['type'] = 'invalid'
    ed.session_slot.write_text(json.dumps(data))
    with pytest.raises(ValueError): recovery.read_snapshot(ed.session_slot)


def test_failed_emergency_write_preserves_previous_snapshot(sessions, monkeypatch):
    _, make = sessions
    ed = make(); edit(ed, 'Safe draft.')
    previous = ed.session_slot.read_bytes()
    def fail(*args): raise OSError('simulated disk failure')
    monkeypatch.setattr(recovery.os, 'replace', fail)
    edit(ed, 'Literal [[note]] in action.')
    assert ed.session_slot.read_bytes() == previous and 'Autosave failed' in ed.status


def test_raw_source_fields_are_validated(sessions):
    _, make = sessions
    ed = make(); edit(ed, 'Literal [[note]] in action.')
    data = json.loads(ed.session_slot.read_text()); data['buffer'][0]['source_raw'] = []
    ed.session_slot.write_text(json.dumps(data))
    with pytest.raises(ValueError): recovery.read_snapshot(ed.session_slot)
