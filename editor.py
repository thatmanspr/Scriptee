"""The Editor class: the main curses-driven editing loop, NORMAL/INSERT/
COMMAND/SEARCH modes, undo/redo, autosave, and every ":command".

Reads config.AUTOSAVE_INTERVAL and pdf_geometry.PDF_FONT_WARNING via
qualified access since both are reassigned at runtime elsewhere (see
config.py / pdf_geometry.py module docstrings) -- everything else here
is either a plain function/class import or a dict/list mutated in place
(WRAP_WIDTH, INDENT, TRANSITION_KEYWORDS), both safe as bare imports.
"""

import curses
import os
import re
import copy
import difflib
import shlex
import hashlib
import subprocess
import textwrap
import time
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Any

import config
from breakdown import breakdown_rows, build_breakdown
import pdf_geometry
from config import DEFAULT_CONFIG, COLOR_MAP
from text_format import (
    WRAP_WIDTH, INDENT, TYPE_LABELS, NEXT_TYPE_ON_ENTER, UPPERCASE_TYPES,
    styled_wrap, wrapped_lines_for, cursor_position, raw_cx_for_visual,
)
from fountain import (
    FountainFidelityError, OMITTED_SCENE, SourceMetadata, TRANSITION_KEYWORDS, from_fountain, split_character_cue, split_scene_number,
    to_fountain, verified_fountain, verified_fountain_document,
)
from stats import compute_stats
from history import ProductionPatch, TitlePatch, history_buffer, materialize
from editor_history import EditorHistory
from editor_renderer import EditorRenderer
from screenplay_buffer import ElementKind, ScreenplayBuffer, ScreenplayDocument, valid_element
from history_store import save_history, load_history
from command_registry import (
    ELEMENT_BINDINGS, LINE_CHORDS, NORMAL_EDIT_ACTIONS, command_for,
    command_rows, element_for, normal_rows, normal_sequence, requires_edit,
)
from document_lock import document_lock
from platform_support import clipboard_text
from production import (
    checked_page_locks, displayed_scene_labels, is_natural_page_marker, issued_note, issued_script_marker,
    locked_page_label, locked_page_marker, locked_scene_insertion, release_issued_scene, row_lock_label,
    row_lock_marker, row_locks, scene_number_assignments, validate_issued_script,
)
from draft_review import ReviewedDraft, compare_drafts, review_rows
from document_state import (
    MAX_REVISION_SETS, REVISION_SET_NAME, clean_buffer, digest, load_state,
    load_state_snapshot, make_state, pending_path, prepare_pending, reconcile_pending, save_state,
)
from recovery import (
    atomic_write_text, recovery_path_for,
    cursor_pos_path_for, new_untitled_recovery_path,
    record_recent_file, backup_previous, session_recovery_path, write_snapshot, write_raw_snapshot, is_bundle,
)
from pdf_export import (
    find_dual_pair, _dual_pair_opener_above,
    export_pdf, page_lock_openings, page_navigation, paginate_buffer, scene_bounds, sides_export_settings,
    character_export_settings, names_for_character, scenes_matching_character,
    buffer_for_scenes, parse_pdf_scope, default_sides_title, sides_excerpt_subtitle,
    tag_revision_marks,
)
from ui_helpers import key_character, read_key, is_printable_char, safe_addstr, prompt_line
from screens import open_file_screen, new_file_metadata, prompt_sides_title, confirm_yes_no
from versions import (
    version_info_for_path, version_path_for, sibling_versions,
    next_version_number, label_for_version_file, possible_version_collision,
)

# --------------------------------------------------------------------------
# Revision color-set tracking ("what changed since last draft")
# --------------------------------------------------------------------------
#
# The standard US industry page-color rotation, in order -- White is the
# first (unrevised) draft and is never itself "locked" (there's nothing to
# mark changes against yet). Once a script goes out for a revision pass,
# every subsequent locked-in color moves one step through this list;
# after Cherry it wraps back around to a second round starting again at
# Blue (handled by lock_next_revision_color() below), matching the
# convention of re-using the same nine colors on a long-running production
# rather than inventing new ones.
REVISION_COLORS = ["White", "Blue", "Pink", "Yellow", "Green",
                    "Goldenrod", "Buff", "Salmon", "Cherry"]

# --------------------------------------------------------------------------
# Editor
# --------------------------------------------------------------------------

_UNSPECIFIED_SIGNATURE = object()


class Editor(EditorHistory, EditorRenderer):
    @property
    def metadata(self) -> dict[str, str]:
        return self.document.metadata

    @metadata.setter
    def metadata(self, fields: dict[str, str]) -> None:
        self.document.metadata = fields

    @property
    def buffer(self) -> ScreenplayBuffer:
        return self.document.buffer

    @buffer.setter
    def buffer(self, elements: Iterable[Mapping[str, Any]]) -> None:
        # Augmented assignment writes the already-owned list back.
        if elements is not self.document.buffer:
            self.document.buffer = ScreenplayBuffer(elements)

    def __init__(self, stdscr, cfg, metadata, buffer, filepath, recovery_path=None,
                 readonly=False, *, opened_signature=_UNSPECIFIED_SIGNATURE):
        self.stdscr = stdscr
        self.cfg = cfg
        if isinstance(buffer, ScreenplayBuffer) and buffer:
            elements = ScreenplayBuffer.restore(list(buffer))
        else:
            elements = ScreenplayBuffer(buffer or [{"type": "action", "text": ""}])
        if isinstance(metadata, SourceMetadata) and metadata.original_element_ids is None:
            metadata = metadata.bind_live_buffer(elements)
        self.document = ScreenplayDocument(metadata, elements)
        self.filepath = filepath
        self.disk_signature = (self.file_signature(filepath) if opened_signature is _UNSPECIFIED_SIGNATURE
                               else opened_signature)
        self.cy, self.cx = 0, 0          # cursor: line index, col in raw text
        self.mode = "NORMAL"
        self.selection_anchor = None
        self.cmdline = ""
        # Opened via `scriptee some/file.fountain` on the command line --
        # starts locked against edits so a quick "let me check something"
        # launch can't turn into an accidental edit; 'e' in NORMAL mode
        # unlocks it. Never true for files opened through the in-app
        # menus, or for a brand-new/not-yet-existing path.
        self.readonly = readonly
        if readonly:
            self.status = "-- READ-ONLY -- press 'e' to enable editing"
        else:
            self.status = ("Ready.  :help for all commands   u/Ctrl-R undo/redo   "
                            ":wq save+quit   :o open   :pdf export   Tab autocompletes")
        # Undo TREE (not a flat stack) -- see the "undo / redo" section
        # below for the full design. self.undo_root is the very first
        # state this session started from; self.undo_current always
        # points to the node matching the *live* self.buffer. Every node
        # keeps its children around forever (pruning only ever trims the
        # far, unbranched past off the root -- see _prune_undo_tree()),
        # so undoing and then making a fresh edit creates a new sibling
        # branch instead of destroying whatever redo history existed
        # before -- the actual bug being fixed here.
        self.undo_root = {"buffer": history_buffer(self.buffer), "cy": 0, "cx": 0,
                           "parent": None, "children": [], "ts": time.time()}
        self.undo_current = self.undo_root
        self._awaiting_new_undo_node = False
        self._undo_node_count = 1
        self.register = None             # last yanked/deleted line, for p/P
        self.named_registers = {}
        self.macros = {}
        self.macro_recording = None
        self.macro_playing = False
        self._macro_command_start = None
        self.dirty = False
        self.search_term = ""
        self.regex_search = None
        self.pending_key = None          # for two-key sequences like dd
        self.count_buffer = ""           # digits typed before "G" -- jump-to-scene count
        self._tab_state = None           # Tab-cycle state, see handle_tab_complete()
        # Whether do_export_pdf() has already offered the missing-title-page
        # prompt this session -- so declining it (leaving every field blank)
        # means "export without a cover page" for the *rest* of this session
        # instead of re-asking on every single :pdf.
        self._title_prompt_shown = False
        self._page_cache = (1, 1, float("-inf"))   # (total pdf pages, script pages, monotonic time)
        self._page_at_cache = None
        self._page_positions = None
        self.buffer_rev = 0              # bumped on every buffer mutation; lets
                                          # per-buffer caches (autocomplete, ...)
                                          # know when they're stale
        self._autocomplete_cache = {}    # {type_name: (buffer_rev, candidates)}
        self.last_command = None         # last ":" command run, for "." repeat
        # Where autosaved recovery data is written. Keyed to the real path
        # when one is known, so re-opening the same file finds its own
        # recovery slot; otherwise a fresh throwaway slot for this
        # never-yet-saved session (see find_orphan_recoveries()).
        if recovery_path is not None:
            self.recovery_path = recovery_path
        elif filepath:
            self.recovery_path = recovery_path_for(filepath)
        else:
            self.recovery_path = new_untitled_recovery_path()
        self.session_slot = session_recovery_path(self.recovery_path)
        self.last_autosave = float("-inf")
        # Restore the saved revision baseline and scene flags from the local sidecar.
        self.revision_color = self.metadata.get("Revision", "White") or "White"
        self.revision_baseline = clean_buffer(self.buffer)
        self.revision_history = []       # [{"color", "date"}], persisted locally
        self._revision_marks_cache = None  # (buffer_rev, baseline_id, set) -- see revised_line_indices()
        state, self.state_signature = load_state_snapshot(self.recovery_path)
        if not state and self.recovery_path.with_suffix('.state.json').exists():
            self.status = "Invalid or unsupported metadata; preserved on disk. Save to a new path."
        self.restore_document_state(state)
        self.setup_colors()

    def restore_document_state(self, state, *, recovered=False):
        self.revision_baseline = clean_buffer(self.buffer)
        self.revision_history = []
        self.active_revision_set = None
        self.parked_revision_sets = {}
        self._revision_marks_cache = None
        flags = state.get("flags", {})
        self.flags = {int(k): dict(v) for k, v in flags.items()
                      if str(k).isdigit() and int(k) > 0 and isinstance(v, dict)
                      and isinstance(v.get("heading"), str) and isinstance(v.get("comment"), str)} if isinstance(flags, dict) else {}
        if not recovered and self.disk_signature is not None:
            headings = [line for line in self.buffer if line.kind is ElementKind.HEADING]
            for flag in self.flags.values():
                scene = flag.get("scene")
                if (flag.get("source_signature") == self.disk_signature and type(scene) is int
                        and 1 <= scene <= len(headings)
                        and headings[scene - 1].text.casefold() == flag.get("scene_heading", flag["heading"]).casefold()):
                    flag["element_id"] = headings[scene - 1].element_id
        revision = state.get("revision", {})
        if isinstance(revision, dict) and revision.get("color") == self.revision_color:
            baseline = revision.get("baseline")
            history = revision.get("history")
            if isinstance(baseline, list) and all(valid_element(line) for line in baseline):
                self.revision_baseline = baseline
            if isinstance(history, list) and all(isinstance(item, dict) and isinstance(item.get("color"), str) and isinstance(item.get("date"), str) for item in history):
                self.revision_history = history
            self.active_revision_set = revision.get("active")
            self.parked_revision_sets = revision.get("sets", {})

    # -- undo / redo (branching tree) ---------------------------------------
    #
    # Every call site elsewhere in this file follows the same two-step
    # pattern: self.snapshot() right before mutating self.buffer, then
    # self.touch() once the mutation is done (possibly several touch()es
    # in a row with no new snapshot() in between, e.g. every keystroke of
    # one INSERT-mode session -- that's what groups a whole typed
    # sentence into a single undo step, exactly like the old flat stack
    # did). What changes here is only *how* those two calls are recorded:
    #
    #   - snapshot() no longer immediately pushes a copy of the buffer.
    #     It just arms `_awaiting_new_undo_node`, so a snapshot() that's
    #     never followed by an actual edit (e.g. "i" then immediately Esc
    #     with nothing typed) creates no undo step at all, instead of a
    #     do-nothing entry cluttering the tree.
    #   - touch() creates or refreshes a reversible splice relative to the
    #     parent node. Only the root stores a full checkpoint. Restoring a
    #     node reconstructs its buffer from the root.
    #   - undo() walks self.undo_current up to its parent (matching the
    #     old "pop the last pushed state" behavior) but leaves the node
    #     itself in the tree, still linked under its parent's children.
    #   - redo() walks back down to a child -- by default the same one
    #     just undone (remembered via parent["_last_child"]), so plain
    #     u/Ctrl-R still feels exactly like the old linear undo/redo.
    #   - A *fresh* edit made after undo()ing creates a brand new sibling
    #     child under whatever node is currently checked out, rather than
    #     clearing anything -- the old "future" is still hanging off its
    #     parent, just no longer the default redo target. :undotree lists
    #     every such branch (every leaf in the tree) so an abandoned one
    #     is never actually unreachable, only out of the default path.
    def restore_saved_history(self):
        if not self.cfg.get('behavior', {}).get('persistent_undo', False):
            return
        try:
            root, current, count = load_history(self.recovery_path, self.disk_signature, self.buffer,
                                                self.metadata, self._history_production())
            buffer = ScreenplayBuffer.restore(materialize(current))
        except FileNotFoundError:
            return
        except (OSError, ValueError, RecursionError, OverflowError) as exc:
            self.status = f"Saved undo history ignored: {exc}"
            return
        self.undo_root, self.undo_current, self._undo_node_count = root, current, count
        remapped_ids = {previous.element_id: restored.element_id for previous, restored in zip(self.buffer, buffer)}
        for flag in getattr(self, "flags", {}).values():
            if flag.get("element_id") in remapped_ids:
                flag["element_id"] = remapped_ids[flag["element_id"]]
        self.document.buffer = buffer
        if isinstance(self.metadata, SourceMetadata):
            self.metadata = self.metadata.bind_live_buffer(buffer)
        self._history_base_node = None
        self._awaiting_new_undo_node = True

    def persist_saved_history(self):
        if not self.cfg.get('behavior', {}).get('persistent_undo', False):
            return
        try:
            save_history(self.recovery_path, self.undo_root, self.undo_current,
                         self.disk_signature, self.buffer, self.metadata, self._history_production())
        except (OSError, ValueError, RecursionError, OverflowError) as exc:
            self.status += f"; undo history not saved: {exc}"

    def show_undo_tree(self):
        """:undotree -- browse every branch (not just the one plain u/
        Ctrl-R would walk) and jump straight to any of them. Only useful
        once history has actually forked (undo, then a fresh edit) --
        with a single linear history there's nothing to pick between."""
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        leaves = self._undo_leaves()
        if len(leaves) <= 1:
            self.status = "No alternate undo branches yet (only one history so far)."
            return
        idx = next((i for i, leaf in enumerate(leaves) if leaf is self.undo_current), 0)
        while True:
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            safe_addstr(self.stdscr, 1, 2,
                        "UNDO BRANCHES  (j/k move, Enter jump to that branch, q back)",
                        curses.A_BOLD)
            start = max(0, idx - max(1, h - 4) + 1)
            for i, node in enumerate(leaves[start:start + max(1, h - 4)], start):
                n_lines = node.get("line_count")
                if n_lines is None:
                    n_lines = len(materialize(node))
                when = time.strftime("%H:%M:%S", time.localtime(node["ts"]))
                marker = "  <- current" if node is self.undo_current else ""
                label = f"branch {i+1}   {when}   {n_lines} line(s){marker}"
                attr = curses.A_REVERSE if i == idx else 0
                safe_addstr(self.stdscr, 3 + i - start, 2, label[: w - 4], attr)
            self.stdscr.refresh()
            ch = read_key(self.stdscr)
            if ch in (ord("j"), curses.KEY_DOWN):
                idx = min(idx + 1, len(leaves) - 1)
            elif ch in (ord("k"), curses.KEY_UP):
                idx = max(idx - 1, 0)
            elif ch in (curses.KEY_ENTER, 10, 13):
                if self._load_undo_node(leaves[idx]):
                    self.status = f"Jumped to undo branch {idx+1}/{len(leaves)}."
                return
            elif ch in (ord("q"), 27):
                return

    def clamp_cursor(self):
        self.cy = max(0, min(self.cy, len(self.buffer) - 1))
        self.cx = max(0, min(self.cx, len(self.buffer[self.cy]["text"])))

    def touch(self, *, title_patch=None, production_patch=None):
        """Mark the buffer dirty *and* bump buffer_rev so revision-keyed
        caches (e.g. Tab autocomplete's candidate list) know to recompute.
        Use this instead of setting self.dirty directly whenever the
        buffer's actual content changes.

        Also keeps the undo tree's current node in sync -- see the
        "undo / redo (branching tree)" section above."""
        self.dirty = True
        self.buffer_rev += 1
        self._page_at_cache = None
        self._sync_current_undo_node(title_patch, production_patch)

    # -- keybind lookup ----------------------------------------------------
    def type_for_key(self, key_char):
        return element_for(self.cfg["keybinds"], key_char)

    def key(self, name):
        return ord(normal_sequence(self.cfg.get("keybinds", {}), name)[0])

    def ctrl_key(self, name):
        """Codepoint for a configured key held with Ctrl, e.g.
        self.ctrl_key("redo") -> 18 (Ctrl-r) by default."""
        letter = self.cfg.get("keybinds", {}).get(
            name, DEFAULT_CONFIG["keybinds"].get(name, ""))
        return (ord(letter.upper()) & 0x1f) if isinstance(letter, str) and len(letter) == 1 and letter.isascii() and letter.isalpha() else (ord(DEFAULT_CONFIG["keybinds"][name].upper()) & 0x1f)

    # -- dual dialogue -------------------------------------------------
    def toggle_dual_dialogue(self):
        """Mark/unmark the current CHARACTER line as Fountain dual
        (simultaneous) dialogue -- paired with the CHARACTER/DIALOGUE
        block immediately above it, matching Fountain's own "^" cue-line
        convention (see to_fountain()/from_fountain()). Only meaningful on
        a CHARACTER line, since that's the only element the flag is ever
        read from -- there's nothing for it to pair on any other type."""
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        line = self.buffer[self.cy]
        if line["type"] != "character":
            self.status = "Dual dialogue only applies to a CHARACTER line (:c first)."
            return
        if line.get("dual"):
            self.snapshot()
            del line["dual"]
            self.status = "Dual dialogue: off for this cue."
            self.touch()
            return
        # Only set the flag if there's an actual CHARACTER+DIALOGUE block
        # directly above (blank lines OK) for it to pair with -- otherwise
        # the flag would set with no error and no visible effect on export,
        # which is exactly the "did that even do anything?" confusion this
        # guards against. See _dual_pair_opener_above().
        if _dual_pair_opener_above(self.buffer, self.cy) is None:
            self.status = ("Dual dialogue needs a CHARACTER + DIALOGUE block "
                            "directly above this cue to pair with (blank lines "
                            "are OK, but nothing else in between) -- write that "
                            "first, then mark this cue.")
            return
        self.snapshot()
        line["dual"] = True
        self.status = "Dual dialogue: on -- pairs with the block above."
        self.touch()

    # -- revision color-set tracking ---------------------------------------
    #
    # The industry "what changed since last draft" workflow: a script's
    # *first* draft is printed on White pages. Once notes come back and a
    # pass of changes goes out, the whole script reprints on a new color
    # (Blue, then Pink, then Yellow, ...) and every line that changed
    # since the previous color gets a "*" in the margin -- so a reader
    # holding a Blue-and-White script can flip straight to the asterisked
    # lines instead of rereading the whole thing.
    #
    # Modeled here as: self.revision_color is the color currently "in
    # effect" (starts "White", meaning no locked draft yet -- nothing is
    # ever marked while White is in effect, matching how a first draft has
    # nothing to compare itself against). self.revision_baseline is a
    # snapshot of the buffer as it stood at the *start* of the current
    # color -- :revision <color> ("lock_revision") snapshots the buffer as
    # the new baseline and advances the color, so change-marks always mean
    # "changed since the most recent lock", not "changed since the file
    # was created". revised_line_indices() diffs the live buffer against
    # that baseline on demand (content-based, via difflib -- so insertions/
    # deletions elsewhere in the script don't throw off which lines
    # further down are considered "changed", the same way a real diff
    # tool handles it) rather than tagging individual lines as they're
    # edited, which would have to survive every insert/delete/undo/redo
    # perfectly to stay accurate.
    def revised_line_indices(self):
        """Buffer indices whose content differs from self.revision_baseline
        -- i.e. what should carry a "*" mark right now. Empty whenever
        revision_color is still "White" (nothing has ever been locked in
        this session) even if revision_baseline happens to differ, so a
        freshly-opened file with no :revision run yet never shows marks.
        Cached against buffer_rev (like _heading_indices()) since this is
        called on every render() to draw the gutter mark."""
        if self.revision_color == "White" and not self.revision_history:
            return set()
        cached = self._revision_marks_cache
        if cached is not None and cached[0] == self.buffer_rev and cached[1] is self.revision_baseline:
            return cached[2]
        def key(line):
            return (line["type"], line["text"], bool(line.get("dual")), bool(line.get("centered")),
                    OMITTED_SCENE in line.get("annotations", ()))

        baseline_keys = [key(line) for line in self.revision_baseline]
        current_keys = [key(line) for line in self.buffer]
        sm = difflib.SequenceMatcher(a=baseline_keys, b=current_keys, autojunk=False)
        marks = set()
        for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
            if tag == "delete" and self.buffer:
                index = min(j1, len(self.buffer) - 1)
                if self.buffer[index].kind == "pagebreak":
                    # The removed rows were before the boundary, so use
                    # the preceding printed element on their original page.
                    previous = index - 1
                    while previous >= 0 and self.buffer[previous].kind != "pagebreak":
                        line = self.buffer[previous]
                        if line.kind != "note" and line.text.strip():
                            index = previous
                            break
                        previous -= 1
                marks.add(index)
            elif tag != "equal":
                marks.update(range(j1, j2))
        self._revision_marks_cache = (self.buffer_rev, self.revision_baseline, marks)
        return marks

    def _history_production(self):
        return {
            "flags": {str(slot): {key: value for key, value in flag.items()
                                 if key not in ("scene", "scene_heading", "source_signature")}
                      for slot, flag in getattr(self, "flags", {}).items()},
            "revision": {
                **self._current_revision_record(),
                **self._revision_set_options(),
            },
        }

    def _current_revision_record(self):
        return {
            "color": self.revision_color,
            "baseline": self.revision_baseline if self.revision_color != "White" or self.revision_history else [],
            "history": self.revision_history,
        }

    def _revision_set_options(self):
        active = getattr(self, "active_revision_set", None)
        return {"active": active, "sets": self.parked_revision_sets} if active is not None else {}

    def _restore_history_production(self, previous, next_state):
        if previous["flags"] != next_state["flags"]:
            self.flags = {int(slot): flag for slot, flag in next_state["flags"].items()}
        revision = next_state["revision"]
        if previous["revision"] != revision:
            self.revision_color = revision["color"]
            self.revision_baseline = revision["baseline"]
            self.revision_history = revision["history"]
            self.active_revision_set = revision.get("active")
            self.parked_revision_sets = revision.get("sets", {})
            self._revision_marks_cache = None

    def _record_revision_history(self, before, previous_title):
        after = self._history_production()["revision"]
        title = TitlePatch.between(previous_title, self.metadata)
        if before == after and not title.changes:
            return
        self.snapshot()
        patch = ProductionPatch("revision", copy.deepcopy(before), copy.deepcopy(after)) if before != after else None
        self._sync_current_undo_node(title if title.changes else None, patch)
        self._page_cache = (1, 1, float("-inf"))

    def lock_revision(self, color):
        """Lock the current buffer in as the new baseline and start
        tracking changes against it under `color` -- ':revision <color>'/
        ':revision next'. Everything that was marked "*" a moment ago
        goes back to unmarked (it's now *part of* this color's printing,
        not a change within it); new marks only appear for edits made
        from this point forward."""
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if color not in REVISION_COLORS:
            self.status = "Unknown revision color. Choose a standard production color."
            return
        before = self._history_production()["revision"]
        previous_title = dict(self.metadata)
        self._start_revision(color)
        self._record_revision_history(before, previous_title)
        # The history edge already records the new revision baseline.
        # Bump buffer_rev so the rendered marks are recomputed immediately.
        self.dirty = True
        self.buffer_rev += 1
        self.status = (f"Locked revision: {color}.  Changes from here on are "
                        f"marked with * (:revision to check status, "
                        f":revision history for the full log).")

    def _start_revision(self, color):
        self.revision_baseline = clean_buffer(self.buffer)
        self.revision_color = color
        entry = {"color": color, "date": date.today().isoformat()}
        self.revision_history = [*self.revision_history, entry]
        self.metadata["Revision"] = color
        self._revision_marks_cache = None

    def manage_revision_sets(self, arg):
        parts = (arg or "").split()
        active = getattr(self, "active_revision_set", None)
        parked = getattr(self, "parked_revision_sets", {})
        if parts == ["list"] or not parts:
            rows = [f"* {active or 'main'} ({self.revision_color})"]
            rows.extend(f"  {name} ({state['color']})" for name, state in sorted(parked.items()))
            self._show_readonly_rows("REVISION SETS", rows)
            return
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if len(parts) != 2 or parts[0] not in ("new", "use") or REVISION_SET_NAME.fullmatch(parts[1].lower()) is None:
            self.status = "Usage: :revset list | new NAME | use NAME"
            return
        action, name = parts[0], parts[1].lower()
        previous_name = active or "main"
        if name == previous_name:
            self.status = f"Already using revision set {name}."
            return
        if action == "new":
            if name in parked or len(parked) + 1 >= MAX_REVISION_SETS:
                self.status = "Choose a new revision set name within the stored-set limit."
                return
            selected = {"color": "White", "history": [], "baseline": []}
        elif name in parked:
            selected = parked[name]
        else:
            self.status = f"No revision set named {name}."
            return
        before = self._history_production()["revision"]
        previous_title = dict(self.metadata)
        self.parked_revision_sets = {key: value for key, value in parked.items() if key != name}
        self.parked_revision_sets[previous_name] = self._current_revision_record()
        self.active_revision_set = name
        self.revision_color = selected["color"]
        self.revision_history = selected["history"]
        self.revision_baseline = selected["baseline"]
        self._revision_marks_cache = None
        self.metadata["Revision Set"] = name
        if self.revision_color != "White" or self.revision_history:
            self.metadata["Revision"] = self.revision_color
        else:
            self.metadata.pop("Revision", None)
        self._record_revision_history(before, previous_title)
        self.dirty = True
        self.buffer_rev += 1
        self.status = f"Using revision set {name} ({self.revision_color})."

    def do_revision(self, arg=None):
        if not arg or not arg.strip():
            n = len(self.revised_line_indices())
            marked = f"  ({n} changed line(s) since lock)" if n else ""
            self.status = (f"Revision: {self.revision_color}{marked}   "
                            ":revision <color>|next|history|off")
            return
        a = arg.strip()
        al = a.lower()
        if al in ("history", "log"):
            self.show_revision_history()
            return
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if al in ("off", "none", "clear"):
            before = self._history_production()["revision"]
            previous_title = dict(self.metadata)
            self.revision_color = "White"
            self.revision_history = []
            self.revision_baseline = clean_buffer(self.buffer)
            self.metadata.pop("Revision", None)
            self._record_revision_history(before, previous_title)
            self._revision_marks_cache = None
            self.dirty = True
            self.buffer_rev += 1
            self.status = "Revision tracking cleared -- back to White (no marks)."
            return
        if al == "next":
            try:
                i = REVISION_COLORS.index(self.revision_color)
            except ValueError:
                i = 0
            # Wraps past Cherry back to Blue (index 1), never back to
            # White -- White only ever means "before the first lock".
            color = REVISION_COLORS[i + 1] if i + 1 < len(REVISION_COLORS) else REVISION_COLORS[1]
        else:
            match = next((c for c in REVISION_COLORS if c.lower() == al), None)
            color = match or a.title()
        self.lock_revision(color)

    def show_revision_history(self):
        if not self.revision_history:
            self.status = "No revisions locked yet -- still on White."
            return
        rows = [f"{i+1}. {e['color']}  --  {e['date']}"
                for i, e in enumerate(self.revision_history)]
        top = 0
        while True:
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            body_h = h - 4
            safe_addstr(self.stdscr, 1, 2,
                        f"REVISION HISTORY  (current: {self.revision_color})"
                        "  (j/k to scroll, Esc/q to close)",
                        curses.A_BOLD | self.pairs.get("accent", 0))
            top = max(0, min(top, max(0, len(rows) - body_h)))
            for i, line in enumerate(rows[top: top + body_h]):
                safe_addstr(self.stdscr, 3 + i, 2, line[: w - 3])
            self.stdscr.refresh()
            ch = read_key(self.stdscr)
            if ch in (27, ord("q")):
                return
            elif ch in (ord("j"), curses.KEY_DOWN):
                top += 1
            elif ch in (ord("k"), curses.KEY_UP):
                top = max(0, top - 1)

    # -- autosave / recovery ---------------------------------------------
    def maybe_autosave(self):
        """Best-effort periodic write to the recovery slot -- never touches
        the real file (only :w/:wq do that) and never raises, so a
        permissions hiccup or full disk can't interrupt editing."""
        if not self.dirty or self.readonly:
            return
        now = time.monotonic()
        if now - self.last_autosave < config.AUTOSAVE_INTERVAL:
            return
        self.last_autosave = now
        try:
            slot = getattr(self, "session_slot", self.recovery_path)
            if slot is None:
                return
            title_keys = self.cfg.get("prompts", {}).get("fields", [])
            state = make_state(self._flags_for_storage(None), self.revision_color,
                               self.revision_baseline, self.revision_history,
                               **self._revision_set_options())
            cursor = (self.cy, self.cx)
            signature = getattr(self, 'disk_signature', None)
            try:
                content, exact = verified_fountain_document(self.metadata, self.buffer, title_keys)
            except FountainFidelityError:
                if not is_bundle(slot):
                    raise
                write_raw_snapshot(slot, self.metadata, self.buffer, state, cursor, signature)
                self.status = "Emergency recovery saved; current edits cannot round-trip as Fountain."
                return
            if is_bundle(slot):
                if exact:
                    write_snapshot(slot, content, state, cursor, signature,
                                   element_ids=[element.element_id for element in self.buffer])
                else:
                    write_raw_snapshot(slot, self.metadata, self.buffer, state, cursor, signature)
            else:  # legacy API compatibility for callers supplying a bare editor
                atomic_write_text(slot, content)
                atomic_write_text(cursor_pos_path_for(slot), f"{self.cy},{self.cx}")
                save_state(slot, self._flags_for_storage(None), self.revision_color,
                           self.revision_baseline, self.revision_history, **self._revision_set_options())
                if slot == self.recovery_path and hasattr(self, 'state_signature'):
                    self.state_signature = digest(slot.with_suffix('.state.json'))
        except (OSError, UnicodeError, ValueError) as exc:
            self.status = f"Autosave failed: {exc}"

    def save_cursor_pos(self):
        """Best-effort write of the current cursor line/col next to
        self.recovery_path, so the next open of this file (recovery *or*
        a normal reopen -- see main()) can restore it. Never raises."""
        if self.recovery_path is None:
            return
        try:
            atomic_write_text(cursor_pos_path_for(self.recovery_path), f"{self.cy},{self.cx}")
        except OSError:
            pass

    def discard_recovery(self):
        """Drops the stale autosaved *content* now that the real file
        matches the buffer. Cursor position is intentionally left alone --
        callers that want it (re)persisted call save_cursor_pos()
        separately, e.g. right after this on a clean :q or right after
        re-keying self.recovery_path in save()."""
        slot = getattr(self, "session_slot", self.recovery_path)
        if slot is not None:
            paths = [slot]
            if slot != self.recovery_path:
                paths += [slot.with_suffix('.state.json'), cursor_pos_path_for(slot)]
            for path in paths:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

    # -- character rename sweep -------------------------------------------
    @staticmethod
    def _case_matched_replacement(matched_text, new_u):
        """`new_u` (already uppercase) reshaped to mirror the case pattern
        of `matched_text`, an individual prose match of the old name --
        ALL CAPS stays ALL CAPS, "Title Case"/"Sentence case" gets each
        word capitalized, anything else (all-lowercase, or genuinely mixed
        like "mAc") falls back to all-lowercase. Keeps a prose sweep from
        leaving a jarring "JOHN" or "MARK" behind mid-sentence just because
        the CHARACTER-cue form of the name is uppercase. This is a
        heuristic, not a grammar-aware rewrite -- unusual capitalization in
        the source prose can still come out wrong; re-check the result.
        """
        if matched_text.isupper():
            return new_u
        if matched_text[:1].isupper():
            return new_u.title()
        return new_u.lower()

    def rename_character(self, old, new, include_prose=False):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        old_u = old.strip().upper()
        new_u = new.strip().upper()
        if not old_u or not new_u:
            self.status = "Usage: :rename OLD NEW"
            return
        changed = history_buffer(self.buffer)
        count = 0
        for ln in changed:
            if ln["type"] != "character":
                continue
            base, ext = split_character_cue(ln["text"])
            if base.upper() == old_u:
                ln["text"] = new_u + (f" {ext}" if ext else "")
                count += 1

        prose_count = 0
        if include_prose:
            # Same line types :pdf char scopes an export by (ACTION +
            # DIALOGUE by default, configurable) -- see
            # character_export_settings()/scenes_matching_character() in
            # pdf_export.py, which this deliberately mirrors rather than
            # inventing its own notion of "prose".
            search_in, _aliases = character_export_settings(self.cfg)
            word_re = re.compile(r'\b' + re.escape(old_u) + r'\b', re.IGNORECASE)
            for ln in changed:
                if ln["type"] not in search_in:
                    continue
                new_text, n = word_re.subn(
                    lambda m: self._case_matched_replacement(m.group(0), new_u),
                    ln["text"])
                if n:
                    ln["text"] = new_text
                    prose_count += n

        if count == 0 and prose_count == 0:
            if include_prose:
                self.status = (f"No CHARACTER cues or prose mentions of "
                                f"'{old_u}' matched.")
            else:
                self.status = f"No CHARACTER cues matched '{old_u}'."
            return
        self.snapshot()
        self.document.buffer = ScreenplayBuffer.restore(changed)
        self.touch()
        if include_prose:
            self.status = (f"Renamed {count} cue(s) + {prose_count} prose "
                            f"mention(s): {old_u} -> {new_u}")
        else:
            self.status = f"Renamed {count} cue(s): {old_u} -> {new_u}"

    # -- last-of-type resume (":lc" / ":lh" / ":lt") ------------------------
    def insert_last_of_type(self, type_name):
        """Set the current (empty) line to `type_name`, filled with
        whichever line of that type was most recently used above the
        cursor -- quick way to resume the same speaker/location/transition
        without retyping it. Only acts on an empty line, so it never
        clobbers text you've already typed; use "o" (or accept the auto
        ":" prompt's default) to get an empty line first.

        - CHARACTER (":lc"): last speaker, stripped of any (V.O.)-style
          extension -- resuming dialogue after an action beat almost never
          wants to repeat the old extension verbatim.
        - HEADING (":lh") / TRANSITION (":lt"): last heading/transition
          text used verbatim -- handy for a quick INT./EXT. re-establish
          or a repeated "CUT TO:" without retyping or Tab-cycling.
        """
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        label = TYPE_LABELS[type_name]
        text = None
        for i in range(self.cy - 1, -1, -1):
            if self.buffer[i]["type"] == type_name:
                raw = self.buffer[i]["text"]
                text = split_character_cue(raw)[0] if type_name == "character" else raw
                break
        if not text:
            self.status = f"No earlier {label} found."
            return
        line = self.buffer[self.cy]
        if line["text"].strip():
            self.status = "Line isn't empty -- open a new line (o) first, then retry."
            return
        self.snapshot()
        line["type"] = type_name
        line["text"] = text
        self.cx = len(text)
        self.touch()
        self.mode = "INSERT"
        self.status = f"-- INSERT --  [{label}]  ({text})"

    # -- help screen ---------------------------------------------------
    def help_text(self):
        bindings = self.cfg["keybinds"]
        return [
            ("NORMAL MODE", None),
            *normal_rows(bindings),
            (f"N{bindings['jump_end']}", "With a numeric count, jump to scene N."),
            ("", None),
            ("INSERT MODE", None),
            ("Enter", "Start a new line or continue dialogue."),
            ("Tab", "Complete a character, scene heading or transition."),
            ("Esc", "Return to normal mode."),
            ("", None),
            ("INLINE STYLING", None),
            ("*text*", "Italic."),
            ("**text**", "Bold."),
            ("", None),
            ("SET ELEMENT TYPE", None),
            *((f":{bindings[kind]}", f"Set element to {TYPE_LABELS[kind]} and enter insert mode.")
              for kind in ELEMENT_BINDINGS),
            ("", None),
            ("COMMANDS", None),
            (":N", "Jump to line N."),
            *command_rows(self.cfg.get("command_aliases")),
        ]

    @staticmethod
    def _flatten_help_rows(rows, wrap_width):
        """Expand help_text()'s (left, desc) rows into one entry per
        actual *screen line*: a header, a blank spacer, a command's own
        first line, or one continuation line per extra line its
        description wraps to.

        show_help() used to scroll/page by *row* (`y = 2 + i` against
        `rows` directly) while a multi-line wrapped description actually
        draws several physical lines -- so the next row's `y` landed back
        on top of lines the previous entry's wrap loop had just written,
        corrupting (overlapping or blanking, depending on scroll offset)
        whatever both entries drew. Flattening first means `top`/`body_h`
        always index real screen lines 1:1, so scrolling can never land
        mid-entry or double up a line again."""
        flat = []
        for left, desc in rows:
            if desc is None:
                flat.append(("header", left, None))
            elif left == "":
                flat.append(("blank", "", None))
            else:
                wrapped = textwrap.wrap(desc, max(10, wrap_width)) or [""]
                flat.append(("cmd", left, wrapped[0]))
                for cont in wrapped[1:]:
                    flat.append(("cont", "", cont))
        return flat

    def show_help(self):
        rows = self.help_text()
        top = 0
        while True:
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            body_h = h - 3
            safe_addstr(self.stdscr, 0, 2,
                        "SCRIPTEE HELP  (j/k, arrows, or PgUp/PgDn to scroll, Esc/q to close)",
                        curses.A_BOLD | self.pairs.get("accent", 0))
            # Reflowed every frame (not cached) since `w` can change on a
            # terminal resize -- cheap either way, this screen is a
            # couple hundred short strings.
            flat = self._flatten_help_rows(rows, w - 26)
            top = max(0, min(top, max(0, len(flat) - body_h)))
            visible = flat[top: top + body_h]
            for i, (kind, left, desc) in enumerate(visible):
                y = 2 + i
                if kind == "header":
                    safe_addstr(self.stdscr, y, 2, left, curses.A_BOLD)
                elif kind == "blank":
                    continue
                elif kind == "cmd":
                    safe_addstr(self.stdscr, y, 2, left, curses.A_BOLD)
                    safe_addstr(self.stdscr, y, 20, desc)
                else:  # "cont" -- wrapped continuation line, no left label
                    safe_addstr(self.stdscr, y, 20, desc)
            self.stdscr.refresh()
            ch = read_key(self.stdscr)
            if ch in (27, ord("q")):
                return
            elif ch in (ord("j"), curses.KEY_DOWN):
                top += 1
            elif ch in (ord("k"), curses.KEY_UP):
                top = max(0, top - 1)
            elif ch == curses.KEY_NPAGE:
                top += body_h
            elif ch == curses.KEY_PPAGE:
                top = max(0, top - body_h)

    # -- main loop -----------------------------------------------------
    def run(self):
        curses.curs_set(1)
        self.stdscr.timeout(1000)  # wake periodically (getch -> -1) for autosave
        while True:
            self.render()
            ch = read_key(self.stdscr)
            self.maybe_autosave()
            if ch == -1:
                continue
            result = self.dispatch_key(ch)
            if result == "QUIT":
                return None
            if isinstance(result, tuple) and result[0] == "OPEN":
                # ':o' picked a different file -- hand it back up to
                # main()'s loop, which re-runs open_and_run() on it. Don't
                # try to swap self.buffer/self.filepath in place here: a
                # fresh Editor (and a fresh open_and_run(), which also
                # handles the newer-autosave-than-saved-file prompt) is
                # simpler and less error-prone than resetting every bit of
                # this instance's state by hand.
                return result

    def dispatch_key(self, ch):
        recording = self.macro_recording
        if recording is not None:
            if len(recording[1]) >= 10000:
                self._stop_macro()
            else:
                if self.mode == "NORMAL" and ch == self.key("command"):
                    self._macro_command_start = len(recording[1])
                recording[1].append(ch)
        if self.mode == "NORMAL":
            return self.handle_normal(ch)
        if self.mode == "INSERT":
            return self.handle_insert(ch)
        if self.mode == "COMMAND":
            result = self.handle_command_key(ch)
            if self.mode != "COMMAND":
                self._macro_command_start = None
            return result
        if self.mode == "SEARCH":
            return self.handle_search_key(ch)
        if self.mode == "VISUAL":
            return self.handle_selection(ch)

    # -- normal mode -----------------------------------------------------
    def handle_normal(self, ch):
        line = self.buffer[self.cy]
        # Any keypress consumes/resets a pending multi-key sequence (e.g. the
        # first "d" of "dd") unless the branch below explicitly re-arms it.
        # Previously this reset only happened on an *unhandled* key, so a
        # stray "d" followed by unrelated navigation/insert keys could leave
        # pending_key stuck at "d" and cause a later, unrelated "d" press to
        # silently delete the current line. See tests/test_scriptee.py.
        pending = self.pending_key
        self.pending_key = None

        # Digits (outside of a ':' command) accumulate as a count prefix
        # for "G" -- e.g. "12G" jumps to scene 12. Anything else clears a
        # half-typed count instead of leaving it to silently apply to some
        # later, unrelated "G" press.
        if ord("0") <= ch <= ord("9"):
            if len(self.count_buffer) < 9:
                self.count_buffer += key_character(ch)
            return
        count_str, self.count_buffer = self.count_buffer, ""

        if ch == 27:  # ESC
            self.status = "-- NORMAL --"
            return
        if pending == "delete_line" and self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if pending in LINE_CHORDS and ch == ord(normal_sequence(self.cfg["keybinds"], pending)[-1]):
            self._complete_line_chord(pending)
            return
        if ch == self.key("command"):
            self.mode = "COMMAND"
            self.cmdline = ""
            return
        if ch == self.key("search"):
            self.mode = "SEARCH"
            self.cmdline = ""
            return
        if ch == self.key("next_match"):
            if getattr(self, "regex_search", None) is not None:
                self._next_regex_match(repeat=True)
                return
            if self.search_term:
                self.jump_to_next_match()
                return
        if ch == self.key("jump_end"):
            # Jump-to-scene-number: "<N>" + this key jumps to scene N
            # (gutter numbering); the bare key with no count jumps to the
            # last line, matching vim's usual meaning for an uncounted G.
            if count_str:
                self.jump_to_scene(int(count_str))
            else:
                self.cy = len(self.buffer) - 1
                self.cx = 0
            return
        if ch == self.key("toggle_readonly") and self.readonly:
            if getattr(self, "macro_recording", None) or getattr(self, "macro_playing", False):
                self.status = "Finish the macro before enabling editing."
                return
            self.readonly = False
            self.status = "-- EDITING ENABLED --"
            return
        if self.readonly and (ch == self.ctrl_key("redo")
                              or any(ch == self.key(action) for action in NORMAL_EDIT_ACTIONS)):
            self.status = "Read-only -- press 'e' to enable editing."
            return
        for action in LINE_CHORDS:
            if ch == self.key(action):
                self.pending_key = action
                return
        if ch == self.key("repeat"):
            if self.last_command is None:
                self.status = "No previous command to repeat."
            else:
                self.execute_command(self.last_command, from_repeat=True)
            return
        if ch == self.key("dual_dialogue"):
            self.toggle_dual_dialogue()
            return
        if ch == self.key("insert_before"):
            self.snapshot()
            self.mode = "INSERT"
            self.status = "-- INSERT --"
            return
        if ch == self.key("insert_after"):
            self.snapshot()
            self.cx = min(self.cx + 1, len(line["text"]))
            self.mode = "INSERT"
            self.status = "-- INSERT --"
            return
        if ch == self.key("open_below"):
            self.snapshot()
            self.open_new_line(self.cy + 1, line["type"], "")
            return
        if ch == self.key("open_above"):
            self.snapshot()
            self.buffer.insert(self.cy, {"type": "action", "text": ""})
            self.cx = 0
            self.mode = "INSERT"
            self.status = "-- INSERT --"
            # Same cache-invalidation requirement as open_new_line() -- "O"
            # inserts above the cursor, which was the other crash path
            # (open_new_line() covers "o" and Enter, but "O" builds its
            # buffer entry inline and was missing this).
            self.touch()
            return
        if ch == self.key("blank_line"):
            self.insert_blank_line()
            return
        if ch == self.key("move_left"):
            self.cx = max(0, self.cx - 1)
            return
        if ch == self.key("move_right"):
            self.cx = min(len(line["text"]), self.cx + 1)
            return
        if ch == self.key("move_down"):
            self._move_visual_row(1)
            return
        if ch == self.key("move_up"):
            self._move_visual_row(-1)
            return
        if ch == self.key("delete_char"):
            t = line["text"]
            if issued_note(line) or locked_page_label(line) or self.cx >= self._scene_text_end(line):
                return
            if self.cx < len(t):
                self.snapshot()
                line["text"] = t[: self.cx] + t[self.cx + 1:]
                self.touch()
            return
        if ch == self.key("undo"):
            self.undo()
            return
        if ch == self.ctrl_key("redo"):
            self.redo()
            return
        if ch == self.key("paste_after"):
            self.paste_lines(self.cy + 1)
            return
        if ch == self.key("paste_before"):
            self.paste_lines(self.cy)
            return

    def _complete_line_chord(self, action):
        self.copy_lines(self.cy, self.cy + 1, delete=action == "delete_line")

    def paste_lines(self, start):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if self.register is None:
            self.status = "Nothing yanked or deleted yet."
            return
        lines = [self.register] if isinstance(self.register, Mapping) else self.register
        self.insert_elements(start, lines)

    def insert_elements(self, start, lines):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        self.snapshot()
        self.buffer[start:start] = lines
        self.cy, self.cx = start, 0
        self.touch()
        self.status = f"Pasted {len(lines)} line(s)."

    _SLOT_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}")

    def manage_register(self, arg):
        parts = (arg or "").split()
        if parts == ["list"]:
            self._show_readonly_rows("REGISTERS", sorted(self.named_registers) or ["No named registers."])
        elif (len(parts) != 2 or parts[0] not in ("save", "use")
              or not self._SLOT_NAME.fullmatch(parts[1])):
            self.status = "Usage: :register save NAME | use NAME | list"
        elif parts[0] == "save":
            if self.register is None:
                self.status = "Yank or delete lines before saving a register."
            else:
                self.named_registers[parts[1]] = copy.deepcopy(self.register)
                self.status = f"Saved register {parts[1]}."
        elif parts[1] in self.named_registers:
            self.register = copy.deepcopy(self.named_registers[parts[1]])
            self.status = f"Using register {parts[1]}."
        else:
            self.status = f"No register named {parts[1]}."

    def manage_macro(self, arg):
        parts = (arg or "").split()
        if parts == ["stop"]:
            if self.macro_recording is None:
                self.status = "No macro is recording."
            else:
                self._stop_macro(self._macro_command_start)
            return
        if (len(parts) != 2 or parts[0] not in ("record", "play")
                or not self._SLOT_NAME.fullmatch(parts[1])):
            self.status = "Usage: :macro record NAME | stop | play NAME"
            return
        action, name = parts
        if self.macro_playing or self.macro_recording is not None:
            self.status = "Stop the active macro first."
            return
        if action == "record":
            self.macro_recording = (name, [])
            self._macro_command_start = None
            self.status = f"Recording {name}. Use :macro stop to finish."
            return
        if name not in self.macros:
            self.status = f"No macro named {name}."
            return
        self.macro_playing = True
        try:
            for key in self.macros[name]:
                self.dispatch_key(key)
        finally:
            self.macro_playing = False

    def _stop_macro(self, stop=None):
        name, keys = self.macro_recording
        self.macros[name] = tuple(keys[:stop])
        self.macro_recording = None
        self._macro_command_start = None
        self.status = f"Recorded macro {name} with {len(self.macros[name])} keys."

    def use_clipboard(self, arg):
        parts = (arg or "").split()
        settings = self.cfg.get("clipboard", {})
        try:
            if parts == ["paste"]:
                if self.readonly:
                    self.status = "Read-only -- press 'e' to enable editing."
                    return
                content = clipboard_text(settings)
                if not content.strip():
                    self.status = "The clipboard has no text."
                    return
                fields, elements = from_fountain(content, self.cfg["prompts"]["fields"])
                if fields:
                    self.status = "Clipboard contains a Fountain title page. Copy body elements only."
                    return
                self.insert_elements(self.cy + 1, elements)
            elif 1 <= len(parts) <= 2 and parts[0] == "copy":
                source = self.register if len(parts) == 1 else self.named_registers.get(parts[1])
                if source is None:
                    self.status = "No lines in that register."
                    return
                lines = [source] if isinstance(source, Mapping) else source
                clipboard_text(settings, verified_fountain({}, lines))
                self.status = f"Copied {len(lines)} line(s) to the clipboard."
            else:
                self.status = "Usage: :clipboard copy [NAME] | paste"
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.status = f"Clipboard failed: {exc}"

    def copy_lines(self, start, stop, *, delete=False):
        if delete and self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        lines = self.buffer[start:stop]
        if delete and any(self._protected_element(line) for line in lines):
            self.status = "Selection includes an issued boundary. Use :sceneomit or unlock it first."
            return
        lines = copy.deepcopy(lines)
        self.register = lines[0] if len(lines) == 1 else lines
        if delete:
            self.snapshot()
            if stop - start == len(self.buffer):
                self.buffer[:] = [{"type": "action", "text": ""}]
            else:
                del self.buffer[start:stop]
            self.cy, self.cx = min(start, len(self.buffer) - 1), 0
            self.touch()
        self.status = f"{'Deleted' if delete else 'Yanked'} {len(lines)} line(s)."

    def start_selection(self, arg=None):
        if arg:
            match = re.fullmatch(r"([0-9]{1,9})(?:-([0-9]{1,9}))?", arg)
            if not match:
                self.status = "Usage: :select [N[-M]]"
                return
            start = int(match[1])
            end = int(match[2] or start)
            if not 1 <= min(start, end) <= max(start, end) <= len(self.buffer):
                self.status = "Selection is outside the screenplay."
                return
            anchor = start - 1
            self.cy, self.cx = end - 1, 0
        else:
            anchor = self.cy
        self.selection_anchor = anchor
        self.mode = "VISUAL"
        self.status = (
            f"Select lines with arrows or {chr(self.key('move_up'))}/{chr(self.key('move_down'))}. "
            f"{chr(self.key('yank_line'))} copies, {chr(self.key('delete_line'))} deletes, Esc cancels."
        )

    def selection_bounds(self):
        if self.mode != "VISUAL" or self.selection_anchor is None:
            return range(0)
        start, end = sorted((self.selection_anchor, self.cy))
        return range(start, end + 1)

    def handle_selection(self, ch):
        if ch == 27:
            self.mode, self.selection_anchor = "NORMAL", None
            self.status = "-- NORMAL --"
        elif ch in (curses.KEY_UP, self.key("move_up"), curses.KEY_DOWN, self.key("move_down")):
            self.cy += -1 if ch in (curses.KEY_UP, self.key("move_up")) else 1
            self.clamp_cursor()
        elif ch in (self.key("yank_line"), self.key("delete_line")):
            selected = self.selection_bounds()
            delete = ch == self.key("delete_line")
            if delete and self.readonly:
                self.status = "Read-only -- press 'e' to enable editing."
                return
            if selected:
                self.copy_lines(selected.start, selected.stop, delete=delete)
            self.mode, self.selection_anchor = "NORMAL", None

    _WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")

    def move_text(self, motion):
        if motion in ("home", "end"):
            self.cx = len(self.buffer[self.cy].text) if motion == "end" else 0
            self.status = ""
            return
        if motion not in ("word", "backword", "wordend"):
            self.status = "Usage: :move word | backword | wordend | home | end"
            return
        backward = motion == "backword"
        indices = range(self.cy, -1, -1) if backward else range(self.cy, len(self.buffer))
        for index in indices:
            matches = self._WORD.finditer(self.buffer[index].text)
            if backward:
                matches = reversed(list(matches))
            for match in matches:
                column = match.end() - 1 if motion == "wordend" else match.start()
                if index != self.cy or (column < self.cx if backward else column > self.cx):
                    self.cy, self.cx = index, column
                    self.status = ""
                    return
        self.status = "No further word in that direction."

    def select_text_object(self, kind):
        start = stop = self.cy
        if kind == "scene":
            bounds = next(((lo, hi) for lo, hi in scene_bounds(self.buffer) if lo <= self.cy < hi), None)
            if bounds is None:
                self.status = "Cursor is outside a scene."
                return
            start, stop = bounds[0], bounds[1] - 1
        elif kind == "speech":
            while start > 0 and self.buffer[start].kind in ("dialogue", "parenthetical"):
                start -= 1
            if self.buffer[start].kind != "character":
                self.status = "Cursor is outside a speech."
                return
            stop = start
            while stop + 1 < len(self.buffer) and self.buffer[stop + 1].kind in ("dialogue", "parenthetical"):
                stop += 1
        elif kind == "action":
            if self.buffer[start].kind != "action" or not self.buffer[start].text.strip():
                self.status = "Cursor is outside a non-empty action paragraph."
                return
            while start > 0 and self.buffer[start - 1].kind == "action" and self.buffer[start - 1].text.strip():
                start -= 1
            while stop + 1 < len(self.buffer) and self.buffer[stop + 1].kind == "action" and self.buffer[stop + 1].text.strip():
                stop += 1
        else:
            self.status = "Usage: :object scene | speech | action"
            return
        self.start_selection(f"{start + 1}-{stop + 1}")

    def _move_visual_row(self, delta):
        """Move the cursor one *visual* (wrapped) row up (delta=-1) or
        down (delta=+1) -- staying inside the current logical line if it
        has another wrapped row in that direction, and only crossing into
        the next/previous logical line once the current one's rows are
        exhausted.

        Before this, "down"/"up" just did cy += delta -- always jumping
        straight to the next *logical* buffer entry regardless of how
        many rows the current line wrapped to. A two-row ACTION line's
        second row was never a landing spot for j/k or the arrow keys at
        all: pressing down from the first row jumped clean over it into
        whatever came next (often a much shorter CHARACTER/DIALOGUE
        line), which is also what made further typing right after land
        somewhere other than where it visually looked like the cursor
        was.

        Horizontal position is preserved by *visual column* (using
        cursor_position()/raw_cx_for_visual(), the same row/col math
        render() itself uses to draw the terminal cursor), not raw
        character offset -- so moving down from column 12 of a wrapped
        row lands on column 12 of the next row (clamped to its length),
        the way any normal text editor's up/down does.
        """
        line = self._display_element(self.buffer[self.cy])
        width = WRAP_WIDTH.get(line["type"], 60)
        row, col = cursor_position(line, width, self.cx)
        n_rows = len(wrapped_lines_for(line, width))
        target_row = row + delta

        if 0 <= target_row < n_rows:
            # Another wrapped row of this same logical line -- land there.
            self.cx = raw_cx_for_visual(line, width, target_row, col)
            return

        new_cy = self.cy + delta
        if new_cy < 0 or new_cy >= len(self.buffer):
            return  # already at the very top/bottom of the document
        self.cy = new_cy
        new_line = self._display_element(self.buffer[self.cy])
        new_width = WRAP_WIDTH.get(new_line["type"], 60)
        new_rows = wrapped_lines_for(new_line, new_width)
        # Moving down lands on the new line's *first* row; moving up
        # lands on its *last* row -- exactly like moving up/down through
        # a wrapped paragraph in any other editor, rather than always
        # landing on row 0 regardless of direction.
        landing_row = 0 if delta > 0 else len(new_rows) - 1
        self.cx = raw_cx_for_visual(new_line, new_width, landing_row, col)

    # -- insert mode -----------------------------------------------------
    def handle_insert(self, ch):
        if self.readonly:
            self.mode = "NORMAL"
            self.status = "Read-only -- press 'e' to enable editing."
            return
        line = self.buffer[self.cy]
        t = line.text
        if issued_note(line) or locked_page_label(line):
            self.mode = "NORMAL"
            self.status = "Issued page markers are edited through :scriptlock or :pagelock."
            return
        text_end = self._scene_text_end(line)
        self.cx = min(self.cx, text_end)
        if ch != 9:
            # Any key other than Tab breaks a Tab-cycle in progress, so the
            # next Tab press starts a fresh completion from scratch.
            self._tab_state = None
        if ch == 27:
            self.mode = "NORMAL"
            self.status = "-- NORMAL --"
            self._number_new_scene()
            return
        if ch == 9:
            if text_end != len(t):
                return
            self.handle_tab_complete()
            return
        if ch in (curses.KEY_ENTER, 10, 13):
            if self._protected_element(line):
                if line.kind == "heading":
                    self.open_new_line(self.cy + 1, line.kind, "")
                else:
                    self.status = "Use the open-below binding to keep the locked page boundary intact."
                return
            self.snapshot()
            before, after = t[: self.cx], t[self.cx:]
            line.text = before
            self.open_new_line(self.cy + 1, line.kind, after)
            # open_new_line() itself calls touch() now (it has to, for the
            # "o"/"O" NORMAL-mode paths too) -- also touch() here since the
            # current line's text was just split/shortened, a real edit in
            # its own right.
            self.touch()
            return
        if ch in (curses.KEY_BACKSPACE, 127, 8):
            if self.cx == 0 and self.cy == 0:
                return
            if self.cx > 0:
                line.text = t[: self.cx - 1] + t[self.cx:]
                self.cx -= 1
            elif self.cy > 0:
                prev = self.buffer[self.cy - 1]
                if self._protected_element(line) or self._protected_element(prev):
                    self.status = "Cannot join across an issued scene or page boundary."
                    return
                self.cx = len(prev.text)
                prev.text += t
                if line.annotations:
                    prev["annotations"] = prev.annotations + line.annotations
                    prev.pop("source_text", None)
                del self.buffer[self.cy]
                self.cy -= 1
            self.touch()
            return
        if ch == curses.KEY_LEFT:
            self.cx = max(0, self.cx - 1)
            return
        if ch == curses.KEY_RIGHT:
            self.cx = min(text_end, self.cx + 1)
            return
        if ch == curses.KEY_UP:
            self._move_visual_row(-1)
            return
        if ch == curses.KEY_DOWN:
            self._move_visual_row(1)
            return
        if is_printable_char(ch):
            c = key_character(ch)
            if c.isalpha() and c.islower() and self._autocap_letter(self.cy, self.cx):
                c = c.upper()
            line.text = t[: self.cx] + c + t[self.cx:]
            self.cx += 1
            self.touch()
            return

    # -- auto-capitalization -------------------------------------------
    # After ". "/"! "/"? " (or at the start of a line that continues one
    # that just ended that way), the next letter typed starts a new
    # sentence, so capitalize it automatically instead of making the
    # writer reach for Shift every time.
    SENTENCE_ENDERS = (".", "!", "?")

    def _autocap_letter(self, cy, cx):
        """Whether a letter about to be typed at (cy, cx) should be
        upper-cased because it starts a new sentence. Only applies to
        freeform prose types (action/dialogue/parenthetical) --
        heading/character/transition/shot are rendered upper-case
        regardless of what's typed, so capitalization there is moot."""
        line = self.buffer[cy]
        if line["type"] in UPPERCASE_TYPES:
            return False
        before = line["text"][:cx]
        stripped = before.rstrip(" ")
        if stripped:
            # Only counts if at least one space separates the sentence-
            # ender from the cursor (". " not just "." with nothing after).
            return stripped[-1] in self.SENTENCE_ENDERS and stripped != before
        # Nothing but spaces (or nothing at all) before the cursor -- this
        # is effectively the start of the line, so a new-line-after-a-
        # full-stop (via Enter) should still capitalize: look at how the
        # previous line (same type) ended instead.
        if cy == 0:
            return False
        prev = self.buffer[cy - 1]
        if prev["type"] != line["type"]:
            return False
        prev_stripped = prev["text"].rstrip(" ")
        return bool(prev_stripped) and prev_stripped[-1] in self.SENTENCE_ENDERS

    # -- new-line creation (Enter / "o") -----------------------------------
    # Enter/`o` always just opens the new line and drops straight into
    # INSERT -- no popup, no guessing prompt. Continuing dialogue
    # (character/parenthetical/dialogue -> dialogue) picks DIALOGUE;
    # anything else defaults to ACTION. If that default isn't what you
    # want, `:` + a type letter (h/a/c/d/p/s/t) in NORMAL mode changes the
    # current line's type -- that's the only place element type changes
    # happen, so Enter never surprises you or interrupts typing.
    def open_new_line(self, index, prev_type, text):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if text:
            # There's already-written text being carried onto the new line
            # (e.g. Enter pressed mid-line, or at the very start of a line,
            # just to open up spacing on a rewrite) -- that's pre-existing
            # content, not a fresh element starting from nothing, so keep
            # its original type instead of guessing the next one. The
            # NEXT_TYPE_ON_ENTER guess is only useful when the line being
            # opened is genuinely blank/unwritten.
            new_type = prev_type
        else:
            new_type = NEXT_TYPE_ON_ENTER.get(prev_type, "action")
        self.buffer.insert(index, {"type": new_type, "text": text})
        self.cy = index
        self.cx = len(text)
        self.mode = "INSERT"
        self.status = "-- INSERT --"
        # touch() here (not left to callers) is what caught the crash below
        # -- inserting a line shifts the buffer index of everything after
        # it, which invalidates any buffer_rev-keyed cache (scene-heading
        # positions, autocomplete candidates, page numbers) even though no
        # *text* changed. Skipping this is exactly what let "o"/"O" above
        # an existing heading crash render() with "ValueError: x not in
        # list" -- the heading-index cache still pointed at the heading's
        # old (pre-insert) position.
        self.touch()

    def insert_blank_line(self):
        """Bare NORMAL-mode 'blank_line' key -- insert an empty ACTION
        line below the cursor and move onto it, staying in NORMAL mode
        throughout. Deliberately the odd one out next to open_below/
        open_above ("o"/"O"), which both drop into INSERT: this is for
        just opening up a gap (e.g. spacing before a new scene) without
        being dumped into typing afterward. Enter, in INSERT mode, already
        opens a new line of its own (see handle_insert()) -- this is the
        NORMAL-mode equivalent of that for when you don't want to type
        anything yet.

        Always ACTION regardless of the current line's type, unlike
        open_new_line()'s NEXT_TYPE_ON_ENTER guess -- a bare spacer line
        isn't "continuing" whatever element the cursor happened to be on,
        so there's no type worth guessing at."""
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        self.snapshot()
        self.buffer.insert(self.cy + 1, {"type": "action", "text": ""})
        self.cy += 1
        self.cx = 0
        self.status = "Blank line added."
        # Same cache-invalidation requirement as open_new_line()/"O" --
        # inserting a line shifts every buffer index after it, which
        # invalidates buffer_rev-keyed caches (heading positions,
        # autocomplete, page numbers) even though no line's own text
        # changed.
        self.touch()

    # -- tab autocomplete ----------------------------------------------
    AUTOCOMPLETE_TYPES = ("character", "heading", "transition")
    BUILTIN_TRANSITIONS = TRANSITION_KEYWORDS

    def autocomplete_candidates(self, t):
        # Cached per element type, invalidated whenever the buffer actually
        # changes (buffer_rev). Tab-cycling itself doesn't recompute (see
        # handle_tab_complete's _tab_state short-circuit); this cache is what
        # keeps a *fresh* Tab press cheap on long scripts too, since it
        # otherwise re-scanned every line in the document from scratch.
        cached = self._autocomplete_cache.get(t)
        if cached is not None and cached[0] == self.buffer_rev:
            return cached[1]
        seen = []
        if t == "character":
            for ln in self.buffer:
                if ln["type"] == "character":
                    base, _ = split_character_cue(ln["text"])
                    if base and base not in seen:
                        seen.append(base)
        elif t == "heading":
            for ln in self.buffer:
                if ln["type"] == "heading" and ln["text"] and ln["text"] not in seen:
                    seen.append(ln["text"])
        elif t == "transition":
            for b in self.BUILTIN_TRANSITIONS:
                seen.append(b)
            for ln in self.buffer:
                if ln["type"] == "transition" and ln["text"] and ln["text"].upper() not in seen:
                    seen.append(ln["text"].upper())
        self._autocomplete_cache[t] = (self.buffer_rev, seen)
        return seen

    def handle_tab_complete(self):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        line = self.buffer[self.cy]
        t = line["type"]
        if t not in self.AUTOCOMPLETE_TYPES:
            return
        if self._tab_state and self._tab_state["cy"] == self.cy:
            state = self._tab_state
        else:
            prefix = line["text"][: self.cx].strip().upper()
            candidates = self.autocomplete_candidates(t)
            matches = [c for c in candidates if c.upper().startswith(prefix)] if prefix \
                else candidates
            if not matches:
                self.status = "No autocomplete matches."
                return
            state = {"cy": self.cy, "prefix": line["text"][: self.cx],
                      "suffix": line["text"][self.cx:], "matches": matches, "idx": -1}
        state["idx"] = (state["idx"] + 1) % len(state["matches"])
        chosen = state["matches"][state["idx"]]
        line["text"] = chosen + state["suffix"]
        self.cx = len(chosen)
        self.touch()
        self._tab_state = state
        self.status = f"[{state['idx']+1}/{len(state['matches'])}] Tab to cycle"

    # -- command mode ------------------------------------------------------
    def handle_command_key(self, ch):
        if ch == 27:
            self.mode = "NORMAL"
            return
        if ch in (curses.KEY_ENTER, 10, 13):
            self.mode = "NORMAL"
            cmd = self.cmdline.strip()
            return self.execute_command(cmd)
        if ch in (curses.KEY_BACKSPACE, 127, 8):
            if self.cmdline:
                self.cmdline = self.cmdline[:-1]
            else:
                # Backspacing on an empty ":" prompt backs all the way out
                # to NORMAL instead of sitting there doing nothing -- so a
                # stray/accidental ":" is as easy to back out of as it was
                # to get into.
                self.mode = "NORMAL"
            return
        if is_printable_char(ch):
            self.cmdline += key_character(ch)

    def execute_command(self, cmd, from_repeat=False):
        if not cmd.strip():
            return
        if not from_repeat:
            # Remember this for "." (repeat last command) in NORMAL mode.
            # Recorded here rather than at the call site so every path that
            # runs a command -- typed, or the auto ":" prompt after Enter --
            # updates it uniformly.
            self.last_command = cmd
        parts = cmd.split(maxsplit=1)
        head = parts[0]
        arg = parts[1] if len(parts) > 1 else None

        aliases = self.cfg.get("command_aliases")
        command = command_for(head, aliases)
        if getattr(self, "macro_recording", None) or getattr(self, "macro_playing", False):
            allowed = {"dual", "find", "fuzzy", "macro", "move", "object", "scene", "select"}
            if command is not None and command.name not in allowed:
                self.status = "Finish the macro before running this command."
                return
        if self.readonly and (self.type_for_key(head) or requires_edit(head, arg, aliases)):
            self.status = "Read-only -- press 'e' to enable editing."
            return

        type_name = self.type_for_key(head)
        if type_name:
            if type_name != self.buffer[self.cy].kind and self._protected_element(self.buffer[self.cy]):
                self.status = "Unlock the element before changing its type."
                return
            self.snapshot()
            self.buffer[self.cy].kind = type_name
            # touch() bumps buffer_rev (not just self.dirty) -- required
            # because scene_number_at()/_heading_indices() and the Tab
            # autocomplete cache are keyed on buffer_rev to avoid rescanning
            # the whole buffer every render/keystroke. Previously this set
            # the type in place without touching buffer_rev, so e.g. typing
            # ":h" on a line right after a transition left the heading-index
            # cache stale (it didn't know about the new heading yet) --
            # render() then called scene_number_at() on a line that
            # "_heading_indices().index(line_index)" couldn't find,
            # crashing with ValueError. It also meant a type-only edit
            # (with no text change) never marked the file dirty, so :h/:a/
            # etc. on existing text could silently go unsaved.
            self.touch()
            # Drop straight into INSERT, cursor at end of whatever text is
            # already on the line -- same as Enter/"o" opening a new line.
            # Previously this left mode at NORMAL (set by handle_command_key
            # just before calling us), so the very next keystrokes were
            # parsed as NORMAL-mode commands instead of typed text: e.g.
            # typing "Vikranth" right after ":a" fed 'V' to NORMAL (no
            # binding, silently dropped) then 'i' to NORMAL (which *enters*
            # INSERT rather than inserting the letter), and only "kranth"
            # actually landed in the buffer. Auto-entering INSERT here
            # closes that gap -- no dropped keys, and no extra "i"/"a"
            # press needed to keep typing after a type-switch.
            self.cx = len(self.buffer[self.cy]["text"])
            self.mode = "INSERT"
            self.status = f"-- INSERT -- ({TYPE_LABELS[type_name]})"
            return

        if command is not None:
            result = command.invoke(self, arg)
            return result if isinstance(result, (str, tuple)) else None
        if head.isdecimal():
            if len(head) > 9:
                self.status = "Line number has too many digits."
                return
            self.cy = max(0, min(int(head) - 1, len(self.buffer) - 1))
            self.cx = 0
            return
        self.status = f"Unknown command: {cmd}"

    def _command_quit(self, head, _arg):
        if self.dirty and head == "q":
            # vim-style refusal: a bare ":q" with unsaved changes does
            # nothing but tell you so -- ":q!" (below) is the explicit
            # override. Autosave already covers the crash/kill case
            # (see config.AUTOSAVE_INTERVAL), but a screenplay editor whose
            # whole premise is "never lose the user's words" shouldn't
            # let a reflexive ":q" throw away in-progress edits with
            # zero friction, especially since the buffer may hold up
            # to ~15s of changes newer than the last autosave snapshot.
            self.status = ("No write since last change "
                            "(:w to save, or :q! to discard changes)")
            return
        if head == "q!" and self.dirty:
            self.discard_recovery()
        if not self.dirty:
            # No unsaved changes -- any lingering recovery *content*
            # (e.g. from a previous crashed session on this same file)
            # is stale now that the real file already matches the
            # buffer. Cursor position is still worth keeping, though,
            # so the next open of this file resumes here.
            self.save_cursor_pos()
        return "QUIT"

    def _command_write_quit(self, arg):
        if self.save(arg):
            return "QUIT"

    def _command_open(self, head, _arg):
        if self.dirty and head == "o":
            self.status = "Unsaved changes -- :w first, or :o! to discard."
            return
        # Browse for another screenplay to open without leaving the
        # app. Delegates to the same file-picker used at startup --
        # 'q' there cancels back into *this* running editor (run()
        # just keeps looping and re-renders it) rather than quitting
        # Scriptee, since we're mid-session here, not at the start
        # menu.
        path = open_file_screen(self.stdscr, self.cfg)
        self.stdscr.clear()
        if not path:
            self.status = "Ready."
            return
        if head == "o!":
            self.discard_recovery()
        return ("OPEN", path)

    def _command_rename(self, arg):
        # shlex.split() (not a plain str.split()) so multi-word names
        # can be quoted, e.g. :rename "OLD MAN" "YOUNG MAN" -- a bare
        # arg.split() != 2 check rejected any character name with a
        # space in it (very common: "OLD MAN", "YOUNG SARAH", "AGENT
        # SMITH", ...), even though rename_character() itself has
        # always been able to match and replace a multi-word cue fine.
        try:
            parts = shlex.split(arg) if arg else []
        except ValueError:
            parts = []  # unbalanced quotes
        # Optional trailing "--all"/"-a" flag: also sweep name
        # mentions in ACTION/DIALOGUE prose, not just CHARACTER cues.
        # Checked/stripped before the arg-count check below so
        # ":rename OLD NEW --all" doesn't get mistaken for the
        # too-many-arguments case.
        include_prose = False
        if parts and parts[-1].lower() in ("--all", "-a"):
            include_prose = True
            parts = parts[:-1]
        if len(parts) != 2:
            self.status = ('Usage: :rename OLD NEW [--all]  '
                            '(quote multi-word names, e.g. '
                            ':rename "OLD MAN" "YOUNG MAN"; --all also '
                            'renames prose mentions, not just cues)')
            return
        old, new = parts
        self.rename_character(old, new, include_prose=include_prose)
        return

    def _command_insert_annotation(self, head, arg):
        self.snapshot()
        entry = {"type": "note", "text": "[[" + (arg or "") + "]]"} if head == "note" else {"type": "pagebreak", "text": "==="}
        self.buffer.insert(self.cy + 1, entry)
        self.cy += 1
        self.cx = 0
        self.touch()
        self.status = "Inserted non-printing note." if head == "note" else "Inserted forced page break."
        return

    def _apply_locks(self, staged, status, *, color=None):
        try:
            validate_issued_script(staged)
            verified_fountain(self.metadata, staged, self.cfg["prompts"]["fields"])
        except (ValueError, FountainFidelityError) as exc:
            self.status = f"Lock change refused: {exc}"
            return
        current = self.buffer[self.cy].element_id
        before = self._history_production()["revision"] if color else None
        previous_title = dict(self.metadata)
        self.snapshot()
        self.document.buffer = staged
        self.cy = next((i for i, element in enumerate(staged) if element.element_id == current), self.cy)
        self.clamp_cursor()
        title, revision = None, None
        if color:
            self._start_revision(color)
            title = TitlePatch.between(previous_title, self.metadata)
            revision = ProductionPatch("revision", copy.deepcopy(before),
                                       copy.deepcopy(self._history_production()["revision"]))
        self.touch(title_patch=title if title and title.changes else None, production_patch=revision)
        self.status = status

    @staticmethod
    def _protected_element(line):
        return (issued_note(line) or locked_page_label(line) or row_locks(line)
                or line.kind == "heading" and split_scene_number(line.text)[1] is not None)

    @staticmethod
    def _scene_text_end(line):
        return len(split_scene_number(line.text)[0]) if line.kind == "heading" else len(line.text)

    def _number_new_scene(self):
        line = self.buffer[self.cy]
        if line.kind != "heading" or not line.text.strip() or split_scene_number(line.text)[1] is not None:
            return
        heads = self._heading_indices()
        headings = [self.buffer[index].text for index in heads]
        if not any(split_scene_number(text)[1] is not None for text in headings):
            return
        try:
            label = scene_number_assignments(headings)[heads.index(self.cy)]
        except ValueError as exc:
            self.status = str(exc)
            return
        line.text += f" #{label}#"
        self.touch()
        self.status = f"Assigned scene {label}."

    @staticmethod
    def _stage_page_anchor(staged, index, page, *, natural):
        position = index
        if index and staged[index - 1].kind == "pagebreak":
            position -= 1
        if locked_page_label(staged[position]) is not None:
            raise ValueError("The selected position already has a locked page.")
        replace = staged[position].kind == "pagebreak" and staged[position].text == "==="
        mark = locked_page_marker(page, natural=natural and not replace)
        if replace:
            staged[position].text = mark["text"]
        else:
            staged.insert(position, mark)

    @staticmethod
    def _clear_page_locks(staged, *, remove_natural):
        for index in reversed(range(len(staged))):
            line = staged[index]
            if locked_page_label(line):
                if remove_natural and is_natural_page_marker(line):
                    del staged[index]
                else:
                    line.text = "==="
            if row_locks(line):
                notes = [note for note in line.annotations if row_lock_label(note) is None]
                if notes:
                    line["annotations"] = notes
                else:
                    line.pop("annotations", None)

    def _stage_page_locks(self, staged):
        existing = set(checked_page_locks(staged))
        openings = [opening for opening in page_lock_openings(staged) if opening[0] not in existing]
        for page, index, offset, row in reversed(openings):
            if row == 0 and offset == 0:
                self._stage_page_anchor(staged, index, page, natural=True)
            else:
                line = staged[index]
                line["annotations"] = [*line.annotations, row_lock_marker(page, offset)]
        return len(openings)

    def manage_page_locks(self, arg):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        staged = ScreenplayBuffer.restore(self.buffer)
        match = re.fullmatch(r"mark ([1-9][0-9]{0,5})", arg or "")
        try:
            if arg in ("clear", "off"):
                if any(issued_note(line) for line in staged):
                    self.status = "Use :scriptlock off to clear locks on an issued draft."
                    return
                if not any(locked_page_label(line) or row_locks(line) for line in staged):
                    self.status = "No locked pages."
                    return
                self._clear_page_locks(staged, remove_natural=arg == "off")
                message = "Cleared page locks." if arg == "off" else "Cleared page labels. Forced breaks remain."
            elif match:
                if match[1] in checked_page_locks(staged):
                    self.status = "That page label is already anchored."
                    return
                self._stage_page_anchor(staged, self.cy, int(match[1]), natural=True)
                message = "Locked 1 page."
            elif arg == "freeze":
                count = self._stage_page_locks(staged)
                if not count:
                    self.status = "All printed pages are already locked."
                    return
                message = f"Locked {count} additional page(s)."
            elif arg:
                self.status = "Usage: :pagelock [mark N | freeze | clear | off]"
                return
            elif checked_page_locks(staged):
                self.status = "Pages are already locked. Use :pagelock mark N for a manual anchor."
                return
            else:
                message = f"Locked {self._stage_page_locks(staged)} page(s)."
        except ValueError as exc:
            self.status = str(exc)
            return
        self._apply_locks(staged, message)

    def jump_to_printed_page(self, arg):
        label = (arg or "").strip().removeprefix("#").casefold()
        for printed, index in page_navigation(self.buffer).items():
            if printed.casefold() == label and index is not None:
                self.cy, self.cx = index, 0
                self.status = f"Script page {printed}."
                return
        self.status = "Choose a printed page label from :pages."

    def show_printed_pages(self):
        try:
            issued = checked_page_locks(self.buffer)
        except ValueError as exc:
            self.status = str(exc)
            return
        rows = [f"{label:>8}  {'locked' if label in issued else 'flowing':<7}"
                + (f"  Line {index + 1}" if index is not None else "")
                for label, index in page_navigation(self.buffer).items()]
        self._show_readonly_rows("SCRIPT PAGES  (:page LABEL to jump)", rows or ["No printable pages."])

    def manage_script_lock(self, arg):
        option = (arg or "").strip()
        try:
            pages = checked_page_locks(self.buffer)
            if option != "off":
                validate_issued_script(self.buffer)
        except ValueError as exc:
            if option != "off":
                self.status = str(exc)
                return
            pages = set()
        heads = self._heading_indices()
        if option == "status":
            labeled = sum(split_scene_number(self.buffer[index].text)[1] is not None for index in heads)
            self.status = f"Issued locks: {len(pages)} page(s), {labeled}/{len(heads)} scene(s). Revision: {self.revision_color}."
            return
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        color = next((color for color in REVISION_COLORS if color.casefold() == option.casefold()), None)
        if option and option != "off" and color is None:
            self.status = "Usage: :scriptlock [status | off | COLOR]"
            return
        staged = ScreenplayBuffer.restore(self.buffer)
        if option == "off":
            for index in heads:
                staged[index].text = split_scene_number(staged[index].text)[0]
            self._clear_page_locks(staged, remove_natural=True)
            for index in reversed(range(len(staged))):
                if issued_note(staged[index]):
                    del staged[index]
            if not staged:
                staged.append({"type": "action", "text": ""})
            self._apply_locks(staged, "Released page and scene locks.")
            return
        try:
            numbered = scene_number_assignments([staged[index].text for index in heads])
            for position, label in numbered.items():
                staged[heads[position]].text += f" #{label}#"
            page_count = len(pages) + self._stage_page_locks(staged)
        except ValueError as exc:
            self.status = f"Script lock refused: {exc}"
            return
        marker = issued_script_marker(staged)
        note_index = next((i for i, line in enumerate(staged) if issued_note(line)), None)
        if note_index is not None and staged[note_index].text == marker["text"] and not numbered and color is None:
            self.status = "Script pages and scenes are already locked."
            return
        if note_index is None:
            staged.insert(0, marker)
        else:
            staged[note_index].text = marker["text"]
        self._apply_locks(staged, f"Locked script: {page_count} page(s), {len(heads)} scene(s).", color=color)

    def _command_scene(self, arg):
        arg = (arg or "").strip()
        if re.fullmatch(r"[0-9]{1,9}", arg):
            self.jump_to_scene(int(arg))
        elif arg.startswith("#"):
            matches = [
                index for index in self._heading_indices()
                if (split_scene_number(self.buffer[index].text)[1] or "").casefold() == arg[1:].casefold()
            ]
            if len(matches) == 1 and len(arg) > 1:
                self.cy, self.cx = matches[0], 0
                self.status = f"Scene {arg}."
            else:
                self.status = "Choose a unique locked scene label."
        else:
            self.status = "Usage: :scene N | #LABEL"

    def lock_scenes(self, arg=None):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        heads = self._heading_indices()
        if arg == "off":
            if any(issued_note(line) for line in self.buffer):
                self.status = "Use :scriptlock off to clear locks on an issued draft."
                return
            staged = ScreenplayBuffer.restore(self.buffer)
            for index in heads:
                staged[index].text = split_scene_number(staged[index].text)[0]
            self._apply_locks(staged, "Released scene locks.")
            return
        if arg:
            self.status = "Usage: :scenelock [off]"
            return
        try:
            labels = scene_number_assignments([self.buffer[index].text for index in heads])
        except ValueError as exc:
            self.status = str(exc)
            return
        if not labels:
            self.status = "No scene numbers to assign."
            return
        self.snapshot()
        for number, label in labels.items():
            self.buffer[heads[number]].text += f" #{label}#"
        self.touch()
        self.status = f"Assigned {len(labels)} scene label(s)."

    def insert_locked_scene(self, arg):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        match = re.fullmatch(r"(?:#([^\s#]+)\s+)?([^#].*)", (arg or "").strip())
        if match is None:
            self.status = "Usage: :sceneinsert [#LABEL] HEADING"
            return
        heading = match[2].removeprefix(".").strip()
        if not heading or split_scene_number(heading)[1] is not None:
            self.status = "Enter a heading without a scene label."
            return
        heads = self._heading_indices()
        labels = [split_scene_number(self.buffer[index].text)[1] for index in heads]
        if match[1]:
            anchors = [i for i, label in enumerate(labels) if (label or "").casefold() == match[1].casefold()]
            if len(anchors) != 1:
                self.status = "Choose a unique locked scene label."
                return
            anchor = anchors[0]
        else:
            anchor = next((i for i in reversed(range(len(heads))) if heads[i] <= self.cy), None)
            if anchor is None:
                self.status = "Move to a scene or supply its locked label."
                return
        try:
            following, label = locked_scene_insertion(labels, anchor)
        except ValueError as exc:
            self.status = str(exc)
            return

        position = heads[following] if following < len(heads) else len(self.buffer)
        # A break immediately before the next heading belongs with that heading.
        while position > heads[following - 1] + 1 and self.buffer[position - 1].kind == "pagebreak":
            position -= 1
        self.snapshot()
        self.buffer.insert(position, {"type": "heading", "text": f"{heading} #{label}#"})
        self.cy, self.cx = position, 0
        self.touch()
        self.status = f"Inserted scene {label}."

    def set_scene_id(self, arg):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        match = re.fullmatch(r"([0-9]{1,9})\s+([A-Za-z0-9][A-Za-z0-9_-]{0,15})", arg or "")
        heads = self._heading_indices()
        if match is None or not 1 <= int(match[1]) <= len(heads):
            self.status = "Usage: :sceneid N LABEL | off"
            return
        index = heads[int(match[1]) - 1]
        text, previous = split_scene_number(self.buffer[index].text)
        label = None if match[2].casefold() == "off" else match[2]
        if label is None:
            self.unlock_scene(match[1])
            return
        if label == previous:
            self.status = "Scene label is already set."
            return
        if any(
            (split_scene_number(self.buffer[other].text)[1] or "").casefold() == label.casefold()
            for other in heads if other != index
        ):
            self.status = "That scene label is already assigned."
            return
        staged = ScreenplayBuffer.restore(self.buffer)
        staged[index].text = f"{text} #{label}#"
        self._apply_locks(staged, f"Scene {match[1]} label {label}.")

    def unlock_scene(self, arg=None):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        selector = (arg or "").strip()
        heads = self._heading_indices()
        if not selector:
            targets = [index for index in reversed(heads) if index <= self.cy][:1]
        elif re.fullmatch(r"[0-9]{1,9}", selector) and 1 <= int(selector) <= len(heads):
            targets = [heads[int(selector) - 1]]
        elif selector.startswith("#") and len(selector) > 1:
            targets = [index for index in heads
                       if (split_scene_number(self.buffer[index].text)[1] or "").casefold() == selector[1:].casefold()]
        else:
            targets = []
        if len(targets) != 1:
            self.status = "Choose one scene with :sceneunlock [N | #LABEL]."
            return
        index = targets[0]
        text, label = split_scene_number(self.buffer[index].text)
        if label is None:
            self.status = "That scene is already unlocked."
            return
        try:
            validate_issued_script(self.buffer)
        except ValueError as exc:
            self.status = f"Scene unlock refused: {exc}"
            return
        staged = ScreenplayBuffer.restore(self.buffer)
        staged[index].text = text
        for line in staged:
            if issued_note(line):
                line.text = release_issued_scene(line.text, label)
                break
        self._apply_locks(staged, f"Unlocked scene {label}.")

    def omit_scene(self, arg):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        match = re.fullmatch(r"([0-9]{1,9}|#[^\s#]+)(?:\s+(restore))?", arg or "")
        heads = self._heading_indices()
        if match is None:
            self.status = "Usage: :sceneomit N | #LABEL [restore]"
            return
        if match[1].startswith("#"):
            matches = [
                index for index in heads
                if (split_scene_number(self.buffer[index].text)[1] or "").casefold() == match[1][1:].casefold()
            ]
            if len(matches) != 1:
                self.status = "Choose a unique locked scene label."
                return
            index = matches[0]
        elif 1 <= int(match[1]) <= len(heads):
            index = heads[int(match[1]) - 1]
        else:
            self.status = "Choose an existing scene position."
            return
        heading = self.buffer[index]
        restore = bool(match[2])
        notes = [note for note in heading.annotations if note != OMITTED_SCENE]
        if not restore:
            notes.append(OMITTED_SCENE)
        if notes == heading.annotations:
            self.status = "Scene omission already has that setting."
            return
        self.snapshot()
        if notes:
            heading["annotations"] = notes
        else:
            heading.pop("annotations", None)
        self.touch()
        self.status = f"Scene {match[1]} {'restored' if restore else 'omitted'} in exports."

    def _command_annotations(self):
        self.status = " | ".join(self.buffer[self.cy].annotations) or "No inline annotations on this line."

    def _command_resume(self, head, _arg):
        self.insert_last_of_type({"lc": "character", "lh": "heading", "lt": "transition"}[head])

    # -- search --------------------------------------------------------
    def handle_search_key(self, ch):
        if ch == 27:
            self.mode = "NORMAL"
            return
        if ch in (curses.KEY_ENTER, 10, 13):
            self.mode = "NORMAL"
            self.search_term = self.cmdline.strip().lower()
            self.regex_search = None
            self.jump_to_next_match()
            return
        if ch in (curses.KEY_BACKSPACE, 127, 8):
            self.cmdline = self.cmdline[:-1]
            return
        if is_printable_char(ch):
            self.cmdline += key_character(ch)

    def jump_to_next_match(self):
        if not self.search_term:
            return
        n = len(self.buffer)
        for offset in range(1, n + 1):
            idx = (self.cy + offset) % n
            if self.search_term in self.buffer[idx]["text"].lower():
                self.cy = idx
                self.cx = 0
                self.status = f"Found: '{self.search_term}'"
                return
        self.status = f"No match for '{self.search_term}'"

    def find_regex(self, pattern):
        if not pattern:
            self.status = "Usage: :find REGEX"
            return
        try:
            compiled = re.compile(pattern)
        except (re.error, OverflowError, RecursionError) as exc:
            self.status = f"Invalid regex: {exc}"
            return
        self.regex_search = compiled
        self.search_term = ""
        self._next_regex_match(repeat=False)

    def _next_regex_match(self, *, repeat):
        pattern = self.regex_search
        start = self.cx + int(repeat)
        n = len(self.buffer)
        for offset in range(n + 1):
            index = (self.cy + offset) % n
            text = self.buffer[index].text
            if offset == 0 and start > len(text):
                continue
            match = pattern.search(text, start if offset == 0 else 0)
            if match is not None and (offset < n or match.start() < start):
                self.cy, self.cx = index, match.start()
                self.status = f"Regex match on line {index + 1}."
                return
        self.status = "No regex match."

    def find_fuzzy_scene(self, query):
        contiguous = " ".join((query or "").casefold().split())
        if not contiguous:
            self.status = "Usage: :fuzzy QUERY"
            return
        needle = contiguous.replace(" ", "")
        matches = []
        for index in self._heading_indices():
            text = self.buffer[index].text.casefold()
            exact = text.find(contiguous)
            if exact != -1:
                matches.append((0, 0, exact, index))
                continue
            start = text.find(needle[0])
            if start == -1:
                continue
            end = start
            for char in needle[1:]:
                end = text.find(char, end + 1)
                if end == -1:
                    break
            if end != -1:
                matches.append((1, end - start, start, index))
        if not matches:
            self.status = "No matching scene."
            return
        self.cy, self.cx = min(matches)[-1], 0
        self.status = f"Scene {self.scene_number_at(self.cy)}: {self.buffer[self.cy].text}"

    def show_spelling(self):
        options = self.cfg.get("spellcheck", {})
        path = options.get("dictionary")
        if not path:
            self.status = "Set spellcheck.dictionary to a UTF-8 word list first."
            return

        def normalize(word):
            return unicodedata.normalize("NFC", word).casefold().replace("’", "'")

        try:
            with Path(path).expanduser().open(encoding="utf-8-sig") as source:
                known = {normalize(word.strip()) for word in source if word.strip()}
        except (OSError, UnicodeError, ValueError) as exc:
            self.status = f"Could not open spelling dictionary: {exc}"
            return
        if not known:
            self.status = "The spelling dictionary is empty."
            return
        known.update(normalize(word) for word in options.get("ignore", []))
        rows = []
        for index, line in enumerate(self.buffer, 1):
            if line.kind in ("action", "dialogue", "parenthetical"):
                unfamiliar = dict.fromkeys(word for word in self._WORD.findall(line.text) if normalize(word) not in known)
                if unfamiliar:
                    rows.append(f"Line {index}  " + ", ".join(unfamiliar))
        self._show_readonly_rows("SPELLING", rows or ["All checked words appear in the dictionary."])

    def check_state_conflict(self, slot):
        if slot is not None and hasattr(self, "state_signature") and digest(slot.with_suffix(".state.json")) != self.state_signature:
            raise ValueError("Revision metadata changed in another session; save to a new path.")

    def persist_document_state(self, *, locked=False, flags=None):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return False
        try:
            if not locked:
                if getattr(self, "recovery_copy_requires_save_as", False):
                    raise ValueError("Recovered copy: save to a new path before publishing metadata.")
                with document_lock(self.recovery_path):
                    if self.filepath and self.file_signature(self.filepath) != self.disk_signature:
                        raise ValueError("Screenplay changed outside Scriptee")
                    if self.recovery_path and pending_path(self.recovery_path).exists():
                        raise ValueError("Pending save; retry explicit save first")
                    self.check_state_conflict(self.recovery_path)
                    if self.filepath and self.dirty:
                        self.status = "Flag change kept in this session. Save the screenplay to publish it."
                        return False
                    return self.persist_document_state(locked=True)
            if flags is None:
                flags = self._flags_for_storage(getattr(self, "disk_signature", None))
            self.check_state_conflict(self.recovery_path)
            save_state(self.recovery_path, flags, self.revision_color,
                       self.revision_baseline, self.revision_history, **self._revision_set_options())
            if self.recovery_path is not None:
                self.state_signature = digest(self.recovery_path.with_suffix(".state.json"))
            return True
        except (OSError, ValueError, TypeError) as exc:
            self.dirty = True
            self.status = f"Could not save flags/revision state: {exc}"
            return False

    def _flag_targets(self):
        """Resolve flag slots to current scene numbers without guessing at duplicates."""
        headings = [self.buffer[index] for index in self._heading_indices()]
        by_id = {line.element_id: scene for scene, line in enumerate(headings, 1)}
        counts = Counter(line.text for line in headings)
        targets = {}
        for slot, flag in getattr(self, "flags", {}).items():
            if "element_id" in flag:
                if flag["element_id"] in by_id:
                    targets[slot] = by_id[flag["element_id"]]
            elif 1 <= slot <= len(headings) and counts[flag["heading"]] == 1 and headings[slot - 1].text == flag["heading"]:
                targets[slot] = slot
        return targets

    def _flags_for_storage(self, signature):
        flags = getattr(self, "flags", {})
        if not flags:
            return {}
        headings = self._heading_indices()
        targets = self._flag_targets()
        stored = {}
        for slot, flag in flags.items():
            if "element_id" not in flag:
                stored[slot] = flag
                continue
            scene = targets.get(slot)
            heading = self.buffer[headings[scene - 1]].text if scene is not None else flag["heading"]
            stored[slot] = dict(flag, scene=scene, scene_heading=heading, source_signature=signature)
        return stored

    def _ordered_flags(self, targets):
        return sorted(self.flags, key=lambda slot: (slot not in targets, targets.get(slot, slot), slot))

    def _update_flag(self, slot, flag=None):
        before = self._history_production()["flags"]
        if flag is None:
            del self.flags[slot]
        else:
            self.flags[slot] = flag
        after = self._history_production()["flags"]
        if before != after:
            self.snapshot()
            self._sync_current_undo_node(production_patch=ProductionPatch("flags", copy.deepcopy(before), copy.deepcopy(after)))
        return self.persist_document_state()

    def do_flags(self, command, arg=None):
        if self.readonly and command in ("flag", "unflag"):
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if not hasattr(self, "flags"):
            self.flags = {}
        headings = self._heading_indices()
        current = sum(index <= self.cy for index in headings)
        targets = self._flag_targets()
        ordered = self._ordered_flags(targets)
        parts = (arg or "").split(maxsplit=1)
        number = int(parts[0]) if parts and parts[0].isascii() and parts[0].isdigit() and len(parts[0]) < 10 else None
        if command == "flag":
            scene = current if number is None else number
            comment = (arg or "") if number is None else (parts[1] if len(parts) == 2 else "")
            if not 1 <= scene <= len(headings):
                self.status = "No such scene to flag."
                return
            slot = next((slot for slot, target in targets.items() if target == scene), None)
            if slot is None:
                slot = scene if scene not in self.flags else max(self.flags) + 1
            line = self.buffer[headings[scene - 1]]
            if self._update_flag(slot, {"heading": line.text, "comment": comment, "element_id": line.element_id}):
                self.status = f"Flagged scene {scene}."
        elif command == "unflag":
            slot = (next((slot for slot, target in targets.items() if target == current), None)
                    if number is None else (ordered[number - 1] if 1 <= number <= len(ordered) else None))
            if slot not in self.flags:
                self.status = "No such flag."
                return
            scene = targets.get(slot)
            if self._update_flag(slot):
                self.status = f"Removed flag on scene {scene}." if scene is not None else "Removed flag with missing scene."
        elif not ordered:
            self.status = "No scene flags."
        elif arg:
            if number is None or not 1 <= number <= len(ordered):
                self.status = "No such flag."
            else:
                self.jump_to_flag(ordered[number - 1])
        else:
            self.show_flags()

    def jump_to_flag(self, slot):
        headings = self._heading_indices()
        scene = self._flag_targets().get(slot)
        flag = self.flags[slot]
        if scene is None:
            self.status = ("Flag target is missing or could not be verified." if "element_id" in flag
                           else "Scene may have shifted since this was flagged; review the flag.")
            return
        self.cy, self.cx = headings[scene - 1], 0
        self.status = f"Scene {scene}: {flag['comment']}"

    def show_flags(self):
        idx = 0
        while self.flags:
            targets = self._flag_targets()
            ordered = self._ordered_flags(targets)
            idx = min(idx, len(ordered) - 1)
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            safe_addstr(self.stdscr, 1, 2, "Flags (j/k move, Enter jump, d delete, q back)", curses.A_BOLD)
            size = max(1, h - 4)
            start = max(0, idx - size + 1)
            for pos in range(start, min(start + size, len(ordered))):
                slot = ordered[pos]
                scene = targets.get(slot)
                flag = self.flags[slot]
                target = f"Scene {scene}" if scene is not None else "Missing scene"
                label = f"{pos+1}. {target}: {flag['heading']} | {flag['comment']}"
                safe_addstr(self.stdscr, 3 + pos - start, 2, label[:max(0, w - 3)], curses.A_REVERSE if pos == idx else 0)
            self.stdscr.refresh()
            ch = read_key(self.stdscr)
            if ch in (ord("j"), curses.KEY_DOWN):
                idx = min(idx + 1, len(ordered) - 1)
            elif ch in (ord("k"), curses.KEY_UP):
                idx = max(0, idx - 1)
            elif ch in (10, 13, curses.KEY_ENTER):
                self.jump_to_flag(ordered[idx])
                return
            elif ch == ord("d") and not self.readonly:
                self._update_flag(ordered[idx])
            elif ch in (ord("q"), 27):
                return

    # -- scene list popup ------------------------------------------------
    def show_scene_list(self):
        labels = self._display_scene_numbers()
        scenes = [(i, *split_scene_number(line.text), OMITTED_SCENE in line.annotations)
                  for i, line in enumerate(self.buffer) if line.kind == "heading"]
        if not scenes:
            self.status = "No scene headings yet."
            return
        idx = 0
        while True:
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            safe_addstr(self.stdscr, 1, 2, "Scenes  (j/k move, Enter jump, q back)", curses.A_BOLD)
            start = max(0, idx - max(1, h - 4) + 1)
            for i, (line_no, text, _, omitted) in enumerate(scenes[start:start + max(1, h - 4)], start):
                attr = curses.A_REVERSE if i == idx else 0
                heading = f"{labels[line_no]:>6}  {'[OMITTED] ' if omitted else ''}{text.upper()}"
                safe_addstr(self.stdscr, 3 + i - start, 2, heading[:max(0, w - 3)], attr)
            self.stdscr.refresh()
            ch = read_key(self.stdscr)
            if ch in (ord("j"), curses.KEY_DOWN):
                idx = min(idx + 1, len(scenes) - 1)
            elif ch in (ord("k"), curses.KEY_UP):
                idx = max(idx - 1, 0)
            elif ch in (curses.KEY_ENTER, 10, 13):
                self.cy = scenes[idx][0]
                self.cx = 0
                return
            elif ch in (ord("q"), 27):
                return

    # -- stats popup -------------------------------------------------------
    def show_stats(self):
        """':stats' -- word counts and a per-character dialogue breakdown,
        scrollable like :help/:scenes. Built from compute_stats(), which
        does the actual counting so it stays testable without a screen."""
        stats = compute_stats(self.buffer)
        pages = self.page_estimate()
        rows = [
            f"~{pages} estimated page(s)   {stats['scene_count']} scene(s)",
            f"{stats['total_words']} words total  "
            f"({stats['dialogue_words']} dialogue / {stats['action_words']} action)",
            "",
        ]
        if stats["characters"]:
            rows.append("CHARACTER            LINES   WORDS")
            for name, lc, wc in stats["characters"]:
                rows.append(f"{name[:20]:<20}  {lc:>5}   {wc:>5}")
        else:
            rows.append("(no dialogue yet)")
        self._show_readonly_rows("SCRIPT STATS", rows)

    def show_breakdown(self):
        report = build_breakdown(self.metadata, self.buffer)
        self._show_readonly_rows("PRODUCTION BREAKDOWN", list(breakdown_rows(report)))

    def _show_readonly_rows(self, title, rows):
        top = 0
        previous_width = None
        wrapped = []
        while True:
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            body_h = max(1, h - 4)
            if w != previous_width:
                wrapped = [part for line in rows for part in textwrap.wrap(line, max(1, w - 3)) or [""]]
                previous_width = w
            safe_addstr(self.stdscr, 1, 2,
                        f"{title}  (j/k to scroll, Esc/q to close)",
                        curses.A_BOLD | self.pairs.get("accent", 0))
            top = max(0, min(top, max(0, len(wrapped) - body_h)))
            for i, line in enumerate(wrapped[top: top + body_h]):
                safe_addstr(self.stdscr, 3 + i, 2, line)
            self.stdscr.refresh()
            ch = read_key(self.stdscr)
            if ch in (27, ord("q")):
                return
            elif ch in (ord("j"), curses.KEY_DOWN):
                top += 1
            elif ch in (ord("k"), curses.KEY_UP):
                top = max(0, top - 1)

    def show_draft_comparison(self, arg):
        self._reviewed_draft = None
        if not arg:
            self.status = "Usage: :compare PATH | N"
            return
        try:
            name = arg.strip()
            if name.isascii() and name.isdecimal():
                if self.filepath is None or int(name) < 1:
                    raise ValueError("Choose a numbered draft of a saved screenplay, or enter a path")
                path = version_path_for(self.filepath, int(name))
            else:
                if len(name) >= 2 and name[0] in ("'", '"') and name[-1] == name[0]:
                    name = name[1:-1]
                path = Path(name).expanduser()
            path = path.resolve()
            raw = path.read_bytes()
            metadata, reference = from_fountain(raw.decode("utf-8"), self.cfg["prompts"]["fields"])
        except (OSError, ValueError) as exc:
            self.status = f"Could not compare draft: {exc}"
            return
        changes = compare_drafts(metadata, reference, self.metadata, self.buffer)
        if changes:
            self._reviewed_draft = ReviewedDraft(path, hashlib.sha256(raw).hexdigest(),
                                                 self.buffer_rev, dict(self.metadata), changes)
            self._show_readonly_rows(f"COMPARE {path.name}", list(review_rows(changes)))
            self.status = f"{len(changes)} change group(s). :restore N[,M...] restores selected groups."
        else:
            self.status = f"No screenplay differences from {path.name}."

    def restore_draft_changes(self, arg):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        review = getattr(self, "_reviewed_draft", None)
        if review is None:
            self.status = "Run :compare before restoring draft changes."
            return
        try:
            parts = [item.strip() for item in (arg or "").split(",")]
            if not all(item.isascii() and item.isdecimal() and len(item) < 10 for item in parts):
                raise ValueError("Usage: :restore N[,M...]")
            selected = sorted(set(map(int, parts)))
            if selected[0] < 1 or selected[-1] > len(review.changes):
                raise ValueError("No such comparison group")
            if (self.buffer_rev != review.buffer_revision or dict(self.metadata) != review.fields
                    or digest(review.path) != review.signature):
                self._reviewed_draft = None
                raise ValueError("Draft or reference changed; run :compare again")
            changes = [review.changes[number - 1] for number in selected]
            candidate = ScreenplayBuffer.restore(list(self.buffer))
            proposed = copy.copy(self.metadata)
            for change in changes:
                if change["kind"] != "title":
                    continue
                key = change["field"]
                if key.casefold() in {"revision", "revision set", "version label", "version branch", "version parent"}:
                    raise ValueError("Use the revision or version commands for production fields")
                if change["reference"] is None:
                    proposed.pop(key, None)
                else:
                    proposed[key] = change["reference"]
            touched = []
            for change in reversed(changes):
                if change["kind"] == "body":
                    start, stop = change["current_range"]
                    candidate[start:stop] = change["reference"]
                    touched.append(start)
            if not candidate:
                candidate.append({"type": "action", "text": ""})
            verified_fountain(proposed, candidate, self.cfg["prompts"]["fields"])
        except (OSError, ValueError) as exc:
            self.status = f"Restore refused: {exc}."
            return
        patch = TitlePatch.between(self.metadata, proposed)
        self.snapshot()
        self.document.buffer = candidate
        self.metadata = proposed
        if touched:
            self.cy = min(min(touched), len(candidate) - 1)
            self.cx = 0
        self.touch(title_patch=patch if patch.changes else None)
        self._page_cache = (1, 1, float("-inf"))
        self._reviewed_draft = None
        self.status = f"Restored {len(changes)} change group(s). Undo remains available."

    # -- versions ------------------------------------------------------
    # ':version' family -- branch the current script into numbered sibling
    # files (Interlude.fountain = v1, Interlude_v2.fountain, ...) living in
    # the same folder. See versions.py for the on-disk naming rules; this
    # section is just the COMMAND-mode UI on top of it.
    def do_version(self, arg):
        if not (arg and arg.strip()):
            return self.do_version_show()
        parts = arg.strip().split(maxsplit=1)
        sub = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else None
        # A trailing "!" (":version 3!", ":version switch!") forces past
        # the "you have unsaved changes" guard, same spirit as ":q!".
        force = sub.endswith("!") and sub != "!"
        if force:
            sub = sub[:-1]
        sub_l = sub.lower()
        if sub_l in ("new", "n"):
            return self.do_version_new(rest)
        if sub_l == "branch":
            if not rest:
                self.status = "Usage: :version branch NAME"
                return
            return self.do_version_new(rest, branch=True)
        if sub_l in ("switch", "list"):
            return self.do_version_switch(force=force)
        if sub_l == "label":
            if not rest:
                self.status = ("Usage: :version label <name>  (or bare "
                                ":version to be prompted instead)")
                return
            return self.do_version_set_label(rest)
        if sub_l.isdecimal() and len(sub_l) <= 9:
            return self.do_version_jump(int(sub_l), force=force)
        self.status = ("Usage: :version  |  :version new [label]  |  "
                        ":version switch  |  :version N  |  "
                        ":version label <name>")

    def do_version_show(self):
        """Bare ':version' -- show which version this file is, and let
        the user (re)name it right there, which is the only place a
        version's label lives (see versions.label_for_version_file)."""
        if not self.filepath:
            self.status = "Not saved yet -- :w to save, then :version to start tracking versions."
            return
        base_stem, n = version_info_for_path(self.filepath)
        current_label = self.metadata.get("Version Label", "")
        if self.readonly:
            tail = f" -- '{current_label}'" if current_label else " (unnamed)"
            self.status = (f"Version {n} of '{base_stem}'{tail}  "
                            "(read-only -- press 'e' to rename)")
            return
        self.stdscr.clear()
        h, w = self.stdscr.getmaxyx()
        tail = f" -- currently named '{current_label}'" if current_label else " -- unnamed so far"
        safe_addstr(self.stdscr, 1, 2,
                    f"Version {n} of '{base_stem}'{tail}"[: w - 3], curses.A_BOLD)
        safe_addstr(self.stdscr, 3, 2,
                    "Name this version (Enter keeps it, clear + Enter removes it):"[: w - 3])
        new_label = prompt_line(self.stdscr, 5, 2, "Label", initial=current_label).strip()
        self.stdscr.clear()
        if new_label == current_label:
            tail = f" -- '{current_label}'" if current_label else " (unnamed)"
            self.status = f"Version {n} of '{base_stem}'{tail}"
            return
        if new_label:
            self.metadata["Version Label"] = new_label
        else:
            self.metadata.pop("Version Label", None)
        self.touch()
        if not self.save():
            return
        self.status = (f"Version {n} named '{new_label}'." if new_label
                        else f"Version {n}'s name cleared.")

    def do_version_set_label(self, text):
        """':version label <name>' -- same as the naming prompt in
        do_version_show(), but scriptable in one line."""
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if not self.filepath:
            self.status = "Save the script first (:w) before naming a version."
            return
        base_stem, n = version_info_for_path(self.filepath)
        if text:
            self.metadata["Version Label"] = text
        else:
            self.metadata.pop("Version Label", None)
        self.touch()
        if not self.save():
            return
        self.status = (f"Version {n} named '{text}'." if text
                        else f"Version {n}'s name cleared.")

    def do_version_new(self, label, *, branch=False):
        """':version new [label]' (':version n' also works) -- branch off
        a new numbered sibling file next to this one, carrying over
        whatever's currently in the buffer (including unsaved edits --
        that in-progress work becomes the new version). The old file on
        disk is never touched: nothing here ever writes to self.filepath,
        only to the freshly computed one, and self.filepath is only
        repointed *after* the new file exists."""
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if not self.filepath:
            self.status = "Save the script first (:w) before creating a version."
            return
        n = next_version_number(self.filepath)
        new_path = version_path_for(self.filepath, n)
        if new_path.exists():
            # Shouldn't normally happen (next_version_number() looks at
            # exactly this), but guard against a stray same-named file
            # dropped in out-of-band rather than silently clobbering it.
            self.status = f"{new_path.name} already exists -- try :version switch."
            return
        if label is None:
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            safe_addstr(self.stdscr, 1, 2,
                        f"New version {n} -- name it? (optional, Enter to skip)"[: w - 3],
                        curses.A_BOLD)
            label = prompt_line(self.stdscr, 3, 2, "Label").strip()
            self.stdscr.clear()
        new_metadata = copy.deepcopy(self.metadata)
        if label:
            new_metadata["Version Label"] = label
        else:
            new_metadata.pop("Version Label", None)
        if branch:
            new_metadata["Version Branch"] = label
            new_metadata["Version Parent"] = Path(self.filepath).name
        try:
            with document_lock(recovery_path_for(new_path)):
                self._publish_version(new_path, new_metadata, n, label)
        except (OSError, UnicodeError, ValueError) as exc:
            self.status = f"Version creation failed: {exc}"

    def _publish_version(self, new_path, new_metadata, n, label):
        if new_path.exists():
            self.status = "Version already exists."
            return
        try:
            content = verified_fountain(new_metadata, self.buffer, self.cfg.get("prompts", {}).get("fields", []))
            target_slot = recovery_path_for(new_path)
            if reconcile_pending(new_path, target_slot) == 'conflict':
                self.status = "Pending version save conflict; journal retained."
                return
            encoded = content.encode("utf-8")
            signature = hashlib.sha256(encoded).hexdigest()
            flags = self._flags_for_storage(signature)
            state_before = prepare_pending(new_path, target_slot, encoded, flags,
                                           self.revision_color, self.revision_baseline, self.revision_history,
                                           **self._revision_set_options())
            try:
                atomic_write_text(new_path, content, exclusive=True)
            except FileExistsError:
                pending_path(target_slot).unlink(missing_ok=True)
                raise
        except (OSError, UnicodeError, ValueError) as exc:
            self.status = f"Version creation failed: {exc}"
            return
        self.disk_signature = signature
        previous_slot = getattr(self, "session_slot", self.recovery_path)
        self.filepath = str(new_path)
        self.recovery_copy_requires_save_as = False
        self.metadata = new_metadata
        self.recovery_path = recovery_path_for(new_path)
        self.state_signature = state_before
        self.save_cursor_pos()
        state_ok = self.persist_document_state(locked=True, flags=flags)
        self.dirty = not state_ok
        if state_ok and previous_slot is not None:
            if hasattr(self, "session_slot"):
                self.discard_recovery()
            else:
                try:
                    previous_slot.unlink(missing_ok=True)
                except OSError:
                    pass
        if hasattr(self, "session_slot"):
            self.session_slot = session_recovery_path(self.recovery_path)
        if not state_ok:
            self.status = "Version saved; metadata save failed. Retry :w. Recovery retained."
        record_recent_file(new_path)
        tail = f" -- '{label}'" if label else ""
        if state_ok:
            self.status = f"Created version {n}{tail} ({new_path.name}). Now editing this version."
            self._clear_completed_journal()
            self.persist_saved_history()

    def do_version_switch(self, force=False):
        """':version switch' (or ':list') -- browse every version of this
        script and jump to one, j/k + Enter. Returns ("OPEN", path) up
        through execute_command/run() to be reopened properly (fresh
        parse, cursor restore, recovery check) rather than trying to
        hand-splice a different file's content into this live session."""
        if not self.filepath:
            self.status = "Not saved yet -- nothing to switch between."
            return
        if self.dirty and not force:
            self.status = ("Unsaved changes -- :w first, or :version switch! "
                            "to discard them and switch anyway.")
            return
        versions = sibling_versions(self.filepath)
        if len(versions) <= 1:
            self.status = "Only one version so far -- :version new to branch off another."
            return
        idx = next((i for i, (_, p) in enumerate(versions) if str(p) == self.filepath), 0)
        while True:
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            safe_addstr(self.stdscr, 1, 2,
                        "Versions  (j/k move, Enter switch, q/Esc back)", curses.A_BOLD)
            start = max(0, idx - max(1, h - 4) + 1)
            for i, (n, p) in enumerate(versions[start:start + max(1, h - 4)], start):
                label = label_for_version_file(p)
                current = "  <- current" if str(p) == self.filepath else ""
                line = f"v{n}  {label or '(unnamed)'}  ({p.name}){current}"
                attr = curses.A_REVERSE if i == idx else 0
                safe_addstr(self.stdscr, 3 + i - start, 2, line[: w - 3], attr)
            self.stdscr.refresh()
            ch = read_key(self.stdscr)
            if ch in (ord("j"), curses.KEY_DOWN):
                idx = min(idx + 1, len(versions) - 1)
            elif ch in (ord("k"), curses.KEY_UP):
                idx = max(idx - 1, 0)
            elif ch in (curses.KEY_ENTER, 10, 13):
                n, p = versions[idx]
                if str(p) == self.filepath:
                    return
                if force:
                    self.discard_recovery()
                return ("OPEN", str(p))
            elif ch in (ord("q"), 27):
                return

    def do_version_jump(self, n, force=False):
        """':version N' -- jump straight to version N without the picker."""
        if not self.filepath:
            self.status = "Not saved yet -- nothing to switch between."
            return
        if self.dirty and not force:
            self.status = (f"Unsaved changes -- :w first, or :version {n}! "
                            "to discard them and switch anyway.")
            return
        target = version_path_for(self.filepath, n)
        if not target.is_file():
            self.status = f"No version {n} found (looked for {target.name})."
            return
        if str(target) == self.filepath:
            self.status = f"Already on version {n}."
            return
        if force:
            self.discard_recovery()
        return ("OPEN", str(target))

    def resolve_version_collision(self, new_path, existing_path):
        """Called from save() when about to create a brand-new file whose
        name looks like it could be another version of `existing_path`
        already sitting in the same folder (e.g. saving "Interlude
        v2.fountain" next to an existing "Interlude.fountain") -- see
        versions.possible_version_collision(). Asks the user whether to
        fold it into that version group (renaming it into the standard
        Base_vN.fountain slot, and offering the same optional label as
        ':version new') or keep it as its own, unrelated script, tucked
        into its own subfolder so the similar name can't collide with --
        or be mistaken for -- the existing one again.

        Returns (path_to_save_to, status_message).
        """
        base_stem, _ = version_info_for_path(existing_path)
        lines = [
            f"'{new_path.name}' looks like it could be another version of",
            f"'{existing_path.name}', already in this folder.",
            "",
            "Save it as a new version of that script?",
        ]
        if confirm_yes_no(self.stdscr, lines, default="y"):
            n = next_version_number(existing_path)
            versioned_path = version_path_for(existing_path, n)
            self.stdscr.clear()
            h, w = self.stdscr.getmaxyx()
            safe_addstr(self.stdscr, 1, 2,
                        f"Saving as version {n} -- name it? (optional, Enter to skip)"[: w - 3],
                        curses.A_BOLD)
            label = prompt_line(self.stdscr, 3, 2, "Label").strip()
            self.stdscr.clear()
            if label:
                self.metadata["Version Label"] = label
            else:
                self.metadata.pop("Version Label", None)
            tail = f" -- '{label}'" if label else ""
            return versioned_path, f"Saved as version {n}{tail} of '{base_stem}'."
        # Keep it separate: its own subfolder next to (not mixed in with)
        # the existing script's files, rather than two similarly-named
        # standalone .fountain files sitting loose in the same directory.
        subdir = new_path.parent / new_path.stem
        subdir.mkdir(parents=True, exist_ok=True)
        return subdir / new_path.name, f"Kept separate from '{existing_path.name}' -- saved in {subdir.name}/."

    # -- save / export -----------------------------------------------------
    @staticmethod
    def safe_filename(title):
        return re.sub(r'[^A-Za-z0-9_\- ]', '', title or "").strip().replace(" ", "_") or "untitled"

    def new_script_dir(self):
        """Where a brand-new, never-saved script's files live: <save_dir>/
        <Title>/ -- e.g. ~/Documents/Scripts/Interlude/ for a script
        titled "Interlude". Shared by resolve_save_path() and
        do_export_pdf()'s own fallback so the .fountain and its default
        PDF land in the same per-title folder, not just the bare
        save_dir root."""
        base_dir = Path(os.path.expanduser(self.cfg["general"]["save_dir"]))
        safe_title = self.safe_filename(self.metadata.get("Title", "untitled"))
        return base_dir / safe_title, safe_title

    def resolve_save_path(self, arg):
        if arg:
            p = Path(os.path.expanduser(arg))
        elif self.filepath:
            p = Path(self.filepath)
        else:
            save_dir, safe_title = self.new_script_dir()
            save_dir.mkdir(parents=True, exist_ok=True)
            p = save_dir / f"{safe_title}.fountain"
        if p.suffix == "":
            p = p.with_suffix(".fountain")
        return p

    @staticmethod
    def file_signature(path):
        if not path:
            return None
        try:
            return hashlib.sha256(Path(path).read_bytes()).hexdigest()
        except OSError:
            return None

    def save(self, arg=None):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return False
        try:
            return self._save(arg)
        except (OSError, UnicodeError, ValueError) as exc:
            self.status = f"Save failed: {exc}"
            return False

    def _clear_completed_journal(self):
        try:
            pending_path(self.recovery_path).unlink(missing_ok=True)
        except OSError as exc:
            self.status += f" Save completed, but the pending journal remains ({exc})."

    def _save(self, arg=None):
        p = self.resolve_save_path(arg)
        same = self.filepath and p.resolve() == Path(self.filepath).resolve()
        if same and getattr(self, 'recovery_copy_requires_save_as', False):
            self.status = 'Recovered copy may conflict with saved work. Use :w NEW-PATH.'
            return False
        if same and hasattr(self, "disk_signature") and self.file_signature(p) != self.disk_signature:
            self.status = "File changed outside Scriptee. Save to a new path (:w PATH)."
            return False
        if not same and p.exists():
            self.status = "Destination exists. Choose a new path (:w PATH)."
            return False
        status_override = None
        if not p.exists():
            # Only relevant the moment a brand-new file is about to be
            # created -- an ordinary re-save of an already-existing path
            # never hits this. See versions.possible_version_collision()
            # and resolve_version_collision() for what this is catching:
            # e.g. saving "Interlude v2.fountain" right next to an
            # existing "Interlude.fountain" in the same folder.
            collision = possible_version_collision(p)
            if collision is not None:
                p, status_override = self.resolve_version_collision(p, collision)
        if p.suffix.lower() != ".fountain" or p.resolve().suffix.lower() != ".fountain":
            self.status = "Screenplay destination must end in .fountain."
            return False
        if p.exists() and not same:
            self.status = "Destination exists. Choose a new path."
            return False
        with document_lock(recovery_path_for(p)):
            return self._publish_save(p, same, status_override)

    def _publish_save(self, p, same, status_override):
        if same and self.file_signature(p) != self.disk_signature:
            self.status = "File changed outside Scriptee. Save to a new path (:w PATH)."
            return False
        if not same and p.exists():
            self.status = "Destination exists. Choose a new path."
            return False
        validate_issued_script(self.buffer)
        content = verified_fountain(self.metadata, self.buffer, self.cfg.get("prompts", {}).get("fields", []))
        encoded = content.encode("utf-8")
        signature = hashlib.sha256(encoded).hexdigest()
        flags = self._flags_for_storage(signature)
        if same and p.exists():
            previous = p.read_bytes()
            previous_signature = hashlib.sha256(previous).hexdigest()
            if hasattr(self, "disk_signature") and previous_signature != self.disk_signature:
                self.status = "File changed outside Scriptee. Save to a new path (:w PATH)."
                return False
            if previous != encoded:
                count = self.cfg.get("behavior", {}).get("backup_count", 20)
                backup_previous(p, previous, count)
                if self.file_signature(p) != previous_signature:
                    self.status = "File changed during backup. Save to a new path (:w PATH)."
                    return False
        target_slot = recovery_path_for(p)
        outcome = reconcile_pending(p, target_slot)
        if outcome == 'conflict':
            self.status = "Pending save conflict. Preserve recovery files and save to a new path."
            return False
        if same:
            if outcome == 'replayed' and load_state(target_slot) == make_state(
                flags, self.revision_color, self.revision_baseline, self.revision_history, **self._revision_set_options()
            ):
                self.state_signature = digest(target_slot.with_suffix('.state.json'))
            self.check_state_conflict(target_slot)
        state_before = prepare_pending(p, target_slot, encoded, flags,
                                       self.revision_color, self.revision_baseline, self.revision_history,
                                       **self._revision_set_options())

        def check_destination():
            if same and self.file_signature(p) != self.disk_signature:
                pending_path(target_slot).unlink(missing_ok=True)
                raise ValueError("File changed outside Scriptee. Save to a new path (:w PATH).")
            if (digest(target_slot.with_suffix(".state.json")) != state_before
                    or (same and getattr(self, "state_signature", state_before) != state_before)):
                pending_path(target_slot).unlink(missing_ok=True)
                raise ValueError("Revision metadata changed during save. Save to a new path (:w PATH).")

        try:
            atomic_write_text(p, content, exclusive=not same or self.disk_signature is None,
                              before_publish=check_destination)
        except FileExistsError:
            pending_path(target_slot).unlink(missing_ok=True)
            raise
        self.disk_signature = signature
        # The real file now reflects the buffer, so whatever recovery data
        # was tracking this session (possibly under an "untitled-*" slot,
        # if this is the first save) is redundant -- drop it, then re-key
        # future autosaves to this now-known path.
        previous_slot = getattr(self, "session_slot", self.recovery_path)
        self.filepath = str(p)
        self.recovery_copy_requires_save_as = False
        self.recovery_path = recovery_path_for(p)
        self.state_signature = state_before
        self.save_cursor_pos()
        self.status = status_override or f"Saved: {p}"
        state_ok = self.persist_document_state(locked=True, flags=flags)
        self.dirty = not state_ok
        if state_ok and previous_slot is not None:
            if hasattr(self, "session_slot"):
                self.discard_recovery()
            else:
                try:
                    previous_slot.unlink(missing_ok=True)
                except OSError:
                    pass
        if hasattr(self, "session_slot"):
            self.session_slot = session_recovery_path(self.recovery_path)
        if state_ok:
            self._clear_completed_journal()
            self.discard_recovery()
        else:
            self.status = "Screenplay saved; metadata save failed. Retry :w. Recovery retained."
        if state_ok:
            self.persist_saved_history()
        record_recent_file(p)
        return state_ok

    def do_export_pdf(self, arg=None):
        cover_enabled = self.cfg["general"].get("cover_page", True)

        # Scoped exports -- ":pdf 1-10", ":pdf 5", ":pdf char NAME" -- see
        # parse_pdf_scope()'s docstring for the full grammar. `scope` is
        # either None (no filter, the plain ':pdf'/':pdf PATH' case),
        # "char:usage" (a malformed "char" scope), or the resolved data
        # needed to build the filtered buffer below. Parsed up front (and
        # not just the None-check) so the "no title page in this file"
        # prompt right below can tell a scoped export apart from a plain
        # one -- a sides/character export gets its own dedicated title
        # prompt further down instead, so it isn't asked twice.
        scope, path_arg = parse_pdf_scope(arg)
        changed_pages = scope == "changed"
        if scope == "changed:usage":
            self.status = 'Usage: :pdf changed ["OUTPUT PATH"]'
            return
        if scope == "range:usage":
            self.status = "PDF scene numbers have too many digits."
            return
        if scope == "char:usage":
            self.status = 'Usage: :pdf char NAME  (quote multi-word names, e.g. :pdf char "OLD MAN")'
            return

        # export_pdf() only adds a title page when metadata is non-empty
        # (see its own "if cover_page and metadata:" check) -- a Fountain
        # file imported from elsewhere that never had a title page loads
        # with metadata == {}, so without this the PDF would silently come
        # out with no cover page at all. Ask once, using the same
        # fields/prompt [n]ew screenplays already get; leaving every field
        # blank is treated as "no cover page, on purpose" and isn't asked
        # again this session (see _title_prompt_shown). Skipped entirely
        # if cover pages are turned off in config -- no point prompting
        # for a page that won't be drawn either way -- and skipped for a
        # scoped export, which never uses this prompt/these fields (see
        # the sides-title prompt below instead).
        if (scope is None and cover_enabled and not self.metadata
                and not self.readonly and not self._title_prompt_shown
                and self.cfg["general"].get("prompt_missing_titlepage", True)):
            self._title_prompt_shown = True
            probed = new_file_metadata(
                self.stdscr, self.cfg,
                heading="No title page in this file -- add one for the PDF "
                        "cover page?  (leave blank + Enter to skip)")
            self.stdscr.clear()
            if probed:
                self._update_cover_fields(probed)

        # Tag lines changed since the last :revision lock ("_revised") on
        # a shallow copy of the buffer *before* any scene/character
        # filtering below -- buffer_for_scenes() itself shallow-copies
        # each dict again, so the tag survives into a scoped sides/
        # character export too. Built even when nothing is marked (an
        # empty marked-indices set); tag_revision_marks() is a no-op copy
        # in that case, still cheap.
        export_buffer = tag_revision_marks(self.buffer, self.revised_line_indices())
        revision_note = None
        if self.revision_color != "White" or self.revision_history:
            last_date = self.revision_history[-1]["date"] if self.revision_history else ""
            revision_note = f"{self.revision_color.upper()} REVISION" + (f" -- {last_date}" if last_date else "")
        scope_suffix = "_changed" if changed_pages else ""
        sides_kind = None   # None | "range" | "char" -- which title to build below
        char_name = None
        lo = hi = None
        if scope is not None and not changed_pages:
            if isinstance(scope, tuple) and scope[0] == "char":
                name = scope[1]
                wanted = scenes_matching_character(self.buffer, name, self.cfg)
                if not wanted:
                    search_in, aliases = character_export_settings(self.cfg)
                    names = names_for_character(name, aliases)
                    checked = ", ".join(["CHARACTER cues"] +
                                         [t.upper() for t in sorted(search_in)])
                    alias_note = ""
                    if len(names) > 1:
                        others = sorted(names - {name.strip().upper()})
                        alias_note = f" (aliases checked: {', '.join(others)})"
                    self.status = (f"No scenes found for '{name.strip().upper()}'"
                                    f"{alias_note} (checked {checked}).")
                    return
                export_buffer = buffer_for_scenes(export_buffer, wanted)
                scope_suffix = f"_{self.safe_filename(name)}"
                sides_kind = "char"
                char_name = name.strip()
            else:
                total_scenes = len(scene_bounds(self.buffer))
                in_range = {n for n in range(1, total_scenes + 1) if n in scope}
                if not in_range:
                    lo, hi = (scope.start, scope.stop - 1) if isinstance(scope, range) else (min(scope), max(scope))
                    label = str(lo) if lo == hi else f"{lo}-{hi}"
                    self.status = (f"No scene(s) {label} -- this script only has "
                                    f"{total_scenes} scene(s).")
                    return
                export_buffer = buffer_for_scenes(export_buffer, in_range)
                lo, hi = min(in_range), max(in_range)
                scope_suffix = f"_scenes_{lo}" if lo == hi else f"_scenes_{lo}-{hi}"
                sides_kind = "range"

        # A scoped export's own title page -- see [sides] in the config
        # reference. Independent of general.cover_page/metadata: a sides
        # or character-draft PDF still gets a title page (naming the
        # scene range or character, plus an "(an excerpt from ...)" note
        # pointing back at the full script) even for a title-page-less
        # import, since sides_metadata always ends up with a Title of its
        # own regardless of what self.metadata has.
        sides_metadata = None
        sides_subtitle = None
        sides_cover_enabled = False
        if sides_kind is not None:
            sides_cfg = sides_export_settings(self.cfg)
            sides_cover_enabled = bool(sides_cfg.get("cover_page", True))
            if sides_cover_enabled:
                sides_title = ""
                if sides_cfg.get("prompt_title", True):
                    if sides_kind == "char":
                        heading = (f"Sides title for {char_name.upper()}  "
                                   "(leave blank + Enter to auto-generate)")
                    else:
                        label = str(lo) if lo == hi else f"{lo}-{hi}"
                        heading = (f"Sides title for scene(s) {label}  "
                                   "(leave blank + Enter to auto-generate)")
                    sides_title = prompt_sides_title(self.stdscr, heading)
                if not sides_title:
                    sides_title = default_sides_title(
                        sides_cfg, start=lo, end=hi,
                        name=char_name if sides_kind == "char" else None)
                sides_metadata = dict(self.metadata)  # keep the rest (Author, ...) as-is
                sides_metadata["Title"] = sides_title
                sides_subtitle = sides_excerpt_subtitle(
                    self.metadata.get("Title", ""), sides_cfg)

        try:
            if path_arg:
                p = Path(os.path.expanduser(path_arg))
                if not p.suffix:
                    p = p.with_suffix(".pdf")
                if p.suffix.lower() != ".pdf":
                    self.status = "PDF destination must end in .pdf."
                    return
            elif self.filepath:
                p = Path(self.filepath).with_suffix("")
                p = p.with_name(p.name + scope_suffix + ".pdf")
            else:
                # No filepath yet -- this script has never been saved (no
                # :w/:wq). Previously this branch resolved a path under
                # save_dir but never created the directory (unlike
                # resolve_save_path()'s equivalent branch, which does),
                # so export_pdf()'s own open(..., "wb") raised
                # FileNotFoundError the first time -- caught below and
                # shown as "PDF export failed: ...", making :pdf look
                # like it flatly required a prior :wq before it would
                # work at all. Same per-title subfolder as a fresh :w
                # would use (see new_script_dir()), created up front so
                # the export always has somewhere to land.
                save_dir, safe_title = self.new_script_dir()
                save_dir.mkdir(parents=True, exist_ok=True)
                p = save_dir / f"{safe_title}{scope_suffix}.pdf"
            scene_numbers = self.cfg["general"].get("pdf_scene_numbers", True)
            if sides_kind is not None:
                export_pdf(p, sides_metadata or {}, export_buffer,
                           scene_numbers=scene_numbers,
                           cover_page=sides_cover_enabled,
                           subtitle=sides_subtitle,
                           revision_note=revision_note)
            elif changed_pages:
                export_pdf(p, self.metadata, export_buffer,
                           scene_numbers=scene_numbers, cover_page=False,
                           revision_note=revision_note, changed_pages_only=True,
                           revision_baseline=self.revision_baseline if revision_note else None)
            else:
                export_pdf(p, self.metadata, export_buffer,
                           scene_numbers=scene_numbers,
                           cover_page=cover_enabled,
                           revision_note=revision_note,
                           revision_baseline=self.revision_baseline if revision_note else None)
            self.status = f"Exported PDF: {p}"
            if pdf_geometry.PDF_FONT_WARNING:
                self.status += f" ({pdf_geometry.PDF_FONT_WARNING})"
        except Exception as e:
            self.status = f"PDF export failed: {e}"

    def do_cover_prompt(self):
        """:cover -- (re-)ask the cover-page fields on demand, prefilled
        with whatever's already set, then drop back into the screenplay.

        Unlike do_export_pdf()'s own one-shot auto-prompt (which only
        fires once per session, see _title_prompt_shown), this is a
        manual command: it resets that one-shot state and shows the
        prompt every single time it's run, however many times that is.
        """
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        self._title_prompt_shown = False
        probed = new_file_metadata(
            self.stdscr, self.cfg,
            heading="Cover Page  (Enter keeps a value, clear it + Enter removes it)",
            initial=self.metadata)
        self.stdscr.clear()
        self._update_cover_fields(probed)
        if not self.cfg["general"].get("cover_page", True):
            self.status = ("Cover page saved, but general.cover_page = false "
                            "in config -- :pdf exports won't include one.")
        elif probed:
            self.status = "Cover page updated."
        else:
            self.status = "Cover page cleared -- :pdf will export with no cover page."

    def _update_cover_fields(self, fields):
        patch = TitlePatch.between(self.metadata, fields)
        if not patch.changes:
            return
        self.snapshot()
        self.touch(title_patch=patch)
        patch.apply(self.metadata)
        self._page_cache = (1, 1, float("-inf"))

    # -- word / page estimate --------------------------------------------
    PAGE_ESTIMATE_REFRESH = 0.5  # seconds

    def _has_title_page(self):
        """Whether export_pdf() will insert a separate title page ahead of
        the script -- mirrors its own `if cover_page and metadata:` check
        exactly, so the TUI's page count and the exported PDF's page count
        always agree on whether that extra page exists."""
        return bool(self.metadata) and self.cfg["general"].get("cover_page", True)

    def page_estimate(self):
        """Page count for the status bar, matching the exported PDF
        page-for-page (title page included, if there is one).

        Recompute at most twice a second during typing. The same snapshot
        provides the cursor's page, including paired dialogue positions.
        """
        total_pdf_pages, _, cached_at = self._page_cache
        now = time.monotonic()
        if now - cached_at < self.PAGE_ESTIMATE_REFRESH:
            return total_pdf_pages
        positions, script_pages = paginate_buffer(self.buffer)
        self._page_positions = (self.buffer_rev, len(self.buffer), positions)
        self._page_at_cache = None
        total_pdf_pages = script_pages + (1 if self._has_title_page() else 0)
        self._page_cache = (total_pdf_pages, script_pages, now)
        return total_pdf_pages

    def _script_pages(self):
        """Script-only page count (no title page) behind the cached
        page_estimate() value -- used for the runtime estimate, where a
        title page isn't screen time. Always freshly consistent with
        page_estimate() since they share the same throttled cache."""
        self.page_estimate()  # refreshes self._page_cache if stale
        return self._page_cache[1]

    def page_number_at(self, line_index, *, allow_stale=False):
        """Read the line's physical page, including the cover offset."""
        positions = getattr(self, "_page_positions", None)
        buf_len = len(self.buffer)
        cover = int(self._has_title_page())
        if allow_stale and positions is not None and positions[1] == buf_len:
            return positions[2][line_index][0] + cover
        cache = self._page_at_cache
        if cache is not None and cache[0] == line_index and cache[1] == buf_len:
            return cache[2]
        key = self.buffer_rev, buf_len
        if positions is None or positions[:2] != key:
            starts, _ = paginate_buffer(self.buffer)
            self._page_positions = (*key, starts)
        else:
            starts = positions[2]
        result = starts[line_index][0] + cover
        self._page_at_cache = (line_index, buf_len, result)
        return result

    def _heading_indices(self):
        """Buffer indices of every HEADING line, in order -- cached against
        buffer_rev so scene_number_at() (called per visible heading, every
        render) doesn't rescan the whole document each time."""
        cached = getattr(self, "_heading_index_cache", None)
        if cached is not None and cached[0] == self.buffer_rev:
            return cached[1]
        indices = [i for i, ln in enumerate(self.buffer) if ln["type"] == "heading"]
        self._heading_index_cache = (self.buffer_rev, indices)
        return indices

    def scene_number_at(self, line_index):
        """1-based scene number for the heading at `line_index` -- None if
        that line isn't a heading. Matches the order :scenes lists them
        in."""
        if self.buffer[line_index]["type"] != "heading":
            return None
        return self._heading_indices().index(line_index) + 1

    def _display_scene_numbers(self):
        cached = getattr(self, "_scene_label_cache", None)
        if cached is None or cached[0] != self.buffer_rev:
            heads = self._heading_indices()
            labels = displayed_scene_labels([self.buffer[index].text for index in heads])
            cached = self._scene_label_cache = (self.buffer_rev, dict(zip(heads, labels)))
        return cached[1]

    def jump_to_scene(self, n):
        """Move the cursor to the Nth scene heading (1-based, same
        numbering as the gutter and :scenes). Bound to <N>G in NORMAL mode
        and to the :scene N command."""
        heads = self._heading_indices()
        if not heads:
            self.status = "No scenes yet."
            return
        n = max(1, min(n, len(heads)))
        self.cy = heads[n - 1]
        self.cx = 0
        self.status = f"Scene {n}/{len(heads)}."

    def runtime_estimate_minutes(self):
        """Rough screen-time estimate using the standard industry rule of
        thumb that one properly-formatted page runs about one minute of
        screen time. Uses script pages only (not the title page, which
        isn't screen time). It's exactly as approximate as that rule is
        (action-heavy pages run faster, dialogue-heavy pages slower) --
        good enough for a status-bar ballpark, not a substitute for a
        table read."""
        return self._script_pages()
