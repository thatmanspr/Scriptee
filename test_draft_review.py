"""Semantic draft comparisons from the editor and the command line."""

import json

import pytest

from draft_review import compare_drafts
from fountain import from_fountain
from test_backups import sandbox
from test_headless_cli import run_cli
from test_identity_fidelity import open_editor


def compared(reference, current):
    old_fields, old = from_fountain(reference, preserve_source=True)
    new_fields, new = from_fountain(current, preserve_source=True)
    return compare_drafts(old_fields, old, new_fields, new)


def test_comparison_distinguishes_duplicate_lines_and_title_changes():
    reference = "Title: Earlier\n\n.INT. STATION - NIGHT  \n\nINT. STATION - NIGHT\n\nAri waits.\n"
    current = "Title: Later\n\nINT. STATION - NIGHT\n\nAri leaves.\n"
    changes = compared(reference, current)
    assert changes[0] == {"kind": "title", "field": "Title", "reference": "Earlier", "current": "Later"}
    body = changes[1:]
    assert body and sum(len(hunk["reference"]) for hunk in body) == 2
    assert [line["text"] for hunk in body for line in hunk["current"]] == ["Ari leaves."]


def test_comparison_ignores_source_formatting_but_includes_notes():
    reference = ".INT. STATION - NIGHT   \r\n\r\n  Ari waits.  \r\n"
    current = "INT. STATION - NIGHT\n\nAri waits.\n"
    assert compared(reference, current) == []
    changes = compared(reference, current.replace("Ari waits.", "Ari waits. [[New note]]"))
    assert changes[0]["current"][0]["annotations"] == ["[[New note]]"]


def test_compare_readonly_editor_uses_live_document_and_numbered_draft(sandbox, monkeypatch):
    path = sandbox / "film_v2.fountain"
    earlier = sandbox / "film.fountain"
    earlier.write_bytes(b"Ari waits.\n")
    path.write_bytes(b"Ari leaves.\n")
    ed = open_editor(path, monkeypatch)
    ed.buffer[0].text = "Ari turns."
    ed.touch()
    ed.readonly = True
    seen = []
    monkeypatch.setattr(ed, "_show_readonly_rows", lambda title, rows: seen.extend(rows))
    ed.execute_command("compare 1")
    assert any("Ari waits." in row for row in seen)
    assert any("Ari turns." in row for row in seen)
    assert path.read_bytes() == b"Ari leaves.\n"
    assert earlier.read_bytes() == b"Ari waits.\n"


@pytest.mark.parametrize("invalid", [False, True])
def test_headless_draft_comparison(tmp_path, monkeypatch, invalid):
    source, reference = tmp_path / "current.fountain", tmp_path / "reference.fountain"
    source.write_bytes(b"Ari leaves.\n")
    reference.write_bytes(b"bad\xff" if invalid else b"Ari waits.\n")
    result = run_cli(tmp_path, monkeypatch, "--compare", reference, source)
    if invalid:
        assert result.returncode == 1 and not result.stdout
    else:
        assert result.returncode == 0, result.stderr
        changes = json.loads(result.stdout)
        assert changes[0]["reference_range"] == [0, 1]
        assert changes[0]["current"][0]["text"] == "Ari leaves."
