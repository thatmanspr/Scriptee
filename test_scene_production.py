"""Verify production scenes through Fountain publication and real PDF output."""

from pypdf import PdfReader

import pdf_geometry
from fountain import split_scene_number
from pdf_export import buffer_for_scenes, export_pdf, paginate_buffer, scenes_matching_character
from production import scene_number_assignments
from test_backups import sandbox
from test_identity_fidelity import open_editor


def test_scene_labels_save_reopen_and_survive_insertion(sandbox, monkeypatch):
    path = sandbox / "Shooting draft.fountain"
    source = b".Platform\r\n\r\n  She waits.  \r\n\r\n.INT. TRAIN - NIGHT\r\n"
    path.write_bytes(source)
    ed = open_editor(path, monkeypatch)
    ed.execute_command("scenelock")
    assert ed.save(), ed.status
    locked = path.read_bytes()
    assert b" #1#" in locked and b" #2#" in locked and b"  She waits.  " in locked
    ed.undo()
    assert ed.save() and path.read_bytes() == source
    ed.redo()
    assert ed.save() and path.read_bytes() == locked

    ed = open_editor(path, monkeypatch)
    ed.snapshot()
    ed.buffer.insert(2, {"type": "heading", "text": "EXT. PLATFORM - NIGHT"})
    ed.buffer.insert(3, {"type": "heading", "text": "INT. ENTRY - NIGHT"})
    ed.touch()
    ed.execute_command("scenelock")
    assert [split_scene_number(ed.buffer[index].text)[1] for index in ed._heading_indices()] == [
        "1", "1A", "1B", "2"
    ]
    assert ed.save(), ed.status
    ed = open_editor(path, monkeypatch)
    ed.execute_command("scene #1b")
    assert ed.buffer[ed.cy].text == "INT. ENTRY - NIGHT #1B#"
    ed.execute_command("scene 2")
    assert ed.buffer[ed.cy].text == "EXT. PLATFORM - NIGHT #1A#"


def test_scene_omission_remains_editable_but_only_placeholder_prints(sandbox, monkeypatch):
    path = sandbox / "Shooting draft.fountain"
    path.write_bytes(
        b"INT. PLATFORM - DAY #4#\n\n@ARI\nThe door is open.\n\n"
        b"EXT. ROAD - DAY #4A#\n\nA car accelerates.\n"
    )
    ed = open_editor(path, monkeypatch)
    ed.execute_command("sceneomit 1")
    assert ed.save(), ed.status
    assert b"The door is open." in path.read_bytes()
    ed = open_editor(path, monkeypatch)
    pdf = sandbox / "shooting.pdf"
    monkeypatch.setattr(pdf_geometry, "PDF_PROFILE", "production")
    export_pdf(pdf, {}, ed.buffer)
    page = PdfReader(pdf).pages[0].extract_text()
    assert "OMITTED" in page and "4A" in page
    assert "PLATFORM" not in page and "door" not in page and "#" not in page
    assert scenes_matching_character(ed.buffer, "Ari") == set()
    starts, total = paginate_buffer(ed.buffer)
    assert starts[0] == starts[1] == starts[2] and total == 1
    export_pdf(pdf, {}, buffer_for_scenes(ed.buffer, {2}))
    page = PdfReader(pdf).pages[0].extract_text()
    assert "4A" in page and "OMITTED" not in page
    ed.execute_command("sceneomit 1 restore")
    assert ed.save() and b"omitted scene" not in path.read_bytes()
    ed.undo()
    assert ed.save() and b"omitted scene" in path.read_bytes()


def test_number_assignment_supports_prefix_suffix_and_collision_at_scale():
    headings = ["Before", "First #1#", *["Inserted"] * 28, "Next #2#", "After"]
    assigned = scene_number_assignments(headings)
    assert assigned[0] == "A1"
    assert assigned[2] == "1A" and assigned[27] == "1Z" and assigned[28] == "1AA"
    assert assigned[31] == "3"
    assert len(set(assigned.values())) == len(assigned)


def test_duplicate_scene_labels_and_readonly_are_safe(sandbox, monkeypatch):
    path = sandbox / "Draft.fountain"
    original = b"INT. HALL #2A#\n\nEXT. STREET #2a#\n"
    path.write_bytes(original)
    ed = open_editor(path, monkeypatch)
    ed.execute_command("scenelock")
    assert "Duplicate" in ed.status and not ed.dirty
    ed.execute_command("sceneid 2 2A")
    assert "already assigned" in ed.status and not ed.dirty
    ed.readonly = True
    for command in ["scenelock", "sceneid 2 off", "sceneomit 1"]:
        ed.execute_command(command)
        assert "Read-only" in ed.status and not ed.dirty
    assert path.read_bytes() == original


def test_insert_locked_scenes_from_label_and_cursor_then_reopen(sandbox, monkeypatch):
    path = sandbox / "Revision.fountain"
    original = (b"INT. DEPOT - NIGHT #24#\r\n\r\n  A train waits.  \r\n\r\n"
                b"EXT. ROAD - NIGHT #25#\r\n")
    path.write_bytes(original)
    ed = open_editor(path, monkeypatch)
    ed.execute_command("sceneinsert #24 EXT. PLATFORM - NIGHT")
    assert ed.buffer[ed.cy].text == "EXT. PLATFORM - NIGHT #24A#"
    ed.execute_command("sceneinsert INT. TRAIN - NIGHT")
    ed.execute_command("sceneinsert #24 EXT. TRACKS - NIGHT")
    assert ed.buffer[ed.cy].text == "EXT. TRACKS - NIGHT #24C#"
    ed.undo()
    assert all("#24C#" not in line.text for line in ed.buffer)
    ed.redo()
    assert ed.save(), ed.status
    assert b"  A train waits.  \r\n" in path.read_bytes()
    ed = open_editor(path, monkeypatch)
    assert [split_scene_number(ed.buffer[index].text)[1] for index in ed._heading_indices()] == [
        "24", "24A", "24B", "24C", "25",
    ]
    ed.execute_command("scene #24b")
    assert ed.buffer[ed.cy].text == "INT. TRAIN - NIGHT #24B#"
    pdf = sandbox / "revision.pdf"
    monkeypatch.setattr(pdf_geometry, "PDF_PROFILE", "production")
    export_pdf(pdf, {}, ed.buffer)
    page = PdfReader(pdf).pages[0].extract_text()
    assert all(label in page.split() for label in ("24", "24A", "24B", "24C", "25"))
    ed.execute_command("sceneinsert #25 INT. WAITING ROOM - NIGHT")
    assert ed.buffer[ed.cy].text == "INT. WAITING ROOM - NIGHT #25A#"


def test_scene_insert_rejects_unlocked_and_readonly(sandbox, monkeypatch):
    path = sandbox / "Draft.fountain"
    path.write_bytes(b"INT. DEPOT - NIGHT\n")
    ed = open_editor(path, monkeypatch)
    ed.execute_command("sceneinsert EXT. ROAD - NIGHT")
    assert ":scenelock" in ed.status and not ed.dirty
    ed.execute_command("scenelock")
    assert ed.save()
    ed.readonly = True
    ed.execute_command("sceneinsert EXT. ROAD - NIGHT")
    assert "Read-only" in ed.status and not ed.dirty


def test_scene_insert_keeps_next_scenes_page_anchor_and_issued_labels(sandbox, monkeypatch):
    path = sandbox / "Issued.fountain"
    path.write_bytes(b"INT. DEPOT - NIGHT #24#\n\nEXT. STATION - NIGHT #24b#\n\n"
                     b"=== [[Scriptee: locked page 4]]\n\nINT. OFFICE - NIGHT #25#\n")
    ed = open_editor(path, monkeypatch)
    ed.execute_command("sceneinsert #24 EXT. ROAD - NIGHT")
    assert ed.save(), ed.status
    saved = path.read_bytes()
    assert saved.index(b"#24b#") < saved.index(b"#24C#") < saved.index(b"locked page 4")
    assert saved.index(b"locked page 4") < saved.index(b"#25#")
