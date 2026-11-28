"""A run's metadata as the labelled rows its tooltip shows, in groups: the
run itself, what ran it, where its report is published."""

from collections.abc import Sequence
from datetime import datetime
from itertools import groupby
from typing import NamedTuple

from ..model import Metadata, Tool, ToolRole

SHORT_SHA = 7

_ROLE_LABEL: dict[ToolRole, str] = {
    'language': 'Language',
    'runtime': 'Runtime',
    'runner': 'Runner',
    'recorder': 'Recorder',
    'builder': 'Builder',
}


class RunFact(NamedTuple):
    label: str
    value: str
    # A commit, set in the code face.
    code: bool = False
    # A time as recorded, which `app.js` shows in the viewer's zone; until it
    # does, `value` shows it at its recorded offset.
    datetime: str | None = None


type RunSheet = tuple[tuple[RunFact, ...], ...]


def run_sheet(
    metadata: Metadata,
    *,
    leading: Sequence[RunFact] = (),
    trailing: Sequence[RunFact] = (),
) -> RunSheet:
    """`leading` and `trailing` frame the run's own group. The project shows
    only beside a title, which the header shows in its place."""
    run = (
        *leading,
        *([RunFact('Project', metadata.project)] if metadata.title else []),
        *(
            [RunFact('Commit', metadata.commit_sha, code=True)]
            if metadata.commit_sha
            else []
        ),
        time_fact('Ran', metadata.timestamp),
        *trailing,
    )
    published = (
        (RunFact('Published', metadata.report_url),) if metadata.report_url else ()
    )
    return tuple(
        group for group in (run, tool_facts(metadata.tools), published) if group
    )


def tool_facts(tools: Sequence[Tool]) -> tuple[RunFact, ...]:
    """A row per role in the schema's order, every language on one."""
    order = list(_ROLE_LABEL)
    by_role = sorted(tools, key=lambda tool: order.index(tool.role))
    return tuple(
        RunFact(
            _ROLE_LABEL[role] + ('s' if len(named) > 1 else ''),
            ', '.join(map(str, named)),
        )
        for role, group in groupby(by_role, key=lambda tool: tool.role)
        for named in [list(group)]
    )


def time_fact(label: str, timestamp: str) -> RunFact:
    """A timestamp Python cannot read shows as written, as `app.js` leaves
    one the browser cannot."""
    try:
        when = datetime.fromisoformat(timestamp)
    except ValueError:
        return RunFact(label, timestamp, datetime=timestamp)
    return RunFact(label, f'{when:%Y-%m-%d %H:%M %Z}'.rstrip(), datetime=timestamp)
