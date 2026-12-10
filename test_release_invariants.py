"""Adversarial tests for ownership and restoration boundaries."""
import pytest
from screenplay_buffer import ScreenplayElement, ScreenplayBuffer
from copy import deepcopy
import json

@pytest.mark.parametrize('field', ['annotations', 'source_annotations'])
@pytest.mark.parametrize('route', ['constructor', 'assignment', 'update', 'setdefault', 'ior'])
def test_annotation_ownership(field, route):
    source = ['note']
    element = ScreenplayElement({'type': 'action', 'text': 'A', **({field: source} if route == 'constructor' else {})})
    if route == 'assignment': element[field] = source
    elif route == 'update': element.update({field: source})
    elif route == 'setdefault': element.setdefault(field, source)
    elif route == 'ior': element |= {field: source}
    source.append(42)
    assert element[field] == ['note']
    element[field].append('valid')
    assert deepcopy(element)[field] == ['note', 'valid']
    assert json.loads(json.dumps(element))[field] == ['note', 'valid']

@pytest.mark.parametrize('operation', [lambda x: x.append(1), lambda x: x.extend(['ok', 1]),
    lambda x: x.insert(0, 1), lambda x: x.__setitem__(0, 1),
    lambda x: x.__setitem__(slice(None), ['ok', 1]), lambda x: x.__iadd__(['ok', 1])])
def test_mutation_rejected_atomically(operation):
    element = ScreenplayElement({'type': 'action', 'text': 'A', 'annotations': ['note']})
    with pytest.raises(ValueError): operation(element['annotations'])
    assert element['annotations'] == ['note']

def test_restore_rejects_duplicate_ids_and_preserves_valid_ownership():
    element = ScreenplayElement({'type': 'action', 'text': 'A', 'annotations': ['note']})
    with pytest.raises(ValueError): ScreenplayBuffer.restore([element, element])
    with pytest.raises(ValueError): ScreenplayBuffer.restore([element, deepcopy(element)])
    with pytest.raises(ValueError): ScreenplayElement({'type': 'action', 'text': 'A'}, element_id='bad')
    restored = ScreenplayBuffer.restore([element])
    assert restored[0].element_id == element.element_id
    restored[0]['annotations'].append('new')
    assert element['annotations'] == ['note']
    assert restored[0] is not element

def test_restore_rejects_invalid_fields_and_identity():
    element = ScreenplayElement({'type': 'action', 'text': 'A', 'annotations': ['note']})
    list.append(element['annotations'], 42)  # deliberately bypass public mutation API
    with pytest.raises(ValueError): ScreenplayBuffer.restore([element])
    element['annotations'] = ['note']
    element._element_id = 'bad'
    with pytest.raises(ValueError): ScreenplayBuffer.restore([element])
