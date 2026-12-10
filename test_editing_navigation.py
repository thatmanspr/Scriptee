"""Exercise editor commands without requiring a terminal for each input."""

import pytest

import config
from test_scriptee import _make_editor


def test_word_motions_cross_elements_without_wrapping():
    ed = _make_editor(buffer=[
        {"type": "action", "text": "Élodie’s lantern."},
        {"type": "character", "text": "Ari"},
    ])
    ed.execute_command("move word")
    assert (ed.cy, ed.cx) == (0, 9)
    ed.execute_command("move wordend")
    assert (ed.cy, ed.cx) == (0, 15)
    ed.execute_command("move word")
    assert (ed.cy, ed.cx) == (1, 0)
    ed.execute_command("move backword")
    assert (ed.cy, ed.cx) == (0, 9)
    ed.execute_command("move home")
    assert (ed.cy, ed.cx) == (0, 0)
    ed.execute_command("move backword")
    assert (ed.cy, ed.cx) == (0, 0)


@pytest.mark.parametrize(("kind", "position", "expected"), [
    ("scene", 6, (1, 7)), ("speech", 6, (4, 7)), ("action", 3, (2, 4))
])
def test_text_objects_select_owned_scene_ranges(kind, position, expected):
    ed = _make_editor(buffer=[
        {"type": "action", "text": "Opening."},
        {"type": "heading", "text": "INT. HALL - DAY"},
        {"type": "action", "text": "Ari listens."},
        {"type": "action", "text": "The clock stops."},
        {"type": "character", "text": "Ari"},
        {"type": "parenthetical", "text": "(whispering)"},
        {"type": "dialogue", "text": "Let’s go."},
        {"type": "heading", "text": "EXT. HALL - DAY"},
    ])
    ed.cy = position
    ed.execute_command(f"object {kind}")
    assert ed.selection_bounds() == range(*expected)
    assert not ed.dirty


def test_regex_repeat_wraps_and_literal_search_restores_existing_behavior():
    ed = _make_editor(buffer=[
        {"type": "action", "text": "René opens. Renée waits."},
        {"type": "action", "text": "René hesitates."},
    ])
    ed.readonly = True
    ed.execute_command(r"find René\b")
    assert (ed.cy, ed.cx) == (0, 0)
    ed.handle_normal(ed.key("next_match"))
    assert (ed.cy, ed.cx) == (1, 0)
    ed.execute_command("find [")
    assert ed.status.startswith("Invalid regex")
    ed.handle_normal(ed.key("next_match"))
    assert (ed.cy, ed.cx) == (0, 0)
    ed.cmdline = "hesitates"
    ed.handle_search_key(13)
    assert ed.regex_search is None and (ed.cy, ed.cx) == (1, 0)
    assert not ed.dirty


def test_fuzzy_scene_prefers_contiguous_match_and_handles_miss():
    ed = _make_editor(buffer=[
        {"type": "heading", "text": "INT. BOATYARD - DAY"},
        {"type": "action", "text": "The barn."},
        {"type": "heading", "text": "EXT. BARN - DUSK"},
    ])
    ed.execute_command("fuzzy barn")
    assert (ed.cy, ed.cx) == (2, 0)
    ed.execute_command("fuzzy btyrd")
    assert (ed.cy, ed.cx) == (0, 0)
    ed.execute_command("fuzzy café")
    assert "No matching scene" in ed.status


def test_local_spelling_reports_words_and_respects_unicode_allowlist(tmp_path, monkeypatch):
    words = tmp_path / "English words.txt"
    words.write_text("waits\ndon't\n", encoding="utf-8")
    cfg, warnings = config.validated_config({
        "spellcheck": {"dictionary": str(words), "ignore": ["René"]},
    })
    assert not warnings
    ed = _make_editor(buffer=[
        {"type": "action", "text": "René waits."},
        {"type": "dialogue", "text": "Don’t hesitat."},
        {"type": "note", "text": "[[notaword]]"},
    ])
    ed.cfg, ed.readonly = cfg, True
    shown = []
    monkeypatch.setattr(ed, "_show_readonly_rows", lambda title, rows: shown.extend(rows))
    ed.execute_command("spell")
    assert shown == ["Line 2  hesitat"] and not ed.dirty
    words.write_bytes(b"bad\xff")
    ed.execute_command("spell")
    assert ed.status.startswith("Could not open spelling dictionary")


def test_oversized_line_number_has_a_diagnostic():
    ed = _make_editor()
    ed.execute_command("9" * 5000)
    assert "Line number" in ed.status and not ed.dirty
