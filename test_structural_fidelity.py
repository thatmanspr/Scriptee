import pytest
from fountain import from_fountain, to_fountain

@pytest.mark.parametrize('newline', ['\n', '\r\n', '\r'])
def test_insert_preserves_untouched_source(newline):
    source = newline.join(['Title:   Film', '', '.Flashback', '', '  He waits.  ', '', '@Alice', 'Hello.', ''])
    meta, buf = from_fountain(source, preserve_source=True)
    buf.insert(2, {'type':'action','text':'She enters.'})
    expected = source.replace('@Alice', 'She enters.' + newline*2 + '@Alice')
    assert to_fountain(meta, buf) == expected


def test_delete_preserves_other_source():
    source = 'Title:   Film\n\n.Flashback\n\n  He waits.  \n\nShe enters.\n\n@Alice\nHello.\n'
    meta, buf = from_fountain(source, preserve_source=True)
    del buf[2]
    assert to_fountain(meta, buf) == source.replace('She enters.\n\n', '')


def test_insert_before_heading_preserves_title():
    source = 'Title:   Film\n\n.Flashback\n\n  He waits.  \n'
    meta, buf = from_fountain(source, preserve_source=True)
    buf.insert(0, {'type':'action','text':'She enters.'})
    assert to_fountain(meta, buf) == source.replace('.Flashback', 'She enters.\n\n.Flashback')


def test_append_preserves_original():
    source = 'Title:   Film\n\n.Flashback\n\n  He waits.  \n'
    meta, buf = from_fountain(source, preserve_source=True)
    buf.append({'type':'action','text':'She enters.'})
    assert to_fountain(meta, buf) == source + '\nShe enters.\n'


def test_move_unique_scene_preserves_source():
    source = 'Title:   Film\n\n.First\n\n  He waits.  \n\n.Second\n\n  She leaves.  \n'
    meta, buf = from_fountain(source, preserve_source=True)
    buf[:] = buf[2:] + buf[:2]
    assert to_fountain(meta, buf) == 'Title:   Film\n\n.Second\n\n  She leaves.  \n\n.First\n\n  He waits.  \n'


def test_insert_dialogue_preserves_cue():
    source = '@Alice\nHello.\n\n  She waits.  \n'
    meta, buf = from_fountain(source, preserve_source=True)
    buf.insert(2, {'type':'dialogue','text':'Goodbye.'})
    assert to_fountain(meta, buf) == source.replace('Hello.', 'Hello.\nGoodbye.')


def test_insert_with_standalone_note_and_pagebreak():
    source = 'Title:   Film\n\n# Act One\n\n.First\n\n  He waits.  \n\n[[keep me]]\n\n===\n\n.Second\n'
    meta, buf = from_fountain(source, preserve_source=True)
    index = next(i for i, x in enumerate(buf) if x['text'] == 'He waits.')
    buf.insert(index, {'type':'action','text':'She enters.'})
    assert to_fountain(meta, buf) == source.replace('  He waits.', 'She enters.\n\n  He waits.')


def test_metadata_edit_preserves_body_and_other_fields():
    source = 'Title:   Film\r\nAuthor:  Alice\r\n\r\n.First\r\n\r\n  He waits.  \r\n'
    meta, buf = from_fountain(source, preserve_source=True)
    meta['Title'] = 'New Film'
    assert to_fountain(meta, buf) == source.replace('Film', 'New Film')
