# Scriptee

**Professional screenwriting. In your terminal.**

Scriptee is a lightweight, keyboard-first screenplay editor inspired by Vim, built for writers who would rather spend their time writing than navigating menus.

Professional screenwriting software doesn't have to be expensive, resource-hungry or needlessly complicated. Scriptee brings professional formatting, revision management and production workflows into a minimal terminal interface.

```text
                 S C R I P T E E

                 [n] New screenplay
                 [o] Open existing
                 [q] Quit
```

No subscriptions. No accounts. No telemetry. No AI.
Just you, your terminal, and your screenplay.

## Features

- **Modal editing** — Vim-inspired motions, text objects, visual selection, named registers, macros and configurable keybindings.
- **Professional PDF export** — Embedded Courier Prime, unified pagination, submission and production profiles, and character-specific shooting sides.
- **Advanced history** — Branching undo, persistent editing history, draft comparison and selective restoration.
- **Document safety** — Atomic saves, pre-save backups, crash recovery, document locking and external modification detection.
- **Production workflows** — Revision sets, scene and page locking, lettered inserts, omitted pages and changed-page exports.
- **Screenplay intelligence** — Character autocomplete, scene navigation, regex search, spellchecking, analytics and production breakdowns.
- **Open formats** — Plain-text Fountain documents, supported FDX interchange and machine-readable reports.
- **Customization** — Human-readable TOML configuration, custom themes, commands, shortcuts and formatting profiles.

## Installation

Scriptee requires Python 3.11 or newer, curses, and virtual environment support.

Download the latest archive from [Releases](https://github.com/thatmanspr/Scriptee/releases/latest), extract it, and run:

```sh
bash install.sh
```

The installer handles Python dependencies in an isolated environment. No root privileges or system-wide Python modifications are required.

If necessary, add the executable directory to your PATH:

```sh
export PATH="$HOME/.local/bin:$PATH"
```

For Fish:

```fish
fish_add_path ~/.local/bin
```

Launch Scriptee:

```sh
scriptee
```

Or open an existing screenplay:

```sh
scriptee screenplay.fountain
```

Re-run the installer to upgrade. Your existing configuration and screenplays are preserved.

Linux is currently the validated stable platform. Native macOS and Windows validation is planned.

## Quick Start

| Command | Action |
|---|---|
| `i` | Start writing |
| `Esc` | Return to normal mode |
| `h j k l` | Navigate |
| `:h` | Scene heading |
| `:a` | Action |
| `:c` | Character |
| `:d` | Dialogue |
| `u` | Undo |
| `Ctrl+r` | Redo |
| `:w` | Save |
| `:wq` | Save and quit |
| `:pdf` | Export PDF |
| `:help` | View available commands |

Existing screenplays open in read-only mode. Press `e` to begin editing.

## Beyond Writing

Scriptee is designed for the entire screenplay editing and production process, not merely typing formatted text.

```text
:version new Second Draft
:compare 1
:restore 2
:scriptlock Blue
:pdf changed
```

Its functionality is also accessible directly from the command line:

```sh
scriptee --stats screenplay.fountain
scriptee --breakdown screenplay.fountain
scriptee --export-pdf screenplay.pdf screenplay.fountain
scriptee --compare draft1.fountain draft2.fountain
scriptee --export-fdx screenplay.fdx screenplay.fountain
```

Write, revise, compare, prepare and export without leaving your terminal.

## Configuration

Scriptee works out of the box. Configuration is optional, not a prerequisite.

For those who enjoy making their tools their own, copy the supplied `config.toml` to:

```text
~/.config/scriptee/config.toml
```

Customize your keybindings, commands, colors, editing behavior, history, recovery settings and PDF formatting.

Validate your configuration with:

```sh
scriptee --check-config
```

## Documentation

| Document | Description |
|---|---|
| [Cheat Sheet](CHEATSHEET.md) | Essential shortcuts and everyday writing commands |
| [Reference Manual](REFERENCE.md) | Complete command reference, configuration and professional workflows |
| [Changelog](CHANGELOG.md) | Release history and improvements |
| [Benchmarks](BENCHMARKS.md) | Performance and resource consumption |
| [Contributing](CONTRIBUTING.md) | Development, testing and contribution guidelines |

New to Scriptee? Start with the **Cheat Sheet**.

Want to understand everything Scriptee can do? Read the **Reference Manual**.

## Engineering

Scriptee is built with Python, curses and ReportLab.

The v3.0.1 release includes 807 passing regression tests covering document integrity, recovery, editing history, screenplay formatting, production workflows and installation.

A documented feature-length editing workload on Arch Linux measured approximately 45 MiB peak memory usage.

Powerful software need not be bloated software.

## Philosophy

Scriptee is built around a few fundamental beliefs:

- The writer's work comes before everything else.
- Professional tools should be accessible to everyone.
- Functionality and minimalism are not mutually exclusive.
- Software should work without demanding your attention.
- Your documents, your workflow and your creative decisions belong to you.

The ambition is simple: make the terminal a first-class environment for professional screenwriting.

## License

Scriptee is free and open-source software under the [GNU General Public License v3](LICENSE).

Courier Prime is distributed under the bundled SIL Open Font License.

Original authors and contributors retain their respective attribution.

---

**Your screenplay. Your terminal. Your rules.**
