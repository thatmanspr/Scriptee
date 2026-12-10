"""Check layout against positions and text in a rendered PDF."""

import re
import random
from copy import deepcopy

from pypdf import PdfReader
import pytest

import config
from pdf_export import export_pdf, paginate_buffer, parse_pdf_scope
from test_scriptee import _make_editor


def render(tmp_path, lines):
    path = tmp_path / "layout.pdf"
    export_pdf(path, {}, lines)
    return [page.extract_text() for page in PdfReader(path).pages]


def test_last_printable_row_does_not_create_numbered_blank_page(tmp_path):
    lines = [{"type": "action", "text": f"Row {i}."} for i in range(28)]
    pages = render(tmp_path, lines)
    assert len(pages) == 1
    assert "Row 27." in " ".join(pages[0].split())
    assert paginate_buffer(lines)[1] == 1


def test_empty_body_has_a_physical_page(tmp_path):
    pages = render(tmp_path, [{"type": "note", "text": "[[Draft only]]"}])
    assert pages == [""]


def test_revision_star_follows_first_row_of_a_wrapped_element(tmp_path):
    lines = [{"type": "action", "text": "The signal holds. " * 240, "_revised": True}]
    pages = render(tmp_path, lines)
    assert len(pages) >= 2
    assert pages[0].count("*") == 1
    assert not any("*" in page for page in pages[1:])


def test_dual_dialogue_cursor_page_is_the_page_with_the_physical_text(tmp_path):
    lines = [
        {"type": "character", "text": "ARI"},
        *[{"type": "dialogue", "text": f"LeftMarker{i:02d}."} for i in range(65)],
        {"type": "character", "text": "RENÉ", "dual": True},
        *[{"type": "dialogue", "text": f"RightMarker{i:02d}."} for i in range(65)],
    ]
    pages = render(tmp_path, lines)
    starts, page_count = paginate_buffer(lines)
    assert len(pages) == page_count == 2
    editor = _make_editor(buffer=lines)
    for index, line in enumerate(lines):
        if line["type"] == "dialogue":
            actual = next(number for number, page in enumerate(pages, 1) if line["text"] in page)
            assert starts[index][0] == actual
            assert editor.page_number_at(index) == actual
    assert re.findall(r"LeftMarker(\d{2})", "".join(pages)) == [f"{i:02d}" for i in range(65)]
    assert re.findall(r"RightMarker(\d{2})", "".join(pages)) == [f"{i:02d}" for i in range(65)]


@pytest.mark.parametrize("paper", ["letter", "a4"])
def test_seeded_physical_page_assignments_match_rendered_text(tmp_path, paper):
    cfg = deepcopy(config.DEFAULT_CONFIG)
    cfg["format"]["pdf"].update(page_size=paper, top_margin_in=0.83, bottom_margin_in=0.91, font_size=11)
    randomizer = random.Random(3589)
    lines = []
    anchors = []
    for index in range(170):
        kind = randomizer.choice(["action", "heading", "transition", "note", "pagebreak"])
        if kind == "pagebreak" and randomizer.randrange(4) != 0:
            kind = "action"
        marker = f"Probe{index:04d}"
        text = f"{marker} " + "Foxes wait beside the river. " * randomizer.randrange(9)
        if kind in ("action", "heading", "transition"):
            anchors.append((index, marker.upper()))
        lines.append({"type": kind, "text": text})
    lines.append({"type": "pagebreak", "text": "==="})
    try:
        config.apply_runtime_config(cfg)
        pages = [page.upper() for page in render(tmp_path, lines)]
        starts, count = paginate_buffer(lines)
        assert len(pages) == count
        for index, marker in anchors:
            actual = [page for page, text in enumerate(pages, 1) if marker in text]
            assert actual == [starts[index][0]]
        assert all(1 <= page <= count for page, _ in starts)
        assert all("PROBE" in page for page in pages)
    finally:
        config.apply_runtime_config(config.DEFAULT_CONFIG)


def test_overwide_english_text_fits_printable_columns(tmp_path):
    cfg = deepcopy(config.DEFAULT_CONFIG)
    cfg["format"]["pdf"].update(font_size=18, right_margin_in=2.0)
    text = "W" * 103
    lines = [
        {"type": kind, "text": text}
        for kind in ("action", "character", "transition")
    ]
    pdf = tmp_path / "wide.pdf"
    extracted = []

    def visit(value, _cm, matrix, _font, size):
        value = value.strip()
        if value and set(value) == {"W"}:
            extracted.append(value)
            assert matrix[4] >= 108 - 0.01
            assert matrix[4] + len(value) * size * 0.60 <= 468 + 0.01

    try:
        config.apply_runtime_config(cfg)
        export_pdf(pdf, {}, lines)
        for page in PdfReader(pdf).pages:
            page.extract_text(visitor_text=visit)
        assert len(extracted) > 3
        # Courier semibold strikes character-cue glyphs twice.
        assert sum(map(len, extracted)) == 4 * len(text)
    finally:
        config.apply_runtime_config(config.DEFAULT_CONFIG)


@pytest.mark.parametrize(
    ("profile", "numbers", "marks"), [("submission", False, False), ("production", True, True)]
)
def test_configured_profile_controls_rendered_production_marks(tmp_path, profile, numbers, marks):
    cfg, diagnostics = config.validated_config({"format": {"pdf": {"profile": profile}}})
    assert not diagnostics
    path = tmp_path / "profile.pdf"
    try:
        config.apply_runtime_config(cfg)
        export_pdf(path, {}, [{"type": "heading", "text": "INT. HALL - DAY", "_revised": True}],
                   scene_numbers=not numbers, revision_note="BLUE REVISION")
        page = PdfReader(path).pages[0].extract_text()
        assert ("1" in page.split()) is numbers
        assert ("*" in page and "BLUE REVISION" in page) is marks
        assert "HALL" in page
    finally:
        config.apply_runtime_config(config.DEFAULT_CONFIG)


def test_invalid_profile_uses_existing_settings():
    cfg, diagnostics = config.validated_config({"format": {"pdf": {"profile": "other"}}})
    assert cfg["format"]["pdf"]["profile"] == "custom"
    assert "format.pdf.profile: invalid value; using default" in diagnostics


@pytest.mark.parametrize(
    ("before", "band", "after"),
    [
        (27, [{"type": "heading", "text": "INT. SIGNAL BOX - NIGHT"}],
         {"type": "action", "text": "A red lamp flickers."}),
        (27, [{"type": "character", "text": "ÉLODIE"}, {"type": "parenthetical", "text": "(quietly)"}],
         {"type": "dialogue", "text": "Watch the bridge."}),
    ],
)
def test_pdf_keeps_heading_or_speech_cue_with_first_content_row(tmp_path, before, band, after):
    lines = [*({"type": "action", "text": f"Beat {number}."} for number in range(before)), *band, after]
    pages = [" ".join(text.split()) for text in render(tmp_path, lines)]
    assert len(pages) == 2
    assert band[0]["text"] in pages[1] and band[0]["text"] not in pages[0]
    assert after["text"] in pages[1]
    assert paginate_buffer(lines)[0][before] == (2, 0)


def test_large_scene_ranges_are_not_materialized():
    scope, _ = parse_pdf_scope("1-150000 review.pdf")
    assert isinstance(scope, range) and scope.start == 1 and scope.stop == 150001
