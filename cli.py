#!/usr/bin/env python3
"""Scriptee command-line entry point."""
import argparse
import sys
from pathlib import Path

VERSION = '3.0.1'


def _headless(source, destination, reference, breakdown):
    from config import load_config
    from fountain import from_fountain

    source = Path(source).expanduser()
    cfg = load_config()
    metadata, buffer = from_fountain(source.read_bytes().decode("utf-8"), cfg["prompts"]["fields"])
    if breakdown:
        import json
        from breakdown import build_breakdown

        print(json.dumps(build_breakdown(metadata, buffer), indent=2))
        return
    if reference is not None:
        import json
        from draft_review import compare_drafts

        old = Path(reference).expanduser().read_bytes().decode("utf-8")
        old_metadata, old_buffer = from_fountain(old, cfg["prompts"]["fields"])
        print(json.dumps(compare_drafts(old_metadata, old_buffer, metadata, buffer), indent=2))
        return
    if destination is None:
        import json
        from stats import compute_stats

        counts = compute_stats(buffer)
        counts["characters"] = [
            {"name": name, "line_count": lines, "word_count": words}
            for name, lines, words in counts["characters"]
        ]
        print(json.dumps(counts, indent=2))
        return

    import pdf_geometry
    from pdf_export import export_pdf

    output = Path(destination).expanduser()
    if output.resolve() == source.resolve():
        raise ValueError("PDF destination must differ from the input screenplay")
    general = cfg["general"]
    export_pdf(output, metadata, buffer, scene_numbers=general["pdf_scene_numbers"],
               cover_page=general["cover_page"])
    if pdf_geometry.PDF_FONT_WARNING:
        print(pdf_geometry.PDF_FONT_WARNING, file=sys.stderr)


def _main():
    parser = argparse.ArgumentParser(description='Scriptee — a local-first terminal screenplay editor')
    parser.add_argument('screenplay', nargs='?', help='Fountain screenplay to open')
    parser.add_argument('--version', action='version', version=f'Scriptee {VERSION}')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check-config', action='store_true', help='Validate config without launching the editor')
    mode.add_argument('--list-commands', action='store_true', help='List editor commands and configured element shortcuts')
    mode.add_argument('--stats', action='store_true', help='Print screenplay analytics as JSON')
    mode.add_argument('--export-pdf', metavar='PATH', help='Export the complete screenplay without opening a terminal')
    mode.add_argument('--compare', metavar='PATH', help='Print JSON differences from another draft')
    mode.add_argument('--breakdown', action='store_true', help='Print a scene production breakdown as JSON')
    mode.add_argument('--import-fdx', metavar='PATH', help='Convert an FDX input to a new Fountain file')
    mode.add_argument('--export-fdx', metavar='PATH', help='Convert a Fountain input to a new FDX file')
    parser.add_argument('--allow-fdx-loss', action='store_true', help='Allow reported unsupported features during FDX conversion')
    args = parser.parse_args()
    if args.import_fdx is not None or args.export_fdx is not None:
        if not args.screenplay:
            parser.error("FDX conversion requires an input screenplay path")
        from config import load_config
        from fdx import convert_fdx

        try:
            losses = convert_fdx(args.screenplay, args.import_fdx or args.export_fdx,
                                 load_config()["prompts"]["fields"], importing=args.import_fdx is not None,
                                 allow_loss=args.allow_fdx_loss)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"Scriptee: {exc}\n")
        if losses:
            print("FDX conversion omitted or normalized " + ", ".join(losses), file=sys.stderr)
        return
    if args.allow_fdx_loss:
        parser.error("--allow-fdx-loss requires --import-fdx or --export-fdx")
    if args.stats or args.export_pdf is not None or args.compare is not None or args.breakdown:
        if not args.screenplay:
            parser.error("--stats, --export-pdf, --compare and --breakdown require a screenplay")
        try:
            _headless(args.screenplay, args.export_pdf, args.compare, args.breakdown)
        except (OSError, ValueError, RuntimeError) as exc:
            parser.exit(1, f"Scriptee: {exc}\n")
        return
    if args.list_commands:
        from config import load_config
        from text_format import TYPE_LABELS
        from command_registry import inventory
        cfg = load_config()
        for row in inventory(cfg['keybinds'], TYPE_LABELS, cfg['command_aliases']):
            print(row)
        return
    if args.check_config:
        from config import CONFIG_PATH, tomllib, validated_config
        try:
            with CONFIG_PATH.open('rb') as stream:
                _, issues = validated_config(tomllib.load(stream), professional_pdf=True)
        except FileNotFoundError:
            print(f'{CONFIG_PATH}: not found; defaults will be used')
            return
        except (OSError, ValueError) as exc:
            parser.exit(1, f'{CONFIG_PATH}: {exc}\n')
        if issues:
            parser.exit(1, '\n'.join(issues) + '\n')
        print(f'{CONFIG_PATH}: valid')
        return
    from app import run
    sys.argv = [sys.argv[0]] + ([args.screenplay] if args.screenplay else [])
    run()


def main():
    if sys.version_info < (3, 11):
        print("Scriptee: Python 3.11 or newer is required. Run ./install.sh for installation guidance.", file=sys.stderr)
        raise SystemExit(1)
    try:
        _main()
    except ModuleNotFoundError as exc:
        if exc.name not in {"curses", "_curses", "reportlab", "PIL", "charset_normalizer"}:
            raise
        print(f"Scriptee: missing runtime dependency {exc.name}. "
              "Run ./install.sh from the extracted release (Linux), or install "
              "requirements.txt in a Python 3.11+ virtual environment. "
              "For missing curses, install your distribution's Python curses support.", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()
