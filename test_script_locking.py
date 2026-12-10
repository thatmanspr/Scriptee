"""Issued-draft checks through the editor, Fountain and physical PDFs."""

from collections import Counter
import re

import config
import pytest

from pdf_export import buffer_for_scenes, export_pdf
from test_backups import sandbox
from test_identity_fidelity import open_editor
from test_page_production import page_text


@pytest.fixture
def production_pdf(monkeypatch):
    settings, issues = config.validated_config({"format": {"pdf": {"profile": "production"}}},
                                               professional_pdf=True)
    assert not issues
    config.apply_runtime_config(settings)
    yield
    config.apply_runtime_config(config.DEFAULT_CONFIG)


def test_issue_lock_preserves_long_action_and_speech_page_for_page(sandbox, monkeypatch, production_pdf):
    source = sandbox / "Issued.fountain"
    action = " ".join(f"Beat {number} arrives through the long tunnel." for number in range(115))
    dialogue = " ".join(f"Then I heard signal {number} in the distance." for number in range(100))
    source.write_text(f"INT. DEPOT - NIGHT\n\n{action}\n\n@ARI\n{dialogue}\n\nEXT. ROAD - DAY\n\nEnd.\n")
    original = source.read_bytes()
    editor = open_editor(source, monkeypatch)
    before = sandbox / "Before.pdf"
    export_pdf(before, {}, editor.buffer)
    assert len(page_text(before)) >= 4
    editor.execute_command("scriptlock")
    assert editor.dirty and editor.save(), editor.status
    issued = source.read_bytes()
    editor.undo()
    assert editor.save() and source.read_bytes() == original
    editor.redo()
    assert editor.save() and source.read_bytes() == issued

    editor = open_editor(source, monkeypatch)
    after = sandbox / "Issued.pdf"
    export_pdf(after, {}, editor.buffer)
    assert page_text(after) == page_text(before)
    assert "(MORE)" in " ".join(page_text(after))
    editor.execute_command("scriptlock off")
    assert editor.save(), editor.status
    assert b"Scriptee:" not in source.read_bytes() and b"#1#" not in source.read_bytes()


def test_locked_scene_insert_reserves_issued_numbers_and_omits_by_label(sandbox, monkeypatch, production_pdf):
    source = sandbox / "Revision.fountain"
    source.write_text("INT. DEPOT - NIGHT #24#\n\nA train waits.\n\n===\n\nEXT. ROAD - DAY #25#\n\nA car passes.\n")
    editor = open_editor(source, monkeypatch)
    editor.execute_command("scriptlock Blue")
    assert editor.dirty, editor.status
    assert not editor.revised_line_indices()
    editor.execute_command("sceneinsert #24 EXT. TRACKS - NIGHT")
    editor.execute_command("sceneinsert #24 EXT. PLATFORM - NIGHT")
    editor.execute_command("sceneomit #24a")
    assert editor.save(), editor.status
    editor = open_editor(source, monkeypatch)
    changed = sandbox / "Changed.pdf"
    editor.execute_command(f'pdf changed "{changed}"')
    assert changed.exists(), editor.status
    [page] = page_text(changed)
    assert "24A OMITTED" in page and "24B EXT. PLATFORM" in page
    assert "25 EXT. ROAD" not in page


def test_conflicting_issued_page_order_preserves_existing_pdf(tmp_path):
    from production import locked_page_marker

    existing = tmp_path / "Issued.pdf"
    existing.write_bytes(b"Existing")
    action = {"type": "action", "text": "A train waits."}
    with pytest.raises(ValueError, match="ascending"):
        export_pdf(existing, {}, [locked_page_marker(7), action, locked_page_marker(5), action])
    assert existing.read_bytes() == b"Existing"


def test_freeze_inserted_page_then_overflow_before_it(sandbox, monkeypatch, production_pdf):
    source = sandbox / "Freeze.fountain"
    source.write_text("INT. DEPOT - NIGHT\n\nOriginal page one.\n\n===\n\nEXT. ROAD - DAY\n\nOriginal page two.\n")
    editor = open_editor(source, monkeypatch)
    editor.execute_command("scriptlock")
    assert editor.save(), editor.status

    def insert_before(label, text):
        from production import locked_page_label

        boundary = next(i for i, line in enumerate(editor.buffer) if locked_page_label(line) == label)
        editor.snapshot()
        editor.buffer[boundary:boundary] = [
            {"type": "action", "text": f"{text} {i}."} for i in range(31)
        ]
        editor.touch()

    insert_before("2", "First revision beat")
    output = sandbox / "Before Freeze.pdf"
    export_pdf(output, {}, editor.buffer)
    before = page_text(output)
    assert len(before) == 3 and before[1].startswith("1A.")
    editor.execute_command("pagelock freeze")
    assert "1 additional" in editor.status, editor.status
    assert editor.save(), editor.status
    editor = open_editor(source, monkeypatch)
    export_pdf(output, {}, editor.buffer)
    assert page_text(output) == before

    insert_before("1A", "New material")
    export_pdf(output, {}, editor.buffer)
    after = page_text(output)
    assert after[1].startswith("1aA.") and "New material" in after[1]
    assert after[-2:] == before[-2:]


def test_locked_deletion_is_reversible_and_publication_guard_keeps_disk(sandbox, monkeypatch):
    source = sandbox / "Protect.fountain"
    source.write_text("INT. DEPOT - NIGHT\n\nA train waits.\n\n===\n\nEXT. ROAD - DAY\n\nA car passes.\n")
    editor = open_editor(source, monkeypatch)
    editor.execute_command("scriptlock Blue")
    assert editor.save(), editor.status
    issued = source.read_bytes()
    editor.execute_command("scene #1")
    editor.copy_lines(editor.cy, editor.cy + 1, delete=True)
    assert "issued boundary" in editor.status and not editor.dirty

    editor.snapshot()
    del editor.buffer[editor.cy]
    editor.touch()
    assert not editor.save() and "Issued scene labels changed" in editor.status
    assert source.read_bytes() == issued
    editor.undo()
    assert editor.save() and source.read_bytes() == issued


def test_new_editor_heading_before_issued_lettered_scene_gets_unique_label(sandbox, monkeypatch):
    source = sandbox / "Place.fountain"
    source.write_text("INT. DEPOT - NIGHT #24#\n\nNew heading\n\nEXT. ROAD - DAY #24A#\n\nEXT. STREET - DAY #25#\n")
    editor = open_editor(source, monkeypatch)
    editor.execute_command("scriptlock")
    editor.cy = next(i for i, line in enumerate(editor.buffer) if line.text == "New heading")
    editor.execute_command("h")
    editor.handle_insert(27)
    assert editor.buffer[editor.cy].text.endswith(" #24aA#")
    editor.execute_command("sceneinsert #24 INT. WAITING ROOM - NIGHT")
    assert editor.buffer[editor.cy].text.endswith(" #24B#")
    assert editor.save(), editor.status


@pytest.mark.parametrize("lines", [54, 79, 113])
def test_issuing_dual_dialogue_preserves_both_columns_and_continuations(sandbox, monkeypatch, production_pdf, lines):
    source = sandbox / "Simultaneous.fountain"
    left = "\n".join(f"Left signal {i}." for i in range(lines))
    right = "\n".join(f"Right signal {i}." for i in range(lines - 4))
    source.write_text(f"INT. DEPOT - NIGHT\n\n@ARI\n{left}\n\n@MIRA ^\n{right}\n\nA train arrives.\n")
    editor = open_editor(source, monkeypatch)
    before = sandbox / "Without Locks.pdf"
    after = sandbox / "With Locks.pdf"
    export_pdf(before, {}, editor.buffer)
    editor.execute_command("scriptlock")
    assert editor.dirty and editor.save(), editor.status
    editor = open_editor(source, monkeypatch)
    export_pdf(after, {}, editor.buffer)
    pages = page_text(after)
    assert len(pages) >= 2 and "(MORE)" in pages[0]
    assert page_text(before) == pages
    assert Counter(re.findall(r"Left signal \d+\.", " ".join(pages))) == Counter(f"Left signal {i}." for i in range(lines))


def test_changed_pages_excludes_already_omitted_page(tmp_path):
    from production import locked_page_marker

    body = [locked_page_marker(1), {"type": "action", "text": "Original."},
            locked_page_marker(2), locked_page_marker(3),
            {"type": "action", "text": "The final beat."}]
    current = [dict(line) for line in body]
    current[-1]["text"] = "The revised beat."
    output = tmp_path / "Changed.pdf"
    export_pdf(output, {}, current, changed_pages_only=True, revision_baseline=body)
    assert page_text(output) == ["3. The revised beat. *"]


def test_late_paragraph_change_has_revision_mark_on_exported_locked_page(tmp_path, production_pdf):
    from production import locked_page_marker, row_lock_marker

    text = " ".join(f"Action index {i}." for i in range(280))
    baseline = [locked_page_marker(1),
                {"type": "action", "text": text, "annotations": [row_lock_marker(2, 53)]}]
    current = [dict(line) for line in baseline]
    current[-1]["text"] = text.replace("Action index 250.", "Action index 450.")
    output = tmp_path / "Changed.pdf"
    export_pdf(output, {}, current, changed_pages_only=True, revision_baseline=baseline)
    [page] = page_text(output)
    assert "Action index 450." in page
    assert "*" in page


def test_issue_with_revision_is_one_edit_and_pages_are_navigable_readonly(sandbox, monkeypatch):
    source = sandbox / "Published.fountain"
    source.write_text("INT. DEPOT - NIGHT\n\nOpening beat.\n\n===\n\nEXT. ROAD - DAY\n\nClosing beat.\n")
    original = source.read_bytes()
    editor = open_editor(source, monkeypatch)
    editor.execute_command("scriptlock Blue")
    assert editor.save(), editor.status
    published = source.read_bytes()
    assert b"Revision: Blue" in published and b"#2#" in published
    editor.undo()
    assert editor.revision_color == "White"
    assert editor.save() and source.read_bytes() == original
    editor.redo()
    assert editor.revision_color == "Blue"
    assert editor.save() and source.read_bytes() == published

    editor = open_editor(source, monkeypatch)
    editor.execute_command("sceneid 1 8")
    assert "Issued scene labels changed" in editor.status and not editor.dirty
    editor.readonly = True
    editor.execute_command("page 2")
    assert editor.buffer[editor.cy].text == "EXT. ROAD - DAY #2#"
    editor.execute_command("scriptlock status")
    assert "2 page(s), 2/2 scene(s). Revision: Blue." in editor.status
    editor.execute_command("scriptlock off")
    assert "Read-only" in editor.status and not editor.dirty


def test_unlock_one_issued_scene_keeps_other_locks_and_can_relock(sandbox, monkeypatch, production_pdf):
    from production import checked_page_locks

    source = sandbox / "Unlock.fountain"
    source.write_text("INT. DEPOT - NIGHT #2#\n\nOpening beat.\n\n===\n\n"
                      "EXT. TRACKS - NIGHT #2A#\n\nA train passes.\n\nEXT. ROAD - DAY #3#\n\nClosing beat.\n")
    editor = open_editor(source, monkeypatch)
    editor.execute_command("scriptlock Blue")
    assert editor.save(), editor.status
    locked = source.read_bytes()
    editor.execute_command("sceneunlock #2a")
    assert editor.save(), editor.status
    unlocked = source.read_bytes()
    assert b"EXT. TRACKS - NIGHT #2A#" not in unlocked
    assert b"INT. DEPOT - NIGHT #2#" in unlocked and b"EXT. ROAD - DAY #3#" in unlocked
    editor.undo()
    assert editor.save() and source.read_bytes() == locked
    editor.redo()
    assert editor.save() and source.read_bytes() == unlocked

    editor = open_editor(source, monkeypatch)
    assert checked_page_locks(editor.buffer) == ["1", "2"]
    output = sandbox / "Production.pdf"
    export_pdf(output, {}, editor.buffer)
    assert all(text in " ".join(page_text(output)) for text in
               ("2 INT. DEPOT", "2A EXT. TRACKS", "3 EXT. ROAD"))
    assert editor._display_scene_numbers()[editor._heading_indices()[1]] == "2A"
    export_pdf(output, {}, buffer_for_scenes(editor.buffer, {2}))
    assert "2A EXT. TRACKS" in " ".join(page_text(output))
    editor.readonly = True
    editor.execute_command("sceneunlock #3")
    assert "Read-only" in editor.status and not editor.dirty
    editor.readonly = False
    editor.execute_command("sceneid 2 2C")
    editor.execute_command("scriptlock")
    assert editor.save(), editor.status
    editor.execute_command("sceneid 2 2D")
    assert "Issued scene labels changed" in editor.status
