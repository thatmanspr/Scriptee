"""Exact-byte source preservation when semantically equal elements diverge."""

from copy import deepcopy
import random

import config
import editor
import pytest

from app import open_and_run
from editor import Editor
from fountain import from_fountain, verified_fountain
from test_backups import sandbox
from test_scriptee import _FakeStdscr


def open_editor(path, monkeypatch, *, cfg=None):
    monkeypatch.setattr(Editor, "setup_colors", lambda self: None)
    monkeypatch.setattr(Editor, "run", lambda self: self)
    return open_and_run(_FakeStdscr(), config.DEFAULT_CONFIG if cfg is None else cfg, str(path))


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_delete_first_duplicate_preserves_survivor_spelling(sandbox, monkeypatch, newline):
    path = sandbox / "duplicate.fountain"
    prefix = newline.join(["\ufeffTitle:   Night Train", "", ""])
    forced = ".INT. STATION - NIGHT   "
    plain = "INT. STATION - NIGHT"
    original = prefix + newline.join([forced, "", plain, ""])
    path.write_bytes(original.encode("utf-8"))
    ed = open_editor(path, monkeypatch)
    for key in "dd":
        ed.handle_normal(ord(key))
    assert ed.save()
    assert path.read_bytes() == (prefix + plain + newline).encode("utf-8")
    ed.undo()
    assert ed.save()
    assert path.read_bytes() == original.encode("utf-8")


def test_reordering_equal_duplicate_lines_reorders_raw_spans(sandbox, monkeypatch):
    path = sandbox / "duplicate.fountain"
    path.write_bytes(b"Title:  Night Train\n\n.INT. STATION - NIGHT   \n\nINT. STATION - NIGHT\n")
    ed = open_editor(path, monkeypatch)
    ed.snapshot()
    ed.buffer.reverse()
    ed.touch()
    assert ed.save()
    assert path.read_bytes() == b"Title:  Night Train\n\nINT. STATION - NIGHT\n\n.INT. STATION - NIGHT   \n"


def test_title_edit_and_reordered_duplicate_edits_preserve_raw_spans(sandbox, monkeypatch):
    path = sandbox / "duplicate.fountain"
    path.write_bytes(b"Title:  Night Train\r\n\r\n.INT. STATION - NIGHT   \r\n\r\nINT. STATION - NIGHT\r\n")
    ed = open_editor(path, monkeypatch)
    ed.metadata["Title"] = "Last Train"
    ed.snapshot()
    ed.buffer.reverse()
    ed.buffer[1].text = "INT. STATION - DAWN"
    ed.touch()
    assert ed.save()
    assert path.read_bytes() == b"Title:  Last Train\r\n\r\nINT. STATION - NIGHT\r\n\r\n.INT. STATION - DAWN   \r\n"


def test_reopened_saved_undo_rebinds_source_to_the_saved_order(sandbox, monkeypatch):
    path = sandbox / "duplicate.fountain"
    cfg = deepcopy(config.DEFAULT_CONFIG)
    cfg["behavior"]["persistent_undo"] = True
    forced, plain = b".INT. STATION - NIGHT  ", b"INT. STATION - NIGHT"
    original = forced + b"\n\n" + plain + b"\n"
    reversed_source = plain + b"\n\n" + forced + b"\n"
    path.write_bytes(original)
    ed = open_editor(path, monkeypatch, cfg=cfg)
    ed.snapshot()
    ed.buffer.reverse()
    ed.touch()
    assert ed.save() and path.read_bytes() == reversed_source

    ed = open_editor(path, monkeypatch, cfg=cfg)
    ed.undo()
    assert ed.save() and path.read_bytes() == original
    ed.redo()
    assert ed.save() and path.read_bytes() == reversed_source


def test_publication_failure_preserves_duplicate_source_before_retry(sandbox, monkeypatch):
    path = sandbox / "duplicate.fountain"
    original = b".INT. STATION - NIGHT   \r\n\r\nINT. STATION - NIGHT\r\n"
    path.write_bytes(original)
    ed = open_editor(path, monkeypatch)
    for key in "dd":
        ed.handle_normal(ord(key))

    def disk_full(*args, **kwargs):
        raise OSError("disk full")

    with monkeypatch.context() as fault:
        fault.setattr(editor, "atomic_write_text", disk_full)
        assert not ed.save()
    assert path.read_bytes() == original and ed.dirty
    assert ed.save()
    assert path.read_bytes() == b"INT. STATION - NIGHT\r\n"


def test_seeded_duplicate_reorders_and_deletions_preserve_each_surviving_span(monkeypatch):
    raw_lines = ["." + "INT. STATION - NIGHT" + " " * i for i in range(8)]
    rng = random.Random(4246)
    monkeypatch.setattr(Editor, "setup_colors", lambda self: None)
    for newline in ("\n", "\r\n", "\r"):
        prefix = newline.join(["\ufeffTitle:   A Moving Picture", "", ""])
        original = prefix + (newline * 2).join(raw_lines) + newline
        for _ in range(20):
            metadata, lines = from_fountain(original, preserve_source=True)
            ed = Editor(_FakeStdscr(), config.DEFAULT_CONFIG, metadata, lines, None)
            retained = rng.sample(range(len(raw_lines)), rng.randint(1, len(raw_lines)))
            rank = {ed.buffer[i].element_id: j for j, i in enumerate(retained)}
            for i in reversed(range(len(raw_lines))):
                if i not in retained:
                    del ed.buffer[i]
            ed.buffer.sort(key=lambda line: rank[line.element_id])
            expected = prefix + (newline * 2).join(raw_lines[i] for i in retained) + newline
            assert verified_fountain(ed.metadata, ed.buffer).encode("utf-8") == expected.encode("utf-8")
