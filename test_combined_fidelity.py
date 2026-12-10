import random
import pytest
from fountain import from_fountain, to_fountain, _semantic_buffer

@pytest.mark.parametrize('newline', ['\n', '\r\n', '\r'])
@pytest.mark.parametrize('note', ['[[note\n  more]]', '/* omitted\n  material */'])
def test_multiline_annotation_and_combined_edits(newline, note):
    source = ('Title:   Film\n\n.First\n\n  He waits.  \n\n' + note + '\n\n.Second\n').replace('\n', newline)
    meta, buf = from_fountain(source, preserve_source=True)
    meta['Title'] = 'New Film'
    buf.insert(1, {'type':'action','text':'New action.'})
    expected = source.replace('Film','New Film').replace('  He waits.', 'New action.' + newline*2 + '  He waits.')
    assert to_fountain(meta, buf) == expected

@pytest.mark.parametrize('count', [2,3,6])
def test_extra_blank_elements(count):
    source = 'Title:   Film\n\n.First\n\n  He waits.  ' + '\n'*(count+2) + '.Second\n'
    meta, buf = from_fountain(source, preserve_source=True)
    buf.insert(1, {'type':'action','text':'New action.'})
    assert to_fountain(meta, buf) == source.replace('  He waits.', 'New action.\n\n  He waits.')

@pytest.mark.parametrize('kind,text', [('heading','Dream sequence'),('character','Alice')])
def test_insert_mixed_case_element(kind,text):
    source = 'Title:   Film\n\n.First\n\n  He waits.  \n'
    meta, buf = from_fountain(source, preserve_source=True)
    buf.append({'type':kind,'text':text})
    saved = to_fountain(meta,buf)
    assert saved.startswith(source)
    assert _semantic_buffer(from_fountain(saved)[1]) == _semantic_buffer(buf)

def test_seeded_combined_edits():
    rng = random.Random(701)
    for i in range(100):
        nl = rng.choice(['\n','\r\n','\r'])
        source = nl.join(['Title:   Film','','.First','','  He waits.  ','','[[note','more]]','','.Second','','She leaves.',''])
        meta, buf = from_fountain(source, preserve_source=True)
        meta['Title'] = f'Film {i}'
        at = rng.choice([1,2,5,6])
        buf.insert(at, {'type':'action','text':f'New action {i}.'})
        saved = to_fountain(meta,buf)
        fields, parsed = from_fountain(saved)
        assert fields == dict(meta)
        assert _semantic_buffer(parsed) == _semantic_buffer(buf)
        assert '  He waits.  ' in saved
        assert '[[note'+nl+'more]]' in saved
