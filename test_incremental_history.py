import random
import pytest
from history import BufferSplice, materialize
from test_scriptee import _make_editor


def lines(*texts):
    return [{'type': 'action', 'text': t} for t in texts]


@pytest.mark.parametrize('before,after', [((),('A',)), (('A',),()), (('A','B','C'),('A','X','C')), (('A','A'),('A',)), (('A',),('A',))])
def test_splice_roundtrip(before, after):
    a,b = lines(*before),lines(*after)
    patch = BufferSplice.between(a,b)
    assert patch.apply(a) == b
    assert patch.apply(b,reverse=True) == a


def test_splice_rejects_wrong_base():
    patch = BufferSplice.between(lines('A'), lines('B'))
    with pytest.raises(ValueError):
        patch.apply(lines('C'))


def test_splice_copies_nested_values():
    original = lines('A')
    changed = [{'type':'action','text':'A','annotations':['old']}]
    patch = BufferSplice.between(original,changed)
    changed[0]['annotations'][0] = 'new'
    restored = patch.apply(original)
    assert restored[0]['annotations'] == ['old']
    restored[0]['annotations'].append('edit')
    assert patch.apply(original)[0]['annotations'] == ['old']


def test_incremental_tree_pruning():
    ed = _make_editor(buffer=lines('A','B','C'))
    ed.cfg['behavior']['max_undo_steps'] = 3
    for i in range(10):
        ed.snapshot(); ed.buffer[1]['text']=str(i); ed.touch()
    assert ed._undo_node_count == 3
    assert 'buffer' in ed.undo_root
    assert 'buffer' not in ed.undo_current
    ed.undo(); assert ed.buffer[1]['text'] == '8'
    ed.undo(); assert ed.buffer[1]['text'] == '7'
    ed.redo(); assert ed.buffer[1]['text'] == '8'


def test_branch_survives_direct_parent_update():
    ed = _make_editor(buffer=lines('A','B'))
    ed.snapshot(); ed.buffer[0]['text']='C'; ed.touch()
    old = ed.undo_current
    ed.undo(); ed.buffer[1]['text']='D'; ed.touch()
    assert materialize(old) == lines('C','B')
    ed.redo(); assert ed.buffer == lines('C','B')


def test_grouped_typing_does_not_duplicate_entire_document():
    ed = _make_editor(buffer=lines(*map(str,range(1000))))
    ed.snapshot()
    for text in ('a','ab','abc'):
        ed.buffer[500]['text']=text; ed.touch()
    patch = ed.undo_current['patch']
    assert len(patch.removed) == len(patch.inserted) == 1
    assert ed._undo_node_count == 2
    ed.undo(); assert ed.buffer[500]['text'] == '500'
    ed.redo(); assert ed.buffer[500]['text'] == 'abc'


def test_seeded_splice_roundtrips():
    rng = random.Random(42)
    for _ in range(300):
        a = lines(*(str(rng.randrange(5)) for _ in range(rng.randrange(30))))
        b = [x.copy() for x in a]
        for _ in range(rng.randrange(10)):
            pos=rng.randrange(len(b)+1)
            b[pos:pos+rng.randrange(4)] = lines(*(str(rng.randrange(5)) for _ in range(rng.randrange(4))))
        p=BufferSplice.between(a,b)
        assert p.apply(a)==b
        assert p.apply(b,reverse=True)==a


def test_noop_delete_does_not_dirty_or_create_history():
    ed = _make_editor(buffer=lines('A')); ed.cx=1
    ed.handle_normal(ed.key('delete_char'))
    assert not ed.dirty and ed._undo_node_count == 1


def test_noop_backspace_does_not_dirty_or_create_history():
    ed = _make_editor(buffer=lines('A')); ed.mode='INSERT'; ed.snapshot()
    ed.handle_insert(127)
    assert not ed.dirty and ed._undo_node_count == 1
