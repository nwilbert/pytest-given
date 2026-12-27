"""Terse builders for reports and their parts, for any test that needs one."""

import dataclasses
from collections.abc import Sequence

from pytest_given.model import (
    AttachmentLabel,
    CaseId,
    CaseIdentity,
    CellValue,
    ColumnId,
    ColumnKind,
    Definition,
    FileAttachment,
    Glossary,
    GlossaryTerm,
    Metadata,
    Narration,
    NarrationLiteral,
    NarrationPart,
    NarrationPlaceholder,
    NarrationTermRef,
    NodeId,
    ParameterCase,
    ParameterColumn,
    ParameterTable,
    Phase,
    ReportData,
    Scenario,
    Status,
    Step,
    TermId,
    TermKind,
    Tool,
    narration_of,
)
from pytest_given.plugin.node_ids import with_slugs

# A test may write a number for a cell; `table` prints it as the recorder would.
type CellSpec = CellValue | int | float
type CaseSpec = tuple[str, list[CellSpec]] | tuple[str, list[CellSpec], Status]


def python_tools(
    pytest: str = '9.0.0', pytest_given: str = '0.1.0'
) -> tuple[Tool, ...]:
    return (
        Tool(role='language', name='Python', version='3.14.0'),
        Tool(role='runner', name='pytest', version=pytest),
        Tool(role='recorder', name='pytest-given', version=pytest_given),
    )


def meta(sha: str | None = None, **overrides: object) -> Metadata:
    base = Metadata(
        project='project',
        timestamp='2026-01-01T00:00:00+00:00',
        tools=python_tools(),
        commit_sha=sha,
    )
    return dataclasses.replace(base, **overrides)


def report(
    *scenarios: Scenario, glossary: Glossary | None = None, sha: str | None = None
) -> ReportData:
    """Its slugs as the pytest recorder writes them."""
    return ReportData(
        metadata=meta(sha), scenarios=with_slugs(list(scenarios)), glossary=glossary
    )


def scn(
    node_id: str,
    title: str | Narration,
    *steps: Step,
    tags: Sequence[str] = (),
    status: Status = 'passed',
    parameters: ParameterTable | None = None,
    suite: list[str] | None = None,
) -> Scenario:
    """A plain scenario; a per-case one where `node_id` has a parametrize tail
    and there is no table; or a grouped one with `parameters`, whose cases
    take their node IDs from the scenario's."""
    base, case = split_node_id(node_id)
    if parameters is not None:
        parameters = dataclasses.replace(
            parameters,
            cases=[
                dataclasses.replace(c, node_id=NodeId(f'{base}[{c.id}]'))
                for c in parameters.cases
            ],
        )
    case_identity = (
        CaseIdentity(id=CaseId(case), node_id=NodeId(node_id))
        if case is not None and parameters is None
        else None
    )
    return Scenario(
        id=NodeId(base),
        narration=_narration(title),
        suite=suite or base.split('::')[0].removesuffix('.py').split('/'),
        case_identity=case_identity,
        slug=test_slug(node_id if case_identity else base),
        tags=list(tags),
        status=status,
        steps=list(steps),
        parameters=parameters,
    )


def split_node_id(node_id: str) -> tuple[str, str | None]:
    """A test's pytest node ID cut at its parametrize tail, as only the tests
    may: `'t.py::test_y[1]'` → `('t.py::test_y', '1')`."""
    path_end = node_id.find('::')
    tail = node_id.find('[', path_end + 1)
    if path_end < 0 or tail < 0 or not node_id.endswith(']'):
        return node_id, None
    return node_id[:tail], node_id[tail + 1 : -1]


def test_slug(identity: str) -> str:
    """The slug a scenario with this identity gets alone in a report: what the
    recorder writes unless another scenario collides with it."""
    base, case = split_node_id(identity)
    alone = Scenario(
        id=NodeId(base),
        narration=Narration(text=''),
        suite=['x'],
        case_identity=None
        if case is None
        else CaseIdentity(id=CaseId(case), node_id=NodeId(identity)),
    )
    return slug_parts_alone(alone)


def step(phase: Phase, text: str | Narration, *children: Step) -> Step:
    return Step(phase=phase, narration=_narration(text), children=list(children))


def term(
    term_id: str,
    canonical: str,
    kind: TermKind | None = 'object',
    definition: str | None = None,
    avoid: tuple[str, ...] = (),
) -> GlossaryTerm:
    return GlossaryTerm(
        id=TermId(term_id),
        kind=kind,
        canonical=canonical,
        definition=None if definition is None else Definition.literal(definition),
        avoid=avoid,
    )


def ref(term_id: str, display: str) -> NarrationTermRef:
    return NarrationTermRef(term_id=TermId(term_id), display=display)


def lit(text: str) -> NarrationLiteral:
    return NarrationLiteral(value=text)


def ph(name: str, column_id: str | None = None) -> NarrationPlaceholder:
    return NarrationPlaceholder(name=name, column_id=ColumnId(column_id or name))


def narr(*parts: NarrationPart) -> Narration:
    return narration_of(parts)


def table(
    columns: list[tuple[str, ColumnKind]],
    *cases: CaseSpec,
    custom: bool = False,
    status: Status = 'passed',
) -> ParameterTable:
    """Columns as (name, kind); a case as (case ID or node ID, cells[,
    status]). `scn` gives the cases its own node IDs.

    A `param` column's ID is its name, as in a real report. The other kinds get
    the generated `derived:N` / `attachment:N` IDs, counted per kind.
    """
    seen: dict[ColumnKind, int] = {}
    built_columns: list[ParameterColumn] = []
    for name, kind in columns:
        if kind == 'param':
            column_id = name
        else:
            column_id = f'{kind}:{seen.get(kind, 0)}'
            seen[kind] = seen.get(kind, 0) + 1
        built_columns.append(
            ParameterColumn(id=ColumnId(column_id), name=name, kind=kind)
        )
    return ParameterTable(
        columns=built_columns,
        cases=[
            ParameterCase(
                id=CaseId(split_node_id(case[0])[1] or case[0]),
                node_id=NodeId(
                    case[0] if '::' in case[0] else f'test_x.py::test_x[{case[0]}]'
                ),
                values=[_printed(cell) for cell in case[1]],
                status=case[2] if len(case) == 3 else status,
                custom_id=custom,
            )
            for case in cases
        ],
    )


def _printed(cell: CellSpec) -> CellValue:
    if isinstance(cell, bool) or not isinstance(cell, (int, float)):
        return cell
    return str(cell)


def _narration(text: str | Narration) -> Narration:
    return text if isinstance(text, Narration) else narr(lit(text))


def glossary_of(*terms: GlossaryTerm) -> Glossary:
    return Glossary(list(terms))


def booking_glossary() -> Glossary:
    """A term of each kind."""
    return glossary_of(
        term('guest', 'Guest', 'actor'),
        term('room', 'Room', 'object'),
        term('search', 'search', 'activity'),
    )


def image(**fields: object) -> FileAttachment:
    """An image attachment, its file unwritten."""
    values: dict[str, object] = {
        'label': AttachmentLabel('Screenshot'),
        'content_type': 'image/png',
        'path': 'shots/a.png',
        'sha256': 'a' * 64,
    }
    return FileAttachment(**(values | fields))


def report_attaching(*attachments: object) -> ReportData:
    """One passed scenario whose one step holds `attachments`."""
    given = step('given', 'a page')
    given.attachments = list(attachments)
    return ReportData(
        metadata=meta('aaa'), scenarios=[scn('t.py::test_a', 'A page', given)]
    )


def slug_parts_alone(scenario: Scenario) -> str:
    (slugged,) = with_slugs([scenario])
    return slugged.slug
