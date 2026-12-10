"""Independent FDX fixtures for supported offline conversion workflows."""

import xml.etree.ElementTree as ET

import pytest

from fdx import read_fdx, write_fdx
from fountain import from_fountain
from test_headless_cli import run_cli


FDX = b"""<?xml version="1.0" encoding="UTF-8"?>
<FinalDraft DocumentType="Script" Template="No" Version="3">
  <Content>
    <Paragraph Type="Scene Heading" Number="12A"><Text>INT. GARE - NIGHT</Text></Paragraph>
    <Paragraph Type="Action"><Text>The clock is </Text><Text Style="Italic">slow</Text><Text>.</Text></Paragraph>
    <Paragraph Type="General"><DualDialogue>
      <Paragraph Type="Character"><Text>REN&#201;</Text></Paragraph>
      <Paragraph Type="Parenthetical"><Text>(aside)</Text></Paragraph>
      <Paragraph Type="Dialogue"><Text>Stay &amp; listen.</Text></Paragraph>
      <Paragraph Type="Character"><Text>ZO&#203;</Text></Paragraph>
      <Paragraph Type="Dialogue"><Text>No!</Text></Paragraph>
    </DualDialogue></Paragraph>
    <Paragraph Type="Action" StartsNewPage="Yes" Alignment="Center"><Text>THE END</Text></Paragraph>
  </Content>
  <TitlePage><Content>
    <Paragraph Type="Title"><Text>Last Stop</Text></Paragraph>
    <Paragraph Type="Author"><Text>Ren&#233; Caron</Text></Paragraph>
  </Content></TitlePage>
</FinalDraft>
"""


def test_hand_authored_fdx_import_and_fountain_reopen(tmp_path):
    path = tmp_path / "Last Stop.fdx"
    path.write_bytes(FDX)
    document, notes = read_fdx(path)
    assert not notes
    metadata, body = from_fountain(document)
    assert metadata == {"Title": "Last Stop", "Author": "René Caron"}
    assert [(line["type"], line["text"]) for line in body] == [
        ("heading", "INT. GARE - NIGHT #12A#"), ("action", "The clock is *slow*."),
        ("character", "RENÉ"), ("parenthetical", "(aside)"), ("dialogue", "Stay & listen."),
        ("character", "ZOË"), ("dialogue", "No!"), ("pagebreak", "==="), ("action", "THE END"),
    ]
    assert body[5]["dual"] and body[-1]["centered"]
    assert path.read_bytes() == FDX


def test_fountain_export_uses_standard_fdx_paragraphs(tmp_path):
    metadata, body = from_fountain(
        "Title: Last Stop\n\n.INT. GARE - NIGHT #A1#\n\n@René\nWait.\n\n"
        "@Zoë ^\n**Go!**\n\n===\n\n> THE END <\n"
    )
    data, notes = write_fdx(metadata, body)
    assert not notes
    root = ET.fromstring(data)
    assert root.find("Content/Paragraph").attrib == {"Type": "Scene Heading", "Number": "A1"}
    dual = root.find("Content/Paragraph/DualDialogue")
    assert [child.attrib["Type"] for child in dual] == ["Character", "Dialogue", "Character", "Dialogue"]
    assert dual[-1].find("Text").attrib["Style"] == "Bold"
    assert root.findall("Content/Paragraph")[-1].attrib["StartsNewPage"] == "Yes"
    path = tmp_path / "Export.fdx"
    path.write_bytes(data)
    round_trip, _ = read_fdx(path)
    assert from_fountain(round_trip) == (metadata, body)


def test_cli_requires_consent_for_loss_and_never_overwrites(tmp_path, monkeypatch):
    source = tmp_path / "original.fountain"
    source.write_text("INT. ROOM - DAY\n\n[[Private note]]\n", encoding="utf-8")
    output = tmp_path / "copy.fdx"
    result = run_cli(tmp_path, monkeypatch, "--export-fdx", output, source)
    assert result.returncode == 1 and "--allow-fdx-loss" in result.stderr and not output.exists()
    result = run_cli(tmp_path, monkeypatch, "--allow-fdx-loss", "--export-fdx", output, source)
    assert result.returncode == 0 and "Fountain notes" in result.stderr
    original_output = output.read_bytes()
    result = run_cli(tmp_path, monkeypatch, "--allow-fdx-loss", "--export-fdx", output, source)
    assert result.returncode == 1 and output.read_bytes() == original_output
    destination = tmp_path / "converted.fountain"
    result = run_cli(tmp_path, monkeypatch, "--import-fdx", destination, output)
    assert result.returncode == 0 and "INT. ROOM - DAY" in destination.read_text(encoding="utf-8")
    assert "[[Private note]]" in source.read_text(encoding="utf-8")


@pytest.mark.parametrize("data", [
    b"<not-an-fdx/>", b"<FinalDraft",
    b'<!DOCTYPE FinalDraft><FinalDraft DocumentType="Script"><Content/></FinalDraft>',
])
def test_invalid_fdx_preserves_destination(tmp_path, monkeypatch, data):
    source = tmp_path / "invalid.fdx"
    source.write_bytes(data)
    destination = tmp_path / "untouched.fountain"
    destination.write_bytes(b"Preserve.")
    result = run_cli(tmp_path, monkeypatch, "--import-fdx", destination, source)
    assert result.returncode == 1 and result.stderr and destination.read_bytes() == b"Preserve."
