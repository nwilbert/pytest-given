"""Parse pytest `excinfo.getrepr(style='short')` output into structured frames.

Each frame block opens with a header line of the form
`<path>:<line>: in <funcname>`, followed by indented code (and optionally a
caret-highlight row). After the last frame, lines starting with `E   ` carry
the exception summary.

All of `capture/` is internal, and so is each `model` module whose functions can
refuse a call from a test body — otherwise a failure's innermost frame is our
`raise` rather than the line that made the mistake.
"""

import re
from dataclasses import dataclass, field

from .. import model
from ..model import TracebackFrame
from .source import to_relpath

# `\S` anchors the path, so an indented source line inside a frame body
# cannot pass for a new frame header.
_FRAME_HEADER_RE = re.compile(r'^(?P<path>\S.*?):(?P<line>\d+): in (?P<func>.+)$')

# Substrings (after backslash → forward-slash normalization) that mark a
# frame as internal. Suffix entries use endswith; others use substring.
# Kept strict on purpose: a missed internal frame is uglier output, but a
# user frame wrongly hidden is a real bug.
_INTERNAL_SUBSTRINGS = (
    '/site-packages/_pytest/',
    '/site-packages/pluggy/',
    f'/{__package__.replace(".", "/")}/',
)
# Named, since a sibling package is imported only through its root; a test holds
# each name to a module that exists.
_INTERNAL_SUFFIXES = tuple(
    f'/{model.__name__.replace(".", "/")}/{module}.py'
    for module in ('narration', 'text')
)

_SITE_PACKAGES_MARKER = '/site-packages/'


@dataclass
class _Pending:
    path: str
    line: int
    func: str
    code: list[str] = field(default_factory=list)


def parse_short_repr(text: str) -> tuple[list[TracebackFrame], str | None]:
    """Parse short-style traceback text into structured frames + error tail.

    Returns `([], None)` for empty input, `([], text)` when no frame headers
    are found (degraded but lossless — the original text lands in the tail).
    """
    if not text:
        return [], None

    lines = text.splitlines()
    pending: list[_Pending] = []
    tail: list[str] = []
    for index, line in enumerate(lines):
        if match := _FRAME_HEADER_RE.match(line):
            pending.append(_Pending(match['path'], int(match['line']), match['func']))
        elif line.startswith(('E   ', 'E\t')):
            tail = lines[index:]
            break
        elif pending:
            pending[-1].code.append(line)
    if not pending and not tail:
        return [], text
    return [_frame(frame) for frame in pending], '\n'.join(tail) if tail else None


def _frame(pending: _Pending) -> TracebackFrame:
    normalized = pending.path.replace('\\', '/')
    return TracebackFrame(
        path=_portable_path(normalized),
        line=pending.line,
        func=pending.func,
        code='\n'.join(pending.code),
        is_internal=is_internal_path(normalized),
    )


def _portable_path(normalized_path: str) -> str:
    """Rewrite a frame path to a stable, machine-independent form: a
    `site-packages` frame loses its machine-specific venv prefix, and a project
    frame that arrives absolute is folded back to rootdir-relative."""
    idx = normalized_path.rfind(_SITE_PACKAGES_MARKER)
    if idx != -1:
        return normalized_path[idx + 1 :]
    return to_relpath(normalized_path)


def is_internal_path(path: str) -> bool:
    """Whether a traceback frame's file, in either separator convention, is
    ours or the machinery's."""
    normalized = path.replace('\\', '/')
    if any(s in normalized for s in _INTERNAL_SUBSTRINGS):
        return True
    return normalized.endswith(_INTERNAL_SUFFIXES)
