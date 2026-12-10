"""Independent PDF checks for the proposed release defaults."""

from pypdf import PdfReader
import pytest

from test_headless_cli import run_cli


def test_unconfigured_export_embeds_courier_prime_and_keeps_cover_text_in_bounds(tmp_path, monkeypatch):
    source = tmp_path / "sample.fountain"
    source.write_text("Title: " + "The Night Crossing " * 12 + "\nAuthor: Élodie García\n\n"
                      "INT. DEPOT - NIGHT\n\nShe checks the ***last light***.\n", encoding="utf-8")
    target = tmp_path / "sample.pdf"
    result = run_cli(tmp_path, monkeypatch, "--export-pdf", target, source)
    assert result.returncode == 0, result.stderr
    pages = PdfReader(target).pages
    assert len(pages) == 2
    assert "Élodie García" in " ".join(pages[0].extract_text().split())
    fonts = [font.get_object() for font in pages[1]["/Resources"]["/Font"].values()]
    for variant in ("CourierPrime-Regular", "CourierPrime-BoldItalic"):
        assert any(str(font["/BaseFont"]).endswith("+" + variant)
                   and "/FontFile2" in font["/FontDescriptor"].get_object() for font in fonts)
    assert "1" in pages[1].extract_text().split()
    assert "*" not in pages[1].extract_text()


def test_dialogue_parenthetical_moves_with_following_speech(tmp_path, monkeypatch):
    source = tmp_path / "speech.fountain"
    source.write_text("@MIRA\n" + "\n".join(f"Speech line {i}." for i in range(53))
                      + "\n(softly)\nThe last ferry has gone.\n", encoding="utf-8")
    target = tmp_path / "speech.pdf"
    result = run_cli(tmp_path, monkeypatch, "--export-pdf", target, source)
    assert result.returncode == 0, result.stderr
    pages = [" ".join(page.extract_text().split()) for page in PdfReader(target).pages]
    assert len(pages) == 2
    assert "(MORE)" in pages[0] and "(softly)" not in pages[0]
    assert "MIRA (CONT'D)" in pages[1] and "(softly)" in pages[1]
    assert "The last ferry has gone." in pages[1]


def test_two_line_action_moves_together_at_bottom_margin(tmp_path, monkeypatch):
    source = tmp_path / "scene.fountain"
    action = "The lantern flashes as Mira steps onto the platform. Pavel reaches for the door before it swings shut."
    source.write_text("\n\n".join(["They wait."] * 27 + [action]), encoding="utf-8")
    target = tmp_path / "scene.pdf"
    result = run_cli(tmp_path, monkeypatch, "--export-pdf", target, source)
    assert result.returncode == 0, result.stderr
    pages = [" ".join(page.extract_text().split()) for page in PdfReader(target).pages]
    assert len(pages) == 2
    assert "The lantern" not in pages[0]
    assert action in pages[1]


def test_opening_fade_uses_body_margin_and_cut_uses_right_margin(tmp_path, monkeypatch):
    source = tmp_path / "scene.fountain"
    source.write_text("FADE IN:\n\nINT. DEPOT - NIGHT\n\nThe lamp flickers.\n\nCUT TO:\n")
    target = tmp_path / "scene.pdf"
    assert run_cli(tmp_path, monkeypatch, "--export-pdf", target, source).returncode == 0
    positions = {}

    def capture(text, _cm, matrix, _font, _size):
        if text.strip() in ("FADE IN:", "CUT TO:"):
            positions[text.strip()] = matrix[4]

    PdfReader(target).pages[0].extract_text(visitor_text=capture)
    assert positions["FADE IN:"] == 108
    assert positions["CUT TO:"] > 480


@pytest.mark.parametrize("override", [False, True])
def test_production_emphasis_uses_configured_fonts(tmp_path, monkeypatch, override):
    source = tmp_path / "revision.fountain"
    source.write_text("INT. DEPOT - NIGHT #24A#\n\nThe lamp flickers.\n\nCUT TO:\n")
    target = tmp_path / "revision.pdf"
    if override:
        cfg = tmp_path / "config"
        cfg.mkdir()
        (cfg / "config.toml").write_text('[format.pdf.emphasis]\nheading_bold = false\n'
                                        'scene_number_bold = false\ntransition_bold = false\n')
    assert run_cli(tmp_path, monkeypatch, "--export-pdf", target, source).returncode == 0
    fonts = {}

    def capture(text, _cm, _matrix, font, _size):
        if text.strip() and font:
            for word in text.split():
                fonts[word] = str(font["/BaseFont"])

    PdfReader(target).pages[0].extract_text(visitor_text=capture)
    face = "+CourierPrime-Regular" if override else "+CourierPrime-Bold"
    for word in ("24A", "INT.", "DEPOT", "NIGHT", "CUT", "TO:"):
        assert fonts[word].endswith(face)
    assert fonts["flickers."].endswith("+CourierPrime-Regular")
