# Scriptee — Cheat sheet

## Start writing

Run `scriptee`, press `n`, enter title details, and use `i` to type. `Esc` returns to NORMAL. Type a colon command and press Enter. The element shortcuts enter INSERT automatically. Existing scripts open read-only; press `e` to edit. Save with `:w`; autosave is separate crash recovery, not an automatic overwrite of your screenplay.

| Element | Command |
|---|---|
| Scene heading | `:h` |
| Action | `:a` |
| Character | `:c` |
| Dialogue | `:d` |
| Parenthetical | `:p` |
| Shot | `:s` |
| Transition | `:t` |

Enter creates a new element; character and parenthetical cues lead to dialogue. Tab completes supported cues.

## Normal mode defaults

| Keys | Action |
|---|---|
| `i` | insert before |
| `a` | insert after |
| `o` | open below |
| `O` | open above |
| `N` | blank line |
| `h` | move left |
| `j` | move down |
| `k` | move up |
| `l` | move right |
| `x` | delete char |
| `dd` | delete line |
| `yy` | yank line |
| `p` | paste after |
| `P` | paste before |
| `u` | undo |
| `Ctrl-R` | redo |
| `/` | search |
| `n` | next match |
| `:` | command |
| `.` | repeat |
| `G` | jump end |
| `e` | toggle readonly |
| `D` | dual dialogue |
| `^` / `$` | First nonblank / end of element |
| `12G` | Jump to scene 12 |
| `Esc` | Normal mode |

## Commands

| Syntax | Action |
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

## Everyday workflows

- `:version new Rewrite`, then `:compare 1` and `:restore 2` to selectively restore a comparison group.
- `:select` and movement keys select whole elements; press the first yank or delete key once. `Esc` cancels.
- `:register save NAME` and `:register use NAME` manage session-local registers.
- `:macro record NAME`, edit, `:macro stop`, `:macro play NAME`.
- `:scriptlock Blue` issues scene/page labels and a revision baseline; `:pdf changed` exports revised pages.
- `:sceneinsert #24 EXT. PARK - DAY` inserts a lettered scene. `:sceneomit #24A` omits it without deleting its writing.
- For an unnumbered submission PDF, set `[format.pdf] profile = "submission"` in your config and restart.
- Reopen after a crash and follow recovery prompts; unnamed sessions may appear under `r` on the start menu.

## Shell

```sh
scriptee --help
scriptee --list-commands
scriptee --check-config
scriptee --stats script.fountain
scriptee --breakdown script.fountain
scriptee --export-pdf script.pdf script.fountain
scriptee --import-fdx script.fountain input.fdx
scriptee --export-fdx script.fdx script.fountain
scriptee --compare old.fountain new.fountain
```

FDX conversion requires a new output path and reports unsupported features; consult REFERENCE.md before allowing conversion losses.
