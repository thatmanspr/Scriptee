"""Typed source coordinates for an imported Fountain document.

The parser reports spans in BOM-stripped, newline-normalized character
coordinates. This module translates only the requested endpoints, avoiding
an integer allocation for every character of a long screenplay. Raw spans
are half-open offsets in the original string (not UTF-8 byte offsets).
"""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SourceSpan:
    start: int
    end: int

    def extract(self, source: str) -> str:
        return source[self.start:self.end]


@dataclass(frozen=True, slots=True)
class SourceDocument:
    text: str
    spans: tuple[SourceSpan | None, ...]

    @classmethod
    def from_normalized(cls, text, spans):
        spans = tuple(spans)
        # A malformed or unavailable source span must never be guessed.
        valid = [s for s in spans if s is not None and 0 <= s[0] <= s[1]]
        endpoints = sorted({p for s in valid for p in s})
        positions = {}
        pos = len(text) - len(text.lstrip('\ufeff'))
        normalized = 0
        for endpoint in endpoints:
            while normalized < endpoint and pos < len(text):
                pos += 2 if text.startswith('\r\n', pos) else 1
                normalized += 1
            if normalized == endpoint:
                positions[endpoint] = pos
        return cls(text, tuple(
            SourceSpan(positions[s[0]], positions[s[1]])
            if s is not None and 0 <= s[0] <= s[1] and s[0] in positions and s[1] in positions
            else None for s in spans
        ))
