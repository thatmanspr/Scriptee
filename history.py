"""Reversible contiguous buffer edits, independent of the terminal.

History nodes store a splice relative to their parent; only roots store a
complete buffer. Internal values are copied at the boundary so live editor
mutations cannot change recorded history.
"""
from dataclasses import dataclass
from copy import deepcopy
from typing import Any, Mapping, Sequence
from screenplay_buffer import ScreenplayElement

Line = Mapping[str, Any]


def semantic_line(line: Line) -> dict:
    return {k: v for k, v in line.items() if not k.startswith('_')}


def history_line(line: Line) -> dict:
    fields = semantic_line(line)
    if isinstance(line, ScreenplayElement):
        return ScreenplayElement.from_mapping(fields, element_id=line.element_id)
    return deepcopy(fields)


def history_buffer(buffer: Sequence[ScreenplayElement]) -> list[ScreenplayElement]:
    return [history_line(line) for line in buffer]


def _same_line(left: Line, right: Line) -> bool:
    return (
        getattr(left, 'element_id', None) == getattr(right, 'element_id', None)
        and (left == right or semantic_line(left) == semantic_line(right))
    )


@dataclass(frozen=True, slots=True)
class BufferSplice:
    start: int
    removed: tuple[dict, ...]
    inserted: tuple[dict, ...]

    @classmethod
    def between(cls, before: Sequence[Line], after: Sequence[Line]):
        left = 0
        common = min(len(before), len(after))
        while left < common and _same_line(before[left], after[left]):
            left += 1
        right = 0
        while right < common - left and _same_line(before[len(before)-1-right], after[len(after)-1-right]):
            right += 1
        return cls(left,
                   tuple(history_line(x) for x in before[left:len(before)-right]),
                   tuple(history_line(x) for x in after[left:len(after)-right]))

    def apply(self, buffer: Sequence[Line], *, reverse=False) -> list[dict]:
        old, new = (self.inserted, self.removed) if reverse else (self.removed, self.inserted)
        end = self.start + len(old)
        if not 0 <= self.start <= end <= len(buffer) or any(
            not _same_line(active, expected) for active, expected in zip(buffer[self.start:end], old)
        ):
            raise ValueError('History splice does not match its base')
        return [*buffer[:self.start], *deepcopy(new), *buffer[end:]]


@dataclass(frozen=True, slots=True)
class TitlePatch:
    """Changes to the specific title fields edited in a transaction."""

    changes: tuple[tuple[str, str | None, str | None], ...]

    @classmethod
    def between(cls, before, after):
        return cls(tuple((key, before.get(key), after.get(key))
                         for key in dict.fromkeys((*before, *after))
                         if before.get(key) != after.get(key)))

    def apply(self, fields, *, reverse=False):
        base, target = (2, 1) if reverse else (1, 2)
        if any(fields.get(change[0]) != change[base] for change in self.changes):
            raise ValueError("A title field changed outside this undo step")
        for change in self.changes:
            key, value = change[0], change[target]
            if value is None:
                fields.pop(key, None)
            else:
                fields[key] = value


@dataclass(frozen=True, slots=True)
class ProductionPatch:
    """One reversible change to scene flags or revision state."""

    field: str
    before: dict
    after: dict

    def apply(self, fields, *, reverse=False):
        base, value = (self.after, self.before) if reverse else (self.before, self.after)
        if fields[self.field] != base:
            raise ValueError(f"Document {self.field} changed outside this undo step")
        fields[self.field] = deepcopy(value)


def move_history_fields(fields, current, target, patch_key):
    """Stage metadata changes between two points in the history tree."""
    pending = []
    ancestors = {}
    node = target
    while node is not None:
        ancestors[id(node)] = len(pending)
        pending.append(node)
        node = node["parent"]

    result = dict(fields)
    node = current
    while id(node) not in ancestors:
        if node is None:
            raise ValueError("Undo target is outside the current history tree")
        if patch := node.get(patch_key):
            patch.apply(result, reverse=True)
        node = node["parent"]
    for child in reversed(pending[:ancestors[id(node)]]):
        if patch := child.get(patch_key):
            patch.apply(result)
    return result


def materialize(node):
    """Iterative reconstruction avoids recursion limits on long branches."""
    patches = []
    while 'buffer' not in node:
        patches.append(node['patch'])
        node = node['parent']
    result = list(node['buffer'])
    for patch in reversed(patches):
        result = patch.apply(result)
    return deepcopy(result)
