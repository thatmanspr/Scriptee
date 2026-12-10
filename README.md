# Scriptee

**Professional screenwriting. In your terminal.**

Scriptee is a local-first, keyboard-driven screenplay editor inspired by Vim. Write in plain-text Fountain, explore alternate drafts, and export submission-ready or production-formatted PDFs without leaving the terminal.

```text
                  S C R I P T E E

                  [n] New screenplay
                  [o] Open existing
                  [q] Quit
```

No accounts, telemetry or mandatory cloud services. Your screenplay remains yours.

## Features

- Modal editing, configurable shortcuts, whole-element visual selection, text objects, named registers and session macros.
- Screenplay-aware formatting, scene navigation, literal/regex search, fuzzy scene lookup, local dictionary checking and character autocomplete.
- PDF export with embedded Courier Prime, shared physical pagination, submission and production profiles, scene/character sides and revision marks.
- Branching undo, optional persistent history, numbered drafts, comparison and selective restoration.
- Atomic recovery bundles, exact-byte pre-save backups, staged saves, advisory locking and external-change detection.
- Scene and page locking, lettered inserts, omitted scenes/pages, revision sets and changed-page exports.
- Fountain storage, supported-subset FDX conversion, headless analytics and production breakdowns.

## Install on Linux

**Requirements:** Python 3.11 or newer, curses, venv/ensurepip and Bash for the installer. The installer creates a private virtual environment and installs the Python dependencies. No root privileges or system-Python modifications are needed.

Download the Linux release ZIP, extract it, and from its directory run:

```sh
bash install.sh
```

If Python prerequisites are missing, the installer prints guidance. For example, on Arch Linux:

```sh
sudo pacman -S --needed python python-pip ncurses
```

Add the launcher directory to PATH if needed:

```sh
export PATH="$HOME/.local/bin:$PATH"
```

Fish users: `fish_add_path ~/.local/bin`.

```sh
scriptee --version
scriptee --check-config
scriptee
```

Re-run the installer to upgrade. Existing settings are not overwritten. An offline installation can reuse an interpreter that already has the runtime dependencies: `SCRIPTEE_OFFLINE=1 bash install.sh`.

Linux is the stable release target. Native macOS and Windows release validation remains deferred; compatibility is not certified on those platforms.

## Write your first scene

Press `n` at startup. Enter title information (blank fields are allowed). Use `i` to type and `Esc` to return to normal mode. Enter `:h` to mark a scene heading, `:a` for action, `:c` for character and `:d` for dialogue. Press Enter while writing to create the next element. Character and parenthetical elements lead to dialogue.

| Keys or command | Action |
|---|---|
| `h j k l` | Navigate |
| `i` / `Esc` | Write / return to normal mode |
| `:h` / `:a` / `:c` / `:d` | Set element type |
| `u` / `Ctrl+r` | Undo / redo |
| `:w` / `:wq` | Save / save and quit |
| `:pdf` | Export a PDF |
| `:help` | List current bindings and commands |

Open a file with `scriptee path/to/script.fountain`. Existing files open read-only; press `e` to enable editing. See the [cheat sheet](CHEATSHEET.md) and [reference](REFERENCE.md) for full workflows.

## Professional workflows

The default PDF profile is `production`, with scene numbers and embedded Courier Prime. Set `[format.pdf] profile = "submission"` for a clean reading copy. `:scriptlock Blue` issues page and scene labels and starts a revision baseline; `:pdf changed` exports changed pages. `:version new Second Draft` creates a separate draft, and `:compare 1` compares it to the original. See the reference for precise behavior and limits.

Headless commands:

```sh
scriptee --stats script.fountain
scriptee --breakdown script.fountain
scriptee --export-pdf script.pdf script.fountain
scriptee --compare older.fountain newer.fountain
scriptee --export-fdx script.fdx script.fountain
scriptee --list-commands
```

## Configuration

Defaults work without a configuration file. Copy the supplied `config.toml` to `~/.config/scriptee/config.toml` (or your configured XDG path) to customize. Restart after editing and run `scriptee --check-config` to validate. `SCRIPTEE_CONFIG_HOME` overrides the config directory. Optional clipboard commands require a working local clipboard provider; see the reference.

## Data ownership and limitations

Fountain is the working document format. Private sidecars and recovery/history data carry additional local state; back these up along with your screenplay. Persistent undo is optional and may retain deleted text. Source preservation covers supported edits, not arbitrary byte-exact transformations. FDX interchange supports a documented subset and reports conversion losses; native Final Draft interoperability is not certified. Selection is element-based, not a full Vim implementation. Complex-script shaping, native macOS/Windows verification and collaboration are outside this release's verified scope.

## Development and license

The full public source repository includes the test suite, CI, and benchmarks. See [CONTRIBUTING.md](https://github.com/thatmanspr/Scriptee/blob/main/CONTRIBUTING.md) for development instructions and [CHANGELOG.md](CHANGELOG.md) for release history.

Scriptee is distributed under the GNU GPL v3. This release builds on the original [Scriptee repository](https://github.com/thatmanspr/Scriptee), including upstream snapshot `868f8c96122826989e926f486fb02b7612f734d2`. Original authors and contributors retain their attribution. Courier Prime is distributed under its bundled SIL Open Font License. See [LICENSE](LICENSE) and `scriptee_fonts/OFL.txt`.
