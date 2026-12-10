"""Fountain format save/load (to_fountain/from_fountain), plus the small
split_character_cue() helper used across stats/pdf_export/editor to strip
a CHARACTER cue's (V.O.)/(CONT'D)-style extension.

TRANSITION_KEYWORDS is mutated in place by config.apply_runtime_config()
(via slice assignment), never reassigned, so plain imports elsewhere stay
correct.
"""

import re

from text_format import SCENE_RE
from source_document import SourceDocument

# --------------------------------------------------------------------------
# Fountain save / load
# --------------------------------------------------------------------------

DIALOGUE_CHAIN_TYPES = {"character", "parenthetical", "dialogue"}

# Recognized un-forced transitions (no leading ">"), e.g. "CUT TO:" -- shared
# between from_fountain()'s import heuristics and the editor's Tab-complete
# builtin list so both agree on the same vocabulary.
TRANSITION_KEYWORDS = ["CUT TO:", "FADE OUT.", "FADE IN:", "DISSOLVE TO:",
                        "SMASH CUT TO:"]

# "MONTAGE" and "SERIES OF SHOTS" are the two slug-style labels screenwriters
# routinely write on their own line, in caps, exactly like a scene heading --
# even though they don't start with INT./EXT. and so never match SCENE_RE.
# Recognized here (own line, optional trailing colon, nothing else on the
# line) so they count as scenes in the gutter, :scenes, :stats, and the PDF
# export, same as everywhere else that already treats them as a heading.
MONTAGE_RE = re.compile(r'^(MONTAGE|SERIES OF SHOTS)\s*:?\s*$')


def _needs_action_force(s):
    """True if writing `s` as a plain ACTION line would make from_fountain()
    misclassify it as something else (heading/character/transition) the
    next time this file is opened -- i.e. whether to_fountain() needs to
    prefix it with a forcing "!" to keep it ACTION on round-trip.

    Mirrors from_fountain()'s own non-blank-line classification rules
    (everything except the dialogue-chain-continuation check, which depends
    on the *previous* line rather than this line's own text and so can't be
    decided here)."""
    if not s:
        return False
    if s.startswith((">", "!", "@", "#", "=", "[[", "/*")) or re.match(r"^[A-Za-z ()]+:", s):
        return True
    if SCENE_RE.match(s):
        return True
    if s.startswith(".") and not s.startswith(".."):
        return True
    if MONTAGE_RE.match(s):
        return True
    if s.startswith("(") and s.endswith(")"):
        return True
    is_shout = s.isupper() and not s.endswith((".", "!", "?"))
    if s in TRANSITION_KEYWORDS or (is_shout and s.endswith("TO:")):
        return True
    if is_shout and len(s) < 40:
        return True
    return False


def _needs_character_force(name):
    """True if writing `name` as a plain (upper-cased) CHARACTER cue would
    make from_fountain() fail to classify it as CHARACTER on the next
    import -- i.e. whether to_fountain() needs the Fountain-spec "@"
    forcing prefix to round-trip it correctly.

    Mirrors from_fountain()'s own CHARACTER heuristic (the "blank line
    before, all-caps, no ending punctuation, under 40 chars" check) on the
    *upper-cased* text, since that's what actually gets written -- casing
    itself is never the problem here, only length and trailing
    punctuation are.
    """
    if not name:
        return False
    up = name.upper()
    is_shout = up.isupper() and not up.endswith((".", "!", "?"))
    reserved = (SCENE_RE.match(up) or MONTAGE_RE.match(up)
                or up.startswith(("@", "!", ".", ">", "#", "=", "("))
                or up in TRANSITION_KEYWORDS or up.endswith(("TO:", "^")))
    return bool(reserved) or not (is_shout and len(up) < 40)


def _looks_like_title_key(line):
    """True if `line` (already confirmed to match the "Letters: value"
    shape) should actually be treated as a title-page key -- as opposed
    to body content that merely happens to have that shape.

    The classic false positive: a screenplay's very first line, with no
    title page at all, is a plain (unforced) TRANSITION like "FADE IN:"
    or "CUT TO:" -- extremely common as literally the opening line of a
    script. That matches "[Letters/spaces]: ..." exactly as well as a
    real "Title: ..." line does, so without this check it was silently
    swallowed into metadata by the title-page loop below -- and since
    nothing ever displays an unrecognized metadata key, it vanished from
    the script entirely rather than showing up misclassified as
    something visible. Reuses the same TRANSITION_KEYWORDS/SCENE_RE/
    MONTAGE_RE vocabulary the body heuristics below already recognize, so
    a genuine title-page key (Title, Author, Draft date, a user's own
    custom cfg["prompts"]["fields"] name, ...) can never collide with
    something that would otherwise parse as a heading or transition.
    """
    up = line.strip().upper()
    is_shout = up.isupper() and not up.endswith((".", "!", "?"))
    if up in TRANSITION_KEYWORDS or (is_shout and up.endswith("TO:")):
        return False
    if SCENE_RE.match(up) or MONTAGE_RE.match(up):
        return False
    return True


def _canonical_fountain(metadata, buffer, *, include_title=True):
    out = []
    preserve_case = isinstance(metadata, SourceMetadata)
    if include_title:
        for key, val in metadata.items():
            if val:
                parts = val.split("\n")
                out.append(f"{key}: {parts[0]}")
                out.extend("    " + part for part in parts[1:])
    if out:
        out.append("")
    n = len(buffer)
    for idx, ln in enumerate(buffer):
        t, txt = ln["type"], ln["text"]
        if t in ("note", "pagebreak"):
            out.append(txt)
            if not ln.get("continued_raw"):
                out.append("")
            continue
        if not txt.strip():
            out.extend(ln.get("annotations", []))
            out.append("")
            continue
        if t == "heading":
            txt_up = txt if preserve_case else txt.upper()
            if SCENE_RE.match(txt_up) or MONTAGE_RE.match(txt_up):
                out.append(txt_up)
            else:
                # Doesn't start with INT/EXT/EST and isn't a recognized
                # MONTAGE/SERIES OF SHOTS slug (e.g. a custom flashback
                # label set via ":h" or imported with a leading "."). Force
                # it with a leading "." so from_fountain() reads it back as
                # a heading -- without this it round-trips as plain ACTION
                # on the next open, silently dropping it from the scene
                # count/gutter/:scenes/PDF export.
                out.append(f".{txt_up}")
        elif t == "character":
            # A leading "@" is Fountain's own forced-character-cue syntax,
            # for a name the plain "blank line + all-caps + short" import
            # heuristic wouldn't otherwise catch (see
            # _needs_character_force()) -- e.g. one that's 40+ chars, or
            # ends in ".", "!", or "?". Without it, a name like that would
            # silently reclassify as ACTION or DIALOGUE the next time this
            # file is opened.
            name = txt if preserve_case else txt.upper()
            cue = f"@{name}" if _needs_character_force(txt) or not name.isupper() else name
            # A trailing "^" is Fountain's own dual-dialogue marker: it
            # tells any Fountain-reading tool (this one included, see
            # from_fountain() below) that this speech pairs side by side
            # with the CHARACTER/DIALOGUE block immediately above it,
            # rather than following it in sequence. Set via ":dual" /
            # the dual_dialogue keybind (see toggle_dual_dialogue()).
            out.append(f"{cue} ^" if ln.get("dual") else cue)
        elif t == "parenthetical":
            out.append(txt if txt.startswith("(") else f"({txt})")
        elif t == "transition":
            out.append(f"> {txt if preserve_case else txt.upper()}")
        elif t == "shot":
            out.append(f"!{txt if preserve_case else txt.upper()} [[scripty2:shot]]")
        elif t == "dialogue" and (idx == 0 or buffer[idx - 1]["type"] not in DIALOGUE_CHAIN_TYPES or txt.startswith(("@", "#", "=")) or (txt.startswith("(") and txt.endswith(")"))):
            out.append(f"{txt} [[scripty2:dialogue]]")
        elif t == "action" and ln.get("centered"):
            out.append(f"> {txt} <")
        elif t == "action" and _needs_action_force(txt):
            # This line's type was set to ACTION (e.g. via ":a") but its
            # text still looks like a heading/character cue/transition on
            # its own -- most commonly a scene heading that got demoted to
            # action without touching its "INT./EXT. ..." text. Written
            # plain, from_fountain() would re-derive the type from that
            # text on the next open and snap it right back to whatever it
            # looked like before, silently undoing the ":a". A leading "!"
            # forces ACTION regardless of what the text looks like.
            out.append(f"!{txt}")
        else:
            out.append(txt)

        if ln.get("annotations"):
            if ln.get("source_text") == txt and ln.get("source_type") == t and ln.get("source_dual", False) == bool(ln.get("dual")) and ln.get("source_centered", False) == bool(ln.get("centered")) and ln.get("source_annotations") == ln["annotations"] and "source_raw" in ln:
                out[-1] = ln["source_raw"]
            else:
                out[-1] += " " + " ".join(ln["annotations"])

        # A CHARACTER/PARENTHETICAL/DIALOGUE speech block is kept glued
        # together with no blank line between its own lines, matching
        # standard Fountain convention. This matters beyond style: blank
        # lines are what from_fountain() now treats as ending an element
        # (see its docstring), so inserting one here between e.g. a
        # CHARACTER cue and its own DIALOGUE would make from_fountain
        # re-detect the dialogue line from scratch instead of reading it
        # back as a continuation -- usually harmless (it'd still often
        # come out as dialogue via other heuristics) but not guaranteed,
        # and definitely not the standard, portable shape other Fountain
        # tools expect. Every other transition (into/out of action,
        # heading, shot, transition, or the start of a new CHARACTER cue)
        # still gets a blank line, same as before.
        next_ln = buffer[idx + 1] if idx + 1 < n else None
        glued = (
            t in DIALOGUE_CHAIN_TYPES
            and next_ln is not None
            and next_ln["type"] in ("parenthetical", "dialogue")
        )
        if not glued:
            out.append("")
    return "\n".join(out).rstrip() + "\n"


# Notes and boneyards are retained in the document. A standalone note is
# an editable non-printing element; inline annotations retain their original
# placement until their owning screenplay line changes.
_TITLE_KEYS = {"title", "credit", "author", "authors", "source", "draft date",
               "date", "contact", "copyright", "notes", "revision", "version label",
               "revision set", "version branch", "version parent",
               "genre", "year", "contact (number)", "contact (email)"}
_ANNOTATION_RE = re.compile(r"\[\[.*?\]\]|/\*.*?\*/", re.DOTALL)
_SHOT_MARK = "[[scripty2:shot]]"
_DIALOGUE_MARK = "[[scripty2:dialogue]]"
OMITTED_SCENE = "[[Scriptee: omitted scene]]"
_SCENE_NUMBER = re.compile(r"^(.*?)\s+#([^#\r\n]+)#$")


def split_scene_number(text):
    """Read the optional Fountain scene number without changing stored text."""
    match = _SCENE_NUMBER.fullmatch(text.rstrip())
    if match and match[1] and match[2].strip():
        return match[1], match[2].strip()
    return text, None


def from_fountain(text, title_keys=(), *, preserve_source=False):
    original_text = text
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Protect multi-line annotations with temporary, unique placeholders
    # so their original content survives the line-oriented parser.
    import uuid
    prefix = f"SCRIPTY_{uuid.uuid4().hex}_"
    protected = {}

    def protect(match):
        value = match.group(0)
        if value in (_SHOT_MARK, _DIALOGUE_MARK):
            return value
        key = f"{prefix}{len(protected)}_END"
        protected[key] = value
        return key

    title_keys = _TITLE_KEYS | {str(key).lower() for key in title_keys}
    text = _ANNOTATION_RE.sub(protect, text.lstrip("\ufeff"))
    token_re = re.compile(re.escape(prefix) + r"\d+_END")
    def restore(value):
        return token_re.sub(lambda match: protected[match.group(0)], value)
    lines = text.split("\n")
    metadata = {}
    title_spans = []
    offset = 0
    i = 0
    # title page: consecutive "Key: Value" lines at top -- but only ones
    # that actually look like title-page keys (see _looks_like_title_key),
    # not body content (e.g. an opening "FADE IN:") that merely has the
    # same shape.
    while (i < len(lines) and re.match(r'^[A-Za-z ()]+:\s?.*$', lines[i] or "")
           and _looks_like_title_key(lines[i])
           and (metadata or lines[i].partition(":")[0].strip().lower() in title_keys)):
        field_start = i
        start = offset
        key, _, val = lines[i].partition(":")
        key = key.strip()
        metadata[key] = restore(val.strip())
        i += 1
        while i < len(lines) and lines[i].startswith(("    ", "\t")):
            metadata[key] += "\n" + restore(lines[i].strip())
            i += 1
        if preserve_source:
            offset += sum(len(restore(lines[j])) + int(j < len(lines) - 1)
                          for j in range(field_start, i))
            title_spans.append((key, (start, offset)))
    title_stop = i
    while i < len(lines) and lines[i].strip() == "":
        i += 1

    buffer = []
    spans = []
    offset += sum(len(restore(line)) + 1 for line in lines[title_stop:i])
    prev_type = None
    # Per the Fountain spec, a CHARACTER cue (and a plain, non-forced
    # TRANSITION like "CUT TO:") is only recognized when the line right
    # before it is blank -- that blank line is the only thing that tells a
    # parser "this all-caps short line is a cue", as opposed to an
    # all-caps action beat some writers use for emphasis (e.g. "THE ROOM
    # EXPLODES."). Previously any all-caps line under 40 chars was read as
    # a character cue no matter where it sat, so a stray all-caps action
    # line mid-paragraph would hijack classification -- and everything
    # after it, until the next blank line, got swept in as DIALOGUE
    # instead of ACTION. `blank_before` (true at the very start of the
    # document too) restores that spec rule.
    blank_before = True
    # Counts the current run of consecutive blank source lines. A single
    # blank line is just Fountain's ordinary element separator -- the one
    # to_fountain() always writes after every non-glued element -- so it
    # carries no meaning of its own and is intentionally NOT stored in the
    # buffer (this is what keeps a freshly-imported file's PDF export at
    # clean industry-standard spacing). But a *longer* run is the writer's
    # own deliberate extra spacing in the editor (e.g. leaving 10 blank
    # lines between two action beats while drafting), and previously that
    # distinction was lost entirely: every run, of any length, collapsed to
    # nothing. That's what made spacing added in the editor vanish the
    # moment the file was reopened, even though to_fountain() had faithfully
    # written it to disk on save -- the save was fine, the *next* read threw
    # it away. Now every blank line beyond the first in a run becomes one
    # {"action", ""} buffer entry, restoring exactly the extra spacing the
    # writer added (round-tripping cleanly with to_fountain(), which writes
    # one "" per such entry) without changing what a single ordinary
    # separator does.
    blank_run = 0
    blank_spans = []
    for raw in lines[i:]:
        start = offset
        offset += len(restore(raw)) + 1
        tokens = token_re.findall(raw)
        annotations = [protected[token] for token in tokens]
        original = restore(raw.strip())
        s = token_re.sub("", raw).strip()
        if annotations and not s:
            # Keep every physical line of a multi-line comment together.
            parts = original.split("\n")
            buffer.extend({"type": "note", "text": part,
                           **({"continued_raw": True} if j < len(parts) - 1 else {})}
                          for j, part in enumerate(parts))
            # Preserve each physical line, including indentation on the first
            # and last line. Offsets refer to normalized source.
            physical = restore(raw).split("\n")
            pos = start
            for part in physical:
                spans.append((pos, pos + len(part)))
                pos += len(part) + 1
            blank_run = 0
            blank_spans.clear()
            continue
        if not s.endswith(_DIALOGUE_MARK) and (re.fullmatch(r"={3,}", s) or re.match(r"^(?:#{1,6}\s*|=(?!=))", s)):
            buffer.append({"type": "pagebreak" if re.fullmatch(r"={3,}", s) else "note", "text": original})
            spans.append((start, offset - 1))
            prev_type = None
            blank_before = True
            blank_run = 0
            blank_spans.clear()
            continue
        if not s:
            # A blank line is Fountain's element separator -- it ends
            # whatever element came before it. Without this reset,
            # prev_type stayed set to "dialogue" (etc.) straight through
            # the blank line, so the *next* paragraph -- even a plain
            # ACTION beat with a blank line clearly separating it from the
            # dialogue above -- fell into the `prev_type in ("character",
            # "parenthetical", "dialogue")` branch below and got lumped in
            # as more dialogue instead of action. Only truly consecutive,
            # non-blank-separated lines after a CHARACTER/PARENTHETICAL/
            # DIALOGUE line should be treated as continuing dialogue.
            prev_type = None
            blank_before = True
            blank_run += 1
            blank_spans.append((start, offset - 1))
            continue

        if blank_run > 1:
            buffer.extend({"type": "action", "text": ""} for _ in range(blank_run - 1))
            spans.extend(blank_spans[-(blank_run - 1):])
        blank_run = 0
        blank_spans.clear()

        is_shout = s.isupper() and not s.endswith((".", "!", "?"))

        if s.endswith(_SHOT_MARK) and s.startswith("!"):
            buffer.append({"type": "shot", "text": s[1:-len(_SHOT_MARK)].rstrip()})
            prev_type = "shot"
        elif s.endswith(_DIALOGUE_MARK):
            buffer.append({"type": "dialogue", "text": s[:-len(_DIALOGUE_MARK)].rstrip()})
            prev_type = "dialogue"
        elif prev_type in DIALOGUE_CHAIN_TYPES and not blank_before:
            if s.startswith("(") and s.endswith(")"):
                buffer.append({"type": "parenthetical", "text": s})
                prev_type = "parenthetical"
            elif s.startswith("@") and len(s) > 1:
                body = s[1:].strip()
                buffer.append({"type": "character", "text": body.rstrip("^").rstrip(), **({"dual": True} if body.endswith("^") else {})})
                prev_type = "character"
            else:
                buffer.append({"type": "dialogue", "text": s})
                prev_type = "dialogue"
        elif s.startswith(">") and s.endswith("<") and len(s) > 1:
            # Centered text, e.g. "> THE END <", is not a transition --
            # it's (centered) action. Previously this fell into the plain
            # ">" branch below, which kept the leading ">" *and* left the
            # trailing "<" stuck onto the text verbatim.
            buffer.append({"type": "action", "text": s[1:-1].strip(), "centered": True})
            prev_type = "action"
        elif s.startswith(">"):
            buffer.append({"type": "transition", "text": s[1:].strip()})
            prev_type = "transition"
        elif SCENE_RE.match(s):
            buffer.append({"type": "heading", "text": s})
            prev_type = "heading"
        elif s.startswith(".") and not s.startswith(".."):
            # A leading "." (not "...") forces a scene heading -- used for
            # slugs that don't start with INT/EXT (e.g. flashback labels).
            buffer.append({"type": "heading", "text": s[1:].strip()})
            prev_type = "heading"
        elif MONTAGE_RE.match(s):
            buffer.append({"type": "heading", "text": s})
            prev_type = "heading"
        elif s.startswith("!"):
            # A leading "!" forces ACTION regardless of what the rest of the
            # line looks like -- the escape hatch to_fountain() reaches for
            # (see there) whenever a line's *type* was manually changed away
            # from something heading/character/transition-shaped while its
            # *text* stayed the same, so re-parsing it here can't silently
            # snap it back to the old type.
            buffer.append({"type": "action", "text": s[1:].strip()})
            prev_type = "action"
        elif s.startswith("@") and len(s) > 1:
            # A leading "@" is Fountain's own forced-character-cue syntax
            # (mirrored by to_fountain(), see _needs_character_force()) --
            # unlike the plain all-caps heuristic below, it works
            # regardless of case, length, trailing punctuation, or a blank
            # line before it, the same way "!"/">"/"." force their own
            # types. This is what other Fountain apps write for names the
            # heuristic would otherwise miss entirely (lowercase names, a
            # name that happens to end in "?", etc.) -- previously nothing
            # here recognized "@" at all, so a foreign file using it fell
            # straight through to plain ACTION or DIALOGUE.
            body = s[1:].strip()
            if body.endswith("^") and len(body) > 1:
                buffer.append({"type": "character", "text": body[:-1].rstrip(), "dual": True})
            else:
                buffer.append({"type": "character", "text": body})
            prev_type = "character"
        elif s.startswith("(") and s.endswith(")"):
            buffer.append({"type": "parenthetical", "text": s})
            prev_type = "parenthetical"
        elif blank_before and (s in TRANSITION_KEYWORDS
                                or (is_shout and s.endswith("TO:"))):
            # Un-forced transition, e.g. "CUT TO:" written without a
            # leading ">". Most Fountain files from other apps (Highland,
            # Slugline, Fade In, ...) write transitions this way rather
            # than forcing them -- previously only the ">"-forced form was
            # recognized, so these fell through to the character-cue
            # check below (all-caps, short, no trailing punctuation) and
            # got misread as a CHARACTER cue, with the actual next action
            # line then lumped in underneath it as DIALOGUE.
            buffer.append({"type": "transition", "text": s})
            prev_type = "transition"
        elif blank_before and is_shout and s.endswith("^") and len(s) > 1:
            # A trailing "^" marks Fountain dual (simultaneous) dialogue --
            # this CHARACTER cue pairs side by side with the block
            # immediately above it, rather than following it. Stripped
            # here and stored as a "dual" flag; to_fountain() re-adds the
            # "^" on save (see there).
            name = s[:-1].rstrip()
            if name and len(name) < 40:
                buffer.append({"type": "character", "text": name, "dual": True})
                prev_type = "character"
            else:
                buffer.append({"type": "action", "text": s})
                prev_type = "action"
        elif blank_before and is_shout and len(s) < 40:
            buffer.append({"type": "character", "text": s})
            prev_type = "character"
        elif prev_type in DIALOGUE_CHAIN_TYPES:
            buffer.append({"type": "dialogue", "text": s})
            prev_type = "dialogue"
        else:
            buffer.append({"type": "action", "text": s})
            prev_type = "action"
        if annotations:
            line = buffer[-1]
            line.update(annotations=annotations, source_annotations=list(annotations), source_raw=original,
                        source_text=line["text"], source_type=line["type"],
                        source_dual=bool(line.get("dual")), source_centered=bool(line.get("centered")))
        spans.append((start, offset - 1))
        blank_before = False
    if not buffer:
        buffer = [{"type": "action", "text": ""}]
    if preserve_source:
        metadata = SourceMetadata(metadata, original_text, buffer, spans, title_keys, title_spans)
    return metadata, buffer



class SourceMetadata(dict):
    """Title fields plus the source snapshot used for conservative text patches."""
    def __init__(self, fields, original, buffer, spans, title_keys, title_spans):
        import copy
        super().__init__(fields)
        self.original = original
        self.original_fields = dict(fields)
        self.original_buffer = copy.deepcopy(buffer)
        self.spans = tuple(spans)
        self.source_document = SourceDocument.from_normalized(original, self.spans)
        title_document = SourceDocument.from_normalized(original, (span for _, span in title_spans))
        self.title_spans = tuple((key, span) for (key, _), span in zip(title_spans, title_document.spans))
        self.title_keys = tuple(title_keys)
        self.original_element_ids = None

    def bind_live_buffer(self, buffer):
        """Associate a freshly opened buffer with its matching source spans."""
        import copy
        metadata = copy.copy(self)
        if self.original_buffer == buffer:
            metadata.original_element_ids = tuple(element.element_id for element in buffer)
        else:
            metadata.original_element_ids = None
        return metadata


def semantic_buffer(buffer):
    return [{k: v for k, v in line.items() if not k.startswith("source_") and not k.startswith("_")} for line in buffer]


# Older callers use this spelling.
_semantic_buffer = semantic_buffer

def _patch_source_text(before, after, raw):
    """Replace an unambiguous text occurrence in a single source span."""
    a, b = before["text"], after["text"]
    if (not a or not b or "\n" in b or "\r" in b
            or {k: v for k, v in before.items() if k != "text"}
            != {k: v for k, v in after.items() if k != "text"}):
        return None
    if before.get("annotations"):
        return _patch_annotated_text(a, b, raw)
    if raw.count(a) != 1:
        return None
    return raw.replace(a, b, 1)


def _patch_annotated_text(before, after, raw):
    """Apply a visible-text edit only when one raw span contains the change."""
    from os.path import commonprefix

    spans = []
    pos = 0
    for annotation in _ANNOTATION_RE.finditer(raw):
        if annotation.group() not in (_SHOT_MARK, _DIALOGUE_MARK):
            spans.append((pos, annotation.start()))
            pos = annotation.end()
    spans.append((pos, len(raw)))
    visible = "".join(raw[start:end] for start, end in spans)
    if visible.count(before) != 1:
        return None
    prefix = len(commonprefix((before, after)))
    suffix = len(commonprefix((before[prefix:][::-1], after[prefix:][::-1])))
    origin = visible.index(before)
    change_start = origin + prefix
    change_end = origin + len(before) - suffix
    matches = []
    offset = 0
    for start, end in spans:
        if offset <= change_start <= change_end <= offset + end - start:
            matches.append((start + change_start - offset, start + change_end - offset))
        offset += end - start
    if len(matches) != 1:
        return None
    start, end = matches[0]
    return raw[:start] + after[prefix:len(after) - suffix] + raw[end:]


def _structural_correspondence(old, new, original_ids, live_ids):
    if original_ids is not None and live_ids is not None:
        old_index = {uid: index for index, uid in enumerate(original_ids)}
        return {index: old_index[uid] for index, uid in enumerate(live_ids) if uid in old_index}

    from collections import Counter
    from difflib import SequenceMatcher
    import json

    old_keys = [json.dumps(element, sort_keys=True) for element in old]
    new_keys = [json.dumps(element, sort_keys=True) for element in new]
    mapping = {}
    for a, b, count in SequenceMatcher(None, old_keys, new_keys, autojunk=False).get_matching_blocks():
        mapping.update((b + i, a + i) for i in range(count))
    # For mapping-only callers, recover moves with a unique value on both sides.
    old_counts, new_counts = Counter(old_keys), Counter(new_keys)
    old_index = {key: i for i, key in enumerate(old_keys)}
    for i, key in enumerate(new_keys):
        if i not in mapping and old_counts[key] == new_counts[key] == 1:
            mapping[i] = old_index[key]
    return mapping


def _structural_patch(metadata, buffer, old, new, live_ids):
    """Reuse exact source lines and gaps wherever element correspondence is safe.

    Physical lines of standalone annotations and extra blank elements have spans.
    Refuse this optimization when source spans are unavailable.
    """
    original = metadata.original
    if not old or len(old) != len(metadata.spans) or any(s is None for s in metadata.spans):
        return None
    if not buffer:
        return None
    raw_spans = metadata.source_document.spans
    if any(span is None for span in raw_spans):
        return None
    spans = [(span.start, span.end) for span in raw_spans]
    newline_match = re.search(r"\r\n|\r|\n", original)
    newline = newline_match.group() if newline_match else "\n"
    mapping = _structural_correspondence(old, new, metadata.original_element_ids, live_ids)
    if not mapping:
        return None
    chunks = [original[:spans[0][0]]]
    for i, element in enumerate(buffer):
        source_i = mapping.get(i)
        if i:
            previous = mapping.get(i - 1)
            if previous is not None and source_i == previous + 1:
                chunks.append(original[spans[previous][1]:spans[source_i][0]])
            else:
                glued = (
                    (buffer[i - 1]["type"] in DIALOGUE_CHAIN_TYPES
                     and element["type"] in ("dialogue", "parenthetical"))
                    or buffer[i - 1].get("continued_raw")
                    or (element["type"] == "action" and not element["text"])
                )
                chunks.append(newline if glued else newline * 2)
        rendered = None
        if source_i is not None:
            a, b = spans[source_i]
            raw = original[a:b]
            rendered = raw if old[source_i] == new[i] else _patch_source_text(old[source_i], new[i], raw)
        if rendered is None:
            rendered = _canonical_fountain({}, [element]).rstrip("\n")
            if not element.get("annotations"):
                if element["type"] == "heading" and element["text"] != element["text"].upper():
                    rendered = "." + element["text"]
                elif element["type"] == "character" and element["text"] != element["text"].upper():
                    rendered = "@" + element["text"] + (" ^" if element.get("dual") else "")
            if (i and element["type"] == "dialogue" and buffer[i - 1]["type"] in DIALOGUE_CHAIN_TYPES
                    and not element.get("annotations") and not element["text"].startswith(("@", "#", "="))
                    and not (element["text"].startswith("(") and element["text"].endswith(")"))):
                rendered = element["text"]
            rendered = rendered.replace("\n", newline)
        chunks.append(rendered)
    chunks.append(original[spans[-1][1]:])
    candidate = "".join(chunks)
    fields, parsed = from_fountain(candidate, metadata.title_keys)
    if fields == dict(metadata) and _semantic_buffer(parsed) == new:
        return candidate
    return None


def _title_patch(metadata, buffer):
    """Patch the title fields the parser actually consumed."""
    original = metadata.original
    if any(span is None for _, span in metadata.title_spans):
        return None
    newline_match = re.search(r"\r\n|\r|\n", original)
    newline = newline_match.group() if newline_match else "\n"
    fields = {}
    for key, span in metadata.title_spans:
        fields.setdefault(key, []).append(span)

    patches = []
    for key, old_value in metadata.original_fields.items():
        value = metadata.get(key)
        if value == old_value:
            continue
        if value is None:
            patches.extend((span.start, span.end, "") for span in fields[key])
            continue
        if "\r" in value:
            return None
        span = fields[key][-1]
        lines = re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$", span.extract(original))
        values = value.split("\n")
        replacement = []
        for index, part in enumerate(values):
            if index < len(lines):
                leader = re.escape(key) + r"[ \t]*:[ \t]*" if index == 0 else r"[ \t]+"
                match = re.fullmatch(r"(" + leader + r")(.*?)([ \t]*)(\r\n|\r|\n|$)", lines[index])
                if match is None:
                    return None
                prefix, _, trailing, ending = match.groups()
            else:
                prefix, trailing, ending = "    ", "", newline
            if index + 1 < len(values):
                ending = ending or newline
            replacement.append(prefix + part + trailing + ending)
        patches.append((span.start, span.end, "".join(replacement)))

    added = [key for key in metadata if key not in metadata.original_fields]
    if added:
        if any(not metadata[key] or not re.fullmatch(r"[A-Za-z ()]+", key)
               or "\r" in metadata[key] for key in added):
            return None
        if metadata.title_spans:
            insert_at = metadata.title_spans[-1][1].end
            addition = [] if original[insert_at - 1] in "\r\n" else [newline]
        else:
            insert_at = len(original) - len(original.lstrip("\ufeff"))
            addition = []
        for key in added:
            values = metadata[key].split("\n")
            addition.append(f"{key}: {values[0]}" + newline)
            addition.extend("    " + value + newline for value in values[1:])
        if not metadata.title_spans:
            addition.append(newline)
        patches.append((insert_at, insert_at, "".join(addition)))

    candidate = original
    for start, end, replacement in sorted(patches, reverse=True):
        candidate = candidate[:start] + replacement + candidate[end:]
    fields, parsed = from_fountain(candidate, metadata.title_keys)
    if fields == dict(metadata) and _semantic_buffer(parsed) == _semantic_buffer(buffer):
        return candidate
    return None


def to_fountain(metadata, buffer):
    """Preserve an imported source verbatim when unchanged; patch safe text edits.

    Eligible structural and title edits reuse original source. Ambiguous
    edits use the existing canonical serializer. A patch is accepted only if reparsing gives the intended model.
    """
    if not isinstance(metadata, SourceMetadata):
        return _canonical_fountain(metadata, buffer)
    old = _semantic_buffer(metadata.original_buffer)
    new = _semantic_buffer(buffer)
    live_ids = None
    if metadata.original_element_ids is not None:
        identities = tuple(getattr(line, "element_id", None) for line in buffer)
        if None not in identities:
            live_ids = identities
    same_order = live_ids is None or live_ids == metadata.original_element_ids
    if dict(metadata) == metadata.original_fields:
        if same_order and old == new:
            return metadata.original
        if same_order and len(old) == len(new) == len(metadata.spans):
            # Normalize only for indexing, retaining the original line endings
            # in the final output via a mapping to source character offsets.
            original = metadata.original
            patches = []
            for before, after, span in zip(old, new, metadata.source_document.spans):
                if before == after:
                    continue
                if span is None:
                    break
                start, end = span.start, span.end
                replacement = _patch_source_text(before, after, original[start:end])
                if replacement is None:
                    break
                patches.append((start, end, replacement))
            else:
                candidate = original
                for start, end, replacement in reversed(patches):
                    candidate = candidate[:start] + replacement + candidate[end:]
                fields, parsed = from_fountain(candidate, metadata.title_keys)
                if fields == dict(metadata) and _semantic_buffer(parsed) == new:
                    return candidate
        candidate = _structural_patch(metadata, buffer, old, new, live_ids)
        if candidate is not None:
            return candidate
    else:
        candidate = _title_patch(metadata, metadata.original_buffer)
        if candidate is not None:
            updated, _ = from_fountain(candidate, metadata.title_keys, preserve_source=True)
            updated.original_element_ids = metadata.original_element_ids
            return to_fountain(updated, buffer)
        if len(metadata.title_spans) > len(metadata.original_fields):
            raise FountainFidelityError("Duplicate title fields cannot be patched safely; no file was published.")

    original = metadata.original
    title_prefix = ""
    if (metadata.title_spans and dict(metadata) == metadata.original_fields
            and metadata.title_spans[-1][1] is not None):
        body = metadata.source_document.spans
        title_prefix = original[:body[0].start] if body and body[0] else original
        if not title_prefix.endswith(("\r", "\n")):
            title_prefix += "\n"
    canonical = _canonical_fountain(metadata, buffer, include_title=not title_prefix)
    # Canonical fallback still retains a uniform imported newline convention
    # and BOM. Mixed line endings cannot be mapped safely after structural edits.
    if "\r\n" in original and "\n" not in original.replace("\r\n", "") and "\r" not in original.replace("\r\n", ""):
        canonical = canonical.replace("\n", "\r\n")
    elif "\r" in original and "\n" not in original:
        canonical = canonical.replace("\n", "\r")
    if not title_prefix:
        canonical = original[:len(original) - len(original.lstrip("\ufeff"))] + canonical
    return title_prefix + canonical


class FountainFidelityError(ValueError):
    """The serialized screenplay cannot be reopened without changing meaning."""


def verified_fountain(metadata, buffer, title_keys=()):
    return verified_fountain_document(metadata, buffer, title_keys)[0]


def verified_fountain_document(metadata, buffer, title_keys=()):
    """Validate the publication boundary, including canonical fallbacks.

    Empty title fields and leading/trailing empty action placeholders are
    editor conventions, not printable content. Canonical capitalization and
    parenthetical wrapping are likewise existing editor conventions for new
    documents; imported content must retain its case.
    """
    content = to_fountain(metadata, buffer)
    fields, parsed = from_fountain(content, title_keys)
    expected = {k: v for k, v in metadata.items() if v}
    if fields != expected and fields != dict(metadata):
        raise FountainFidelityError("Title fields cannot round-trip safely; check title metadata.")

    def comparable(lines, normalize=False):
        result = _semantic_buffer(lines)
        for line in result:
            for flag in ("dual", "centered", "continued_raw"):
                if line.get(flag) is False:
                    line.pop(flag)
            if normalize:
                if line["type"] in ("heading", "character", "transition", "shot"):
                    line["text"] = line["text"].upper()
                if line["type"] == "parenthetical" and not line["text"].startswith("("):
                    line["text"] = "(" + line["text"] + ")"
        while result and result[0] == {"type": "action", "text": ""}:
            result.pop(0)
        while result and result[-1] == {"type": "action", "text": ""}:
            result.pop()
        return result

    actual = comparable(parsed)
    if actual != comparable(buffer) and (isinstance(metadata, SourceMetadata) or actual != comparable(buffer, True)):
        raise FountainFidelityError("Screenplay cannot round-trip safely; no file was published. Check element types, whitespace or annotations.")
    exact = fields == dict(metadata) and _semantic_buffer(parsed) == _semantic_buffer(buffer)
    return content, exact


def split_character_cue(text):
    """Split a CHARACTER line into (base_name, extension), where extension
    is a trailing parenthetical like "(V.O.)" or "(CONT'D)" -- kept
    separate so a rename sweep can preserve it."""
    text = text.strip()
    m = re.search(r'\(([^)]*)\)\s*$', text)
    if m:
        base = text[: m.start()].strip()
        ext = f"({m.group(1)})"
        return base, ext
    return text, ""
