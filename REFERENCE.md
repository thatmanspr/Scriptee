# Scriptee 3 — User reference

This guide covers the Linux-first 3.0.1 release. Start with the [cheat sheet](CHEATSHEET.md) for everyday keys. Command examples use default bindings; `:help` and `scriptee --list-commands` report your active configuration.

- [Installation](#install--run)
- [Modes and elements](#modes)
- [Movement and editing](#movement--basic-editing)
- [Undo and revisions](#undo--redo)
- [Saving and PDF export](#saving-quitting-opening)
- [Configuration](#config-reference)
- [Advanced editing](#editing-and-navigation)
- [Draft comparison](#draft-comparison)
- [Production and interchange](#scene-numbers-omissions-and-fdx)
- [Complete command index](#complete-command-index)
- [Complete configuration template](#complete-configuration-template)

## Install & run

```bash
chmod +x install.sh
./install.sh
scriptee
```

The installer checks Python 3.11+, curses and virtual-environment support, stages a private installation, installs dependencies and publishes the user-local launcher only after runtime checks. It never invokes sudo or modifies system Python. Missing prerequisites produce actionable guidance. Defaults work without a user configuration. Copy the supplied `config.toml` to your config directory only if you want to customize it. Existing settings are preserved. See [README](README.md) for PATH and offline installation.

## Modes

Vim-style modal editing. `Esc` returns to NORMAL in the editor. Whole-element selection is also available via `:select`.

| Mode | Entered with | What it does |
|---|---|---|
| **NORMAL** | (default / `Esc`) | Move around, issue commands |
| **INSERT** | `i` / `a` / `o` / `O` / `Enter` | Type screenplay text |
| **COMMAND** | `:` | Set a line's type, or run a `:`-command |
| **SEARCH** | `/` | Search for text in the buffer |

## Line types

`:` + a letter, in NORMAL mode, sets the current line's element type and enters INSERT mode.
Indent, wrap width, and uppercasing update immediately.

| Command | Element | Example |
|---|---|---|
| `:h` | Scene heading | `INT. KITCHEN - DAY` |
| `:a` | Action | `He pours the coffee, hands shaking.` |
| `:c` | Character | `VIKRANTH` |
| `:d` | Dialogue | `Parledu ra.` |
| `:p` | Parenthetical | `(quietly)` |
| `:s` | Shot | `CLOSE ON THE PHOTO FRAME` |
| `:t` | Transition | `CUT TO:` |

**Example** — turning a plain line into a scene heading:

```
1. Type "int kitchen day" on a blank line.
2. Press Esc to leave INSERT.
3. Type :h and Enter.
   -> the line becomes "INT KITCHEN DAY", formatted as a heading.
      Fix it up to "INT. KITCHEN - DAY" and keep writing.
```

`:` is the only thing that changes a line's type — `Enter` never
reclassifies a line on its own.

## Moving between elements

`Enter` (and `o`, open line below) opens a new line and drops you
straight into INSERT:

- After **CHARACTER**, **PARENTHETICAL**, or **DIALOGUE**, the new line
  continues as **DIALOGUE**.
- After anything else (**ACTION**, **HEADING**, **SHOT**,
  **TRANSITION**), the new line defaults to **ACTION**.

Override the default with `:` + a type letter. Backspacing right after
`Enter` merges back into the end of the previous line, as usual.

**Example — a full exchange:**

```
:c  Enter  VIKRANTH  Enter        -> types "VIKRANTH", continues DIALOGUE
Parledu ra.  Enter                -> types the line, continues DIALOGUE
Esc  :c  Enter  RISHITHA  Enter   -> new speaker
Vaadu na mundhe...  Esc           -> done, back to NORMAL
```

## Movement & basic editing

Standard vim motions (remappable — see [Config](#config-reference)):

| Key | Action |
|---|---|
| `h` `j` `k` `l` | left / down / up / right |
| `^` | jump to the first word of the line (skips leading blanks) |
| `$` | jump to the last character of the line |
| `i` | insert before cursor |
| `a` | insert after cursor |
| `o` | open a new line below, insert |
| `O` | open a new line above, insert |
| `N` | insert a blank line below the cursor, **stay in NORMAL** (no insert) |
| `x` | delete character under cursor |
| `dd` | delete (cut) current line (press `d` twice) |
| `yy` | yank (copy) current line (press `y` twice) |
| `p` | paste the register on a new line below the cursor |
| `P` | paste the register on a new line above the cursor |
| `e` | unlock a file opened read-only from the shell |

`j`/`k` (and the arrow keys in INSERT mode) move by visual row, not
straight to the next element. On a wrapped ACTION/DIALOGUE line, moving
down from the first row lands on the line's second row at the same
column, not on the next element — only from the last row does down
cross into the next element. Up mirrors this.

`^` and `$` mirror vim: `^` lands on the first non-blank character (the
start of the first *word*), not necessarily column 0, and falls back to
column 0 on a blank/whitespace-only line; `$` lands *on* the last
character, not one column past it (that "past the end" slot is where
`a` moves you, for appending). Plain `0` isn't bound to "start of line"
the way vim binds it, since digits are already used as a count prefix
for `G` (e.g. `12G` jumps to scene 12).

`N` is the odd one out next to `o`/`O`: it opens a blank ACTION line
below the cursor (moving you onto it) but leaves you in NORMAL instead
of dropping into INSERT — for when you just want the spacing (e.g.
before a new scene) without typing right away. `Enter`, in INSERT mode,
already opens a new line of its own (see [Moving between
elements](#moving-between-elements) above) — `N` is the NORMAL-mode
equivalent for when you don't want to type yet.

## Yank / paste

`yy` copies the whole current line (element type included) into a
single-line register; `dd` fills the same register with whatever it cuts,
so a delete can be moved elsewhere with `p`/`P` just like a yank. `p`
pastes as a new line below the cursor, `P` above it — always a full new
line, never a mid-line splice. Both are one undoable step (`u` reverts
a paste like any other edit).

The scratch register is overwritten by subsequent cuts or yanks. Use `:select` to copy whole-element ranges, `:register save NAME` and `:register use NAME` for named registers, and `:clipboard` for system clipboard operations. Registers are session-local. Character-wise visual selection is not implemented.

## Undo / redo

`u` undoes the last change, `Ctrl-r` redoes it — undo history is a real
*tree*, not a flat stack: undoing and then making a different edit than
the one you undid doesn't destroy the old "future", it just becomes a
sibling branch. Plain `u`/`Ctrl-r` always follow the branch you were
just on (so day-to-day it feels exactly like a linear undo/redo), and
`:undotree` opens a picker over every branch the session has forked
into, letting you jump straight to any of them. Up to
`behavior.max_undo_steps` (default 50) steps of *unbranched* history are
kept — a tree with active branches can grow past that cap, since
discarding a branch to make room is exactly what this feature exists to
avoid.

## Revision color-set tracking

`:revision <color>` locks the current draft in as a new baseline and
starts tracking every line changed from that point on — the standard
white/blue/pink/yellow "what changed since last draft" workflow. Locked
lines get a `*` both in the editor's left gutter and in the exported
PDF's right margin, and every PDF page carries a small
"`COLOR REVISION -- date`" stamp once a color's been locked.

| Command | Effect |
|---|---|
| `:revision` | Show the current color and how many lines are marked changed |
| `:revision <color>` | Lock the buffer as the new baseline, start tracking under `<color>` |
| `:revision next` | Lock in the next color in the standard rotation |
| `:revision history` | List saved revision history |
| `:revision off` | Clear tracking, back to White (no marks) |

The standard nine-color rotation is White → Blue → Pink → Yellow →
Green → Goldenrod → Buff → Salmon → Cherry, wrapping back to Blue after
Cherry (White is never re-entered by `next` — it only ever means "before
the first lock"). The current color is saved to the title page as a
plain `Revision: <color>` field, so reopening the file resumes on the
right color. Scriptee stores the baseline and revision history locally
in a path-keyed `.state.json` sidecar when the screenplay is saved or
autosaved. Pure deletions mark the adjacent surviving line; dual-dialogue
and centered-format changes are also detected. Use `:scriptlock` and `:pdf changed` for locked-page production revision tracking.

## Search

`/text` + `Enter` searches the whole buffer (wraps around); `n` repeats
the last search. Case-insensitive.

## Inline styling

Fountain markup typed directly into ACTION/DIALOGUE/etc. text:

| Type this | Get |
|---|---|
| `*italic*` | Italic (real `Courier-Oblique` in the exported PDF) |
| `**bold**` | Bold (real `Courier-Bold` in the exported PDF) |

```
He picks up the *photo frame* and just **stares**.
```

Bold/italic spans survive a wrap point — a styled phrase that spills
onto a second row stays styled on both rows.

## Tab autocomplete

In INSERT mode, `Tab` autocompletes from what you've already written
elsewhere in the script:

- **CHARACTER** lines cycle through character names used elsewhere.
- **HEADING** lines cycle through scene headings already written.
- **TRANSITION** lines cycle built-ins (`CUT TO:`, `FADE OUT.`, ... —
  configurable, see `[transitions]`) plus any you've typed yourself.

Type a few letters to narrow the matches; press `Tab` again to cycle to
the next match; any other key ends the cycle.

```
:c Enter VIK<Tab>   -> if "VIKRANTH" appears earlier in the script,
                        Tab completes it immediately.
```

## `:lc` / `:lh` / `:lt` — resume the last cue

On an empty line, fill it in from whatever was most recently used above
the cursor, and drop straight into INSERT:

| Command | Resumes |
|---|---|
| `:lc` | Last **CHARACTER** used above (strips any `(V.O.)`-style extension) |
| `:lh` | Last **SCENE HEADING** used above, verbatim |
| `:lt` | Last **TRANSITION** used above, verbatim |

**Example** — resuming the same speaker after an action beat:

```
VIKRANTH
Parledu ra.

He looks away, then back at her.

o Esc :lc Enter    -> new line, filled with "VIKRANTH", continues DIALOGUE
Nenu osthanu.
```

## `:rename` — rename a character everywhere

```
:rename OLD NEW
:rename "OLD MAN" "YOUNG MAN"      (quote multi-word names)
:rename OLD NEW --all              (also sweep ACTION/DIALOGUE prose)
```

Sweeps every CHARACTER cue matching `OLD` (case-insensitive) to `NEW`,
preserving any `(V.O.)`/`(CONT'D)`-style extension. One undoable step
(`u` reverts the whole sweep).

By default that's *all* it touches — a mention of the name in ACTION
prose or DIALOGUE is left alone. Add `--all` (or `-a`) to also replace
whole-word, case-insensitive mentions of `OLD` in the same line types
`:pdf char` searches (ACTION + DIALOGUE by default, configurable via
`character_export.search_in` — see [Config reference](#config-reference)). Each
prose match is reshaped to match its own capitalization — ALL CAPS stays
ALL CAPS, "Title Case"/"Sentence case" becomes Title Case, anything else
becomes lowercase — so a sweep doesn't leave a stray "JOHN" or "MARK"
sitting in the middle of a sentence. That's a heuristic: unusual
capitalization in the source can still come out wrong, so skim the
result. `--all` does not follow `character_export.aliases` — it matches
`OLD` literally, the same as the cue sweep. See
[Limitations](#development-and-limitations).

## `:dual` — dual (simultaneous) dialogue

Marks the current CHARACTER cue as pairing with the CHARACTER + DIALOGUE
block directly above it — two people talking over each other, printed
as two side-by-side columns on export. Same as pressing the
`dual_dialogue` key (`D` by default).

**Example:**

```
VIKRANTH
Nuvvu matladaku..

RISHITHA           <- write this cue + its dialogue first
Em chestav ra?
                     then, with cursor on RISHITHA's line: :dual (or D)
                     -> both cues render as two side-by-side columns,
                        right here in the editor and in :pdf.
```

Write the first CHARACTER+DIALOGUE block, then the second cue, then run
`:dual`/`D` on that second cue — it pairs backward with whatever's
directly above (blank lines OK). If there's nothing valid to pair with,
the status bar explains why.

If a pair runs long enough to hit a page break in `:pdf`, it splits
mid-block instead of moving to a fresh page as one atomic unit:
whichever column(s) are still mid-speech at the break get `(MORE)` at
the foot of the page and their cue repeated with `(CONT'D)` at the top
of the next, the same treatment single-column dialogue gets. A break
that instead falls between cues (rather than mid-speech) just rolls
onto a fresh page plainly, with no `(MORE)`/`(CONT'D)` — same rule
single-column dialogue follows.

## `:version` — numbered drafts of a script

Branch a script into numbered sibling files (`Interlude.fountain` →
`Interlude_v2.fountain` → `Interlude_v3.fountain`, ...) without losing
track of earlier drafts, and move between them from inside the editor.
Needs the current file saved at least once (`:w`) before any of this
works — there's nothing to number yet otherwise.

| Command | Does |
|---|---|
| `:version` | Show which version this file is, and prompt to (re)name it — Enter keeps the current label, clear + Enter removes it |
| `:version new [label]` | Branch off a new numbered sibling file, carrying over the current buffer (including unsaved edits), and switch to editing it. The old file is left untouched. Prompts for a label if none is given; `:version n` also works. |
| `:version switch` | Browse every version of this script — `j`/`k` move, `Enter` switches, `q`/`Esc` backs out. `:version list` also works. |
| `:version N` | Jump straight to version `N` without the picker |
| `:version label <name>` | Name the current version in one line, no prompt |

Switching versions with unsaved changes is refused, same as `:q` — add
`!` to override and discard them anyway, e.g. `:version 3!` or
`:version switch!`.

**Example:**

```
:w                       -> save "Interlude.fountain" first
:version new             -> prompts for a label, then creates and
                             switches to "Interlude_v2.fountain"
...edit...
:version switch          -> browse every version, Enter to jump back
:version 1               -> or jump straight to version 1
```

Saving a brand-new file under a name that looks like another version of
an existing one already in the same folder (e.g. saving
`Interlude v2.fountain` next to an existing `Interlude.fountain`) asks
whether to fold it into that version group instead of leaving two
similarly-named standalone files sitting loose in the same directory.

## `:scenes` / `:stats` / jumping around

| Command | Does |
|---|---|
| `:scenes` | Pop up a jump-list of every scene heading. `j`/`k` move, `Enter` jumps, `q`/`Esc` closes. |
| `:stats` | Word counts + a per-character dialogue breakdown (lines/words each). `j`/`k` scrolls. |
| `:scene N` | Jump straight to scene `N` (same numbering as the left gutter / `:scenes`) |
| `<N>G` | Same as `:scene N`, from NORMAL mode — e.g. `12G` jumps to scene 12 |
| `G` | Jump to the last line (no count prefix) |
| `:42` | Jump to line 42 |

## `:flag` / `:flags` — scene flags

Lightweight bookmarks for scenes that need another pass — a beat that
doesn't land yet, a line to double-check, a note to yourself before a
table read. Each flag can carry an optional comment, and every flag gets
a number of its own (shown in `:flags`, separate from the scene number
it points at).

| Command | Does |
|---|---|
| `:flag` | Flag the scene the cursor is currently in. |
| `:flag N` | Flag scene `N` instead. |
| `:flag <comment>` | Flag the current scene with a note, e.g. `:flag tighten this exchange`. |
| `:flag N <comment>` | Flag scene `N` with a note, e.g. `:flag 4 too on-the-nose`. |
| `:flags` | Open the flag list — `j`/`k` move, `Enter` jumps to that flag's scene, `d` deletes it, `q`/`Esc` closes. |
| `:flags N` | Jump straight to flag `N`'s scene, without opening the list — same split as `:scene N` vs `:scenes`. |
| `:unflag` | Remove the flag on the current scene, if it has one. |
| `:unflag N` | Remove flag number `N` (the number `:flags` shows it as — not scene `N`). |

Flagging an already-flagged scene again replaces its comment rather than
creating a second entry, so `:flag 4 note` is safe to run more than
once. Flags are numbered by scene order (the earliest-flagged scene in
the script is always flag 1), so that numbering can shift as flags are
added or removed elsewhere in the list — same spirit as scene numbers
themselves, which are positional, not fixed IDs.

Flags live in a small sidecar file next to the script's autosave slot
(not inside the `.fountain` file itself), so a flagged script stays a
plain, portable Fountain file that opens the same in any other tool.
New flags follow the live heading through edits and reorder, even when two
headings have identical wording. If the original heading is removed, its
flag stays visible as missing. Undo can restore the target. After a save,
reopen uses the recorded position only when the screenplay fingerprint
matches. If the file changed externally, the flag is retained for review.
Old positional flags resolve only when the recorded scene and unique heading
agree. Creating a new version carries flags forward. Flag changes made with
unsaved edits stay in the session and its recovery data until an explicit
save publishes them with the matching screenplay.

## `.` — repeat the last command

In NORMAL mode, `.` re-runs whatever `:` command you last executed —
`:lc`, `:rename OLD NEW`, `:w`, `:pdf`, an element-type shortcut, etc.
Repeated presses re-run the original command, not "repeat the repeat."

## Saving, quitting, opening

| Command | Does |
|---|---|
| `:w` | Save (Fountain format) |
| `:w <path>` | Save to a specific path |
| `:wq` | Save and quit |
| `:wq <path>` | Save to path and quit |
| `:q` | Quit — refuses with a warning if there are unsaved changes |
| `:q!` | Quit, discarding unsaved changes |
| `:o` | Open a different screenplay without leaving Scriptee (same picker as `[o]` at the start menu) |

Files save as `.fountain` — plain-text, git-diffable, readable in any
editor, importable by other Fountain tools (Highland, Fade In,
Slugline, ...). Default save location is `general.save_dir`
(`~/Documents/Scripts` out of the box). A brand-new, never-saved script
gets its own subfolder named after its Title — e.g. a script titled
"Interlude" saves to `~/Documents/Scripts/Interlude/Interlude.fountain`
(and any default-location `:pdf` export lands right alongside it in the
same folder). Once a script has a real path (saved, or opened from
somewhere else), that path is used as-is — this only applies to picking
a location for a script that's never been saved before.

## `:pdf` / `:cover` — PDF export

```
:pdf                        -> export next to the saved file
:pdf ~/Desktop/draft.pdf    -> export to a specific path
:cover                      -> (re-)fill in Title/Author/Genre/... fields
```

`:pdf` produces an industry-formatted screenplay PDF: correct margins,
Courier 12pt (or a custom embedded font, see Config), scene numbers in
the left gutter, bold scene headings/transitions, semi-bold character
cues, italic parentheticals, `(MORE)`/`(CONT'D)` on a speech that splits
across a page, dual-dialogue columns, and a title page built from
whatever cover fields are set.

Blank-line spacing in the editor is normalized on export — `:pdf`
always prints the standard single-line gap between elements, matching
Final Draft/Highland/etc. output, regardless of how many blank lines you
left while writing.

If a script has no title page at all (e.g. imported from a `.fountain`
file that never had one) and you run `:pdf`, Scriptee asks once for the
same fields `[n]ew` screenplays get. `:cover` runs the same prompt on
demand, prefilled with whatever's already set.

### Sides — exporting a scene range or a single character's scenes

```
:pdf 5                       -> just scene 5
:pdf 1-10                    -> scenes 1 through 10
:pdf 1-10 ~/Desktop/side.pdf -> scenes 1-10, to a specific path
:pdf char VIKRANTH           -> every scene VIKRANTH appears in
:pdf char "OLD MAN"          -> quote multi-word names
:pdf character VIKRANTH out.pdf   -> "character" also works, with a path
```

A **scene range** (`N` or `N-M`) exports only those scene headings and
everything under them, in order.

A **character filter** (`char`/`character` + a name) exports every
scene that name appears in — as a CHARACTER cue, mentioned in ACTION
prose, and mentioned in another character's DIALOGUE (all three by
default; see `[character_export]` below to change this). This means a
scene where the character has no line of their own, or is only ever
talked *about* by someone else, is still included for full context.
A scene where the character has their own CHARACTER cue is always
included, regardless of that config.

Name matching is always case-insensitive and whole-word: `:pdf char AL`
won't match `ALEX` or `ALWAYS`, and `DANNY`/`danny`/`Danny` all match
the same way. If nothing matches — a bad scene number or a name that
isn't in the script — the status bar says so and nothing is exported.

**Nicknames/aliases:** if other characters refer to someone by a name
other than their CHARACTER cue (e.g. dialogue calls DANNY "Dan"), add an
alias so both names resolve to the same character:

```toml
[character_export.aliases]
DANNY = ["Dan"]
```

`:pdf char Danny` and `:pdf char Dan` then both pull in every scene
mentioning either name. See `[character_export]` in the
[Config reference](#config-reference) for the full options.

A scoped export:

- Keeps each scene's original number in the left-gutter stamp — a sides
  PDF for scenes 4, 9, and 12 is still labeled `4`, `9`, `12`.
- Gets its own title page, separate from the full script's own cover
  fields — see [Sides title page](#sides-title-page) below.
- Gets an auto-suffixed filename when no explicit path is given:
  `script.fountain` → `script_scenes_1-10.pdf` or `script_VIKRANTH.pdf`.
  Give an explicit path (as the last argument) to override that.

### Sides title page

Before writing the PDF, a scoped export asks for a one-line Title — just
that field, not the full `[prompts]` list `[n]ew`/`:cover` ask for:

```
Title -> [type something, or leave blank + Enter]
```

Leave it blank and Scriptee builds one for you:

- A scene range becomes `Sides (Scene 4 - Scene 9)` (or `Sides (Scene 5)`
  for a single scene).
- `:pdf char VIKRANTH` becomes `Sides - VIKRANTH Draft`.

Either way — typed or auto-generated — the rest of the title page
(Author, Genre, Year, Contact) is carried over as-is from the full
script's own cover fields (whatever `:cover` has set), and a small note
is printed under the title naming which script this is excerpted from:

```
      SIDES (SCENE 4 - SCENE 9)
   (an excerpt from Beach House)

         by Priya Menon
```

That excerpt note uses the full script's own Title, so it shows up
whether you typed a custom sides title or let one auto-generate — the
only thing that turns it off is `sides.excerpt_note = false` in config.
If the full script has no title of its own (see below), the note is
simply skipped rather than printing `(an excerpt from )`.

**Imported Fountain with no title page at all:** if you're working from
a `.fountain` file that never had a title page (nothing shows when you
run `:cover`), a scoped export still gets its own title page — `Sides
(Scene 4)`, `Sides - VIKRANTH Draft`, etc. — since that title doesn't
depend on the full script having one. There's just no Author/Contact/etc.
to carry over, and no excerpt note (nothing to excerpt *from*). Note
that this is separate from the *full* `:pdf` export's own "no title page
in this file" prompt (see above) — a scoped export never triggers that
one; it only ever asks its own one-field Title prompt.

Every part of this is configurable — see `[sides]` in the
[Config reference](#config-reference):

- `cover_page = false` turns off the scoped title page entirely,
  restoring the old "sides never get a cover page" behavior.
- `prompt_title = false` skips the Title prompt and always
  auto-generates.
- `title_format` / `title_format_single` / `character_title_format`
  control the auto-generated wording.
- `excerpt_note = false` (or `excerpt_format`) controls the "(an excerpt
  from ...)" line.

## `:help`

Pops up a reference of every mode, keybind, and command, reflecting your
actual config (a remap never leaves it showing stale letters). `j`/`k`/
arrows or Page Up/Down scroll, `Esc`/`q` closes.

## Opening files: fuzzy filter & recents

At the `[o]` open screen (or `:o` mid-session):

- `j`/`k` browse, `Enter` opens the highlighted file.
- `/` starts a live filter: the list narrows as you type, matching the
  filename as a subsequence (not necessarily contiguous), so `scnt`
  matches `scriptee_confidential.fountain`. `Esc` clears the filter.
- `e` types an exact path instead of picking from the list.

Recently-opened files (including ones outside `save_dir`) show up
first, deduplicated against the rest of `save_dir`.

## Opening a file from the shell

```bash
scriptee some/screenplay.fountain
```

Skips the start menu and opens that file directly. If it already
exists, it opens read-only (press `e` to unlock editing). A path that
doesn't exist yet behaves like `[n]ew`, fully editable, saving there.

## Autosave, backups and crash recovery

Autosave writes periodic recovery bundles, not the original screenplay. The default interval is 15 seconds of dirty editing. Use `:w` to commit the screenplay. Named recovery candidates open as copies; save them to a new unused path with `:w PATH` or create a new draft. Untitled recovered sessions appear under `r` on the start menu when available. Original recovery candidates are retained. Do not delete active lock files.

Explicit saves retain exact previous bytes in the configured backup directory (default 20 retained copies per screenplay). To recover a prior save, copy the relevant backup to a separate Fountain file and open it for review. Staged publication checks external screenplay and sidecar changes, and refuses conflicts rather than silently overwriting them. Advisory locks coordinate cooperating writers with the same recovery directory; external writers and real power-loss durability are not fully controlled. Save-as requires a new destination when recovering a named copy.

Recovery, revision sidecars, backups and optional history live under the configured local data directory. Back them up alongside your screenplay if you need local state to survive a move. Recovery can lose edits made since the last snapshot.

## Status bar: length, page, and scene numbers

The status bar shows an estimated page count and runtime
(`~12p (~12min)`, one page ≈ one minute) plus the current page
(`Pg 3/12`). Scene headings are numbered live in the left gutter as you
write, matching `:scenes`. The page count and cursor page use the shared physical PDF layout; the runtime estimate is approximate. Printed locked labels can differ from physical page positions.

## Config reference

`~/.config/scriptee/config.toml` (or the configured platform path). Defaults apply if absent. Copy the provided template to customize.
Edit it, save, relaunch. Every section below is a table in that file.

### `[general]`

| Key | Default | Meaning |
|---|---|---|
| `save_dir` | `~/Documents/Scripts` | Default save/open location (each new script gets its own `<save_dir>/<Title>/` subfolder) |
| `pdf_scene_numbers` | `true` | Stamp scene numbers in the PDF's left margin on `:pdf` |
| `cover_page` | `true` | Master on/off for the *full-script* PDF cover page. Scoped (sides/character) exports have their own switch — see `[sides]` below. |
| `prompt_missing_titlepage` | `true` | Ask once for title-page fields if a full (unscoped) `:pdf` is run on a script that has none |

### `[prompts]`

`fields` — which fields `[n]ew` (and `:cover`) ask for, in order.
Default `["Title", "Author", "Genre", "Year", "Contact (Number)", "Contact (Email)"]`.
Add/remove/reorder freely; any field left blank is skipped.

### `[sides]`

Title page for a *scoped* `:pdf` export — a scene range or `:pdf char
NAME` — see [Sides title page](#sides-title-page) above. Independent of
`[general]`'s `cover_page`/`prompt_missing_titlepage`, which only ever
govern the full-script export.

| Key | Default | Meaning |
|---|---|---|
| `cover_page` | `true` | Master on/off for a scoped export's title page. `false` restores the old "sides never get a cover page" behavior, no matter what else is set below. |
| `prompt_title` | `true` | Ask for a custom Title before each scoped export (just that one field). `false` skips the prompt and always auto-generates. |
| `title_format` | `"Sides (Scene {start} - Scene {end})"` | Auto-generated title for a scene-range export when the prompt is left blank/skipped. `{start}`/`{end}` are the first/last scene numbers exported. |
| `title_format_single` | `"Sides (Scene {start})"` | Used instead of `title_format` when the range is a single scene, so it reads `Sides (Scene 4)` rather than `Sides (Scene 4 - Scene 4)`. |
| `character_title_format` | `"Sides - {name} Draft"` | Auto-generated title for a `:pdf char NAME` export. `{name}` is the character name exactly as typed. |
| `excerpt_note` | `true` | Draw a small "(an excerpt from ...)" line under the sides title, naming the full script's own Title. Skipped automatically when the full script has no title. |
| `excerpt_format` | `"(an excerpt from {title})"` | Wording of that line. `{title}` is the full script's Title. |

### `[character_export]`

Controls `:pdf char NAME` / `:pdf character NAME` (see
[Sides](#sides--exporting-a-scene-range-or-a-single-characters-scenes)).

| Key | Default | Meaning |
|---|---|---|
| `search_in` | `["action", "dialogue"]` | Line types searched for the name/alias, in addition to an exact CHARACTER-cue match (which always counts). Also accepts `"parenthetical"`, `"shot"`, `"transition"`. Set to `[]` to match only exact CHARACTER cues. |
| `aliases` | `{}` | `[character_export.aliases]` sub-table mapping a character's name to a list of nicknames, e.g. `DANNY = ["Dan"]`. Matched case-insensitively and whole-word, same as `:pdf char`. |

### `[behavior]`

| Key | Default | Meaning |
|---|---|---|
| `backup_count` | `20` | Retain this many pre-save backups; zero disables |
| `persistent_undo` | `false` | Persist compatible history locally; may retain deleted passages |
| `autosave_interval_secs` | `15` | Seconds of unsaved editing between autosave snapshots |
| `max_undo_steps` | `50` | Undo tree depth (unbranched history only — see [Undo / redo](#undo--redo)) |
| `max_recent_files` | `15` | How many paths the `[o]`pen recents list remembers |
| `esc_delay_ms` | `25` | ncurses `ESCDELAY` — how long a lone `Esc` byte waits before being treated as a real Esc rather than the start of an arrow-key sequence |

### `[keybinds]`

The configured normal-mode actions and element shortcuts are remappable: the 7 line-type letters
(`heading`/`action`/`character`/`dialogue`/`parenthetical`/`shot`/`transition`)
plus bare NORMAL-mode keys — `insert_before`/`insert_after`/
`open_below`/`open_above`/`blank_line`, `move_left`/`move_down`/`move_up`/
`move_right`, `delete_char`/`delete_line`, `yank_line`/`paste_after`/
`paste_before`, `undo`/`redo` (redo is held with Ctrl automatically,
e.g. `r` → `Ctrl-r`), `search`/`next_match`, `command`, `repeat`,
`jump_end`, `toggle_readonly`, `dual_dialogue`. `:help` always reflects
your actual bindings.

```toml
[keybinds]
move_down = "n"   # example remap: n/e/i/o instead of j/k/h/l
move_up = "e"
move_left = "i"
move_right = "o"
```

### `[colors]`

Per-element terminal colors: `heading`, `character`, `dialogue`,
`transition`, `action`, `shot`, `parenthetical`, `accent`. Any of
`black`/`red`/`green`/`yellow`/`blue`/`magenta`/`cyan`/`white`/`default`.

### `[transitions]`

`builtins` — un-forced transition text (no leading `>`) recognized on
`.fountain` import and offered by Tab-complete on TRANSITION lines.
Default `["CUT TO:", "FADE OUT.", "FADE IN:", "DISSOLVE TO:", "SMASH CUT TO:"]`.
Add your own, e.g. `"WIPE TO:"`.

### `[format.wrap_width]` / `[format.indent]`

Terminal column widths and left-indents per element. Independent of
`[format.pdf]`'s margins below — they ship in lockstep by default, but
changing a PDF margin without the matching terminal wrap width means the
terminal view and the exported PDF wrap text differently.

### `[format.pdf]`

| Key | Default | Meaning |
|---|---|---|
| `profile` | `"production"` | `production`, `submission`, or `custom` |
| `dialogue_right_in` | `2.5` | Professional dialogue right margin in inches |
| `font_size` | `12` | |
| `page_size` | `"letter"` | `"letter"` or `"a4"` |
| `font_family` | `"courier_prime"` | Embedded Courier Prime, `"courier"` (base font), or `"custom"` |
| `left_edge_in` | `1.5` | Heading/action/shot left margin |
| `dialogue_left_in` | `2.5` | |
| `parenthetical_left_in` | `3.1` | |
| `character_left_in` | `3.7` | |
| `right_margin_in` / `top_margin_in` / `bottom_margin_in` | `1.0` each | |
| `dual_dialogue_gutter_in` | `0.3` | Gap between the two dual-dialogue columns |

These also drive the in-editor page-count estimate.

### `[format.pdf.custom_font]`

Only used when `font_family = "custom"`. Absolute `.ttf` paths:

```toml
[format.pdf]
font_family = "custom"

[format.pdf.custom_font]
regular = "/home/you/.fonts/CourierPrime-Regular.ttf"
bold    = "/home/you/.fonts/CourierPrime-Bold.ttf"
italic  = "/home/you/.fonts/CourierPrime-Italic.ttf"
```

`bold`/`italic` are optional and fall back to `regular` if left blank. A
bad or missing path falls back to plain Courier, with a note on the
`:pdf` status line.

### `[format.pdf.emphasis]`

Which elements are force-styled on `:pdf`, regardless of any inline
`**bold**`/`*italic*` you typed:

| Key | Default | Applies to |
|---|---|---|
| `heading_bold` | `true` | Scene headings |
| `heading_underline` | `false` | Underlined scene headings |
| `scene_number_bold` | `true` for the professional profiles | Scene numbers when printed |
| `character_bold` | `false` for the professional profiles | Character cues |
| `transition_bold` | `true` | Transitions |
| `parenthetical_italic` | `false` for the professional profiles | Parentheticals |

ACTION and DIALOGUE are never force-styled — they only get bold/italic
from `**`/`*` markers you type.

## Headless command-line workflows

```sh
scriptee --version
scriptee --help
scriptee --check-config
scriptee --list-commands
scriptee --stats screenplay.fountain
scriptee --breakdown screenplay.fountain
scriptee --compare reference.fountain screenplay.fountain
scriptee --export-pdf draft.pdf screenplay.fountain
scriptee --import-fdx converted.fountain input.fdx
scriptee --export-fdx converted.fdx input.fountain
```

Analytics, breakdown and comparison produce JSON. PDF export applies the active configuration and does not prompt. FDX conversion uses a new destination and rejects unsupported content unless `--allow-fdx-loss` is explicitly supplied.

## Persistent history

Set `[behavior] persistent_undo = true` to preserve compatible branching history across sessions. Saved history is validated against the document fingerprint and metadata; incompatible or malformed history is not applied. Undo/redo, flag edits, title edits, and supported revision-state changes participate in reversible transactions. Separate filesystem actions such as creating a new draft or exporting a PDF are not undone by editing history. History can retain deleted text.

## Notes and forced page breaks

`:note TEXT` inserts a nonprinting annotation. `:annotations` displays inline notes. `:pagebreak` inserts a forced Fountain page break.

## Command aliases and key chords

```toml
[command_aliases]
memo = "note"
write = "w"

[keybinds]
delete_line = "dz"
yank_line = "yc"
```

The aliases run the built-in commands with the same argument handling
and read-only rules. Custom alias names cannot hide built-in commands
or configured element shortcuts. Alias targets must be existing built-in
names. Alias names and bindings are case-sensitive.

The delete and yank actions accept two printable keys. A single-letter
setting still means to press it twice, including the default `dd` and
`yy`. A pending sequence clears on an unrelated key, which is then
processed normally. The first key cannot overlap another normal action
or use a digit. Control chords consumed by terminal flow control, signals
or special-key handling cannot be assigned to redo. Invalid entries
fall back with diagnostics. The application preserves the user's TOML.
Use `:help`, `scriptee --list-commands` or `scriptee --check-config`.


## Draft comparison

Use `:compare PATH` for another Fountain file or `:compare N` for a
numbered draft in the current file's version family. Paths are relative
to the launcher working directory unless given as absolute paths.
The reference comes from disk, and the current side includes unsaved
edits. In the scrollable comparison, `-` is the reference side and
`+` is the current side. Identical semantic content with different
Fountain forcing or spacing is treated as equal. Notes, type changes,
title fields and supported attributes are included.

`scriptee --compare REFERENCE CURRENT` compares two saved files and
writes a JSON array of numbered-in-display change groups. Body ranges
in the JSON are zero-based with exclusive ends. Comparison can run
in read-only mode. It leaves both documents intact.


## Selective restoration

After `:compare PATH` or `:compare N`, use `:restore 2` to restore group
2 from the reference. Select several groups in one operation with
`:restore 1,3`. The result is one undoable edit to the live draft. The
reference file stays intact. The current document and its metadata
must still match the comparison, and the reference fingerprint must
still match the copy reviewed. Rerun `:compare` after changing or
restoring the document.

Body restoration uses the reference's parsed values. Restored entries
receive new line IDs and can lose source-only formatting from the
reference. Unchanged entries keep their IDs and formatting where
supported. Production fields such as Revision and Version Label use
their own commands. If the resulting document cannot safely round-trip
as Fountain, the whole selection is refused.


## Scene breakdown

`:breakdown` shows a read-only report for the live script. Use
`scriptee --breakdown screenplay.fountain` for the equivalent JSON
from a saved file. Each scene has a number, heading, starting element,
setting, location, time of day, cast cues and tagged production items.
Cue extensions such as `(V.O.)` are grouped with the underlying name.

Use explicit single-line Fountain notes, either alone or inline:
`[[prop: Brass clock]]` or `[[wardrobe: Raincoat]]`. Supported tags
are prop, costume/wardrobe, set dressing, makeup, animal, vehicle,
extra, stunt, sound, effect, vfx and equipment. Tags before the first
heading are listed for the whole script. Repeated items are deduplicated
within each scene ignoring case. Ordinary notes and boneyards stay out
of the report. Items are taken from explicit tags rather than inferred
from prose.


## Fountain preservation and staged saves

The last exact duplicate title key supplies the active value. Updating that value preserves earlier source entries. Removing an exact key removes all its occurrences. A cover change that would discard duplicate title source is refused. Newly added fields follow the parsed title block, even when the body begins without a separating blank line. Canonical body serialization retains the original title block when the title fields are unchanged.

A single localized visible-text change beside a note or boneyard can preserve the annotation's exact location and bytes. An edit that crosses an ambiguous annotation boundary can still canonicalize the owning element. Newly authored capitalization and parenthetical conventions still apply. The tested round trips cover a defined corpus of supported Fountain content. Full grammar interoperability with other editors and byte-exact preservation after arbitrary edits remain unverified.

The existing save and version commands check destination conflicts. A staged overwrite rechecks the open screenplay and its revision sidecar before publication. A conflict at that point preserves external changes and leaves the editor available to save elsewhere. The checks narrow the race window with non-cooperating writers. The filesystem replacement itself remains unconditional after the final check. Save-as uses exclusive publication for the destination name, including symlink entries.


## PDF layout and profiles

Set `profile` under `[format.pdf]` and restart Scriptee. The profile applies to `:pdf`, scoped sides and `--export-pdf`.

| Profile | PDF marks |
|---|---|
| `custom` | Uses `general.pdf_scene_numbers` and displays available revision marks |
| `submission` | Hides scene numbers, revision stars and the revision footer |
| `production` (default) | Shows scene numbers and available revision marks, including original scene numbers in sides |

Paper size, cover settings, font options and margins use their existing configuration. The editor's page count and cursor page use the same physical layout as a full PDF. Cursor display refreshes periodically while typing. The first row of a split element receives its revision star. Trailing structural spacing and a terminal forced page break do not print an extra page. The renderer wraps text that exceeds the configured PDF columns, even when it fits the editor's configured character widths.


## Editing and navigation

- `:select [N[-M]]` highlights a range of whole screenplay elements. With no argument, selection starts at the cursor. Up/down or the configured movement keys extend it. Press the first key of the configured yank or delete sequence once to copy or delete. Press Esc to cancel. Read-only sessions can select and copy. Cut and paste each form one undo step. `p` and `P` paste the whole selected group under their configured bindings. Pasted lines get new identities and may use canonical Fountain formatting.
- `:move word`, `:move backword` and `:move wordend` move through words and contractions across elements. `:move home` and `:move end` go to an element boundary. `:object scene`, `:object speech` and `:object action` select the containing scene, speech or non-empty action run. Both commands accept aliases through `[command_aliases]`.
- `:find REGEX` searches raw element text using Python regular expressions. It searches from the cursor and wraps. The configured next-match key advances to the next regex position. A new literal search with `/` switches next-match back to literal search. `:fuzzy QUERY` jumps to a scene heading, ranking contiguous matches first.
- `:spell` checks action, dialogue and parentheticals against `[spellcheck].dictionary`, a UTF-8 file containing one word per line. Add accepted names and other terms to `[spellcheck].ignore`. Reports are read-only and the dictionary is local.
- `:register save NAME` saves the scratch register to a named slot. `:register use NAME` restores it to the scratch register. `:register list` lists names. `:macro record NAME` captures subsequent editing keys, `:macro stop` finishes, and `:macro play NAME` replays them at the cursor. Playback uses the usual undo groups. Save, quit, export, modal popups and clipboard operations are unavailable while recording or replaying. Registers and macros live in the current editor session.
- `:clipboard copy [NAME]` sends verified Fountain from the scratch or named register to the clipboard. `:clipboard paste` inserts a Fountain body below the cursor in one undo step. Clipboard text with title metadata is refused. Default providers are `wl-copy`/`wl-paste` on Wayland, `xclip` on X11, `pbcopy`/`pbpaste` on macOS and Windows PowerShell clipboard commands. Set `[clipboard].copy` and `[clipboard].paste` to executable argument arrays for a different provider. Providers exchange UTF-8 with Scriptee. A missing, failed or timed-out provider leaves the buffer intact. Native clipboard providers still require validation on their respective hosts.


## Scene numbers, omissions and FDX

- `:scenelock` saves scene numbers in Fountain. It assigns 1 through N on the first lock of an unnumbered draft and preserves existing `#LABEL#` tags. For headings added manually between issued numbers, rerun the command to assign suffixes. Added headings ahead of the first issued scene can receive prefixes such as `A1`.
- `:sceneinsert [#LABEL] HEADING` adds a heading after the specified scene and its consecutive lettered inserts. Omit `#LABEL` to use the scene at the cursor. After locking, `:sceneinsert #24 EXT. PLATFORM - NIGHT` assigns 24A, then 24B and 24C on subsequent inserts in that series. The command works at the end of the draft and after 24Z assigns 24AA. The cursor lands on the new heading. Press the configured `open_below` binding (default `o`) to write the scene. The insert is one undo step. The command accepts an alias under `[command_aliases]`.
- `:sceneid N LABEL` assigns a unique label by positional scene number. `:sceneid N off` clears it. Use `:scene #LABEL` to jump by a locked label or `:scene N` to jump by position. Scene ranges and flags continue to use positions. The editor gutter and PDF scene marks display the locked labels when present.
- `:sceneomit N` marks a scene omitted. The source text remains editable and exports show an `OMITTED` heading with its label. `:sceneomit N restore` includes the scene again. Label and omission changes use normal undo and save. Sides selected by character skip omitted scenes.
- `scriptee --import-fdx OUTPUT.fountain INPUT.fdx` imports an FDX copy. `scriptee --export-fdx OUTPUT.fdx INPUT.fountain` exports a copy. The converter requires new destinations. Supported content includes ordinary screenplay elements, numbered headings, dual dialogue, basic bold or italic runs, centered action, forced page starts and standard typed title fields. Unknown paragraph types, certain production data, unsupported styles, Fountain notes and other unrepresentable content require `--allow-fdx-loss` and emit diagnostics. Publisher-specific fonts, margins, headers, footers and other presentation settings are outside the conversion. The interchange fixtures use XML and an independently authored FDX sample. Opening generated files in a licensed Final Draft installation remains unverified. FDX never replaces Fountain as the editor's working format.


## Page locks, changed pages and revision sets

- `:pagelock` anchors physical script-page starts, including starts within wrapped elements. See [Issuing and revising a locked script](#issuing-and-revising-a-locked-script) for current behavior.
- `:pdf changed ["OUTPUT PATH"]` exports the physical pages affected by the active revision baseline, still using their full-script printed labels. This export has no cover. A missing change leaves the destination intact. Use a quoted path if it contains spaces.
- `:revset new NAME` starts an independent revision baseline. The existing baseline becomes the `main` set on first use. `:revset use NAME` switches sets and `:revset list` shows names and colors. Set names are case-insensitive and up to 12 sets can be held per draft. The screenplay body never changes when switching sets. The active label travels in Fountain. Saved baselines and history live in the private state, currently schema 3 when named sets exist. Keep the sidecar and recovery bundles with local backups.
- `:version branch NAME` creates a new numbered draft with the current text, active revision and parked revision sets. The parent file remains independently editable. `Version Branch` and `Version Parent` are descriptive Fountain title fields. `:version switch` and `:version N` retain their existing behavior.
- Physical PDF pagination keeps a heading with following content and a character cue with the start of its speech when the group fits on a page. Locked page labels and revision marks are tracked by that layout. Changes adjacent to a locked break mark the affected preceding page. Font geometry and PDF profiles can still differ from a publisher's house standard.
- Private state containing duplicate JSON keys, aliasing numeric flag keys or non-JSON numeric constants is treated as invalid and retained. A completed save with a journal cleanup error reports that the screenplay and metadata were committed. The next open or save can reconcile the retained journal. File replacement with non-cooperating external writers and power-loss durability retain the documented filesystem limits.


## Professional PDF defaults

Fresh configs use `[format.pdf] profile = "production"` and `font_family = "courier_prime"`. That uses bundled regular, bold, italic and bold-italic faces with 12 pt body text on Letter. PDFs show sequential scene numbers before locking and saved labels after locking. If your settings specify `submission`, change the profile to `production` for numbered exports. The legacy `custom` profile keeps the established layout defaults, and `font_family = "courier"` selects PDF base Courier. If a previous configuration sets scene numbering and omits the profile, its numbering continues through the custom profile.

With the professional profiles, `dialogue_right_in` sets the right margin for ordinary dialogue. Set `heading_bold`, `scene_number_bold` and `transition_bold` independently under `[format.pdf.emphasis]`. All three are enabled by default. Underlining scene headings is also configurable. Inline `***bold and italic***` and `_underline_` render on PDF pages. Configure a distinct optional custom face with `[format.pdf.custom_font].bold_italic`. The submission body has no production numbers or revision marks. Page numbers begin on the second script page.


## Issuing and revising a locked script

| Command | Behavior |
|---|---|
| `:scriptlock` | Issue the current script pages and scene numbers together in one undo step. The command preserves existing issued labels. Save with `:w`. |
| `:scriptlock Blue` | Issue the script and start tracking edits against that issue in the named revision color. Repeating the command can issue new labels and start a new baseline. |
| `:scriptlock status` | Show counts of anchored pages and numbered scenes, plus the revision color. Available in read-only mode. |
| `:scriptlock off` | Release both sets of labels and remove the page breaks that locking added. Previously forced breaks and the revision baseline remain. Undo restores the locks. |
| `:pagelock` | Anchor the current physical script pages, including boundaries inside long action, speeches and dual dialogue. The cover is outside the numbering. |
| `:pagelock mark N` | Place an unused base page number at the current element boundary. The labels must follow script order. |
| `:pagelock freeze` | Anchor the currently printed overflow pages. Later overflow before an issued 24A can print as 24aA, then 24bA. |
| `:pagelock off` | Release standalone page locks and remove their generated breaks. `:pagelock clear` retains their structural breaks. |
| `:pages` and `:page LABEL` | View printed page labels and jump to the element at a page's start. When the start falls inside a wrapped element, the jump lands on that element. |
| `:scenelock` and `:scenelock off` | Assign scene labels or remove standalone scene labels. |
| `:sceneunlock [N \| #LABEL]` | Release a single scene's locked number, including in an issued script. Omit the argument to use the scene at the cursor. `:sceneid N off` does the same by position. |
| `:sceneomit #LABEL [restore]` | Omit or restore a numbered scene by its issued label. Positional scene numbers still work. |
| `:pdf changed [PATH]` | Export revised script pages without a cover. For a locked script with a revision baseline, compare each printed page to the same label in that baseline. Previously empty pages are included only when their printed content changes. |

For lettered scenes, use `:sceneinsert #24 HEADING` or move to the scene and run `:sceneinsert HEADING`. A new heading written with the scene-heading binding also receives a label when you leave Insert mode in a numbered script. A heading added between 24 and an already issued 24A can receive 24aA. Omitted scenes retain their labels. In an issued script, saving and PDF export check that issued anchors and labels remain present and in order. Use `:sceneomit` for removal during production.

Unlocking a scene is one undo step. The editor and numbered PDFs show its provisional number until you use `:scenelock` to assign it or `:sceneid N LABEL` to set a specific number. Run `:scriptlock` to include that number in the issue record again. Page anchors and the other issued scene labels stay in place.

Fountain stores page locks and the issue record as Scriptee annotations. Other Fountain apps can read the screenplay body, while locked pagination is specific to Scriptee. Mid-element page locks are recorded at a wrapped row within the element. Keep the paper and layout settings consistent for a production draft. Rewriting that element can move the words that occupy the locked row. Scene and page omission remain independent. Production PDF and changed-page exports use the same layout as the printed-page browser. Each command can be assigned a `[command_aliases]` alias.

The shared layout keeps short wrapped action together when possible and moves an intervening parenthetical onto the same page as the following dialogue. Long speeches can break within sentences. Existing forced breaks and locked production anchors still control document boundaries. A title page that cannot fit its supplied fields is refused with a diagnostic. The original professional PDF formatting received owner approval in 3.0.0.



## Complete command index

Generated from the built-in command registry. Custom aliases and bindings can change the available shortcuts; use `:help` or `scriptee --list-commands` for your active configuration.

| Syntax | Description |
|---|---|
| `:q` | Quit unless unsaved changes exist. |
| `:q!` | Quit and discard unsaved edits. |
| `:w [path]` | Save screenplay. |
| `:wq [path]` | Save and quit on success. |
| `:o` | Open another screenplay. |
| `:o!` | Open another screenplay and discard unsaved edits. |
| `:pdf [path \| N \| N-M \| char NAME \| changed [PATH]]` | Export screenplay, shooting sides or changed pages. |
| `:cover` | Edit title-page metadata. |
| `:rename OLD NEW [--all]` | Rename character cues and optionally prose. |
| `:dual` | Toggle simultaneous dialogue. |
| `:undotree` | Browse and restore undo branches. |
| `:revision [COLOR \| next \| history \| off]` | Inspect or change revision tracking. |
| `:revset list \| new NAME \| use NAME` | Manage independent revision baselines. |
| `:version [new [LABEL] \| branch NAME \| switch \| N \| label NAME]` | Manage drafts and branches. |
| `:note TEXT` | Insert a non-printing note. |
| `:pagebreak` | Insert a forced page break. |
| `:scriptlock [status \| off \| COLOR]` | Issue or unlock the script, with an optional revision baseline. |
| `:pagelock [mark N \| freeze \| clear \| off]` | Lock printable pages or place a manual page anchor. |
| `:page LABEL` | Jump by the printed script page label. |
| `:pages` | List printed script pages and issued locks. |
| `:annotations` | Display inline notes. |
| `:flag [N] [comment]` | Flag a scene. |
| `:flags [N]` | Browse flags or jump to one. |
| `:unflag [N]` | Remove a flag. |
| `:scenes` | Browse scenes. |
| `:stats` | Display screenplay statistics. |
| `:breakdown` | Show scene cast, locations and production tags. |
| `:compare PATH \| N` | Compare the live draft with a file or numbered draft. |
| `:restore N[,M...]` | Restore selected change groups from the last comparison. |
| `:scene N \| #LABEL` | Jump to a scene by position or locked label. |
| `:scenelock [off]` | Lock scene numbers or release standalone scene locks. |
| `:sceneinsert [#LABEL] HEADING` | Insert a scene with the next locked letter suffix. |
| `:sceneunlock [N \| #LABEL]` | Release one scene label from the current issue. |
| `:sceneid N LABEL \| off` | Set or clear a scene label by position. |
| `:sceneomit N \| #LABEL [restore]` | Mark a scene omitted or restore it to exports. |
| `:select [N[-M]]` | Select whole screenplay elements. |
| `:move word \| backword \| wordend \| home \| end` | Move within words and elements. |
| `:object scene \| speech \| action` | Select a screenplay text object. |
| `:find REGEX` | Search with a regular expression. |
| `:fuzzy QUERY` | Jump to the best matching scene heading. |
| `:spell` | Review words absent from your offline dictionary. |
| `:register save NAME \| use NAME \| list` | Store or recall a named line register. |
| `:macro record NAME \| stop \| play NAME` | Record and replay terminal editing keys. |
| `:clipboard copy [NAME] \| paste` | Copy elements or paste Fountain from the system clipboard. |
| `:lc` | Resume last character cue., aliases: :lastchar |
| `:lh` | Resume last scene heading. |
| `:lt` | Resume last transition. |
| `:help` | Display editor help. |


## Complete configuration template

The shipped `config.toml` is the editable, commented configuration reference. The following is the shipped template.

```toml
# Scriptee config
# Location: ~/.config/scriptee/config.toml
# Copy this template to the location above to customize; defaults work without it.
# Edit it, save, and relaunch scriptee.

[general]
save_dir = "~/Documents/Scripts"
# Stamp each scene's number in the left/right PDF margins on :pdf export,
# matching the numbers already shown in the editor's left gutter. Set to
# false for a clean draft PDF with no margin numbers.
pdf_scene_numbers = true
# Master on/off for the PDF cover page, independent of whatever's in the
# title-page fields below. false means :pdf never draws one, full stop.
# :cover (in-app) still works either way, so fields can be filled in
# ahead of flipping this back on.
cover_page = true
# If a script has no title page at all (e.g. imported from a Fountain file
# that never had one) and you hit :pdf, ask once for the same fields [n]ew
# screenplays get -- otherwise the export silently has no cover page. Set
# to false to never ask and just export without one. Has no effect if
# cover_page above is false.
prompt_missing_titlepage = true

[prompts]
# Fields asked when creating a new screenplay. Add, remove, reorder freely.
# Any field left blank when prompted is simply skipped.
fields = ["Title", "Author", "Genre", "Year", "Contact (Number)", "Contact (Email)"]

[sides]
# Title page for a *scoped* ":pdf" export -- a scene range ("sides") or
# ":pdf char NAME" (a character's draft). Entirely independent of
# [general]'s cover_page/prompt_missing_titlepage, which only ever
# govern the full-script export.
#
# Master on/off: whether a scoped export gets a title page at all. false
# means scene-range and character exports never draw one, no matter what
# else is set below.
cover_page = true
# Ask for a custom title before each scoped export -- just the one
# field, not the full [prompts] fields list above, since a sides PDF
# keeps the rest of the cover page (Author, Contact, ...) as whatever's
# already set for the full script. Leaving the prompt blank + Enter
# auto-generates one from the *_format strings below. Set to false to
# skip the prompt entirely and always auto-generate.
prompt_title = true
# Auto-generated title for a scene-range export when the prompt above is
# left blank (or skipped). {start}/{end} are the first/last scene
# numbers in the exported range.
title_format = "Sides (Scene {start} - Scene {end})"
# Used instead of title_format when the range is a single scene, so it
# reads "Sides (Scene 4)" rather than "Sides (Scene 4 - Scene 4)".
# {start} and {end} are both that one scene number.
title_format_single = "Sides (Scene {start})"
# Auto-generated title for a ":pdf char NAME" export. {name} is the
# character name exactly as typed at the prompt.
character_title_format = "Sides - {name} Draft"
# Small line under the sides title naming which script it's excerpted
# from, e.g. "(an excerpt from Beach House)" -- drawn whether the title
# above was typed in or auto-generated. Uses whatever's already in the
# full script's own Title field (see :cover); skipped automatically when
# that's empty (e.g. an imported .fountain with no title page at all)
# since there's no script title to name. Set to false to never draw
# this line.
excerpt_note = true
excerpt_format = "(an excerpt from {title})"

[character_export]
# Controls ":pdf char NAME" (a.k.a. ":pdf character NAME") -- the scoped
# export that pulls out every scene one character is in. A scene always
# counts if the name matches a CHARACTER cue exactly; this list adds
# other line types to also search, so a name just *mentioned* in the
# scene (not necessarily spoken by that character) still pulls the scene
# in, for full context. Matching is always case-insensitive and
# whole-word, so "AL" won't match "ALEX" or "ALWAYS".
#
# "dialogue" is what makes another character saying "...tell Danny..."
# in their own line count -- on by default, along with "action" (a
# character doing something with no dialogue of their own). Add
# "parenthetical", "shot", or "transition" too, or trim the list down to
# just ["action"] (or even []) to match only exact CHARACTER cues.
search_in = ["action", "dialogue"]

[character_export.aliases]
# Nicknames/alternate names for a character, so scenes that only use the
# nickname still get pulled into that character's sides export. Keys are
# matched case-insensitively against whatever name you pass to
# ":pdf char" -- values are a list of alternates to also search for
# (also case-insensitive, whole-word). Example, commented out:
# DANNY = ["Dan"]
# means ":pdf char Danny" (or ":pdf char Dan") includes every scene
# mentioning either "Danny" or "Dan". Empty by default -- add a line per
# character that actually gets nicknamed in your script.

[behavior]
# Seconds of dirty (unsaved), idle-tolerant editing between autosave
# snapshots to the crash-recovery slot. Never touches your real file.
autosave_interval_secs = 15
# Previous saved versions retained per screenplay (0 disables backups).
backup_count = 20
# How many undo/redo steps are kept on the unbranched undo history.
max_undo_steps = 50
persistent_undo = false
# How many paths the "recent files" list at [o]pen remembers.
max_recent_files = 15
# ncurses ESCDELAY in milliseconds -- how long a lone Esc byte waits before
# scriptee treats it as a real Esc rather than the start of a longer escape
# sequence (arrow keys etc.). Kept low so Esc feels instant; raise it only
# if your terminal/multiplexer needs more time.
esc_delay_ms = 25

[keybinds]
# Command-mode line-type setters, e.g. typing ":h<Enter>" sets the
# current line to a scene heading. Change the letters to remap them.
heading = "h"
action = "a"
character = "c"
dialogue = "d"
parenthetical = "p"
shot = "s"
transition = "t"

# Bare NORMAL-mode keys (pressed without a leading ":"). These can safely
# share a letter with a line-type setter above -- "a" here is "append
# after cursor", unrelated to ":a" setting the current line to ACTION --
# since one only applies bare in NORMAL mode and the other only after ":".
insert_before = "i"      # enter INSERT at the cursor
insert_after = "a"       # enter INSERT just past the cursor
open_below = "o"         # open a new line below, enter INSERT
open_above = "O"         # open a new line above, enter INSERT
blank_line = "N"         # insert a blank line below the cursor, stay in NORMAL
move_left = "h"
move_down = "j"
move_up = "k"
move_right = "l"
delete_char = "x"
delete_line = "d"        # pressed twice, vim-style ("dd"); also fills the register
yank_line = "y"          # pressed twice, vim-style ("yy") -- copies into the register
paste_after = "p"        # paste the register as a new line below the cursor
paste_before = "P"       # paste the register as a new line above the cursor
undo = "u"
redo = "r"               # held with Ctrl automatically -- i.e. Ctrl-r
search = "/"
next_match = "n"
command = ":"
repeat = "."              # re-run the last ":" command
jump_end = "G"            # bare G: jump to last line; "<N>G": jump to scene N
toggle_readonly = "e"     # unlock a file opened read-only from the shell
dual_dialogue = "D"       # mark/unmark current CHARACTER as dual dialogue

[command_aliases]
# Optional colon-command aliases, for example notes = "annotations".

[colors]
# Any of: black, red, green, yellow, blue, magenta, cyan, white, default
heading       = "yellow"
character     = "cyan"
dialogue      = "white"
transition    = "magenta"
action        = "white"
shot          = "green"
parenthetical = "white"
accent        = "blue"

[transitions]
# Un-forced transition text (no leading ">") recognized when importing a
# .fountain file and offered by Tab-complete on TRANSITION lines. Add your
# own house-style transitions here, e.g. "WIPE TO:".
builtins = ["CUT TO:", "FADE OUT.", "FADE IN:", "DISSOLVE TO:", "SMASH CUT TO:"]

[format]
# Terminal column widths (characters) and left-indents (columns) per
# element. These are independent of [format.pdf]'s margins below, not
# derived from them -- change wrap_width.action and left_edge_in together
# if you want the terminal view and the exported PDF to keep agreeing on
# where lines wrap (they're only in lockstep by default, not by formula).

[format.wrap_width]
heading       = 60
action        = 60
shot          = 60
character     = 40
parenthetical = 32
dialogue      = 40
transition    = 74

[format.indent]
heading       = 0
action        = 0
shot          = 0
character     = 22
parenthetical = 18
dialogue      = 10
# transition has no indent -- it's right-aligned instead.

[format.pdf]
profile = "production"      # "custom", "submission", or "production"
font_size = 12
page_size = "letter"       # "letter" or "a4"
# "courier" uses the PDF spec's built-in base-14 Courier family (zero
# embedding, works everywhere, and is what makes an exported PDF look
# right in any viewer with no extra install). Set to "custom" to instead
# embed your own TrueType font -- e.g. Courier Prime, a free font made to
# match Courier's own character metrics but with cleaner letterforms --
# via [format.pdf.custom_font] below. A bad or missing path silently
# falls back to Courier with a note in the status bar after :pdf, so a
# typo here can never break an export.
#
# Courier Prime is bundled and embedded by default.
font_family = "courier_prime" # embedded, or choose "courier" or "custom"
left_edge_in = 1.5         # heading / action / shot start column
dialogue_left_in = 2.5
dialogue_right_in = 2.5
parenthetical_left_in = 3.1
character_left_in = 3.7
right_margin_in = 1.0
top_margin_in = 1.0
bottom_margin_in = 1.0
# Gap between the two columns when printing dual (simultaneous) dialogue.
dual_dialogue_gutter_in = 0.3

[format.pdf.custom_font]
# Absolute paths to .ttf files. Only used when font_family = "custom"
# above. "regular" is required; "bold"/"italic" fall back to "regular"
# if left blank (so a font with no distinct bold/italic weight still
# works, just without the visual distinction bold/italic markup gives).
# Note: column math (wrap width, dual-dialogue columns) still assumes a
# Courier-like fixed 0.6em character advance -- an actual monospaced font
# at that metric (Courier Prime included) lines up correctly; a
# proportional or unusually-spaced font may not.
regular = ""
bold = ""
italic = ""
bold_italic = ""

[format.pdf.emphasis]
# Which elements are force-styled on :pdf export, regardless of any inline
# **bold**/*italic* markup (or lack of it) you typed. These are the
# standard screenplay-format conventions; turn any of them off if your
# house style differs. ACTION and DIALOGUE are never force-styled either
# way -- they only ever get bold/italic from **/* markers you actually type.
heading_bold          = true
heading_underline     = false
scene_number_bold     = true
character_bold        = false
transition_bold       = true
parenthetical_italic  = false

[spellcheck]
dictionary = ""            # UTF-8 word list, one word per line
ignore = []                # Additional accepted names and terms

[clipboard]
copy = []                  # Optional executable and argument list
paste = []                 # Optional executable and argument list
```

## Development and limitations

The full source repository contains tests and benchmarks; see CONTRIBUTING.md. The end-user ZIP intentionally omits development files. Linux is the validated release platform. Native Windows and macOS validation remains deferred. Fountain source preservation is bounded by supported constructs and edits; arbitrary edits can normalize source. Revision state and history may require private sidecars. Undo branches can exceed the configured unbranched history cap. Visual selection is whole-element based; named registers and macros are session-local. Spellchecking requires a local dictionary. FDX conversion supports a documented subset and is not independently certified against a licensed Final Draft installation. No collaboration or complex-script shaping guarantee. Keep independent backups.

