"""Production breakdown of scene headers, cues and explicit Fountain tags."""

import re

from fountain import split_character_cue
from pdf_export import scene_bounds


TAG_GROUPS = {
    "prop": "props", "costume": "wardrobe", "wardrobe": "wardrobe",
    "set dressing": "set_dressing", "makeup": "makeup", "animal": "animals",
    "vehicle": "vehicles", "extra": "extras", "stunt": "stunts",
    "sound": "sound", "effect": "effects", "vfx": "visual_effects",
    "equipment": "equipment",
}
_TAG = re.compile(r"\[\[\s*([^:\r\n]+):\s*([^\r\n]+?)\s*\]\]")
_SETTING = re.compile(r"^(INT\.?/EXT\.?|EXT\.?/INT\.?|I/E\.?|INT\.?|EXT\.?|EST\.?)\s+", re.IGNORECASE)


def _items_and_cast(lines):
    cast = {}
    items = {}
    for line in lines:
        if line["type"] == "character":
            name, _ = split_character_cue(line["text"])
            if name.strip():
                cast[name.strip().upper()] = None
        notes = list(line.get("annotations", []))
        if line["type"] == "note" and not line.get("continued_raw"):
            notes.append(line["text"])
        for note in notes:
            match = _TAG.fullmatch(note.strip())
            if match is None:
                continue
            group = TAG_GROUPS.get(match[1].strip().casefold())
            value = match[2].strip()
            if group and value:
                items.setdefault(group, {}).setdefault(value.casefold(), value)
    return {group: list(values.values()) for group, values in items.items()}, list(cast)


def build_breakdown(metadata, buffer):
    """Return a JSON-compatible report without modifying its input."""
    bounds = scene_bounds(buffer)
    lead = bounds[0][0] if bounds else len(buffer)
    items, _ = _items_and_cast(buffer[:lead])
    report = {"title": metadata.get("Title", ""), "script_items": items, "scenes": []}
    for number, (start, end) in enumerate(bounds, 1):
        heading = buffer[start]["text"]
        match = _SETTING.match(heading)
        setting = match[1].upper() if match else ""
        label = heading[match.end():] if match else heading
        location, sep, time = label.rpartition(" - ")
        items, cast = _items_and_cast(buffer[start:end])
        report["scenes"].append({
            "number": number, "heading": heading, "first_element": start + 1,
            "setting": setting, "location": location.strip() if sep else label.strip(),
            "time_of_day": time.strip() if sep else "", "cast": cast, "items": items,
        })
    return report


def breakdown_rows(report):
    if report["script_items"]:
        yield "SCRIPT-LEVEL ITEMS"
        for group, items in report["script_items"].items():
            yield f"  {group.replace('_', ' ').title()}: {', '.join(items)}"
        yield ""
    for scene in report["scenes"]:
        yield f"{scene['number']}. {scene['heading']}  (line {scene['first_element']})"
        if scene["cast"]:
            yield "  Cast: " + ", ".join(scene["cast"])
        for group, items in scene["items"].items():
            yield f"  {group.replace('_', ' ').title()}: {', '.join(items)}"
        yield ""
    if not report["scenes"]:
        yield "No scene headings."
