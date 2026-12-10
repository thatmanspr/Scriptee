"""Verify per-scene production breakdown from the Fountain model."""

import json

from fountain import from_fountain
from test_headless_cli import run_cli


SOURCE = """Title: The Clock

[[prop: Master key]]

INT. STATION - NIGHT

Ari sets the clock down. [[prop: Brass clock]] [[costume: Raincoat]]

@René (V.O.)
Bring the map.

@ARI
I have it.

[[prop: brass clock]]
[[A private note that is not a production tag.]]

EXT. RIVER - DAWN

[[vehicle: Ferry]]
[[stunt: Fall through railing]]

/*
[[prop: removed prop]]
*/
"""


def test_breakdown_extracts_explicit_tags_locations_and_cast():
    from breakdown import build_breakdown

    metadata, buffer = from_fountain(SOURCE)
    report = build_breakdown(metadata, buffer)
    assert report["title"] == "The Clock"
    assert report["script_items"] == {"props": ["Master key"]}
    first, second = report["scenes"]
    assert (first["number"], first["setting"], first["location"], first["time_of_day"]) == (1, "INT.", "STATION", "NIGHT")
    assert first["cast"] == ["RENÉ", "ARI"]
    assert first["items"] == {"props": ["Brass clock"], "wardrobe": ["Raincoat"]}
    assert second["items"] == {"vehicles": ["Ferry"], "stunts": ["Fall through railing"]}
    assert second["cast"] == []


def test_headless_report_does_not_modify_screenplay(tmp_path, monkeypatch):
    path = tmp_path / "film.fountain"
    path.write_bytes(SOURCE.encode())
    result = run_cli(tmp_path, monkeypatch, "--breakdown", path)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["scenes"][1]["location"] == "RIVER"
    assert path.read_bytes() == SOURCE.encode()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["film.fountain"]


def test_readonly_terminal_breakdown_lists_live_tags(monkeypatch):
    from test_scriptee import _make_editor

    metadata, buffer = from_fountain(SOURCE)
    ed = _make_editor(buffer=buffer)
    ed.metadata = metadata
    ed.readonly = True
    rows = []
    monkeypatch.setattr(ed, "_show_readonly_rows", lambda title, report: rows.extend(report))
    ed.execute_command("breakdown")
    assert any("Brass clock" in row for row in rows)
    assert any("Ferry" in row for row in rows)
    assert all("private note" not in row.lower() for row in rows)
    assert not ed.dirty


def test_compound_setting_and_custom_heading_remain_reportable():
    from breakdown import build_breakdown

    metadata, buffer = from_fountain(
        "INT./EXT. CAR - GARAGE - NIGHT\n\n[[VFX: Digital rain]]\n\n"
        ".MONTAGE\n\n[[equipment: Long-lens camera]]\n"
    )
    compound, custom = build_breakdown(metadata, buffer)["scenes"]
    assert (compound["setting"], compound["location"], compound["time_of_day"]) == ("INT./EXT.", "CAR - GARAGE", "NIGHT")
    assert compound["items"] == {"visual_effects": ["Digital rain"]}
    assert custom["location"] == "MONTAGE" and custom["time_of_day"] == ""
    assert custom["items"] == {"equipment": ["Long-lens camera"]}
