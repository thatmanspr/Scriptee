"""Curses presentation for the editor; no persistence or mutation logic."""
import curses
from pathlib import Path
from config import COLOR_MAP
from text_format import WRAP_WIDTH, INDENT, TYPE_LABELS, styled_wrap, cursor_position
from pdf_export import find_dual_pair
from fountain import split_scene_number
from production import issued_note, locked_page_label
from ui_helpers import safe_addstr


class EditorRenderer:
    # -- colors --------------------------------------------------------
    def setup_colors(self):
        curses.start_color()
        curses.use_default_colors()
        colors = self.cfg["colors"]
        self.pairs = {}
        names = ["heading", "character", "dialogue", "transition",
                 "action", "shot", "parenthetical", "accent"]
        for i, name in enumerate(names, start=1):
            fg = COLOR_MAP.get(colors.get(name, "white"), curses.COLOR_WHITE)
            curses.init_pair(i, fg, -1)
            self.pairs[name] = curses.color_pair(i)

    def attr_for_type(self, t):
        return self.pairs.get(t, 0)

    # -- render -----------------------------------------------------------
    # The widest column any element actually uses: CHARACTER (indent 22 +
    # width 40 = 62) and TRANSITION (right-aligned within a 74-wide column)
    # are the outer edges; everything else (heading/action/shot at 0+60,
    # dialogue at 10+40, parenthetical at 18+32) sits inside that. Plus a
    # left gutter for the scene-number column and a matching right pad, so
    # the whole block reads as one deliberate "page" rather than text
    # jammed against the left edge with the rest of a wide terminal empty.
    PAGE_LEFT_GUTTER = 4
    PAGE_CONTENT_WIDTH = 74
    PAGE_RIGHT_PAD = 4
    PAGE_BLOCK_WIDTH = PAGE_LEFT_GUTTER + PAGE_CONTENT_WIDTH + PAGE_RIGHT_PAD
    # Two-column layout for a Fountain dual-dialogue pair (see
    # find_dual_pair()) -- splits PAGE_CONTENT_WIDTH the same way export_pdf()
    # splits the printed page, so the terminal view stops lying about what
    # the PDF will actually look like. Independent of WRAP_WIDTH/INDENT
    # (which are user-configurable per format.wrap_width/indent) since a
    # dual pair's columns are a fixed fraction of the page block, not a
    # per-element setting -- mirrors how PAGE_LEFT_GUTTER etc. above aren't
    # configurable either.
    PAGE_DUAL_GUTTER = 4
    PAGE_DUAL_COL_WIDTH = (PAGE_CONTENT_WIDTH - PAGE_DUAL_GUTTER) // 2

    def _render_dual_block(self, stdscr, origin, screen_row, content_h,
                            i, block1_end, second_start, block2_end):
        """Draw a Fountain dual-dialogue pair (see find_dual_pair()) as two
        real side-by-side columns at PAGE_DUAL_COL_WIDTH, mirroring
        export_pdf()'s layout instead of the old single-column stand-in.
        Returns (screen_row, cursor_screen_pos) -- cursor_screen_pos stays
        None unless self.cy falls on a line inside this block, in which
        case it's the (row, col) render() should move the terminal cursor
        to, same contract as the single-column path below.

        Rows are built per-source-line (not flattened across the whole
        block) specifically so each row stays tagged with the buffer index
        and local wrapped-row it came from -- that's what lets the cursor
        be placed correctly when it's sitting inside this block, the same
        way the single-column loop tracks it via `screen_row - len(rows) +
        cursor_row`.
        """
        col_w = self.PAGE_DUAL_COL_WIDTH
        col1_x = origin
        col2_x = origin + col_w + self.PAGE_DUAL_GUTTER

        def column_rows(start, end):
            # -> [(buf_idx, local_row_idx, row), ...] flattened in draw order
            out = []
            for idx in range(start, end + 1):
                for li, row in enumerate(styled_wrap(self.buffer[idx], col_w)):
                    out.append((idx, li, row))
            return out

        col1 = column_rows(i, block1_end)
        col2 = column_rows(second_start, block2_end)
        n_rows = max(len(col1), len(col2))
        cursor_screen_pos = None
        selection = self.selection_bounds()

        for r in range(n_rows):
            if screen_row >= content_h:
                break
            for col_x, col in ((col1_x, col1), (col2_x, col2)):
                if r >= len(col):
                    continue
                buf_idx, local_row, row = col[r]
                t = self.buffer[buf_idx]["type"]
                plain = "".join(c for c, _ in row)
                # CHARACTER cues center over their column, like the PDF's
                # _draw_styled_row_centered(); PARENTHETICAL/DIALOGUE stay
                # left-aligned to the column edge -- there's no room in a
                # ~35-char column for the wider single-column indents.
                x = col_x + max(0, (col_w - len(plain)) // 2) if t == "character" else col_x
                cx = x
                for substr, style in row:
                    attr = self.attr_for_type(t)
                    if buf_idx in selection:
                        attr |= curses.A_REVERSE
                    if style == "bold":
                        attr |= curses.A_BOLD
                    elif style == "italic":
                        attr |= curses.A_UNDERLINE
                    safe_addstr(stdscr, screen_row, cx, substr, attr)
                    cx += len(substr)
                if buf_idx == self.cy:
                    cursor_row, cursor_col = cursor_position(self.buffer[buf_idx], col_w, self.cx)
                    if cursor_row == local_row:
                        cursor_screen_pos = (screen_row, x + cursor_col)
            screen_row += 1
        return screen_row, cursor_screen_pos

    @staticmethod
    def _display_element(line):
        if issued_note(line):
            return {"type": "note", "text": "[Issued script]"}
        if (label := locked_page_label(line)) is not None:
            return {"type": "pagebreak", "text": f"[Locked page {label}]"}
        if line["type"] == "heading":
            text, label = split_scene_number(line["text"])
            if label is not None:
                return {"type": "heading", "text": text}
        return line

    def render(self):
        stdscr = self.stdscr
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        content_h = h - 3
        # Centers the page block in wide terminals; on anything narrower
        # than the block itself (e.g. a stock 80-col terminal) block_x0 is
        # 0 and origin falls back to the old fixed left margin, so nothing
        # regresses for people already running it at a normal width.
        block_x0 = max(0, (w - self.PAGE_BLOCK_WIDTH) // 2)
        origin = block_x0 + self.PAGE_LEFT_GUTTER
        page_right = origin + self.PAGE_CONTENT_WIDTH
        # Faint page-edge rules so the centered block reads as an
        # intentional page rather than an unexplained gap on both sides --
        # only worth drawing once there's actually margin to frame.
        if block_x0 > 1:
            frame_attr = self.pairs.get("accent", 0) | curses.A_DIM
            left_rule = block_x0
            right_rule = min(w - 1, block_x0 + self.PAGE_BLOCK_WIDTH - 1)
            for row in range(content_h):
                safe_addstr(stdscr, row, left_rule, "\u2502", frame_attr)
                safe_addstr(stdscr, row, right_rule, "\u2502", frame_attr)
        # figure out which buffer line to start rendering from (simple scroll)
        start = max(0, self.cy - content_h // 2)
        revised_marks = self.revised_line_indices()
        scene_labels = self._display_scene_numbers()
        selection = self.selection_bounds()

        screen_row = 0
        cursor_screen_pos = None
        i = start
        while i < len(self.buffer) and screen_row < content_h:
            line = self.buffer[i]
            t = line["type"]
            # A dual-dialogue pair (see find_dual_pair()) renders as two
            # real side-by-side columns here, matching what :pdf actually
            # prints, instead of walking the two blocks one after another
            # like ordinary single-column dialogue.
            if t == "character" and not line.get("dual"):
                pair = find_dual_pair(self.buffer, i)
                if pair is not None:
                    block1_end, second_start, block2_end = pair
                    screen_row, dual_cursor = self._render_dual_block(
                        stdscr, origin, screen_row, content_h,
                        i, block1_end, second_start, block2_end)
                    if dual_cursor is not None:
                        cursor_screen_pos = dual_cursor
                    i = block2_end + 1
                    continue
            width = WRAP_WIDTH.get(t, 60)
            indent = INDENT.get(t)
            display = self._display_element(line)
            rows = styled_wrap(display, width)
            plain_rows = ["".join(c for c, _ in row) for row in rows]
            for wi, row in enumerate(rows):
                if screen_row >= content_h:
                    break
                plain = plain_rows[wi]
                if indent is None:  # right aligned (transition)
                    x = max(origin, page_right - len(plain))
                elif t == "character":
                    # Center over the DIALOGUE block below it (not its own
                    # INDENT/WRAP_WIDTH band, which starts further right
                    # and extends well past where dialogue actually ends)
                    # -- INDENT["character"] alone is a fixed left tab, so
                    # a short cue like "JOHN" sat visibly left of a long
                    # one like "THE STRANGER" instead of both reading as
                    # centered above the same dialogue paragraph. Mirrors
                    # the same (width - len(plain)) // 2 treatment
                    # _render_dual_block() already does for character cues
                    # over a dual-dialogue column, just referenced against
                    # dialogue's band instead of the character column's
                    # own. export_pdf() intentionally keeps the fixed-tab
                    # convention for non-dual cues -- this only changes
                    # how it looks while writing.
                    dlg_indent = INDENT.get("dialogue", 10)
                    dlg_width = WRAP_WIDTH.get("dialogue", 40)
                    dlg_center = origin + dlg_indent + dlg_width / 2
                    x = max(origin, round(dlg_center - len(plain) / 2))
                else:
                    x = origin + indent
                # Scene number gutter: only on a heading's first wrapped
                # row, so a long heading that wraps doesn't repeat it.
                if t == "heading" and wi == 0:
                    scene_no = scene_labels[i]
                    safe_addstr(stdscr, screen_row, max(0, x - len(scene_no) - 1),
                                scene_no, curses.A_BOLD | self.pairs.get("accent", 0))
                # Revision mark: a "*" one column left of the page-block's
                # own left edge, on an element's first wrapped row only
                # (matching how the scene-number gutter above also only
                # marks a heading's first row) -- see revised_line_indices().
                if wi == 0 and line.get("annotations"):
                    safe_addstr(stdscr, screen_row, max(0, block_x0 + 1), "~", curses.A_DIM)
                if wi == 0 and i in revised_marks:
                    safe_addstr(stdscr, screen_row, max(0, block_x0),
                                "*", curses.A_BOLD | self.pairs.get("accent", 0))
                col = x
                for substr, style in row:
                    attr = self.attr_for_type(t)
                    if i in selection:
                        attr |= curses.A_REVERSE
                    if style == "bold":
                        attr |= curses.A_BOLD
                    elif style == "italic":
                        attr |= curses.A_UNDERLINE
                    safe_addstr(stdscr, screen_row, col, substr, attr)
                    col += len(substr)
                screen_row += 1
            if i == self.cy:
                cursor_row, cursor_col = cursor_position(display, width, min(self.cx, len(display["text"])))
                # Clamp to the rows actually drawn -- if this line's own
                # wrapped rows didn't all fit before content_h cut the loop
                # off (a very long single element on a short terminal), the
                # unclamped math could point above where this line started
                # or at a row that was never drawn.
                cursor_row = min(cursor_row, len(rows) - 1)
                base_row = max(0, screen_row - len(rows) + cursor_row)
                base_row = min(base_row, screen_row - 1)
                if indent is None:
                    line_x = max(origin, page_right - len(plain_rows[cursor_row]))
                else:
                    line_x = origin + indent
                cursor_screen_pos = (base_row, line_x + cursor_col)
            i += 1

        # status bar
        if selection:
            mode_str = f"-- VISUAL {selection.start + 1}-{selection.stop} --"
        else:
            mode_str = "-- READ-ONLY --" if self.readonly else f"-- {self.mode} --"
        type_str = TYPE_LABELS.get(self.buffer[self.cy]["type"], "?")
        pages = self.page_estimate()
        mins = self.runtime_estimate_minutes()
        runtime_str = f"{mins // 60}h{mins % 60:02d}m" if mins >= 60 else f"{mins}min"
        dirty_flag = "*" if self.dirty else ""
        fname = Path(self.filepath).name if self.filepath else "[No Name]"
        left = f"{mode_str}  [{type_str}]  {fname}{dirty_flag}"
        cur_page = self.page_number_at(self.cy, allow_stale=True)
        right = f"~{pages}p (~{runtime_str})  Pg {cur_page}/{pages}  Ln {self.cy+1}/{len(self.buffer)}"
        safe_addstr(stdscr, h - 3, 0, "-" * w, self.pairs.get("accent", 0))
        safe_addstr(stdscr, h - 2, 1, left, curses.A_BOLD)
        safe_addstr(stdscr, h - 2, max(1, w - len(right) - 1), right)

        if self.mode == "COMMAND":
            safe_addstr(stdscr, h - 1, 0, ":" + self.cmdline)
        elif self.mode == "SEARCH":
            safe_addstr(stdscr, h - 1, 0, "/" + self.cmdline)
        else:
            safe_addstr(stdscr, h - 1, 0, self.status[: w - 1])

        # cursor_screen_pos stays None when the current line's row never
        # got drawn at all -- e.g. a terminal resized down so far that
        # content_h is 0 or the current line falls outside the visible
        # window. Previously that meant move() was simply skipped for the
        # frame, leaving the real terminal cursor sitting at whatever
        # position it was left at *before* the resize -- which can be well
        # outside the new, smaller screen. Always move() somewhere valid
        # for the current dimensions (falling back to the bottom-left,
        # which is always in range) so the cursor never goes stale across
        # a resize.
        if cursor_screen_pos:
            sy, sx = cursor_screen_pos
        else:
            sy, sx = h - 1, 0
        stdscr.move(max(0, min(sy, h - 1)), max(0, min(sx, w - 1)))
        stdscr.refresh()


