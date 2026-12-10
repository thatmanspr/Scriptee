import pytest
from fountain import from_fountain, verified_fountain, _canonical_fountain


def test_edited_inline_annotation_not_reverted():
    meta, buf = from_fountain('He [[old]] waits.\n', preserve_source=True)
    buf[0]['annotations'] = ['[[new]]']
    out = verified_fountain(meta, buf)
    assert '[[new]]' in out and '[[old]]' not in out


def test_canonical_import_preserves_mixed_case():
    meta, buf = from_fountain('.Flashback\n\n@Alice\nHello.\n\n> Dissolve to:\n', preserve_source=True)
    out = _canonical_fountain(meta, buf)
    _, parsed = from_fountain(out)
    assert [(x['type'],x['text']) for x in parsed] == [(x['type'],x['text']) for x in buf]


def test_unchanged_inline_note_position():
    source = 'He [[old]] waits.\n'
    meta, buf = from_fountain(source, preserve_source=True)
    assert verified_fountain(meta, buf) == source

@pytest.mark.parametrize('newline',['\n','\r\n','\r'])
def test_multiline_title_edit_preserves_untouched_source(newline):
    source = '\ufeff' + newline.join(['Title:   Film','Author:  Alice','Contact: first','    second','','.Flashback','','  He waits.  ',''])
    meta, buf = from_fountain(source, preserve_source=True)
    meta['Contact'] = 'first\nthird\nfourth'
    assert verified_fountain(meta, buf) == source.replace('    second', '    third' + newline + '    fourth')


def test_delete_title_field_preserves_body_and_unrelated_fields():
    source = '\ufeffTitle:   Film\nAuthor:  Alice\nContact: first\n    second\n\n.Flashback\n\n  He waits.  \n'
    meta, buf = from_fountain(source, preserve_source=True)
    del meta['Contact']
    assert verified_fountain(meta, buf) == source.replace('Contact: first\n    second\n','')


def test_add_multiline_title_field_preserves_body():
    source = 'Title:   Film\n\n.Flashback\n\n  He waits.  \n'
    meta, buf = from_fountain(source, preserve_source=True)
    meta['Contact'] = 'first\nsecond'
    assert verified_fountain(meta, buf) == source.replace('Title:   Film\n','Title:   Film\nContact: first\n    second\n')
