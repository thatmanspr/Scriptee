"""Compare screenplay content without depending on the terminal."""

from dataclasses import dataclass
from difflib import SequenceMatcher
import json
from pathlib import Path

from fountain import semantic_buffer


@dataclass(frozen=True, slots=True)
class ReviewedDraft:
    path: Path
    signature: str
    buffer_revision: int
    fields: dict[str, str]
    changes: list[dict]


def compare_drafts(reference_fields, reference, current_fields, current):
    """Record title edits and ordered, zero-based half-open body changes."""
    changes = [
        {"kind": "title", "field": key, "reference": reference_fields.get(key),
         "current": current_fields.get(key)}
        for key in dict.fromkeys((*reference_fields, *current_fields))
        if reference_fields.get(key) != current_fields.get(key)
    ]
    old, new = semantic_buffer(reference), semantic_buffer(current)
    if old == new:
        return changes
    old_keys = [json.dumps(line, sort_keys=True) for line in old]
    new_keys = [json.dumps(line, sort_keys=True) for line in new]
    matcher = SequenceMatcher(None, old_keys, new_keys, autojunk=False)
    for operation, start, stop, live_start, live_stop in matcher.get_opcodes():
        if operation != "equal":
            changes.append({
                "kind": "body",
                "reference_range": [start, stop],
                "current_range": [live_start, live_stop],
                "reference": old[start:stop],
                "current": new[live_start:live_stop],
            })
    return changes


def review_rows(changes):
    for number, change in enumerate(changes, 1):
        if change["kind"] == "title":
            yield f"{number}. Title field {change['field']!r}"
            yield f"- {change['reference']!r}"
            yield f"+ {change['current']!r}"
        else:
            start, stop = change["reference_range"]
            live_start, live_stop = change["current_range"]
            yield f"{number}. Reference {start + 1} (+{stop - start} lines), current {live_start + 1} (+{live_stop - live_start} lines)"
            for prefix, side in (("-", "reference"), ("+", "current")):
                for line in change[side]:
                    notes = f" {line['annotations']!r}" if line.get("annotations") else ""
                    attributes = ", ".join(flag for flag in ("dual", "centered", "continued_raw") if line.get(flag))
                    style = f" ({attributes})" if attributes else ""
                    yield f"{prefix} [{line['type']}{style}] {line['text']!r}{notes}"
        yield ""
