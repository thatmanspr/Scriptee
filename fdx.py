"""Offline conversion between Fountain elements and the supported FDX subset."""

from pathlib import Path
import re
import xml.etree.ElementTree as ET

from fountain import OMITTED_SCENE, from_fountain, split_scene_number, verified_fountain
from pdf_export import find_dual_pair
from production import locked_page_label
from recovery import atomic_write_bytes
from text_format import tokenize_inline


_TYPES = {
    "Action": "action", "Scene Heading": "heading", "Character": "character",
    "Dialogue": "dialogue", "Parenthetical": "parenthetical", "Transition": "transition",
    "Shot": "shot",
}
_FDX_TYPES = {kind: name for name, kind in _TYPES.items()}
_TITLE_FIELDS = {"Title", "Credit", "Author", "Authors", "Source", "Draft Date", "Contact", "Copyright", "Notes"}
_FDX_LIMIT = 16 * 1024 * 1024
_XML_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


class _NoDoctype(ET.TreeBuilder):
    def doctype(self, *_args):
        raise ValueError("FDX document type declarations are unsupported.")


def _check_losses(losses, allow_loss):
    if losses and not allow_loss:
        raise ValueError("FDX conversion would omit or normalize " + ", ".join(sorted(losses))
                         + ". Use --allow-fdx-loss to proceed.")


def _read_text(paragraph, losses, *, title=False):
    pieces = []
    for child in paragraph:
        if child.tag != "Text":
            losses.add(f"{child.tag} paragraph data")
            continue
        if list(child):
            losses.add("nested Text formatting")
        text = "".join(child.itertext())
        style = {part for part in child.get("Style", "").split("+") if part not in ("", "AllCaps")}
        if child.get("RevisionID", "0") not in ("", "0"):
            losses.add("revision marks")
        if (style - {"Bold", "Italic", "Underline"}
                or ("Underline" in style and len(style) > 1) or (style and title)):
            losses.add("unsupported emphasis")
        if not title:
            if "*" in text:
                losses.add("literal asterisk styling")
            if {"Bold", "Italic"} <= style:
                text = f"***{text}***"
            elif "Bold" in style:
                text = f"**{text}**"
            elif "Italic" in style:
                text = f"*{text}*"
            elif "Underline" in style:
                text = f"_{text}_"
        pieces.append(text)
    return "".join(pieces)


def _read_paragraph(paragraph, losses):
    kind = paragraph.get("Type", "General")
    text = _read_text(paragraph, losses)
    if kind in ("Center", "General"):
        element_type = "action"
    else:
        element_type = _TYPES.get(kind, "action")
        if kind not in _TYPES:
            losses.add(f"custom paragraph type {kind!r}")
    if "\r" in text or "\n" in text:
        losses.add("embedded paragraph line breaks")
        text = " ".join(text.splitlines())
    if element_type == "parenthetical" and not (text.startswith("(") and text.endswith(")")):
        losses.add("parenthetical wrapping")
        text = f"({text})"
    if element_type == "heading" and (label := paragraph.get("Number")):
        if not re.fullmatch(r"[^#\r\n]+", label) or label != label.strip():
            raise ValueError("An FDX scene number cannot be represented in Fountain.")
        text += f" #{label}#"
    if text.strip() != text and text.strip():
        losses.add("paragraph edge whitespace")
    element = {"type": element_type, "text": text.strip()}
    if element_type == "action" and (kind == "Center" or paragraph.get("Alignment") == "Center"):
        element["centered"] = True
    return element


def read_fdx(source, title_keys=(), *, allow_loss=False):
    """Return checked Fountain text and descriptions of any conversion losses."""
    with Path(source).open("rb") as stream:
        data = stream.read(_FDX_LIMIT + 1)
    if len(data) > _FDX_LIMIT:
        raise ValueError("FDX input exceeds the 16 MiB conversion limit.")
    try:
        root = ET.fromstring(data, parser=ET.XMLParser(target=_NoDoctype()))
    except ET.ParseError as exc:
        raise ValueError(f"Invalid FDX XML: {exc}") from exc
    if root.tag != "FinalDraft" or root.get("DocumentType") != "Script" or len(root.findall("Content")) != 1:
        raise ValueError("Expected a Final Draft script with one Content section.")
    losses = set()
    for section in ("LockedPages", "UnanchoredScriptNotes", "TagData"):
        element = root.find(section)
        if element is not None and len(element):
            losses.add(section)
    metadata, _ = from_fountain("", title_keys, preserve_source=True)
    fields = {key.casefold(): key for key in (*_TITLE_FIELDS, *title_keys)}
    for paragraph in root.findall("TitlePage/Content/Paragraph"):
        text = _read_text(paragraph, losses, title=True).strip()
        if not text:
            continue
        kind = fields.get(paragraph.get("Type", "").casefold())
        if kind is None:
            losses.add("untyped title-page text moved to Notes")
            kind = "Notes"
        metadata[kind] = metadata[kind] + "\n" + text if kind in metadata else text
    body = []
    for paragraph in root.find("Content"):
        if paragraph.tag != "Paragraph":
            losses.add(f"{paragraph.tag} script content")
            continue
        if paragraph.get("StartsNewPage") == "Yes":
            body.append({"type": "pagebreak", "text": "==="})
        dual = paragraph.find("DualDialogue")
        if dual is None:
            body.append(_read_paragraph(paragraph, losses))
            continue
        if len(paragraph) != 1 or any(child.tag != "Paragraph" for child in dual):
            raise ValueError("Unsupported FDX dual-dialogue structure.")
        pair = [_read_paragraph(child, losses) for child in dual]
        cues = [index for index, line in enumerate(pair) if line["type"] == "character"]
        if len(cues) != 2 or cues[0] != 0 or any(
            line["type"] not in ("character", "parenthetical", "dialogue") for line in pair
        ):
            raise ValueError("Expected two FDX speeches in a dual-dialogue block.")
        pair[cues[1]]["dual"] = True
        body.extend(pair)
    # FDX files frequently contain an empty General paragraph at EOF.
    while body and body[-1] == {"type": "action", "text": ""}:
        body.pop()
    _check_losses(losses, allow_loss)
    result = verified_fountain(metadata, body, title_keys)
    return result, sorted(losses)


def write_fdx(metadata, buffer, *, allow_loss=False):
    """Return FDX bytes and descriptions of any omitted Fountain content."""
    root = ET.Element("FinalDraft", {"DocumentType": "Script", "Template": "No", "Version": "3"})
    content = ET.SubElement(root, "Content")
    losses = set()

    def add_line(parent, line, new_page=False):
        kind, text = line["type"], line["text"]
        if line.get("annotations"):
            losses.add("Fountain inline notes")
        attrs = {"Type": _FDX_TYPES[kind]}
        if new_page:
            attrs["StartsNewPage"] = "Yes"
        if kind == "heading":
            text, label = split_scene_number(text)
            if label is not None:
                attrs["Number"] = label
        if line.get("centered"):
            attrs["Alignment"] = "Center"
        if _XML_CONTROL.search(text):
            raise ValueError("Script contains a character that cannot be written to FDX XML.")
        paragraph = ET.SubElement(parent, "Paragraph", attrs)
        for text, style in tokenize_inline(text) or [("", "normal")]:
            value = "Bold+Italic" if style == "bolditalic" else style.title()
            ET.SubElement(paragraph, "Text", {} if style == "normal" else {"Style": value}).text = text

    index = 0
    new_page = False
    while index < len(buffer):
        line = buffer[index]
        if line["type"] == "heading" and OMITTED_SCENE in line.get("annotations", ()):
            _, label = split_scene_number(line["text"])
            losses.add("omitted scenes rendered as placeholders")
            add_line(content, {"type": "heading", "text": f"OMITTED #{label}#" if label else "OMITTED"}, new_page)
            new_page = False
            index += 1
            while index < len(buffer) and buffer[index]["type"] != "heading":
                index += 1
            continue
        if line["type"] == "note":
            losses.add("Fountain notes and outlines")
        elif line["type"] == "pagebreak":
            if locked_page_label(line) is not None:
                losses.add("locked PDF page labels")
            if new_page:
                losses.add("consecutive forced page breaks")
            new_page = True
        elif (pair := find_dual_pair(buffer, index)) is not None:
            first_end, second_start, second_end = pair
            attrs = {"Type": "General"}
            if new_page:
                attrs["StartsNewPage"] = "Yes"
            dual = ET.SubElement(ET.SubElement(content, "Paragraph", attrs), "DualDialogue")
            for item in (*buffer[index:first_end + 1], *buffer[second_start:second_end + 1]):
                add_line(dual, item)
            if second_start != first_end + 1:
                losses.add("extra spacing inside paired dialogue")
            new_page = False
            index = second_end + 1
            continue
        else:
            if line.get("dual"):
                losses.add("unpaired dual-dialogue cue")
            add_line(content, line, new_page)
            new_page = False
        index += 1
    if new_page:
        losses.add("a trailing forced page break")
    if metadata:
        cover = ET.SubElement(ET.SubElement(root, "TitlePage"), "Content")
        for name, text in metadata.items():
            if name not in _TITLE_FIELDS:
                if text:
                    losses.add(f"Fountain title field {name!r}")
                continue
            if _XML_CONTROL.search(text):
                raise ValueError("Title metadata contains an invalid XML character.")
            ET.SubElement(ET.SubElement(cover, "Paragraph", {"Type": name}), "Text").text = text
    _check_losses(losses, allow_loss)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True), sorted(losses)


def convert_fdx(source, destination, title_keys=(), *, importing, allow_loss=False):
    source, destination = Path(source).expanduser(), Path(destination).expanduser()
    source_suffix, dest_suffix = (".fdx", ".fountain") if importing else (".fountain", ".fdx")
    if source.suffix.casefold() != source_suffix or destination.suffix.casefold() != dest_suffix:
        raise ValueError(f"Expected a {source_suffix} source and a {dest_suffix} destination.")
    if importing:
        content, losses = read_fdx(source, title_keys, allow_loss=allow_loss)
        data = content.encode("utf-8")
    else:
        fields, body = from_fountain(source.read_bytes().decode("utf-8"), title_keys)
        data, losses = write_fdx(fields, body, allow_loss=allow_loss)
    atomic_write_bytes(destination, data, exclusive=True)
    return losses
