"""Production numbering for Fountain scene labels."""

import re
from urllib.parse import quote, unquote

from fountain import split_scene_number


_PAGE_NUMBER = r"[1-9][0-9]{0,5}[A-Za-z]{0,32}"
_PAGE_MARK = re.compile(rf"=== \[\[Scriptee: locked page ({_PAGE_NUMBER})(?: (natural))?\]\]")
_ROW_MARK = re.compile(rf"\[\[Scriptee: locked page ({_PAGE_NUMBER}) at row ([0-9]{{1,7}})\]\]")
ISSUED_NOTE = "[[Scriptee: issued script "
_ISSUED = re.compile(re.escape(ISSUED_NOTE) + r"pages=([0-9A-Za-z,]*) scenes=([^\s\]]*)\]\]")


def locked_page_label(line):
    if line["type"] == "pagebreak" and (match := _PAGE_MARK.fullmatch(line["text"])):
        return match[1]
    return None


def locked_page_marker(number, *, natural=False):
    origin = " natural" if natural else ""
    return {"type": "pagebreak", "text": f"=== [[Scriptee: locked page {number}{origin}]]"}


def is_natural_page_marker(line):
    match = _PAGE_MARK.fullmatch(line["text"])
    return locked_page_label(line) is not None and bool(match[2])


def row_lock_label(note):
    match = _ROW_MARK.fullmatch(note)
    return (int(match[2]), match[1]) if match else None


def row_lock_marker(page, offset):
    return f"[[Scriptee: locked page {page} at row {offset}]]"


def row_locks(line):
    return sorted(mark for note in line.get("annotations", ()) if (mark := row_lock_label(note)) is not None)


def checked_page_locks(lines):
    """Validate issued page order before using it in an editing or publication command."""
    locked = []
    seen = set()
    previous = 0
    for line in lines:
        label = locked_page_label(line)
        rows = row_locks(line)
        if len({offset for offset, _ in rows}) != len(rows):
            raise ValueError("Two locked pages share an element row.")
        labels = [label] if label else [label for _, label in rows]
        for label in labels:
            number = int(re.match(r"[0-9]+", label)[0])
            if number < previous or label.casefold() in seen:
                raise ValueError("Locked page labels must be unique and in ascending order.")
            previous = number
            locked.append(label)
            seen.add(label.casefold())
    return locked


def issued_note(line):
    return line["type"] == "note" and line["text"].startswith(ISSUED_NOTE)


def issued_script_marker(lines):
    pages = checked_page_locks(lines)
    scenes = [label for line in lines if line["type"] == "heading"
              if (label := split_scene_number(line["text"])[1]) is not None]
    packed = ",".join(quote(label, safe="") for label in scenes)
    return {"type": "note", "text": f"{ISSUED_NOTE}pages={','.join(pages)} scenes={packed}]]"}


def release_issued_scene(note, label):
    """Remove a single reservation from an already validated issue record."""
    pages, scenes = _ISSUED.fullmatch(note).groups()
    retained = [entry for entry in scenes.split(",") if unquote(entry).casefold() != label.casefold()]
    return f"{ISSUED_NOTE}pages={pages} scenes={','.join(retained)}]]"


def validate_issued_script(lines):
    """Refuse an export or save that drops, duplicates or reorders issued labels."""
    pages = checked_page_locks(lines)
    notes = [line for line in lines if issued_note(line)]
    if not notes:
        return
    match = _ISSUED.fullmatch(notes[0]["text"])
    if len(notes) != 1 or match is None:
        raise ValueError("Invalid issued-script record. Undo the change or use :scriptlock off.")
    required_pages = [label for label in match[1].split(",") if label]
    page_set = set(required_pages)
    if [label for label in pages if label in page_set] != required_pages:
        raise ValueError("An issued page anchor is missing. Undo the change or use :scriptlock off.")
    required = [unquote(label).casefold() for label in match[2].split(",") if label]
    issued = set(required)
    actual = [label.casefold() for line in lines if line["type"] == "heading"
              if (label := split_scene_number(line["text"])[1]) is not None]
    if len(actual) != len(set(actual)) or [label for label in actual if label in issued] != required:
        raise ValueError("Issued scene labels changed. Undo the change or use :sceneomit for removals.")


def letter_suffix(number):
    """Return A through Z, then AA onward."""
    letters = []
    while number > 0:
        number, digit = divmod(number - 1, 26)
        letters.append(chr(ord("A") + digit))
    return "".join(reversed(letters))


def overflow_page_number(base, following, offset):
    if not offset:
        return base
    suffix = letter_suffix(offset)
    if following and following.startswith(base) and not following[len(base):].isdigit():
        tail = following[len(base):]
        if tail.isalpha():
            return base + suffix.lower() + tail
    return base + suffix


def locked_scene_insertion(labels, anchor):
    """Return the following scene's position and the next label in the series."""
    match = re.fullmatch(r"([0-9]{1,9})[A-Za-z]*", labels[anchor] or "")
    if match is None:
        raise ValueError("Choose a numeric scene label. Run :scenelock to assign labels.")
    base = match[1]
    series = re.compile(re.escape(base) + r"([A-Z]*)")
    position = anchor + 1
    while position < len(labels) and series.fullmatch((labels[position] or "").upper()):
        position += 1
    suffixes = [
        match[1] for label in labels
        if (match := series.fullmatch((label or "").upper()))
        and not re.search(r"[a-z][A-Z]", label)
    ]
    suffixes.append("")
    last = max(suffixes, key=lambda suffix: (len(suffix), suffix))
    ordinal = 0
    for char in last:
        ordinal = ordinal * 26 + ord(char) - ord("A") + 1
    return position, base + letter_suffix(ordinal + 1)


def scene_number_assignments(headings):
    """Return new labels by scene position without renumbering existing ones."""
    labels = [split_scene_number(text)[1] for text in headings]
    locked = [label.casefold() for label in labels if label is not None]
    used = set(locked)
    if len(used) != len(locked):
        raise ValueError("Duplicate scene labels. Use :sceneid to resolve them first.")
    if not used:
        return {index: str(index + 1) for index in range(len(headings))}
    first, last = (next(label for label in source if label is not None)
                   for source in (labels, reversed(labels)))
    number = re.match(r"[0-9]{1,9}", last)
    following = int(number[0]) + 1 if number else 1
    assignments = {}
    previous = None
    remaining = len(locked)
    upcoming = iter(label for label in labels if label is not None)
    next_issued = next(upcoming, None)
    for index, label in enumerate(labels):
        if label is not None:
            previous = label
            remaining -= 1
            next_issued = next(upcoming, None)
            continue
        suffix = 1
        if previous is None:
            candidate = letter_suffix(suffix) + first
            while candidate.casefold() in used:
                suffix += 1
                candidate = letter_suffix(suffix) + first
        elif remaining:
            match = re.fullmatch(r"([0-9]{1,9})[A-Za-z]*", previous)
            base = match[1] if match else previous
            if next_issued and re.fullmatch(re.escape(base) + r"[a-zA-Z]+", next_issued):
                prefix, tail = base, next_issued[len(base):]
                letter = str.lower
            else:
                prefix, tail = base, ""
                letter = str.upper
            candidate = prefix + letter(letter_suffix(suffix)) + tail
            while candidate.casefold() in used:
                suffix += 1
                candidate = prefix + letter(letter_suffix(suffix)) + tail
        else:
            while str(following) in used:
                following += 1
            candidate = str(following)
            following += 1
        used.add(candidate.casefold())
        assignments[index] = candidate
    return assignments


def displayed_scene_labels(headings):
    """Labels for a numbered draft, including provisional labels for unlocked scenes."""
    try:
        provisional = scene_number_assignments(headings)
    except ValueError:
        # Imported duplicate numbers are diagnosed when locking the draft.
        provisional = {}
    return [split_scene_number(text)[1] or provisional.get(i, str(i + 1))
            for i, text in enumerate(headings)]
