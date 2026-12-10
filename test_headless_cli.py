"""Run analytics and PDF export with redirected stdio and isolated settings."""

import json
from pathlib import Path
import subprocess
import sys

from pypdf import PdfReader
import pytest

CLI = Path(__file__).with_name("cli.py")
SCRIPT = "Title: Last Train\n\nINT. STATION - NIGHT\n\nAri waits.\n\n@René\nAll aboard!\n\n[[Private production note]]\n"


def run_cli(tmp_path, monkeypatch, *args):
    monkeypatch.setenv("SCRIPTEE_CONFIG_HOME", str(tmp_path / "config"))
    return subprocess.run([sys.executable, str(CLI), *map(str, args)], cwd=tmp_path,
                          stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=15)


def test_stats_is_json_with_unicode_names_and_no_local_writes(tmp_path, monkeypatch):
    source = tmp_path / "script.fountain"
    source.write_text(SCRIPT, encoding="utf-8")
    result = run_cli(tmp_path, monkeypatch, "--stats", source)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "total_words": 9, "dialogue_words": 2, "action_words": 2, "scene_count": 1,
        "characters": [{"name": "RENÉ", "line_count": 1, "word_count": 2}],
    }
    assert sorted(path.name for path in tmp_path.iterdir()) == ["script.fountain"]


def test_pdf_honors_config_without_prompting(tmp_path, monkeypatch):
    source = tmp_path / "script.fountain"
    source.write_text(SCRIPT, encoding="utf-8")
    config_home = tmp_path / "config"
    config_home.mkdir()
    settings = config_home / "config.toml"
    settings.write_text("[general]\ncover_page = false\npdf_scene_numbers = false\n", encoding="utf-8")
    output = tmp_path / "Draft Review.pdf"
    result = run_cli(tmp_path, monkeypatch, "--export-pdf", output, source)
    assert result.returncode == 0, result.stderr
    pdf = PdfReader(output)
    assert len(pdf.pages) == 1
    page = " ".join(pdf.pages[0].extract_text().split())
    assert "All aboard!" in page and "Private production note" not in page
    assert "1" not in page.split()
    assert source.read_text(encoding="utf-8") == SCRIPT
    assert sorted(path.name for path in config_home.iterdir()) == ["config.toml"]


def test_headless_submission_profile_hides_scene_numbers(tmp_path, monkeypatch):
    source = tmp_path / "script.fountain"
    source.write_text(SCRIPT, encoding="utf-8")
    config_home = tmp_path / "config"
    config_home.mkdir()
    (config_home / "config.toml").write_text(
        '[format.pdf]\nprofile = "submission"\n', encoding="utf-8"
    )
    output = tmp_path / "Submission.pdf"
    result = run_cli(tmp_path, monkeypatch, "--export-pdf", output, source)
    assert result.returncode == 0, result.stderr
    pages = PdfReader(output).pages
    assert len(pages) == 2
    body = pages[1].extract_text()
    assert "STATION" in body and "1" not in body.split()


@pytest.mark.parametrize("input_exists", [False, True])
def test_bad_input_preserves_existing_pdf(tmp_path, monkeypatch, input_exists):
    source, output = tmp_path / "input.fountain", tmp_path / "output.pdf"
    if input_exists:
        source.write_bytes(b"Bad \xff text")
    output.write_bytes(b"previous PDF")
    result = run_cli(tmp_path, monkeypatch, "--export-pdf", output, source)
    assert result.returncode == 1 and result.stderr
    assert output.read_bytes() == b"previous PDF"


def test_pdf_rejects_input_as_destination_and_headless_modes_require_input(tmp_path, monkeypatch):
    source = tmp_path / "source.pdf"
    source.write_text(SCRIPT, encoding="utf-8")
    result = run_cli(tmp_path, monkeypatch, "--export-pdf", source, source)
    assert result.returncode == 1 and "destination" in result.stderr.lower()
    assert source.read_text(encoding="utf-8") == SCRIPT
    assert run_cli(tmp_path, monkeypatch, "--stats").returncode == 2
