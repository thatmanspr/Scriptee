"""A speech can continue across a PDF break between actual Fountain lines."""

import re

from pypdf import PdfReader

from fountain import from_fountain
from pdf_export import export_pdf, paginate_buffer


def test_continuation_between_physical_dialogue_lines(tmp_path):
    source = (
        "INT. RIVER PLATFORM - DAWN\n\nAri checks the signal.\n\n@RENÉ\n"
        + "".join(f"Marker {number:02d}, hold the line.\n" for number in range(1, 66))
        + "\nAri lowers the lamp.\n"
    )
    metadata, elements = from_fountain(source)
    output = tmp_path / "speech.pdf"
    export_pdf(output, metadata, elements)
    paragraphs = [" ".join(page.extract_text().split()) for page in PdfReader(output).pages]
    assert len(paragraphs) == paginate_buffer(elements)[1] == 2
    assert "(MORE)" in paragraphs[0]
    assert "RENÉ (CONT'D)" in paragraphs[1]
    assert re.findall(r"Marker (\d{2})", " ".join(paragraphs)) == [f"{number:02d}" for number in range(1, 66)]
    number_on_second_page = int(re.search(r"Marker (\d{2})", paragraphs[1]).group(1))
    index = next(i for i, line in enumerate(elements) if line["text"].startswith(f"Marker {number_on_second_page:02d}"))
    assert paginate_buffer(elements)[0][index] == (2, 1)
