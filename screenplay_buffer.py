"""Owned live screenplay elements with a mapping-compatible storage boundary."""

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from enum import StrEnum
from operator import index
from re import fullmatch
from typing import Any
from uuid import uuid4


class ElementKind(StrEnum):
    ACTION = "action"
    HEADING = "heading"
    CHARACTER = "character"
    DIALOGUE = "dialogue"
    PARENTHETICAL = "parenthetical"
    TRANSITION = "transition"
    SHOT = "shot"
    NOTE = "note"
    PAGEBREAK = "pagebreak"


ELEMENT_KINDS = frozenset(ElementKind)
_REQUIRED = frozenset({"type", "text"})
_TEXT_FIELDS = frozenset({"text", "source_raw", "source_text", "source_type"})
_BOOLEAN_FIELDS = frozenset({"dual", "centered", "continued_raw", "source_dual", "source_centered"})
_ANNOTATION_FIELDS = frozenset({"annotations", "source_annotations"})


class _AnnotationList(list):
    """Owned list retaining the existing mutable annotation interface."""

    @staticmethod
    def _checked(values):
        values = list(values)
        if not all(isinstance(value, str) for value in values):
            raise ValueError("Annotations must contain only text")
        return values

    def __init__(self, values=()):
        super().__init__(self._checked(values))

    def append(self, value):
        super().append(self._checked([value])[0])

    def insert(self, position, value):
        super().insert(position, self._checked([value])[0])

    def extend(self, values):
        super().extend(self._checked(values))

    def __setitem__(self, position, value):
        super().__setitem__(position, self._checked(value) if isinstance(position, slice)
                            else self._checked([value])[0])

    def __iadd__(self, values):
        self.extend(values)
        return self


def _validated_field(key, value):
    if not isinstance(key, str):
        raise ValueError("Element keys must be text")
    if key == "type":
        return ElementKind(value)
    if key in _TEXT_FIELDS and not isinstance(value, str):
        raise ValueError(f"Element {key} must be text")
    if key in _BOOLEAN_FIELDS and type(value) is not bool:
        raise ValueError(f"Element {key} must be a boolean")
    if key in _ANNOTATION_FIELDS and (not isinstance(value, list) or not all(isinstance(note, str) for note in value)):
        raise ValueError(f"Element {key} must be a list of text values")
    return _AnnotationList(value) if key in _ANNOTATION_FIELDS else value


def valid_element(fields):
    if not isinstance(fields, dict) or not _REQUIRED.issubset(fields):
        return False
    try:
        for key, value in fields.items():
            _validated_field(key, value)
    except (TypeError, ValueError):
        return False
    return True


def valid_element_ids(ids, count=None):
    return (isinstance(ids, list) and (count is None or len(ids) == count)
            and all(isinstance(value, str) and fullmatch(r"[0-9a-f]{32}", value) for value in ids)
            and len(set(ids)) == len(ids))


class ScreenplayElement(dict[str, Any]):
    """One editable Fountain element, including any imported source fields."""

    __slots__ = ("_element_id",)

    def __init__(self, fields: Mapping[str, Any], *, element_id: str | None = None):
        if not _REQUIRED.issubset(fields):
            raise ValueError("Element requires both type and text")
        super().__init__({key: _validated_field(key, value) for key, value in fields.items()})
        if element_id is not None and not valid_element_ids([element_id]):
            raise ValueError("Invalid element identity")
        self._element_id = uuid4().hex if element_id is None else element_id

    @classmethod
    def from_mapping(cls, fields: Mapping[str, Any], *, element_id: str | None = None) -> "ScreenplayElement":
        return cls(deepcopy(dict(fields)), element_id=element_id)

    @property
    def element_id(self) -> str:
        return self._element_id

    def __deepcopy__(self, memo):
        element = dict.__new__(type(self))
        memo[id(self)] = element
        element._element_id = self._element_id
        dict.update(element, deepcopy(dict(self), memo))
        return element

    def __setitem__(self, key, value):
        super().__setitem__(key, _validated_field(key, value))

    def update(self, *args, **kwargs):
        values = {key: _validated_field(key, value) for key, value in dict(*args, **kwargs).items()}
        super().update(values)

    def __ior__(self, fields):
        self.update(fields)
        return self

    def setdefault(self, key, default=None):
        if key not in self:
            self[key] = default
        return self[key]

    @staticmethod
    def _check_removable(key):
        if key in _REQUIRED:
            raise ValueError(f"Element {key} is required")

    def __delitem__(self, key):
        self._check_removable(key)
        super().__delitem__(key)

    def pop(self, key, *args):
        self._check_removable(key)
        return super().pop(key, *args)

    def popitem(self):
        key = next(reversed(self))
        return key, self.pop(key)

    def clear(self):
        raise ValueError("Element type and text are required")

    @property
    def kind(self) -> ElementKind:
        return self["type"]

    @kind.setter
    def kind(self, value: str) -> None:
        self["type"] = value

    @property
    def text(self) -> str:
        return self["text"]

    @text.setter
    def text(self, value: str) -> None:
        self["text"] = value

    @property
    def annotations(self) -> list[str]:
        return self.get("annotations", [])


class ScreenplayBuffer(list[ScreenplayElement]):
    """Copy incoming elements so each live position owns its mutable data."""

    __slots__ = ()

    def __init__(self, elements: Iterable[Mapping[str, Any]]) -> None:
        super().__init__(self._copy_elements(elements))

    @classmethod
    def restore(cls, elements: list[ScreenplayElement]) -> "ScreenplayBuffer":
        """Restore owned entries from an identity-bearing history state."""
        elements = list(elements)
        if not all(isinstance(element, ScreenplayElement) and valid_element(element)
                   for element in elements):
            raise ValueError("Invalid restoration element")
        if not valid_element_ids([element.element_id for element in elements]):
            raise ValueError("Invalid or duplicate restoration identity")
        restored = cls(())
        list.extend(restored, (ScreenplayElement.from_mapping(element, element_id=element.element_id)
                               for element in elements))
        return restored

    @staticmethod
    def _copy_elements(elements):
        return [ScreenplayElement.from_mapping(element) for element in elements]

    def append(self, element):
        super().append(ScreenplayElement.from_mapping(element))

    def insert(self, index, element):
        super().insert(index, ScreenplayElement.from_mapping(element))

    def extend(self, elements):
        super().extend(self._copy_elements(elements))

    def __setitem__(self, index, value):
        if isinstance(index, slice):
            value = self._copy_elements(value)
        else:
            value = ScreenplayElement.from_mapping(value)
        super().__setitem__(index, value)

    def __iadd__(self, elements):
        self.extend(elements)
        return self

    def __imul__(self, count):
        # Repetition creates independent elements while retaining the originals.
        count = index(count)
        if count <= 0:
            self.clear()
        elif count > 1:
            self.extend(list(self) * (count - 1))
        return self


@dataclass(slots=True)
class ScreenplayDocument:
    """Editable screenplay content independent of a terminal session."""

    metadata: dict[str, str]
    buffer: ScreenplayBuffer
