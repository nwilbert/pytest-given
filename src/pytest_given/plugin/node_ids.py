"""What the pytest recorder reads off a node ID: the only code that takes one
apart, as only it knows what a pytest node ID means."""

from dataclasses import replace

import pytest

from ..model import (
    CapturedScenario,
    CaseId,
    CaseIdentity,
    NodeId,
    Scenario,
    Step,
    scenario_identity,
)
from ..report import SlugParts, unique_slugs


def base_id(item: pytest.Function) -> NodeId:
    """The item's node ID without its parametrize tail."""
    return NodeId(item.nodeid[: len(item.nodeid) - len(item.name)] + item.originalname)


def case_identity_of(item: pytest.Function) -> CaseIdentity | None:
    callspec = getattr(item, 'callspec', None)
    if callspec is None:
        return None
    return CaseIdentity(id=CaseId(callspec.id), node_id=NodeId(item.nodeid))


def with_slugs(scenarios: list[CapturedScenario]) -> list[CapturedScenario]:
    """The scenarios with their slugs, unique among them, so run on a whole
    session's scenarios at once."""
    slugs = unique_slugs({scenario_identity(s): slug_parts(s) for s in scenarios})
    return [replace(s, slug=slugs[scenario_identity(s)]) for s in scenarios]


def slug_parts[S: Step](scenario: Scenario[S]) -> SlugParts:
    """`<file>/<func>`: the file's basename without `.py` and a leading
    `test_`, the part after the first `::` without a leading `test_`. A
    per-case scenario's case ID is its tail, and the file's directories its
    parents."""
    file_part, _, func_part = scenario.id.partition('::')
    *parents, basename = file_part.split('/')
    name = '/'.join(
        [
            basename.removesuffix('.py').removeprefix('test_'),
            func_part.removeprefix('test_'),
        ]
    )
    case = scenario.case_identity
    return SlugParts(
        name=name,
        tail='' if case is None else f'[{case.id}]',
        parents=tuple(parents),
        fallback=scenario_identity(scenario),
    )
