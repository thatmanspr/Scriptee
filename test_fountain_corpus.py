"""Publication fixtures with literal expectations independent of the serializer."""

import random

import pytest

from fountain import from_fountain, semantic_buffer, verified_fountain
from recovery import backup_directory
from test_backups import sandbox
from test_identity_fidelity import open_editor


SOURCE = (
    "\ufeffTitle:   L’été\r\n"
    "Author:  Zoë García\n"
    "Contact: first\r"
    "\tsecond\r\n"
    "\r\n"
    "# Act I\r"
    "= The arrival\n"
    "\r\n"
    ".Gare du Nord #A1#\r\n"
    "\n"
    "  Zoë opens [[opens only once\r\n  per draft]] the café door.  \r"
    "\n"
    "/* omitted\r  À bientôt */\r\n"
    "\n"
    "@Élodie\r\n"
    "I’m here…\r"
    "\r"
    "@Zoë ^\n"
    "“Enfin.”\r\n"
    "\r\n"
    "===\n"
    "\n"
    "> THE END <"
)


def test_mixed_fountain_corpus_save_undo_and_reopen(sandbox, monkeypatch):
    path = sandbox / "Gare du Nord.fountain"
    raw = SOURCE.encode()
    path.write_bytes(raw)
    ed = open_editor(path, monkeypatch)
    assert ed.save() and path.read_bytes() == raw
    assert not backup_directory(path).exists()
    opening = next(line for line in ed.buffer if line.text == "Zoë opens  the café door.")
    ed.snapshot()
    opening.text = "Zoë closes  the café door."
    ed.touch()
    assert ed.save(), ed.status
    expected = SOURCE.replace("Zoë opens [[", "Zoë closes [[").encode()
    assert path.read_bytes() == expected
    reopened = open_editor(path, monkeypatch)
    assert reopened.metadata == ed.metadata
    assert semantic_buffer(reopened.buffer) == semantic_buffer(ed.buffer)
    ed.undo()
    assert ed.save() and path.read_bytes() == raw
    ed.redo()
    assert ed.save() and path.read_bytes() == expected


def test_title_continuation_and_adjacent_body_keep_original_boundaries():
    source = "\ufeffTitle:   Train\r\nContact: first\r\n\tsecond  \n.First\r  He waits.  "
    fields, lines = from_fountain(source, preserve_source=True)
    fields["Contact"] = "first\nthird"
    fields["Author"] = "Renée"
    lines[-1]["text"] = "He leaves."
    assert verified_fountain(fields, lines) == (
        "\ufeffTitle:   Train\r\nContact: first\r\n\tthird  \n"
        "Author: Renée\r\n.First\r  He leaves.  "
    )


def test_cover_update_edits_active_duplicate_only():
    source = "Title:   Working title\r\nTitle:  Current title\n\n  He waits.  \r"
    fields, lines = from_fountain(source, preserve_source=True)
    fields["Title"] = "Final title"
    assert verified_fountain(fields, lines) == source.replace("Current title", "Final title")


def test_explicit_cover_removal_does_not_reactivate_an_earlier_duplicate():
    source = "Title: Train\nAuthor:  Zoë\r\nAuthor: Ari\n\n  He waits.  \r"
    fields, lines = from_fountain(source, preserve_source=True)
    del fields["Author"]
    assert verified_fountain(fields, lines) == "Title: Train\n\n  He waits.  \r"


def test_repeated_imported_bom_survives_localized_edit():
    source = "\ufeff\ufeffTitle:   Train\r\n\r\n  He waits.  \r"
    fields, lines = from_fountain(source, preserve_source=True)
    lines[0]["text"] = "He leaves."
    assert verified_fountain(fields, lines) == "\ufeff\ufeffTitle:   Train\r\n\r\n  He leaves.  \r"


def test_canonical_body_fallback_keeps_opaque_title_source():
    source = "Title:   Working title\r\nTitle:  Current title\n\n  He waits.  \r"
    fields, lines = from_fountain(source, preserve_source=True)
    lines[0]["text"] = "INT. STATION - NIGHT"
    published = verified_fountain(fields, lines)
    assert published.startswith("Title:   Working title\r\nTitle:  Current title\n\n")
    assert from_fountain(published)[1] == lines


@pytest.mark.parametrize("ending", ["", "\n", "\r\n", "\r"])
def test_annotation_edits_target_only_visible_text_across_line_endings(ending):
    randomizer = random.Random(727)
    for _ in range(20):
        a, b, c = randomizer.choices(["\n", "\r\n", "\r"], k=3)
        source = f"\ufeffTitle: Film{a}{b}  She waits [[waits{c} for Zoë]].  {ending}"
        fields, lines = from_fountain(source, preserve_source=True)
        assert verified_fountain(fields, lines) == source
        lines[0]["text"] = "She watches ."
        assert verified_fountain(fields, lines) == source.replace("waits [[", "watches [[")
