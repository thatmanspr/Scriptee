"""Production page locks and revised-page exports against physical PDFs."""

from pypdf import PdfReader
import pytest

from fountain import from_fountain
from pdf_export import export_pdf, paginate_buffer
from production import locked_page_label, locked_page_marker, row_locks
from test_backups import sandbox
from test_identity_fidelity import open_editor
from test_scriptee import _make_editor


def page_text(path):
    return [" ".join(page.extract_text().split()) for page in PdfReader(path).pages]


def test_page_locks_persist_through_save_and_keep_overflow_labels(sandbox, monkeypatch):
    fountain = sandbox / "Locked.fountain"
    original = b"INT. FIRST - DAY\n\nOpening beat.\n\n===\n\nINT. SECOND - DAY\n\nLast beat.\n"
    fountain.write_bytes(original)
    ed = open_editor(fountain, monkeypatch)
    ed.execute_command("pagelock")
    assert ed.save(), ed.status
    locked = fountain.read_bytes()
    assert locked.count(b"Scriptee: locked page") == 2
    ed.undo()
    assert ed.save() and fountain.read_bytes() == original
    ed.redo()
    assert ed.save() and fountain.read_bytes() == locked

    ed = open_editor(fountain, monkeypatch)
    second = next(index for index, line in enumerate(ed.buffer) if locked_page_label(line) == "2")
    ed.snapshot()
    ed.buffer[second:second] = [
        {"type": "action", "text": f"Insert beat {number}."} for number in range(32)
    ]
    ed.touch()
    assert ed.save(), ed.status
    output = sandbox / "Locked.pdf"
    export_pdf(output, {}, ed.buffer)
    texts = page_text(output)
    assert len(texts) == paginate_buffer(ed.buffer)[1] == 3
    assert texts[1].startswith("1A.") and "Insert beat 31." in texts[1]
    assert texts[2].startswith("2.") and "SECOND" in texts[2]


def test_changed_export_keeps_original_labels_and_no_cover(sandbox, monkeypatch):
    fountain = sandbox / "Revision.fountain"
    fountain.write_text(
        "Title: Locked Pages\n\n=== [[Scriptee: locked page 1]]\n\nINT. FIRST - DAY\n\n"
        "Unchanged.\n\n=== [[Scriptee: locked page 2]]\n\nINT. SECOND - DAY\n\n"
        "Second beat.\n\n=== [[Scriptee: locked page 3]]\n\nINT. THIRD - DAY\n\nLast beat.\n",
        encoding="utf-8",
    )
    ed = open_editor(fountain, monkeypatch)
    ed.execute_command("revision Blue")
    beat = next(line for line in ed.buffer if line.text == "Second beat.")
    ed.snapshot()
    beat.text = "Replacement beat."
    ed.touch()
    assert ed.save(), ed.status
    ed = open_editor(fountain, monkeypatch)
    ed.readonly = True
    output = sandbox / "Changed Pages.pdf"
    ed.execute_command(f'pdf changed "{output}"')
    assert output.exists(), ed.status
    [page] = page_text(output)
    assert page.startswith("2.") and "Replacement beat." in page and "*" in page
    assert "Unchanged." not in page and "Last beat." not in page and "LOCKED PAGES" not in page


def test_empty_locked_page_keeps_its_number(tmp_path):
    lines = [
        locked_page_marker(1),
        {"type": "action", "text": "First beat."},
        locked_page_marker(2),
        locked_page_marker(3),
        {"type": "action", "text": "Third beat."},
    ]
    output = tmp_path / "Omitted page.pdf"
    export_pdf(output, {}, lines)
    texts = page_text(output)
    assert len(texts) == 3 and texts[1] == "2. OMITTED PAGE"
    assert texts[2].startswith("3.") and "Third beat." in texts[2]


def test_auto_lock_preserves_interior_wrapped_starts_and_allows_manual_lock():
    ed = _make_editor(buffer=[{"type": "action", "text": ("Run down the corridor. " * 300).rstrip()}])
    ed.execute_command("pagelock")
    assert "Locked 3 page(s)" in ed.status and ed.dirty
    assert [label for _, label in row_locks(ed.buffer[1])] == ["2", "3"]
    ed.undo()
    ed.execute_command("pagelock mark 7")
    assert locked_page_label(ed.buffer[0]) == "7"
    ed.execute_command("pagelock mark 7")
    assert "already anchored" in ed.status
    ed.readonly = True
    ed.execute_command("pagelock clear")
    assert "Read-only" in ed.status and locked_page_label(ed.buffer[0]) == "7"
    ed.readonly = False
    ed.execute_command("pagelock clear")
    assert ed.buffer[0].text == "==="


def test_no_changes_does_not_replace_previous_pdf(tmp_path):
    output = tmp_path / "Existing.pdf"
    output.write_bytes(b"Previous")
    _, body = from_fountain("INT. HALL - DAY\n\nAri waits.\n")
    with pytest.raises(ValueError, match="No changed PDF pages"):
        export_pdf(output, {}, body, changed_pages_only=True)
    assert output.read_bytes() == b"Previous"


def test_deleted_last_beat_marks_its_locked_page(tmp_path):
    ed = _make_editor(buffer=[
        locked_page_marker(1),
        {"type": "action", "text": "Earlier beat."},
        {"type": "action", "text": "Delete this beat."},
        locked_page_marker(2),
        {"type": "action", "text": "Unchanged page two."},
    ])
    ed.execute_command("revision Blue")
    ed.snapshot()
    del ed.buffer[2]
    ed.touch()
    output = tmp_path / "Changes.pdf"
    ed.execute_command(f'pdf changed "{output}"')
    assert output.exists(), ed.status
    [changed_page] = page_text(output)
    assert changed_page.startswith("1.") and "Earlier beat." in changed_page
    assert "Unchanged page two." not in changed_page
