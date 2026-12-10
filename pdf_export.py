"""PDF export: row drawing, pagination simulation, sides/character-scoped
export settings, and the top-level export_pdf() entry point.

Reads pdf_geometry's PDF_* geometry/font constants via qualified
`pdf_geometry.NAME` access (see pdf_geometry.py's module docstring for
why a bare import would be unsafe here).
"""

import re
import shlex
import io
from difflib import SequenceMatcher
from pathlib import Path
from recovery import atomic_write_bytes

try:
    from reportlab.lib.units import inch
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas
except ImportError:
    pass

import pdf_geometry
from pdf_geometry import HAVE_REPORTLAB, _pdf_font_for_style, PDF_SEMIBOLD_OFFSET
import config
from text_format import WRAP_WIDTH, styled_wrap, _styled_wrap_uncached
from fountain import DIALOGUE_CHAIN_TYPES, OMITTED_SCENE, split_character_cue, split_scene_number
from production import (
    displayed_scene_labels, locked_page_label, overflow_page_number, row_lock_label, row_locks,
    validate_issued_script,
)

def _draw_styled_row(c, row, x, y, size, right_align=False):
    """Draw one styled_wrap() row (list of (substr, style) pieces),
    switching fonts per piece so bold/italic render as real Courier-Bold/
    Courier-Oblique instead of plain text. "semibold" pieces stay in the
    regular font but get struck twice with a sub-point horizontal offset --
    a standard faux-bold trick that thickens strokes just enough to read as
    heavier than plain text without the full weight of true Courier-Bold
    (used for CHARACTER cues, which are conventionally bolder than dialogue
    but shouldn't compete visually with scene headings/transitions, which
    stay true bold). Returns nothing; draws in place."""
    if right_align:
        total = sum(c.stringWidth(s, _pdf_font_for_style(st), size) for s, st in row)
        x = x - total
    cx = x
    for substr, style in row:
        font = _pdf_font_for_style(style)
        c.setFont(font, size)
        c.drawString(cx, y, substr)
        if style == "semibold":
            c.drawString(cx + PDF_SEMIBOLD_OFFSET, y, substr)
        width = c.stringWidth(substr, font, size)
        if style in ("underline", "bold-underline"):
            c.saveState()
            c.setLineWidth(0.45)
            c.line(cx, y - 1.5, cx + width, y - 1.5)
            c.restoreState()
        cx += width


def _draw_styled_row_centered(c, row, center_x, y, size):
    """Measure the styled pieces and center the complete row."""
    total = sum(c.stringWidth(s, _pdf_font_for_style(st), size) for s, st in row)
    _draw_styled_row(c, row, center_x - total / 2, y, size)


def _forced_style(rows, style):
    """Return a copy of styled_wrap() rows with every piece's style forced
    to `style`, discarding whatever inline **bold**/*italic* markup (or
    lack of it) the source text had. Used for the screenplay-convention
    elements that are *always* a fixed style regardless of what the writer
    typed -- scene headings and character cues are always bold, transitions
    are always bold, and parenthetical asides are always italic."""
    return [[(substr, style) for substr, _ in row] for row in rows]


def _piece_width(text, style):
    font = _pdf_font_for_style(style)
    size = pdf_geometry.PDF_FONT_SIZE
    if font in ("Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique"):
        return len(text) * size * 0.6
    return stringWidth(text, font, size)


def _fit_pdf_rows(rows, available):
    """Keep existing wraps when they fit, then wrap overflow by glyph width."""
    fitted = []
    for pieces in rows:
        allowance = available - (PDF_SEMIBOLD_OFFSET if any(style == "semibold" for _, style in pieces) else 0)
        if sum(_piece_width(text, style) for text, style in pieces) <= allowance + 1e-6:
            fitted.append(pieces)
            continue
        glyphs = [(char, style, _piece_width(char, style)) for text, style in pieces for char in text]
        start = 0
        while start < len(glyphs):
            end, gap, width = start, None, 0
            while end < len(glyphs):
                char, _, advance = glyphs[end]
                if char.isspace():
                    gap = end
                if width + advance > allowance + 1e-6:
                    break
                width += advance
                end += 1
            if end == start:
                raise ValueError("PDF column is too narrow for the configured font.")
            if end < len(glyphs) and gap is not None and gap > start:
                end = gap
            row = []
            for char, style, _ in glyphs[start:end]:
                if row and row[-1][1] == style:
                    row[-1] = (row[-1][0] + char, style)
                else:
                    row.append((char, style))
            fitted.append(row)
            start = end
            while start < len(glyphs) and glyphs[start][0].isspace():
                start += 1
    return fitted


def _pdf_element_is_glued(buffer, idx):
    """True if buffer[idx] should be kept glued to the line right after it
    -- no blank line between them -- when exporting to PDF. Pulled out as
    its own function (mirroring the "glued" rule to_fountain() already
    applies, see its docstring) so it's testable without needing reportlab
    installed, and so export_pdf() can't silently drift from it again."""
    t = buffer[idx]["type"]
    next_ln = buffer[idx + 1] if idx + 1 < len(buffer) else None
    return (
        t in DIALOGUE_CHAIN_TYPES
        and next_ln is not None
        and next_ln["type"] in ("parenthetical", "dialogue")
    )


def _dialogue_block_end(buffer, i):
    """Given i pointing at a CHARACTER line, return the index of the last
    line of its glued CHARACTER/PARENTHETICAL/DIALOGUE chain (walking the
    same "glued" rule _pdf_element_is_glued() applies one pair at a time)."""
    k = i
    while _pdf_element_is_glued(buffer, k):
        k += 1
    return k


def _dialogue_continues_on_next_line(buffer, index):
    if index + 1 == len(buffer):
        return False
    following = buffer[index + 1]
    return following["type"] == "dialogue" and bool(following["text"].strip())


def _next_content_index(buffer, i):
    """Index of the next buffer line after i with non-blank text, or None
    if there isn't one. Blank buffer lines (a spacer the writer typed, not
    a Fountain structural separator -- see from_fountain()) don't normally
    appear between two dialogue blocks, but this tolerates it if they do."""
    k = i + 1
    while k < len(buffer) and not buffer[k]["text"].strip():
        k += 1
    return k if k < len(buffer) else None


def tag_revision_marks(buffer, marked_indices):
    """Return a new list of shallow-copied line dicts (the originals are
    never mutated -- same pattern buffer_for_scenes() already uses for
    its own "_export_scene_no" tag) with "_revised" set True on every
    index in `marked_indices`. export_pdf() looks for that key to draw
    the per-line "*" mark; see revised_line_indices()/do_export_pdf() in
    editor.py, which computes `marked_indices` and calls this before a
    scoped export's own buffer_for_scenes() filtering (so the flag
    survives into a sides/character-scoped PDF too)."""
    out = []
    for i, ln in enumerate(buffer):
        if i in marked_indices:
            ln = dict(ln)
            ln["_revised"] = True
        out.append(ln)
    return out


def find_dual_pair(buffer, i):
    """If buffer[i] starts a Fountain dual-dialogue pair -- a CHARACTER
    line whose paired second cue (the next non-blank line after this
    block) carries the "dual" flag (see toggle_dual_dialogue()) -- return
    (block1_end, second_start, block2_end): block1_end is the last index
    of the first CHARACTER/PARENTHETICAL/DIALOGUE chain, second_start is
    the paired CHARACTER line's index, and block2_end is the last index of
    its own chain. Returns None if buffer[i] isn't a dual-pair opener."""
    if buffer[i]["type"] != "character" or buffer[i].get("dual"):
        return None
    block1_end = _dialogue_block_end(buffer, i)
    m = _next_content_index(buffer, block1_end)
    if m is None or buffer[m]["type"] != "character" or not buffer[m].get("dual"):
        return None
    block2_end = _dialogue_block_end(buffer, m)
    return block1_end, m, block2_end


def _dual_pair_opener_above(buffer, i):
    """Search upward from buffer[i] (exclusive) for the CHARACTER line
    whose dialogue chain ends directly before buffer[i] -- tolerating
    blank buffer lines and walking back through a PARENTHETICAL/DIALOGUE
    chain -- so it's a valid dual-dialogue pairing target for buffer[i].
    Returns that CHARACTER line's index, or None if buffer[i] has nothing
    to pair with above it (used by toggle_dual_dialogue() to check *before*
    setting the "dual" flag, so the flag is never set to something that
    would silently do nothing on export -- see find_dual_pair(), which
    does the same walk but forward and requires the flag already set)."""
    k = i - 1
    while k >= 0:
        t, txt = buffer[k]["type"], buffer[k]["text"]
        if not txt.strip():
            k -= 1
            continue
        if t == "character":
            break
        if t in ("dialogue", "parenthetical"):
            k -= 1
            continue
        return None  # hit something that isn't a dialogue chain -- no target
    else:
        return None
    if buffer[k].get("dual"):
        return None  # that cue is itself already the second half of a pair
    block1_end = _dialogue_block_end(buffer, k)
    if _next_content_index(buffer, block1_end) != i:
        return None
    return k


def _dual_column_rows(buffer, i, end):
    """Wrapped rows for one column of a dual-dialogue block (buffer[i..end],
    a CHARACTER line plus its PARENTHETICAL/DIALOGUE chain), at the
    narrower pdf_geometry.PDF_DUAL_WRAP_WIDTH -- each row tagged with the index of its source element so the caller can position
    and font each one correctly."""
    out = []
    for idx in range(i, end + 1):
        ln = buffer[idx]
        if ln["type"] == "character":
            rows = [[(ln["text"].upper(), "semibold" if pdf_geometry.PDF_CHARACTER_BOLD else None)]]
        elif ln["type"] == "parenthetical":
            body = ln["text"] if ln["text"].startswith("(") else f"({ln['text']})"
            rows = _forced_style(
                _styled_wrap_uncached({"type": "parenthetical", "text": body},
                                      pdf_geometry.PDF_DUAL_WRAP_WIDTH),
                "italic") if pdf_geometry.PDF_PAREN_ITALIC else _styled_wrap_uncached(
                {"type": "parenthetical", "text": body}, pdf_geometry.PDF_DUAL_WRAP_WIDTH)
        else:  # dialogue
            rows = styled_wrap(ln, pdf_geometry.PDF_DUAL_WRAP_WIDTH)
        out.extend((idx, row) for row in _fit_pdf_rows(rows, pdf_geometry.PDF_DUAL_COL_WIDTH))
    return out


pdf_geometry.PDF_ROWS_PER_PAGE = 55
# export_pdf() prints single-spaced 12pt Courier (12pt leading) inside a
# US Letter page with 1in top/bottom margins, i.e. 9in = 648pt of usable
# height. A row is drawn whenever the *current* y position hasn't yet
# dropped below the bottom margin, so a page holds floor(648/12) + 1 = 55
# rows before the 56th row rolls onto a fresh page. Kept as one named
# constant (rather than re-deriving it independently in two places) so
# paginate_buffer() below and export_pdf() can't quietly drift apart. Its
# *value* is recomputed by _recompute_pdf_geometry() once config is
# loaded -- 55 here is only the pre-config startup default.


def _body_rows(line, width=None):
    kind, text = line["type"], line["text"]
    geometry = pdf_geometry
    if kind == "character":
        return [[(text.upper(), "semibold" if geometry.PDF_CHARACTER_BOLD else None)]]
    if kind == "transition":
        return [[(text.upper(), "bold" if geometry.PDF_TRANSITION_BOLD else None)]]
    if kind == "parenthetical":
        body = text if text.startswith("(") else f"({text})"
        rows = _styled_wrap_uncached({"type": kind, "text": body}, width or WRAP_WIDTH[kind])
        return _forced_style(rows, "italic") if geometry.PDF_PAREN_ITALIC else rows
    rows = styled_wrap(line, width or WRAP_WIDTH.get(kind, 60))
    if kind == "heading" and geometry.PDF_HEADING_UNDERLINE:
        return _forced_style(rows, "bold-underline" if geometry.PDF_HEADING_BOLD else "underline")
    return _forced_style(rows, "bold") if kind == "heading" and geometry.PDF_HEADING_BOLD else rows


def _printable_body(buffer):
    visible = []
    positions = []
    omitted = False
    labels = iter(displayed_scene_labels([line["text"] for line in buffer if line["type"] == "heading"]))
    for line in buffer:
        kind = line["type"]
        if kind == "heading":
            text, label = split_scene_number(line["text"])
            fallback = next(labels)
            omitted = OMITTED_SCENE in line.get("annotations", ())
            line = dict(line, text="OMITTED" if omitted else text,
                        _export_scene_no=label or line.get("_export_scene_no", fallback))
        if omitted and kind != "heading" and locked_page_label(line) is None:
            # An omitted scene can still contain the start of an issued page.
            visible.extend({"type": "pagebreak", "text": f"=== [[Scriptee: locked page {number}]]"}
                           for _, number in row_locks(line))
            positions.append(len(visible) - 1)
            continue
        positions.append(len(visible))
        if kind != "note":
            visible.append(line)
    return visible, positions


def _script_layout(buffer, draw=None, *, openings=None, labels=None):
    """Place physical rows. A PDF consumer can draw each placement immediately."""
    geometry = pdf_geometry
    professional = geometry.PDF_PROFILE in ("submission", "production")
    limit = geometry.PDF_ROWS_PER_PAGE
    positions = [None] * len(buffer)
    page, row, last_page = 1, 0, 0
    base_label, base_page = None, 0
    character = ""
    scene = 0
    authored_page = 0
    remaining_locks = (label for line in buffer for label in (
        [locked_page_label(line)] if locked_page_label(line) else [label for _, label in row_locks(line)]
    ))
    next_lock = next(remaining_locks, None)

    def emit(pieces, x, *, align="left", index=None, label=None, revised=False, changed=False):
        nonlocal last_page
        if index is not None and positions[index] is None:
            positions[index] = (page, row)
        last_page = page
        page_label = str(page) if base_label is None else overflow_page_number(base_label, next_lock, page - base_page)
        if labels is not None:
            labels.setdefault(page, page_label)
        if draw is not None:
            printed = labels[page] if labels is not None else page_label
            draw(page, printed, row, pieces, x, align, label, revised, changed)

    def advance_if_full():
        nonlocal page, row
        if row >= limit:
            page += 1
            row = 0

    def start_locked_page(label, *, more=(), continued=()):
        nonlocal base_label, base_page, page, row, next_lock
        if last_page < base_page:
            emit([("OMITTED PAGE", None)], geometry.PDF_LEFT_EDGE, changed=True)
            row += 1
        carry = bool(row and (page == authored_page or page == last_page and not continued))
        if carry:
            if row < limit:
                for x, align, _ in more:
                    emit([("(MORE)", None)], x, align=align)
            page += 1
            row = 0
        base_label, base_page = label, page
        next_lock = next(remaining_locks, None)
        if labels is not None and draw is None:
            labels[page] = label
        if carry and continued:
            emit_continuations(continued)

    def record_opening(owner, offset):
        nonlocal authored_page
        authored_page = page
        if openings is not None:
            openings.setdefault(page, (owner, offset, row))

    def continuation_rows(x, align, cue, available):
        return (x, align, _fit_pdf_rows([continuation(cue)], available))

    def keep_with_next(needed):
        nonlocal row
        if needed <= limit and row + needed > limit:
            row = limit
            advance_if_full()

    def continuation(label):
        label = label.upper()
        if not re.search(r"\(CONT['’]D\)$", label):
            label += " (CONT'D)"
        return [(label, "semibold" if geometry.PDF_CHARACTER_BOLD else None)]

    def rows_for(line, available):
        width = min(WRAP_WIDTH.get(line["type"], 60), max(1, int((available + 1e-6) / _piece_width("M", None))))
        return _fit_pdf_rows(_body_rows(line, width if professional else None), available)

    def first_speech_rows(following):
        """Rows needed to keep leading parentheticals with audible dialogue."""
        needed = 1
        width = geometry.PDF_RIGHT_EDGE - geometry.PDF_PAREN_LEFT
        while following < len(buffer) and buffer[following]["type"] == "parenthetical":
            needed += len(rows_for(buffer[following], width))
            following += 1
        if following < len(buffer) and buffer[following]["type"] == "dialogue" and buffer[following]["text"].strip():
            if professional:
                dialogue_width = geometry.PDF_DIALOGUE_RIGHT - geometry.PDF_DIALOGUE_LEFT
                dialogue_rows = len(rows_for(buffer[following], dialogue_width))
                if dialogue_rows > 1 or _dialogue_continues_on_next_line(buffer, following):
                    needed += 1
            return needed
        return 0

    def action_opening_rows(wrapped):
        return min(len(wrapped), 3 if len(wrapped) == 3 else 2)

    def emit_continuations(columns):
        nonlocal row
        for offset in range(max(len(rows) for _, _, rows in columns)):
            advance_if_full()
            for x, align, rows in columns:
                if offset < len(rows):
                    emit(rows[offset], x, align=align)
            row += 1

    index = 0
    while index < len(buffer):
        line = buffer[index]
        kind, text = line["type"], line["text"]
        advance_if_full()
        locks = dict(row_locks(line))
        if kind == "pagebreak":
            label = locked_page_label(line)
            if label is not None:
                start_locked_page(label)
            elif row:
                page += 1
                row = 0
            positions[index] = (page, row)
            character = ""
        elif not text.strip():
            positions[index] = (page, row)
        elif (pair := find_dual_pair(buffer, index)) is not None:
            first_end, second_start, second_end = pair
            columns = (
                (geometry.PDF_DUAL_COL1_X, index, _dual_column_rows(buffer, index, first_end)),
                (geometry.PDF_DUAL_COL2_X, second_start, _dual_column_rows(buffer, second_start, second_end)),
            )
            keep_with_next(min(2, max(len(column[2]) for column in columns)))
            for offset in range(max(len(column[2]) for column in columns)):
                advance_if_full()
                if offset in locks:
                    active = [
                        continuation_rows(x + geometry.PDF_DUAL_COL_WIDTH / 2, "center",
                                          buffer[cue]["text"], geometry.PDF_DUAL_COL_WIDTH)
                        for x, cue, parts in columns
                        if 0 < offset < len(parts) and buffer[parts[offset - 1][0]]["type"] in DIALOGUE_CHAIN_TYPES
                    ]
                    start_locked_page(locks.pop(offset), more=active, continued=active)
                record_opening(index, offset)
                revised_at_row = False
                for x, _, rows in columns:
                    if offset >= len(rows):
                        continue
                    owner, pieces = rows[offset]
                    cue = buffer[owner]["type"] == "character"
                    revised = positions[owner] is None and buffer[owner].get("_revised", False)
                    emit(pieces, x + geometry.PDF_DUAL_COL_WIDTH / 2 if cue else x,
                         align="center" if cue else "left", index=owner,
                         revised=revised and not revised_at_row,
                         changed=buffer[owner].get("_revised", False))
                    revised_at_row |= revised
                row += 1
                continuing = [
                    (x, cue) for x, cue, rows in columns
                    if offset + 1 < len(rows) and buffer[rows[offset][0]]["type"] == "dialogue"
                ]
                if continuing and row >= limit - int(professional):
                    for x, _ in continuing:
                        emit([("(MORE)", None)], x + geometry.PDF_DUAL_COL_WIDTH / 2 if professional else x,
                             align="center" if professional else "left")
                    row = limit
                    advance_if_full()
                    emit_continuations([
                        continuation_rows(x + geometry.PDF_DUAL_COL_WIDTH / 2, "center",
                                          buffer[cue]["text"], geometry.PDF_DUAL_COL_WIDTH)
                        for x, cue in continuing
                    ])
            for label in locks.values():
                start_locked_page(label)
            for missing in range(index, second_end + 1):
                if positions[missing] is None:
                    positions[missing] = positions[index]
            index = second_end + 1
            character = ""
            row += 1
            continue
        else:
            if kind == "character":
                character = text
            elif kind not in DIALOGUE_CHAIN_TYPES:
                character = ""
            if kind == "heading":
                scene += 1
            x = {
                "character": geometry.PDF_CHARACTER_LEFT,
                "dialogue": geometry.PDF_DIALOGUE_LEFT,
                "parenthetical": geometry.PDF_PAREN_LEFT,
                "transition": geometry.PDF_RIGHT_EDGE,
            }.get(kind, geometry.PDF_LEFT_EDGE)
            align = "right" if kind == "transition" else "left"
            if professional and kind == "transition" and text.strip().upper().rstrip(":") == "FADE IN":
                x, align = geometry.PDF_LEFT_EDGE, "left"
            if kind == "action" and line.get("centered"):
                x = (geometry.PDF_LEFT_EDGE + geometry.PDF_RIGHT_EDGE) / 2
                align = "center"
            available = geometry.PDF_RIGHT_EDGE - (
                geometry.PDF_LEFT_EDGE if align in ("right", "center") else x
            )
            if kind == "dialogue":
                available = geometry.PDF_DIALOGUE_RIGHT - x
            rows = rows_for(line, available)
            if kind == "heading":
                following = index + 1
                while (following < len(buffer) and buffer[following]["type"] != "pagebreak"
                       and not buffer[following]["text"].strip()):
                    following += 1
                if following < len(buffer) and buffer[following]["type"] not in ("heading", "pagebreak"):
                    following_line = buffer[following]
                    needed = 1
                    if professional and following_line["type"] in ("action", "shot"):
                        needed = action_opening_rows(rows_for(following_line, geometry.PDF_RIGHT_EDGE - geometry.PDF_LEFT_EDGE))
                    elif professional and following_line["type"] == "character":
                        cue_width = geometry.PDF_RIGHT_EDGE - geometry.PDF_CHARACTER_LEFT
                        needed = len(rows_for(following_line, cue_width)) + first_speech_rows(following + 1)
                    keep_with_next(len(rows) + 1 + needed)
            elif kind == "character":
                needed = first_speech_rows(index + 1)
                if needed:
                    keep_with_next(len(rows) + needed)
            elif professional and kind in ("action", "shot"):
                keep_with_next(action_opening_rows(rows))
            spoken = kind == "dialogue" and bool(character)
            next_dialogue = (first_speech_rows(index + 1) if professional else
                             _dialogue_continues_on_next_line(buffer, index)) if spoken else 0
            for offset, pieces in enumerate(rows):
                if professional and kind in ("action", "shot") and len(rows) - offset == 2:
                    keep_with_next(2)
                advance_if_full()
                if offset in locks:
                    resumed = spoken or kind == "parenthetical" and bool(character)
                    speech_start = continuation_rows(geometry.PDF_CHARACTER_LEFT, "left", character,
                                                     geometry.PDF_RIGHT_EDGE - geometry.PDF_CHARACTER_LEFT)
                    start_locked_page(locks.pop(offset), more=[speech_start] if resumed else (),
                                      continued=[speech_start] if resumed else ())
                record_opening(index, offset)
                first = offset == 0
                label = line.get("_export_scene_no", scene) if first and kind == "heading" else None
                emit(pieces, x, align=align, index=index, label=label,
                     revised=first and line.get("_revised", False), changed=line.get("_revised", False))
                row += 1
                remaining = len(rows) - offset - 1
                needs = (min(remaining, 2) or next_dialogue) if professional else bool(remaining or next_dialogue)
                split_here = row >= limit if not professional else row + needs > limit - 1
                if spoken and needs and split_here:
                    emit([("(MORE)", None)], geometry.PDF_CHARACTER_LEFT if professional else geometry.PDF_DIALOGUE_LEFT)
                    row = limit
                    advance_if_full()
                    continuation_width = geometry.PDF_RIGHT_EDGE - geometry.PDF_CHARACTER_LEFT
                    emit_continuations([
                        continuation_rows(geometry.PDF_CHARACTER_LEFT, "left", character, continuation_width)
                    ])
            for label in locks.values():
                start_locked_page(label)
            if not _pdf_element_is_glued(buffer, index):
                row += 1
        index += 1
    if last_page < base_page:
        emit([("OMITTED PAGE", None)], geometry.PDF_LEFT_EDGE, changed=True)
    last_page = max(last_page, 1)
    for index, position in enumerate(positions):
        if position[0] > last_page:
            positions[index] = (last_page, limit - 1)
    return positions, last_page


def paginate_buffer(buffer):
    """Return element starts and script page count from the PDF row layout."""
    visible, source_indices = _printable_body(buffer)
    positions, total = _script_layout(visible)
    if not positions:
        return [(1, 0)] * len(source_indices), total
    return [positions[min(index, len(positions) - 1)] for index in source_indices], total


def page_lock_openings(buffer):
    """Locate the authored rows at the beginning of every physical script page."""
    visible, source_indices = _printable_body(buffer)
    sources = {}
    for source, index in enumerate(source_indices):
        if buffer[source]["type"] != "note":
            sources.setdefault(index, source)
    openings = {}
    labels = {}
    _script_layout(visible, openings=openings, labels=labels)
    if not openings:
        raise ValueError("Cannot lock a script without printable content.")
    return [(labels[page], sources[index], offset, row) for page, (index, offset, row) in openings.items()]


def page_navigation(buffer):
    """Map each printed page to the first editable element or its empty anchor."""
    visible, source_indices = _printable_body(buffer)
    openings, labels = {}, {}
    positions, _ = _script_layout(visible, openings=openings, labels=labels)
    targets = {}
    for index, (page, _row) in enumerate(positions):
        targets.setdefault(page, index)
    for page, (index, _offset, _row) in openings.items():
        targets[page] = index
    sources = {}
    for source, index in enumerate(source_indices):
        if buffer[source]["type"] != "note":
            sources.setdefault(index, source)
    attached = {label: index for index, line in enumerate(buffer)
                for _, label in row_locks(line)}
    return {label: sources.get(targets.get(page), attached.get(label)) for page, label in labels.items()}


def _printed_pages(buffer, labels):
    rows = {}

    def record(page, _page_label, row, pieces, x, align, label, _revised, _changed):
        rows.setdefault(page, []).append((row, tuple(pieces), x, align, label))

    _script_layout(buffer, record, labels=labels)
    return rows


def _page_labels(buffer):
    labels = {}
    _script_layout(buffer, labels=labels)
    return labels


def _revised_page_rows(current, previous):
    """Mark the first printed row of each insertion, replacement or deletion."""
    changes = SequenceMatcher(a=[row[1:] for row in previous],
                              b=[row[1:] for row in current], autojunk=False)
    marks = {current[min(start, len(current) - 1)][0]
             for kind, _, _, start, _ in changes.get_opcodes() if kind != "equal"}
    return marks or {current[0][0]}


def scene_bounds(buffer):
    """List of (start_idx, end_idx_exclusive) for every scene in `buffer`,
    in scene order (1-based externally, matching :scenes/scene_number_at).
    A scene is a HEADING line plus everything up to (not including) the
    next HEADING. Anything before the first heading has no scene number
    and is never included by scene/character PDF filtering below."""
    heads = [i for i, ln in enumerate(buffer) if ln["type"] == "heading"]
    bounds = []
    for n, start in enumerate(heads):
        end = heads[n + 1] if n + 1 < len(heads) else len(buffer)
        bounds.append((start, end))
    return bounds


def sides_export_settings(cfg):
    """Resolve cfg["sides"] against the defaults, tolerating a partial or
    missing section (old configs on disk, or a bare {}/None passed from a
    test) exactly like character_export_settings() does. Returns a plain
    dict with every [sides] key present."""
    default = config.DEFAULT_CONFIG["sides"]
    sides = (cfg or {}).get("sides", {}) if cfg is not None else {}
    resolved = dict(default)
    resolved.update(sides or {})
    return resolved


def default_sides_title(sides_cfg, *, start=None, end=None, name=None):
    """Auto-generated Title for a scoped ":pdf" export, used when the
    title prompt is left blank (or skipped via sides.prompt_title =
    false). Pass either `name` (a ":pdf char NAME" export) or `start`/
    `end` (a scene-range export) -- never both.
    """
    if name is not None:
        return sides_cfg["character_title_format"].format(name=name)
    if start == end:
        return sides_cfg["title_format_single"].format(start=start, end=end)
    return sides_cfg["title_format"].format(start=start, end=end)


def sides_excerpt_subtitle(script_title, sides_cfg):
    """The small "(an excerpt from ...)" line drawn under a scoped
    export's title, or None if sides.excerpt_note is off or the script
    itself has no title to excerpt from -- e.g. an imported .fountain
    file that never had a title page, where self.metadata is {} and
    there's nothing to name (see do_export_pdf())."""
    if not sides_cfg.get("excerpt_note", True):
        return None
    script_title = (script_title or "").strip()
    if not script_title:
        return None
    return sides_cfg["excerpt_format"].format(title=script_title)


def character_export_settings(cfg):
    """Resolve cfg["character_export"] against the defaults, tolerating a
    partial or missing section (old configs on disk, or a bare {} passed
    from a test) exactly like the rest of apply_runtime_config() does.
    Returns (search_in: set[str], aliases: dict[str, list[str]]).
    """
    ce_default = config.DEFAULT_CONFIG["character_export"]
    ce = (cfg or {}).get("character_export", ce_default) if cfg is not None else ce_default
    search_in = set(ce.get("search_in", ce_default["search_in"]))
    aliases = ce.get("aliases", ce_default["aliases"]) or {}
    return search_in, aliases


def names_for_character(name, aliases):
    """The uppercased set of names to search for when resolving `name`
    against `character_export.aliases`: `name` itself, plus every other
    name in whichever alias group it belongs to. Lookup works from either
    side -- `:pdf char Danny` (the canonical CHARACTER-cue name, an alias
    key) and `:pdf char Dan` (one of its configured nicknames, an alias
    value) both resolve to the same {DANNY, DAN} group, so it doesn't
    matter which name you actually type at the prompt.
    """
    name_u = name.strip().upper()
    names = {name_u} if name_u else set()
    for key, alist in (aliases or {}).items():
        key_u = key.strip().upper()
        group = {key_u} | {a.strip().upper() for a in (alist or []) if a.strip()}
        if name_u in group:
            names.update(group)
    return names


def scenes_matching_character(buffer, name, cfg=None):
    """1-based scene numbers (see scene_bounds()) where `name` (or one of
    its configured aliases, see names_for_character()) speaks -- a
    CHARACTER cue whose base name (extension like "(V.O.)" stripped, see
    split_character_cue()) matches -- or is mentioned in one of the line
    types listed in cfg["character_export"]["search_in"] (ACTION and
    DIALOGUE by default). Matching is case-insensitive and whole-word
    only (a search for "AL" doesn't match "ALWAYS" or hit inside "ALEX"),
    so a short or common name doesn't pull in unrelated scenes.

    Searching DIALOGUE (on by default) is what gives a scoped export full
    context even when the requested character never appears in a scene
    themselves: if some *other* character's line mentions them by name
    (or by an alias, lowercase, mixed case, mid-sentence -- anything that
    still matches as a whole word), that scene is included too. Prose
    line types beyond CHARACTER cues are searched because a character can
    also appear in a scene with no dialogue of their own at all, and
    :rename deliberately does NOT touch prose (see its docstring /
    Limitations in REFERENCE.md), so this has to do its own scan rather
    than reusing that matcher.

    cfg=None uses the built-in defaults (search ACTION + DIALOGUE, no
    aliases) -- callers with a loaded config should pass it so
    user-configured search_in/aliases are honored.
    """
    search_in, aliases = character_export_settings(cfg)
    names = names_for_character(name, aliases)
    if not names:
        return set()
    word_res = [re.compile(r'\b' + re.escape(n) + r'\b') for n in names]
    bounds = scene_bounds(buffer)
    matches = set()
    for scene_no, (start, end) in enumerate(bounds, start=1):
        if OMITTED_SCENE in buffer[start].get("annotations", ()):
            continue
        for i in range(start, end):
            ln = buffer[i]
            t = ln["type"]
            if t == "character":
                base, _ext = split_character_cue(ln["text"])
                if base.strip().upper() in names:
                    matches.add(scene_no)
                    break
            elif t in search_in:
                text_u = ln["text"].upper()
                if any(wr.search(text_u) for wr in word_res):
                    matches.add(scene_no)
                    break
    return matches


def buffer_for_scenes(buffer, scene_numbers):
    """A new buffer (line dicts shallow-copied, never the originals --
    export_pdf must not see mutations bleed back into the live document)
    containing only the given 1-based scene numbers, in scene order
    regardless of the order `scene_numbers` was given in. Each kept
    HEADING line carries its *original* scene number under
    "_export_scene_no" so export_pdf() can stamp that instead of a
    position-in-the-subset count -- a sides PDF for scenes 4, 9, and 12
    should still say "4", "9", "12" in the margin, not "1", "2", "3",
    since that's the number continuity/AD sheets and the rest of the cast
    already reference.
    """
    bounds = scene_bounds(buffer)
    labels = displayed_scene_labels([buffer[start]["text"] for start, _ in bounds])
    out = []
    for scene_no in sorted(n for n in scene_numbers if 1 <= n <= len(bounds)):
        start, end = bounds[scene_no - 1]
        for i in range(start, end):
            ln = dict(buffer[i])
            if locked_page_label(ln) is not None:
                continue
            if row_locks(ln):
                ln["annotations"] = [note for note in ln["annotations"] if not row_lock_label(note)]
            ln.pop("_wrap_cache", None)
            if ln["type"] == "heading":
                label = labels[scene_no - 1]
                ln["_export_scene_no"] = scene_no if label == str(scene_no) else label
            out.append(ln)
    return out


def parse_pdf_scope(arg):
    """Parse the optional scope prefix off a ':pdf' argument.

    Returns (scene_numbers, path_arg):
    - scene_numbers: a set of 1-based scene numbers to restrict the
      export to, or None for "no scene/character filter, export
      everything" (the plain ':pdf' / ':pdf PATH' case).
    - path_arg: whatever's left over to hand to the existing path
      resolution in do_export_pdf() -- None if nothing followed the
      scope.

    Recognized scopes (case-insensitive keywords, everything else is
    passed straight through as a path exactly like before so old
    ':pdf ~/Desktop/draft.pdf' usage is untouched):

        :pdf 5                    -> just scene 5
        :pdf 1-10                 -> scenes 1 through 10
        :pdf 1-10 ~/sides.pdf     -> scenes 1-10, to that path
        :pdf char VIKRANTH        -> every scene VIKRANTH is in
        :pdf char "OLD MAN" out.pdf
        :pdf character VIKRANTH   -> "character" also accepted

    `scene_numbers` is a set of scene numbers, not yet resolved against
    the actual document (a name/range that matches nothing is reported
    by the caller, not here -- this function only parses the grammar).
    """
    if not arg or not arg.strip():
        return None, None
    try:
        tokens = shlex.split(arg)
    except ValueError:
        tokens = arg.split()
    if not tokens:
        return None, None

    head = tokens[0].lower()
    if head == "changed":
        if len(tokens) > 2:
            return "changed:usage", None
        return "changed", tokens[1] if len(tokens) == 2 else None
    if head in ("char", "character"):
        if len(tokens) < 2:
            return "char:usage", None
        name = tokens[1]
        path = tokens[2] if len(tokens) > 2 else None
        return ("char", name), path

    range_m = re.fullmatch(r'(\d+)-(\d+)', tokens[0])
    single_m = re.fullmatch(r'\d+', tokens[0])
    if range_m:
        if any(len(bound) > 9 for bound in range_m.groups()):
            return "range:usage", None
        lo, hi = int(range_m.group(1)), int(range_m.group(2))
        if lo > hi:
            lo, hi = hi, lo
        path = tokens[1] if len(tokens) > 1 else None
        requested = range(lo, hi + 1)
        return set(requested) if len(requested) <= 10000 else requested, path
    if single_m:
        if len(tokens[0]) > 9:
            return "range:usage", None
        path = tokens[1] if len(tokens) > 1 else None
        return {int(tokens[0])}, path

    # Doesn't match any scope keyword/pattern -- the whole arg is a path,
    # exactly like every ':pdf' call before scoping existed.
    return None, arg


def _draw_professional_cover(c, fields, subtitle, revision_note):
    geometry = pdf_geometry
    size, step = geometry.PDF_FONT_SIZE, geometry.PDF_LEADING
    width = geometry.PDF_RIGHT_EDGE - geometry.PDF_LEFT_EDGE
    contact = [value for key, value in fields.items() if key.casefold().startswith("contact") and value]

    def rows(text, style=None):
        return _fit_pdf_rows([[(line, style)] for line in text.splitlines()], width)

    centered = rows((fields.get("Title") or "Untitled").upper())
    if subtitle:
        centered += [[]] + rows(subtitle, "italic")
    author = fields.get("Author") or fields.get("Authors")
    if author:
        centered += [[]] + rows(fields.get("Credit") or "Written by") + [[]] + rows(author)
    if fields.get("Source"):
        centered += [[]] + rows(fields["Source"])
    footer = [row for value in contact for row in rows(value)]
    if revision_note:
        footer += rows(revision_note)
    footer_top = geometry.PDF_BOTTOM_Y + step * max(1, len(footer) - 1)
    y = max(geometry.PDF_PAGE_H * 0.56, footer_top + step * (len(centered) + 2))
    if y > geometry.PDF_TOP_Y:
        raise ValueError("Title-page text does not fit the printable area.")
    for pieces in centered:
        _draw_styled_row_centered(c, pieces, geometry.PDF_PAGE_W / 2, y, size)
        y -= step
    for pieces in footer:
        _draw_styled_row(c, pieces, geometry.PDF_LEFT_EDGE, footer_top, size)
        footer_top -= step


def export_pdf(path, metadata, buffer, scene_numbers=True, cover_page=True,
               subtitle=None, revision_note=None, changed_pages_only=False, revision_baseline=None):
    """Render `buffer` to an industry-formatted PDF at `path`.

    scene_numbers: stamp each scene heading's number (matching the
    editor's own left-gutter numbering, see scene_number_at()) in the
    left and right margins, mirroring how a production script marks scene
    numbers. On by default since the editor already computes and shows
    these numbers live -- carrying them into the PDF is what production
    ("locked") scripts actually look like, not just an aesthetic add-on.
    Pass False for a clean draft PDF with no margin numbers.

    cover_page: master on/off for the title page, independent of whether
    `metadata` has anything in it. Off means never draw one, full stop --
    for the "I never want a cover page, ever" case (general.cover_page in
    config), as distinct from prompt_missing_titlepage's "ask once if
    there's nothing to put on one" case, which is about the prompt, not
    the page itself.

    subtitle: an optional small-font line drawn just under the title --
    used by do_export_pdf()'s scoped (sides/character) exports for the
    "(an excerpt from ...)" note (see sides_excerpt_subtitle()). None
    (the default) draws nothing extra and leaves the title page laid out
    exactly as it always has been.

    revision_note: an optional small-font line (e.g. "BLUE REVISION --
    2026-08-20") stamped in the bottom-right corner of every script page
    -- the standard industry marker for which color-set draft a printed
    page belongs to, alongside the per-line "*" marks drawn next to any
    buffer line tagged "_revised" (see revised_line_indices()/
    lock_revision() in editor.py). None (the default, and every export
    before revision tracking existed) draws nothing extra.
    """
    if not HAVE_REPORTLAB:
        raise RuntimeError("reportlab is not installed (pip install reportlab)")

    path = Path(path)
    if path.suffix.lower() != ".pdf" or path.resolve().suffix.lower() != ".pdf":
        raise ValueError("PDF destination must end in .pdf")
    validate_issued_script(buffer)
    buffer, _ = _printable_body(buffer)
    profile = pdf_geometry.PDF_PROFILE
    if profile == "production":
        scene_numbers = True
    elif profile == "submission":
        scene_numbers = False
        revision_note = None
    anchored = any(locked_page_label(line) or row_locks(line) for line in buffer)
    labels = _page_labels(buffer) if anchored else None
    changed_pages = set()
    compared = anchored and revision_baseline is not None
    revision_rows = {}
    if compared:
        baseline, _ = _printable_body(revision_baseline)
        previous_labels = _page_labels(baseline)
        previous = {previous_labels[page]: rows
                    for page, rows in _printed_pages(baseline, previous_labels).items()}
        for page, rows in _printed_pages(buffer, labels).items():
            earlier = previous.get(labels[page], [])
            if earlier != rows:
                changed_pages.add(page)
                revision_rows[page] = _revised_page_rows(rows, earlier)
    elif changed_pages_only:
        def collect(page, _page_label, _row, _pieces, _x, _align, _label, _revised, changed):
            if changed:
                changed_pages.add(page)

        _script_layout(buffer, collect)
    if changed_pages_only:
        if not changed_pages:
            raise ValueError("No changed PDF pages to export.")
        cover_page = False
    output = io.BytesIO()
    c = canvas.Canvas(output, pagesize=(pdf_geometry.PDF_PAGE_W, pdf_geometry.PDF_PAGE_H),
                      initialFontName=pdf_geometry.PDF_FONT if profile != "custom" else None)
    page_w, page_h = pdf_geometry.PDF_PAGE_W, pdf_geometry.PDF_PAGE_H
    # Standard screenplay format is single-spaced Courier 12 -- 12pt leading
    # (6 lines/inch), not 14.4. The old 14.4 leading plus the tiny 0.3x gap
    # between elements (below) is what made this look cramped/uneven next
    # to properly-formatted PDFs: within a block lines sat too far apart
    # relative to the *between-block* gap, so nothing looked proportional.
    # All geometry below comes from PDF_* globals -- set once by
    # _recompute_pdf_geometry() from cfg["format"]["pdf"] -- rather than
    # being hardcoded here, so config.toml controls both this and the
    # in-editor wrap widths without the two being able to silently drift
    # apart (paginate_buffer() reads the same globals).
    size, leading = pdf_geometry.PDF_FONT_SIZE, pdf_geometry.PDF_LEADING
    left_edge = pdf_geometry.PDF_LEFT_EDGE          # heading/action/shot
    right_edge = pdf_geometry.PDF_RIGHT_EDGE
    top_y = pdf_geometry.PDF_TOP_Y
    bottom_y = pdf_geometry.PDF_BOTTOM_Y

    # Title page
    if cover_page and metadata and profile in ("submission", "production"):
        _draw_professional_cover(c, metadata, subtitle, revision_note)
        c.showPage()
    elif cover_page and metadata:
        c.setFont(pdf_geometry.PDF_FONT, size)
        title = metadata.get("Title", "Untitled")
        title_y = page_h * 0.55
        c.setFont(pdf_geometry.PDF_FONT, 16)
        c.drawCentredString(page_w / 2, title_y, title.upper())
        if subtitle:
            # Small italic note under the title (e.g. "(an excerpt from
            # ...)" on a sides/character export) -- kept in its own font
            # size well below the 16pt title so it reads as a caption,
            # not a second title.
            c.setFont(_pdf_font_for_style("italic"), 9)
            c.drawCentredString(page_w / 2, title_y - 20, subtitle)
            y = title_y - 20 - 24
        else:
            y = title_y - 40
        c.setFont(pdf_geometry.PDF_FONT, size)
        author = metadata.get("Author", "")
        if author:
            c.drawCentredString(page_w / 2, y, f"by {author}")
            y -= 20
        for key in ("Genre", "Year"):
            if metadata.get(key):
                c.drawCentredString(page_w / 2, y, f"{key}: {metadata[key]}")
                y -= 16
        contact_lines = [v for k, v in metadata.items() if k.startswith("Contact") and v]
        cy = bottom_y + 20 * len(contact_lines)
        for line in contact_lines:
            c.drawString(left_edge, cy, line)
            cy -= 16
        c.showPage()

    script_page = None
    printed_labels = set()

    def stamp_revision_note():
        if revision_note:
            c.setFont(pdf_geometry.PDF_FONT, 8)
            c.drawRightString(right_edge, max(8, bottom_y - 0.3 * inch), revision_note)

    def draw(page, page_label, row, pieces, x, align, label, revised, _changed):
        nonlocal script_page
        if changed_pages_only and page not in changed_pages:
            return
        if page != script_page:
            if page_label in printed_labels:
                raise ValueError(f"Duplicate PDF page label {page_label}. Check locked page anchors.")
            printed_labels.add(page_label)
            if script_page is not None:
                c.showPage()
            script_page = page
            if page != 1 or page_label != "1" or changed_pages_only:
                c.setFont(pdf_geometry.PDF_FONT, size)
                number_margin = 0.75 if profile == "custom" else 0.5
                c.drawRightString(right_edge, max(page_h - number_margin * inch, top_y + size), f"{page_label}.")
            stamp_revision_note()
        y = top_y - row * leading
        if scene_numbers and label is not None:
            number_font = pdf_geometry.PDF_FONT_BOLD if pdf_geometry.PDF_SCENE_NUMBER_BOLD else pdf_geometry.PDF_FONT
            number = str(label)
            number_width = stringWidth(number, number_font, size)
            if profile == "custom" or number_width <= 0.4 * inch:
                c.setFont(number_font, size)
                c.drawString(left_edge - 0.5 * inch, y, number)
            else:
                right = left_edge - 0.1 * inch
                c.setFont(number_font, min(size, size * max(1, right - 6) / number_width))
                c.drawRightString(right, y, number)
        if align == "center":
            _draw_styled_row_centered(c, pieces, x, y, size)
        else:
            _draw_styled_row(c, pieces, x, y, size, right_align=align == "right")
        marks = revision_rows.get(page)
        if compared:
            revised = marks is not None and row in marks
            if revised:
                marks.remove(row)
        if revised and profile != "submission":
            c.setFont(pdf_geometry.PDF_FONT, size)
            c.drawString(right_edge + 6, y, "*")

    _script_layout(buffer, draw, labels=labels)
    if script_page is None:
        stamp_revision_note()
    c.showPage()
    c.save()
    atomic_write_bytes(path, output.getvalue())


