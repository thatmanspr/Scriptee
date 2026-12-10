"""Command dispatch, configured bindings, help and validation without curses."""

from collections import Counter
from dataclasses import dataclass
import re


@dataclass(frozen=True, slots=True)
class Command:
    name: str
    usage: str
    description: str
    handler: str
    aliases: tuple[str, ...] = ()
    requires_edit: bool = False
    argument: str = "none"

    def invoke(self, editor, arg):
        method = getattr(editor, self.handler)
        if self.argument == "command":
            return method(self.name, arg)
        if self.argument == "arg":
            return method(arg)
        return method()


COMMANDS = (
    Command('q', ':q', 'Quit unless unsaved changes exist.', '_command_quit', argument='command'),
    Command('q!', ':q!', 'Quit and discard unsaved edits.', '_command_quit', argument='command'),
    Command('w', ':w [path]', 'Save screenplay.', 'save', requires_edit=True, argument='arg'),
    Command('wq', ':wq [path]', 'Save and quit on success.', '_command_write_quit', requires_edit=True, argument='arg'),
    Command('o', ':o', 'Open another screenplay.', '_command_open', argument='command'),
    Command('o!', ':o!', 'Open another screenplay and discard unsaved edits.', '_command_open', argument='command'),
    Command('pdf', ':pdf [path | N | N-M | char NAME | changed [PATH]]', 'Export screenplay, shooting sides or changed pages.', 'do_export_pdf', argument='arg'),
    Command('cover', ':cover', 'Edit title-page metadata.', 'do_cover_prompt', requires_edit=True),
    Command('rename', ':rename OLD NEW [--all]', 'Rename character cues and optionally prose.', '_command_rename', requires_edit=True, argument='arg'),
    Command('dual', ':dual', 'Toggle simultaneous dialogue.', 'toggle_dual_dialogue', requires_edit=True),
    Command('undotree', ':undotree', 'Browse and restore undo branches.', 'show_undo_tree', requires_edit=True),
    Command('revision', ':revision [COLOR | next | history | off]', 'Inspect or change revision tracking.', 'do_revision', requires_edit=True, argument='arg'),
    Command('revset', ':revset list | new NAME | use NAME', 'Manage independent revision baselines.', 'manage_revision_sets', argument='arg'),
    Command('version', ':version [new [LABEL] | branch NAME | switch | N | label NAME]', 'Manage drafts and branches.', 'do_version', argument='arg'),
    Command('note', ':note TEXT', 'Insert a non-printing note.', '_command_insert_annotation', requires_edit=True, argument='command'),
    Command('pagebreak', ':pagebreak', 'Insert a forced page break.', '_command_insert_annotation', requires_edit=True, argument='command'),
    Command('scriptlock', ':scriptlock [status | off | COLOR]', 'Issue or unlock the script, with an optional revision baseline.', 'manage_script_lock', argument='arg'),
    Command('pagelock', ':pagelock [mark N | freeze | clear | off]', 'Lock printable pages or place a manual page anchor.', 'manage_page_locks', requires_edit=True, argument='arg'),
    Command('page', ':page LABEL', 'Jump by the printed script page label.', 'jump_to_printed_page', argument='arg'),
    Command('pages', ':pages', 'List printed script pages and issued locks.', 'show_printed_pages'),
    Command('annotations', ':annotations', 'Display inline notes.', '_command_annotations'),
    Command('flag', ':flag [N] [comment]', 'Flag a scene.', 'do_flags', requires_edit=True, argument='command'),
    Command('flags', ':flags [N]', 'Browse flags or jump to one.', 'do_flags', argument='command'),
    Command('unflag', ':unflag [N]', 'Remove a flag.', 'do_flags', requires_edit=True, argument='command'),
    Command('scenes', ':scenes', 'Browse scenes.', 'show_scene_list'),
    Command('stats', ':stats', 'Display screenplay statistics.', 'show_stats'),
    Command('breakdown', ':breakdown', 'Show scene cast, locations and production tags.', 'show_breakdown'),
    Command('compare', ':compare PATH | N', 'Compare the live draft with a file or numbered draft.', 'show_draft_comparison', argument='arg'),
    Command('restore', ':restore N[,M...]', 'Restore selected change groups from the last comparison.', 'restore_draft_changes', requires_edit=True, argument='arg'),
    Command('scene', ':scene N | #LABEL', 'Jump to a scene by position or locked label.', '_command_scene', argument='arg'),
    Command('scenelock', ':scenelock [off]', 'Lock scene numbers or release standalone scene locks.', 'lock_scenes', requires_edit=True, argument='arg'),
    Command('sceneinsert', ':sceneinsert [#LABEL] HEADING', 'Insert a scene with the next locked letter suffix.', 'insert_locked_scene', requires_edit=True, argument='arg'),
    Command('sceneunlock', ':sceneunlock [N | #LABEL]', 'Release one scene label from the current issue.', 'unlock_scene', requires_edit=True, argument='arg'),
    Command('sceneid', ':sceneid N LABEL | off', 'Set or clear a scene label by position.', 'set_scene_id', requires_edit=True, argument='arg'),
    Command('sceneomit', ':sceneomit N | #LABEL [restore]', 'Mark a scene omitted or restore it to exports.', 'omit_scene', requires_edit=True, argument='arg'),
    Command('select', ':select [N[-M]]', 'Select whole screenplay elements.', 'start_selection', argument='arg'),
    Command('move', ':move word | backword | wordend | home | end', 'Move within words and elements.', 'move_text', argument='arg'),
    Command('object', ':object scene | speech | action', 'Select a screenplay text object.', 'select_text_object', argument='arg'),
    Command('find', ':find REGEX', 'Search with a regular expression.', 'find_regex', argument='arg'),
    Command('fuzzy', ':fuzzy QUERY', 'Jump to the best matching scene heading.', 'find_fuzzy_scene', argument='arg'),
    Command('spell', ':spell', 'Review words absent from your offline dictionary.', 'show_spelling'),
    Command('register', ':register save NAME | use NAME | list', 'Store or recall a named line register.', 'manage_register', argument='arg'),
    Command('macro', ':macro record NAME | stop | play NAME', 'Record and replay terminal editing keys.', 'manage_macro', argument='arg'),
    Command('clipboard', ':clipboard copy [NAME] | paste', 'Copy elements or paste Fountain from the system clipboard.', 'use_clipboard', argument='arg'),
    Command('lc', ':lc', 'Resume last character cue.', '_command_resume', ('lastchar',), True, 'command'),
    Command('lh', ':lh', 'Resume last scene heading.', '_command_resume', requires_edit=True, argument='command'),
    Command('lt', ':lt', 'Resume last transition.', '_command_resume', requires_edit=True, argument='command'),
    Command('help', ':help', 'Display editor help.', 'show_help'),
)
LOOKUP = {key: command for command in COMMANDS for key in (command.name, *command.aliases)}

ELEMENT_BINDINGS = {
    "heading": "h", "action": "a", "character": "c",
    "dialogue": "d", "parenthetical": "p", "shot": "s",
    "transition": "t",
}
NORMAL_BINDINGS = {
    "insert_before": "i", "insert_after": "a", "open_below": "o", "open_above": "O",
    "blank_line": "N", "move_left": "h", "move_down": "j", "move_up": "k", "move_right": "l",
    "delete_char": "x", "delete_line": "d", "yank_line": "y", "paste_after": "p", "paste_before": "P",
    "undo": "u", "redo": "r", "search": "/", "next_match": "n", "command": ":", "repeat": ".",
    "jump_end": "G", "toggle_readonly": "e", "dual_dialogue": "D",
}
DEFAULT_KEYBINDS = {**ELEMENT_BINDINGS, **NORMAL_BINDINGS}
LINE_CHORDS = ("delete_line", "yank_line")
NORMAL_EDIT_ACTIONS = (
    "insert_before", "insert_after", "open_below", "open_above", "blank_line",
    "delete_char", "delete_line", "paste_after", "paste_before", "undo", "dual_dialogue",
)
_RESERVED_CONTROL = frozenset("cijmqsz")


def command_for(head, aliases=None):
    return LOOKUP.get(head) or (LOOKUP.get(aliases.get(head)) if aliases else None)


def requires_edit(head, arg=None, aliases=None):
    command = command_for(head, aliases)
    if command is None:
        return False
    if command.name == 'version':
        sub = (arg or '').split(maxsplit=1)
        return bool(sub and sub[0].lower().rstrip('!') in ('new', 'n', 'label', 'branch'))
    if command.name == 'scriptlock':
        return arg != 'status'
    return command.requires_edit


def element_for(bindings, key):
    return next((kind for kind in ELEMENT_BINDINGS if bindings.get(kind) == key), None)


def binding_value(action, value):
    lengths = (1, 2) if action in LINE_CHORDS else (1,)
    if not isinstance(value, str) or len(value) not in lengths:
        return False
    if not all(key.isascii() and key.isprintable() and not key.isspace() for key in value):
        return False
    if action == "redo":
        return value.isalpha() and value.lower() not in _RESERVED_CONTROL
    return True


def normal_sequence(bindings, action):
    value = bindings.get(action)
    if not binding_value(action, value):
        value = NORMAL_BINDINGS[action]
    return value * 2 if action in LINE_CHORDS and len(value) == 1 else value


def resolve_binding_conflicts(bindings):
    issues = []
    for group in (ELEMENT_BINDINGS, NORMAL_BINDINGS):
        reserved = set("0123456789") | (set(LOOKUP) if group is ELEMENT_BINDINGS else set())
        ordinary = [action for action in group if action != "redo"]
        if any(any(key in reserved for key in bindings[action]) for action in ordinary):
            issues.append("keybinds: reserved key in one mode; using defaults for affected bindings")
            for action in ordinary:
                if any(key in reserved for key in bindings[action]):
                    bindings[action] = group[action]
        while True:
            counts = Counter(bindings[action][0] for action in ordinary)
            collisions = [action for action in ordinary
                          if counts[bindings[action][0]] > 1 and bindings[action] != group[action]]
            if not collisions:
                break
            issue = "keybinds: duplicate bindings in one mode; using defaults for affected bindings"
            if issue not in issues:
                issues.append(issue)
            for action in collisions:
                bindings[action] = group[action]
    return issues


def validated_aliases(aliases, bindings):
    result, issues = {}, []
    blocked = set(LOOKUP) | {bindings[kind] for kind in ELEMENT_BINDINGS}
    for name, target in aliases.items():
        if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*!?", name)
                or not isinstance(target, str) or target not in LOOKUP):
            issues.append(f"command_aliases.{name}: expected a command name and a built-in target")
        elif name in blocked:
            issues.append(f"command_aliases.{name}: alias collides with an existing command or type binding")
        else:
            result[name] = LOOKUP[target].name
    return result, issues


def command_rows(aliases=None):
    for command in COMMANDS:
        names = (*command.aliases, *(alias for alias, target in (aliases or {}).items() if target == command.name))
        suffix = ', aliases: ' + ', '.join(':' + name for name in names) if names else ''
        yield command.usage, command.description + suffix


def normal_rows(keybinds):
    for action in NORMAL_BINDINGS:
        value = normal_sequence(keybinds, action)
        shown = 'Ctrl-' + value.upper() if action == 'redo' else value
        yield shown, action.replace("_", " ")


def inventory(keybinds, type_labels, aliases=None):
    for usage, description in command_rows(aliases):
        yield f'{usage}\t{description}'
    for kind in ELEMENT_BINDINGS:
        if kind in keybinds:
            yield f':{keybinds[kind]}\tSet element to {type_labels[kind]} and enter insert mode.'
    yield ':N\tJump to line N.'
    yield ':version n / list / N! / switch!\tVersion subcommand aliases and forced switching.'
    yield "\nConfigured NORMAL bindings:"
    for shown, description in normal_rows(keybinds):
        yield f'{shown}\t{description}'
    yield "Digits + jump_end\tJump to scene number."
    yield "Escape\tReturn to normal mode."
    yield "\nFixed INSERT bindings: Enter, Tab, Escape, Backspace, arrow keys; printable text."
    yield "Fixed COMMAND/SEARCH bindings: Enter, Escape, Backspace; printable text."
    yield "Menu bindings are contextual; see :help and REFERENCE.md."
