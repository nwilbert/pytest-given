"""Unit tests for the case-grouping pass."""

import dataclasses
import math
from datetime import UTC, datetime
from enum import Enum, IntEnum
from typing import cast

import pytest

from pytest_given import (
    Glossary,
    Template,
    attach,
    given,
    scenario,
    then,
    when,
    when_then,
)
from pytest_given.capture.template import narration_from
from pytest_given.grouping import (
    ParamInfo,
    ParamSpec,
    checks,
    columns,
    group_parametrized,
    templatize,
)
from pytest_given.grouping.context import build_group
from pytest_given.grouping.raw_params import case_key
from pytest_given.model import (
    Attachment,
    AttachmentRef,
    CapturedTermRef,
    CapturedValue,
    Narration,
    NarrationLiteral,
    NarrationPart,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    NodeId,
    Pin,
    PytestGivenError,
    ReportData,
    Scenario,
    SentenceId,
    SourceLocation,
    Status,
    Step,
    StepPath,
    StoryId,
    TermId,
    captured_placeholder,
    narration_of,
    narration_text,
    scenario_identity,
    walk_steps,
)
from pytest_given.plugin.order import in_report_order
from pytest_given.report.md_renderer import render_md
from tests.ubiquitous_language import adopt_pytest_given, pg
from tests.unit.delta.builders import meta
from tests.unit.grouping.cases import captured


def _promotion(param_names: list[str]) -> columns.ColumnBuilder:
    """A filled builder over a one-case group — enough for the scenario-title
    pass, which reads only `param_names` and each case's bindings."""
    case = captured(id=NodeId('t.py::t[1]'), narration=Narration(text='x'), suite=['m'])
    spec = ParamSpec(names=param_names, values=[0] * len(param_names))
    group = build_group([case], {case_key(case): spec})
    return columns.ColumnBuilder.for_params(group, {})


def test_templatize_scenario_title_asserts_on_unknown_placeholder() -> None:
    """An invariant, not a user error: collection validated these placeholders
    already, and does it with a locator this code path cannot reproduce. A
    future path that built parts directly should fail loudly here."""
    narration = Narration(
        text='', parts=(captured_placeholder(name='cup_zize', column_id='cup_zize'),)
    )
    with pytest.raises(AssertionError, match='cup_zize'):
        templatize.templatize_scenario_title(narration, _promotion(['cup_size']))


def test_group_parametrized_all_skipped_groups_as_skipped() -> None:
    nid1, nid2 = NodeId('t::x[1]'), NodeId('t::x[2]')
    scenarios = [
        captured(id=nid1, narration=Narration(text='x'), suite=['m'], status='skipped'),
        captured(id=nid2, narration=Narration(text='x'), suite=['m'], status='skipped'),
    ]
    param_info = {
        nid1: ParamSpec(names=['n'], values=[1]),
        nid2: ParamSpec(names=['n'], values=[2]),
    }
    grouped = group_parametrized(scenarios, param_info)
    assert len(grouped) == 1
    assert grouped[0].status == 'skipped'


def test_group_parametrized_all_skipped_keeps_the_skip_reason() -> None:
    """The grouped scenario reports `skipped`, and both renderers print the
    reason beside it — so dropping it left the grouped view saying less than
    the same test would with `group_parametrized=False`."""
    nid1, nid2 = NodeId('t::x[1]'), NodeId('t::x[2]')
    scenarios = [
        captured(
            id=nid,
            narration=Narration(text='x'),
            suite=['m'],
            status='skipped',
            reason='needs a database',
        )
        for nid in (nid1, nid2)
    ]
    param_info = {
        nid1: ParamSpec(names=['n'], values=[1]),
        nid2: ParamSpec(names=['n'], values=[2]),
    }
    [grouped] = group_parametrized(scenarios, param_info)
    assert grouped.status == 'skipped'
    assert grouped.skip_reason == 'needs a database'


def _cases(*specs: tuple[Status, str | None]) -> tuple[list[Scenario], ParamInfo]:
    scenarios = [
        captured(
            id=NodeId(f't::x[{index}]'),
            narration=Narration(text='x'),
            suite=['m'],
            status=status,
            reason=reason,
        )
        for index, (status, reason) in enumerate(specs, start=1)
    ]
    param_info: ParamInfo = {
        case_key(scenario): ParamSpec(names=['n'], values=[index])
        for index, scenario in enumerate(scenarios, start=1)
    }
    return scenarios, param_info


@scenario(
    t'A {pg["Parametrized scenario"].l} takes the {pg["Status"].l} of its worst '
    t'{pg["Case"].l}: failed, then error, then xfailed, then passed, then skipped',
    tags=['parametrization'],
    stories=adopt_pytest_given,
)
@pytest.mark.parametrize(
    ('statuses', 'status', 'reason'),
    [
        ('passed, failed, skipped', 'failed', None),
        ('xfailed, failed', 'failed', None),
        ('error, failed', 'failed', None),
        ('xfailed, error', 'error', None),
        ('passed, xfailed', 'xfailed', 'planned'),
        ('skipped, xfailed', 'xfailed', 'planned'),
        ('skipped, passed', 'passed', None),
        ('skipped, skipped', 'skipped', None),
    ],
)
def test_a_parametrized_scenario_takes_its_worst_cases_status(
    statuses: str, status: Status, reason: str | None
) -> None:
    with given(
        t'{pg["Case"].s} of one {pg["Parametrized scenario"].l} that ended '
        t'{statuses}, each xfailed one for the reason "planned"'
    ):
        cases, param_info = _cases(
            *(
                (case_status, 'planned' if case_status == 'xfailed' else None)
                for case_status in cast(list[Status], statuses.split(', '))
            )
        )
    with when(
        t'the {pg["Group"]("grouping")} pass collapses them',
        pins=adopt_pytest_given['group'],
    ):
        [grouped] = group_parametrized(cases, param_info)
    with then(t'the {pg["Scenario"].l} is {status}'):
        assert grouped.status == status
    with then(t'its xfail reason is {reason}'):
        assert grouped.xfail_reason == reason


def test_a_failed_case_outranks_an_xfailed_one() -> None:
    [grouped] = group_parametrized(*_cases(('xfailed', 'planned'), ('failed', None)))
    assert grouped.status == 'failed'
    assert grouped.xfail_reason is None


def test_xfailed_outranks_skipped() -> None:
    [grouped] = group_parametrized(*_cases(('skipped', None), ('xfailed', 'planned')))
    assert grouped.status == 'xfailed'


@scenario(
    t'A {pg["Parametrized scenario"].l} shows only the skip or xfail reason all '
    t'its {pg["Case"].l.s} share',
    tags=['parametrization'],
)
@pytest.mark.parametrize(
    ('status', 'first', 'second', 'shared'),
    [
        ('skipped', 'needs a database', 'needs a service', None),
        ('skipped', 'needs a database', 'needs a database', 'needs a database'),
        ('xfailed', 'flaky', 'slow', None),
        ('xfailed', 'flaky', 'flaky', 'flaky'),
    ],
    ids=['skipped-different', 'skipped-shared', 'xfailed-different', 'xfailed-shared'],
)
def test_a_group_shows_a_reason_only_its_cases_share(
    status: Status, first: str, second: str, shared: str | None
) -> None:
    with given(
        t'two {status} {pg["Case"].l.s}, one saying {first} and one saying {second}'
    ):
        cases = _cases((status, first), (status, second))
    with when(t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}'):
        [grouped] = group_parametrized(*cases)
    with then(
        t'the {pg["Parametrized scenario"].l} is {status}, showing the reason '
        t'{shared} beside it'
    ):
        assert grouped.status == status
        reason = grouped.skip_reason if status == 'skipped' else grouped.xfail_reason
        assert reason == shared


@scenario(
    t'A skipped {pg["Case"].l} shows its reason in the {pg["Parameter table"].l}',
    tags=['parametrization', 'spec/language-neutral-schema'],
)
def test_skipped_case_shows_its_reason_in_the_parameter_table() -> None:
    with given(
        t'a passed {pg["Case"].l} and one skipped for the reason "needs a grinder"'
    ):
        cases = _cases(('passed', None), ('skipped', 'needs a grinder'))
    with when(t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}'):
        [grouped] = group_parametrized(*cases)
    with then(
        t'the skipped {pg["Case"].l} holds the reason, and the grouped '
        t'{pg["Scenario"].l} holds none of its own'
    ):
        assert grouped.parameters is not None
        assert [case.reason for case in grouped.parameters.cases] == [
            None,
            'needs a grinder',
        ]
        assert grouped.reason is None
    with then(
        t"the Markdown report's row of the skipped {pg['Case'].l} reads "
        t'"skipped: needs a grinder"'
    ):
        md = render_md(ReportData(metadata=meta(), scenarios=[grouped]))
        [row] = [line for line in md.splitlines() if line.startswith('| 2 |')]
        assert row.endswith('skipped: needs a grinder |')


def test_a_passed_group_does_not_inherit_a_skipped_anchors_reason() -> None:
    nid1, nid2 = NodeId('t::x[1]'), NodeId('t::x[2]')
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='x'),
            suite=['m'],
            status='skipped',
            reason='needs a database',
        ),
        captured(id=nid2, narration=Narration(text='x'), suite=['m'], status='passed'),
    ]
    param_info: ParamInfo = {
        nid1: ParamSpec(names=['n'], values=[1]),
        nid2: ParamSpec(names=['n'], values=[2]),
    }
    [grouped] = group_parametrized(scenarios, param_info)
    assert grouped.status == 'passed'
    assert grouped.skip_reason is None


def test_an_xfailed_group_does_not_inherit_a_skipped_anchors_reason() -> None:
    nid1, nid2 = NodeId('t::x[1]'), NodeId('t::x[2]')
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='x'),
            suite=['m'],
            status='skipped',
            reason='needs a database',
        ),
        captured(
            id=nid2,
            narration=Narration(text='x'),
            suite=['m'],
            status='xfailed',
            reason='planned',
        ),
    ]
    param_info: ParamInfo = {
        nid1: ParamSpec(names=['n'], values=[1]),
        nid2: ParamSpec(names=['n'], values=[2]),
    }
    [grouped] = group_parametrized(scenarios, param_info)
    assert grouped.status == 'xfailed'
    assert grouped.skip_reason is None
    assert grouped.xfail_reason == 'planned'


def test_the_shared_reason_ignores_passed_cases() -> None:
    [grouped] = group_parametrized(
        *_cases(('passed', None), ('xfailed', 'planned'), ('xfailed', 'planned'))
    )
    assert grouped.xfail_reason == 'planned'


def test_group_parametrized_mixed_pass_skip_groups_as_passed() -> None:
    nid1, nid2 = NodeId('t::x[1]'), NodeId('t::x[2]')
    scenarios = [
        captured(id=nid1, narration=Narration(text='x'), suite=['m'], status='passed'),
        captured(id=nid2, narration=Narration(text='x'), suite=['m'], status='skipped'),
    ]
    param_info = {
        nid1: ParamSpec(names=['n'], values=[1]),
        nid2: ParamSpec(names=['n'], values=[2]),
    }
    grouped = group_parametrized(scenarios, param_info)
    assert grouped[0].status == 'passed'


@scenario(
    t'A {pg["Parametrized scenario"].l} keeps its place among the '
    t'{pg["Scenario"].l.s} around it',
    tags=['parametrization'],
    stories=adopt_pytest_given,
)
def test_group_parametrized_keeps_source_order() -> None:
    with given(t'a plain {pg["Scenario"].l} between two parametrized ones'):
        first, mid, last = NodeId('t.py::a[1]'), NodeId('t.py::b'), NodeId('t.py::c[1]')
        scenarios = [
            captured(
                id=node_id,
                narration=Narration(text=node_id),
                suite=['m'],
                source=SourceLocation(relpath='t.py', line=line),
            )
            for node_id, line in [(first, 1), (mid, 5), (last, 9)]
        ]
        param_info = {
            first: ParamSpec(names=['n'], values=[1]),
            last: ParamSpec(names=['n'], values=[1]),
        }
    with when(
        t'the {pg["Group"]("grouping")} pass runs and the {pg["Report"].l} '
        t'orders its result',
        pins=adopt_pytest_given['group'],
    ):
        grouped = group_parametrized(scenarios, param_info)
        ordered = in_report_order(grouped, {first: 0, mid: 1, last: 2})
    with then(t'the {pg["Report"].l} lists them in the order the file declares'):
        assert [scenario_identity(s) for s in ordered] == ['t.py::a', mid, 't.py::c']


@scenario(
    t'Same-named {pg["Parametrized scenario"].l.s} on '
    t'different test functions stay apart',
    tags=['parametrization'],
)
def test_group_parametrized_distinct_functions_same_name_do_not_group() -> None:
    """Grouping keys on the test function (the node ID without its
    parametrize tail), not on the rendered label."""
    with given(t'two test functions whose {pg["Case"].l.s} share one name'):
        nid1, nid2 = NodeId('t::x[1]'), NodeId('t::y[1]')
        scenarios = [
            captured(id=nid1, narration=Narration(text='same label'), suite=['m']),
            captured(id=nid2, narration=Narration(text='same label'), suite=['m']),
        ]
        param_info = {
            nid1: ParamSpec(names=['n'], values=[1]),
            nid2: ParamSpec(names=['k'], values=[1]),
        }
    with when(t'the {pg["Group"]("grouping")} pass runs'):
        grouped = group_parametrized(scenarios, param_info)
    with then(
        t'each function keeps its own {pg["Scenario"].l} and {pg["Parameter table"].l}'
    ):
        assert {s.id for s in grouped} == {'t::x', 't::y'}
        assert {
            tuple(c.name for c in s.parameters.columns) for s in grouped if s.parameters
        } == {
            ('n',),
            ('k',),
        }


@scenario(
    t'A grouped {pg["Scenario"].l} names its test, and each {pg["Case"].l} its '
    t'{pg["Case ID"].l} and {pg["Node ID"].l}',
    tags=['parametrization', 'spec/language-neutral-schema'],
)
def test_a_grouped_scenarios_id_has_no_case() -> None:
    with given(
        t'two {pg["Case"]("cases")} of t::x, touching-edges and apart, which '
        t'{pg["Group"].l} into one {pg["Scenario"].l}'
    ):
        nid1, nid2 = NodeId('t::x[touching-edges]'), NodeId('t::x[apart]')
        scenarios = [
            captured(id=nid, narration=Narration(text='x'), suite=['m'])
            for nid in (nid1, nid2)
        ]
        param_info = {
            nid1: ParamSpec(names=['n'], values=[1]),
            nid2: ParamSpec(names=['n'], values=[2]),
        }
    with when('they are grouped'):
        [grouped] = group_parametrized(scenarios, param_info)
    with then(
        t'the grouped {pg["Scenario"].l} is named t::x, without either '
        t'{pg["Case ID"].l}, and names no case of its own'
    ):
        assert grouped.id == 't::x'
        assert grouped.case_identity is None
    with then(
        t'each {pg["Case"].l} keeps its {pg["Case ID"].l} and its {pg["Node ID"].l}'
    ):
        assert grouped.parameters is not None
        assert [(case.id, case.node_id) for case in grouped.parameters.cases] == [
            ('touching-edges', nid1),
            ('apart', nid2),
        ]


def test_each_case_keeps_whether_its_id_is_custom() -> None:
    scenarios, param_info = _cases(('passed', None), ('passed', None))
    second = case_key(scenarios[1])
    param_info[second] = param_info[second]._replace(custom_id=True)
    [grouped] = group_parametrized(scenarios, param_info)
    assert grouped.parameters is not None
    assert [case.custom_id for case in grouped.parameters.cases] == [False, True]


def test_param_cell_unwraps_a_term_instance_to_its_display() -> None:
    glossary = Glossary()
    guest = glossary.actor('Guest')
    nid1, nid2 = NodeId('t::x[alice]'), NodeId('t::x[bob]')
    scenarios = [
        captured(id=nid1, narration=Narration(text='x'), suite=['m'], status='passed'),
        captured(id=nid2, narration=Narration(text='x'), suite=['m'], status='passed'),
    ]
    param_info = {
        nid1: ParamSpec(names=['guest'], values=[guest('Alice')]),
        nid2: ParamSpec(names=['guest'], values=[guest('Bob')]),
    }
    grouped = group_parametrized(scenarios, param_info)
    assert [case.values[0] for case in grouped[0].parameters.cases] == ['Alice', 'Bob']


def test_a_non_scalar_parametrize_value_still_reaches_the_cell_as_a_string() -> None:
    """Coercion moved to the cell; the shape it produces is unchanged."""
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    nid = NodeId('t::x[a]')
    scenarios = [
        captured(id=nid, narration=Narration(text='x'), suite=['m'], status='passed')
    ]
    param_info = {nid: ParamSpec(names=['when'], values=[moment])}
    grouped = group_parametrized(scenarios, param_info)
    assert grouped[0].parameters.cases[0].values == [str(moment)]


def test_an_enum_parametrize_value_reaches_the_cell_as_its_narrated_text() -> None:
    """A `str` or `int` mixin enum is no plain JSON value: reading the report
    back would turn `Color.RED` into its `.value`, unlike the narration."""

    class Color(str, Enum):  # noqa: UP042 — a StrEnum's str() is its value already
        RED = 'red'

    class Size(IntEnum):
        LARGE = 3

    values = [Color.RED, Size.LARGE]
    ids = [NodeId(f't::x[{index}]') for index in range(len(values))]
    scenarios = [
        captured(id=nid, narration=Narration(text='x'), suite=['m'], status='passed')
        for nid in ids
    ]
    param_info = {
        nid: ParamSpec(names=['x'], values=[value])
        for nid, value in zip(ids, values, strict=True)
    }
    grouped = group_parametrized(scenarios, param_info)
    assert [case.values[0] for case in grouped[0].parameters.cases] == [
        f'{Color.RED}',
        f'{Size.LARGE}',
    ]


def test_param_cells_are_printed_strings() -> None:
    """A reader in any language shows a cell as written; only a Boolean stays
    a JSON value, so it can be worded by a phrase."""

    class Size(Enum):
        LARGE = 3

    class Meters(float):
        pass

    values: list[object] = [1, 1.5, None, 'x', Size.LARGE, Meters(0.5), True]
    ids = [NodeId(f't::x[{index}]') for index in range(len(values))]
    scenarios = [
        captured(id=nid, narration=Narration(text='x'), suite=['m'], status='passed')
        for nid in ids
    ]
    param_info = {
        nid: ParamSpec(names=['x'], values=[value])
        for nid, value in zip(ids, values, strict=True)
    }
    grouped = group_parametrized(scenarios, param_info)
    assert [case.values[0] for case in grouped[0].parameters.cases] == [
        '1',
        '1.5',
        'None',
        'x',
        str(Size.LARGE),
        '0.5',
        True,
    ]


def test_a_non_finite_float_reaches_the_cell_as_a_string() -> None:
    """JSON has no spelling for infinity or NaN; `json.dumps` would write
    `Infinity` / `NaN`, which strict parsers reject."""
    values = [math.inf, -math.inf, math.nan, 1.5]
    ids = [NodeId(f't::x[{index}]') for index in range(len(values))]
    scenarios = [
        captured(id=nid, narration=Narration(text='x'), suite=['m'], status='passed')
        for nid in ids
    ]
    param_info = {
        nid: ParamSpec(names=['x'], values=[value])
        for nid, value in zip(ids, values, strict=True)
    }
    grouped = group_parametrized(scenarios, param_info)
    assert [case.values[0] for case in grouped[0].parameters.cases] == [
        'inf',
        '-inf',
        'nan',
        '1.5',
    ]


def test_templatize_keeps_a_scenario_title_term_ref_verbatim() -> None:
    """Whether or not the ref's expression names a parametrize argument.

    A scenario title is evaluated once at decoration time, so nothing in it can
    vary per case — and a term ref in a *step* no longer varies either, so a
    parametrize name matching its expression means nothing here.
    """
    narration = Narration(
        text='Alice arrives',
        parts=(
            CapturedTermRef(
                term_id=TermId('guest'), display='Alice', expression='guest'
            ),
            NarrationLiteral(value=' arrives'),
        ),
    )
    for param_names in (['guest'], ['euros']):
        out = templatize.templatize_scenario_title(narration, _promotion(param_names))
        ref = next(p for p in out.parts if isinstance(p, NarrationTermRef))
        assert ref == narration.parts[0]


@scenario(
    t'The grouped tree comes from the first passed {pg["Case"].l}',
    tags=['parametrization'],
)
def test_baseline_is_the_first_passed_case_not_the_first_case() -> None:
    with given(t'a skipped first {pg["Case"].l} and a second one that ran'):
        nid1, nid2 = NodeId('t.py::test_brew[200]'), NodeId('t.py::test_brew[350]')
        ran = Step(phase='when', narration=Narration(text='I brew'))
        scenarios = [
            captured(
                id=nid1, narration=Narration(text='brew'), suite=['m'], status='skipped'
            ),
            captured(
                id=nid2,
                narration=Narration(text='brew'),
                suite=['m'],
                status='passed',
                steps=[ran],
            ),
        ]
        param_info = {
            nid1: ParamSpec(names=['cup_size'], values=[200]),
            nid2: ParamSpec(names=['cup_size'], values=[350]),
        }
    with when(t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}'):
        grouped = group_parametrized(scenarios, param_info)
    with then(t'the tree is the one the passed {pg["Case"].l} recorded'):
        assert [s.narration.text for s in grouped[0].steps] == ['I brew']


def test_grouped_scenario_keeps_the_first_cases_identity_fields() -> None:
    """Baseline selection scopes to the step tree — deep links and ordering
    must not shift with which case happened to pass."""
    nid1, nid2 = NodeId('t.py::test_brew[200]'), NodeId('t.py::test_brew[350]')
    src1 = SourceLocation(relpath='t.py', line=10)
    src2 = SourceLocation(relpath='t.py', line=99)
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='brew'),
            suite=['m'],
            status='skipped',
            source=src1,
            tags=['a'],
        ),
        captured(
            id=nid2,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            source=src2,
            tags=['b'],
        ),
    ]
    param_info = {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
    }
    grouped = group_parametrized(scenarios, param_info)
    assert (grouped[0].id, grouped[0].source, grouped[0].tags) == (
        't.py::test_brew',
        src1,
        ['a'],
    )


def test_no_case_passed_falls_back_to_the_first_case() -> None:
    """With no case to promote from, the baseline is the first case — and the
    others must still narrate its tree, or the group is refused."""
    nid1, nid2 = NodeId('t.py::test_brew[200]'), NodeId('t.py::test_brew[350]')
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='brew'),
            suite=['m'],
            status='failed',
            steps=[Step(phase='when', narration=Narration(text='first'))],
        ),
        captured(
            id=nid2,
            narration=Narration(text='brew'),
            suite=['m'],
            status='failed',
            steps=[Step(phase='when', narration=Narration(text='first'))],
        ),
    ]
    param_info = {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
    }
    grouped = group_parametrized(scenarios, param_info)
    assert [s.narration.text for s in grouped[0].steps] == ['first']


def test_with_no_passed_case_the_baseline_is_one_that_recorded_a_tree() -> None:
    """A skipped case records no steps at all, so taking it as the baseline
    just because it came first renders the whole scenario step-less — hiding
    the failing case's steps and its error, which is the one thing a reader
    opens a failed scenario for."""
    nid1, nid2 = NodeId('t.py::test_brew[200]'), NodeId('t.py::test_brew[350]')
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='brew'),
            suite=['m'],
            status='skipped',
            steps=[],
        ),
        captured(
            id=nid2,
            narration=Narration(text='brew'),
            suite=['m'],
            status='failed',
            steps=[Step(phase='when', narration=Narration(text='it brews'))],
        ),
    ]
    param_info = {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
    }
    grouped = group_parametrized(scenarios, param_info)[0]
    assert [s.narration.text for s in grouped.steps] == ['it brews']


def _comparable(cases: list[Scenario]) -> list[Scenario]:
    return build_group(
        cases, {case_key(case): ParamSpec(names=[], values=[]) for case in cases}
    ).comparable


def test_comparable_is_every_passed_case() -> None:
    """Rule 6 refuses a group whose passed cases differ in shape, so by the
    time cells are filled every passed case is comparable by construction."""
    base = captured(
        id=NodeId('t.py::t[1]'),
        narration=Narration(text='x'),
        suite=['m'],
        status='passed',
        steps=[Step(phase='given', narration=Narration(text='a'))],
    )
    other = dataclasses.replace(base, id=NodeId('t.py::t[2]'))
    assert _comparable([base, other]) == [base, other]


def test_comparable_excludes_a_non_passed_case() -> None:
    """A failed case with the exact same step structure as the baseline must
    still drop out — status is now the only thing that disqualifies a case."""
    base = captured(
        id=NodeId('t.py::t[1]'),
        narration=Narration(text='x'),
        suite=['m'],
        status='passed',
        steps=[Step(phase='given', narration=Narration(text='a'))],
    )
    other = captured(
        id=NodeId('t.py::t[2]'),
        narration=Narration(text='x'),
        suite=['m'],
        status='failed',
        steps=[Step(phase='given', narration=Narration(text='a'))],
    )
    assert _comparable([base, other]) == [base]


def _two_case_group(
    steps1: list[Step], steps2: list[Step]
) -> tuple[list[Scenario], ParamInfo]:
    nid1, nid2 = NodeId('t.py::test_brew[200]'), NodeId('t.py::test_brew[350]')
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=steps1,
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
        captured(
            id=nid2,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=steps2,
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
    ]
    return scenarios, {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
    }


def _three_case_group(
    steps1: list[Step], steps2: list[Step], steps3: list[Step]
) -> tuple[list[Scenario], ParamInfo]:
    """`_two_case_group` with a middle case, for the several tests that must
    distinguish "checks every case" from "checks only an end one"."""
    nid1, nid2, nid3 = (
        NodeId('t.py::test_brew[a]'),
        NodeId('t.py::test_brew[b]'),
        NodeId('t.py::test_brew[c]'),
    )
    scenarios = [
        captured(
            id=nid,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=case_steps,
            source=SourceLocation(relpath='tests/t.py', line=12),
        )
        for nid, case_steps in ((nid1, steps1), (nid2, steps2), (nid3, steps3))
    ]
    return scenarios, {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
        nid3: ParamSpec(names=['cup_size'], values=[500]),
    }


@scenario(
    t'A plain-str {pg["Narration"].l} that varies across {pg["Case"].l.s} is refused',
    tags=['parametrization', 'validation'],
)
def test_a_varying_str_narration_raises_rule_one() -> None:
    with given(t'two {pg["Case"].l.s} whose text differs but records no parts'):
        scenarios, info = _two_case_group(
            [Step(phase='when', narration=Narration(text='the machine brews 200 ml'))],
            [Step(phase='when', narration=Narration(text='the machine brews 350 ml'))],
        )
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then('the error names the test, the missing parts and the t-string fix'):
        message = str(excinfo.value)
        assert (
            "step narration in 't.py::test_brew' varies across parametrize cases"
            in message
        )
        assert 'records no parts' in message
        assert 'Use a t-string' in message
        assert message.endswith('(t.py:12)')
    with then(
        t'it names the {pg["Case"].l} whose values were baked in, and the '
        t'per-case opt-out'
    ):
        assert 'case [200]' in message
        assert 'group_parametrized=False' in message


def test_a_varying_str_narration_names_the_violating_steps_own_phase() -> None:
    """The fix hint must name the keyword for the step that actually violated
    rule 1, not a hardcoded 'when' — a violating `given` step must be told to
    write `given(t"…")`, not `when(...)`."""
    scenarios, info = _two_case_group(
        [Step(phase='given', narration=Narration(text='a 200 ml cup'))],
        [Step(phase='given', narration=Narration(text='a 350 ml cup'))],
    )
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(scenarios, info)
    message = str(excinfo.value)
    assert 'given(t"…")' in message
    assert 'when(' not in message


def test_a_constant_str_narration_does_not_raise() -> None:
    scenarios, info = _two_case_group(
        [Step(phase='when', narration=Narration(text='the machine brews'))],
        [Step(phase='when', narration=Narration(text='the machine brews'))],
    )
    assert group_parametrized(scenarios, info)[0].steps[0].narration.text == (
        'the machine brews'
    )


def test_rule_one_checks_every_comparable_case_not_just_an_end_one() -> None:
    """Rule 1 sweeps `comparable`, and a two-case fixture cannot tell "checks
    every case" from "checks the last one". Here only the *middle* case renders
    differently: sweeping an end case alone finds nothing and the group ships
    the baseline's text as if it spoke for all three."""
    scenarios, info = _three_case_group(
        [Step(phase='when', narration=Narration(text='the machine brews 200 ml'))],
        [Step(phase='when', narration=Narration(text='the machine brews 350 ml'))],
        [Step(phase='when', narration=Narration(text='the machine brews 200 ml'))],
    )
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(scenarios, info)
    assert 'records no parts' in str(excinfo.value)


def test_rule_one_reads_the_walked_step_in_a_nested_position() -> None:
    """Rule 1 looks each case's step up by path, which must be the path being
    walked and not a fixed top-level one. The parent here is constant *and*
    reads exactly like the child's baseline text, so reading `(0,)` for the
    child compares it against that constant parent, finds them equal, and lets
    the varying child text ship as the baseline's."""

    def steps(child_text: str) -> list[Step]:
        return [
            Step(
                phase='given',
                narration=Narration(text='the machine brews 200 ml'),
                children=[Step(phase='when', narration=Narration(text=child_text))],
            ),
        ]

    scenarios, info = _two_case_group(
        steps('the machine brews 200 ml'), steps('the machine brews 350 ml')
    )
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(scenarios, info)
    assert 'records no parts' in str(excinfo.value)


def _value_step(
    rendered: str,
    expression: str = 'price',
    format_spec: str = '',
    conversion: str | None = None,
) -> Step:
    return Step(
        phase='then',
        narration=Narration(
            text=f'the drink costs {rendered} euros',
            parts=(
                NarrationLiteral(value='the drink costs '),
                CapturedValue(
                    rendered=rendered,
                    expression=expression,
                    format_spec=format_spec,
                    conversion=conversion,
                ),
                NarrationLiteral(value=' euros'),
            ),
        ),
    )


@scenario(
    t'A narrated value that varies becomes a derived {pg["Parameter table"].l} column',
    tags=['parametrization'],
)
def test_a_varying_bare_name_interpolation_becomes_a_derived_column() -> None:
    with given(t'two {pg["Case"].l.s} narrating a value that differs'):
        scenarios, info = _two_case_group(
            [_value_step('2.0', format_spec='.2f', conversion='r')],
            [_value_step('3.5', format_spec='.2f', conversion='r')],
        )
    with when(t'{pg["Templatize"]("templatizing")} walks the {pg["Case"].l.s}'):
        grouped = group_parametrized(scenarios, info)[0]
    with then('the value becomes a derived column beside the parametrize one'):
        assert [(c.id, c.name, c.kind) for c in grouped.parameters.columns] == [
            ('cup_size', 'cup_size', 'param'),
            ('derived:0', 'price', 'derived'),
        ]
        assert [case.values for case in grouped.parameters.cases] == [
            ['200', '2.0'],
            ['350', '3.5'],
        ]
    with then(t'the {pg["Step"].l} keeps a placeholder pointing at that column'):
        part = grouped.steps[0].narration.parts[1]
        assert isinstance(part, NarrationPlaceholder)
        assert (part.name, part.column_id) == ('price', 'derived:0')
    with then('the placeholder keeps the format spec and conversion it narrated'):
        # They pass through the derived-placeholder site unchanged — rule 3
        # re-applies them to the raw value.
        assert (part.format_spec, part.conversion) == ('.2f', 'r')


def test_a_grouped_steps_text_is_rebuilt_from_its_parts() -> None:
    scenarios, info = _two_case_group([_value_step('2.0')], [_value_step('3.5')])
    grouped = group_parametrized(scenarios, info)[0]
    step = grouped.steps[0]
    assert step.narration.text == 'the drink costs {price} euros'
    assert step.narration.text == ''.join(
        p.value if isinstance(p, NarrationLiteral) else '{' + p.name + '}'
        for p in step.narration.parts
    )


def test_a_plain_str_steps_text_survives_grouping_when_another_step_promotes() -> None:
    """`_templatize_step_narration`'s `if not narration.parts: return narration`
    guard: a step with `parts == []` (plain str narration) must return its
    narration unchanged, even inside a scenario where a *different* step
    promotes a value. Without the guard, the rebuild's list comprehension
    would iterate zero parts and reduce the str step's text to ''."""

    def steps(price: str) -> list[Step]:
        return [
            Step(phase='given', narration=Narration(text='a fresh cup')),
            _value_step(price),
        ]

    scenarios, info = _two_case_group(steps('2.0'), steps('3.5'))
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.steps[0].narration.text == 'a fresh cup'
    assert grouped.steps[0].narration.parts == ()


def test_a_param_placeholders_step_text_is_rebuilt_too() -> None:
    # rendered values must be a faithful `!r:>6` rendering of cup_size (200,
    # 350) so rule 3 doesn't flag this fixture as a rebinding.
    step = Step(
        phase='when',
        narration=Narration(
            text='I insert $   200',
            parts=(
                NarrationLiteral(value='I insert $'),
                CapturedValue(
                    rendered='   200',
                    expression='cup_size',
                    format_spec='>6',
                    conversion='r',
                ),
            ),
        ),
    )
    other = dataclasses.replace(
        step,
        narration=Narration(
            text='I insert $   350',
            parts=(
                NarrationLiteral(value='I insert $'),
                CapturedValue(
                    rendered='   350',
                    expression='cup_size',
                    format_spec='>6',
                    conversion='r',
                ),
            ),
        ),
    )
    scenarios, info = _two_case_group([step], [other])
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.steps[0].narration.text == 'I insert ${cup_size}'
    placeholder = grouped.steps[0].narration.parts[1]
    assert isinstance(placeholder, NarrationPlaceholder)
    # format_spec/conversion pass through the param-name placeholder site
    # unchanged — rule 3 re-applies them to the raw value.
    assert (placeholder.format_spec, placeholder.conversion) == ('>6', 'r')


@scenario(
    t'A narrated value that is the same in every {pg["Case"].l} stays inline as a '
    t'{pg["Value highlight"].l}',
    tags=['parametrization'],
)
def test_a_constant_interpolation_stays_inline_and_makes_no_column() -> None:
    with given(t'two {pg["Case"].l.s} narrating the same value'):
        scenarios, info = _two_case_group([_value_step('2.0')], [_value_step('2.0')])
    with when(t'{pg["Templatize"]("templatizing")} walks the {pg["Case"].l.s}'):
        grouped = group_parametrized(scenarios, info)[0]
    with then(t'the {pg["Parameter table"].l} gains no column for it'):
        assert [c.kind for c in grouped.parameters.columns] == ['param']
    with then(
        t'the {pg["Step"].l} keeps the value inline, as a {pg["Value highlight"].l}'
    ):
        assert isinstance(grouped.steps[0].narration.parts[1], NarrationValue)
        assert grouped.steps[0].narration.text == 'the drink costs 2.0 euros'


@scenario(
    t'A varying interpolation that is not a bare name is refused',
    tags=['diagnostics', 'parametrization', 'validation'],
)
def test_a_varying_compound_interpolation_raises_rule_two() -> None:
    with given(t'two {pg["Case"].l.s} narrating a computed expression'):
        scenarios, info = _two_case_group(
            [_value_step('2.0', expression='cup_size * 0.01')],
            [_value_step('3.5', expression='cup_size * 0.01')],
        )
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then('the error quotes the expression and shows the bind-a-local fix'):
        message = str(excinfo.value)
        assert (
            "'cup_size * 0.01' in 't.py::test_brew' varies across parametrize cases"
            in message
        )
        assert 'value = cup_size * 0.01' in message
        assert message.endswith('(t.py:12)')


def test_rule_two_names_the_violating_steps_own_phase() -> None:
    """Mirrors the rule-1 phase test: rule 2's fix hint must name the keyword
    for the step that actually violated it, not a hardcoded 'when'."""
    scenarios, info = _two_case_group(
        [
            Step(
                phase='given',
                narration=Narration(
                    text='a 2.0 euro cup',
                    parts=(
                        NarrationLiteral(value='a '),
                        CapturedValue(rendered='2.0', expression='cup_size * 0.01'),
                        NarrationLiteral(value=' euro cup'),
                    ),
                ),
            )
        ],
        [
            Step(
                phase='given',
                narration=Narration(
                    text='a 3.5 euro cup',
                    parts=(
                        NarrationLiteral(value='a '),
                        CapturedValue(rendered='3.5', expression='cup_size * 0.01'),
                        NarrationLiteral(value=' euro cup'),
                    ),
                ),
            )
        ],
    )
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(scenarios, info)
    message = str(excinfo.value)
    assert 'given(t"… {value} …").' in message
    assert 'when(' not in message
    assert 'expected outcome' not in message


@scenario(
    t'A varying expression in a then is refused with the fix of an expected-outcome '
    t'column',
    tags=['diagnostics', 'parametrization', 'validation'],
)
def test_rule_two_in_a_then_offers_an_expected_outcome_column() -> None:
    with given(
        t'two {pg["Case"].l.s} whose then narrates an outcome derived from an input'
    ):
        scenarios, info = _two_case_group(
            [_value_step('[1, 2]', expression='[1, 2] if enabled else []')],
            [_value_step('[]', expression='[1, 2] if enabled else []')],
        )
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then('the error first suggests parametrizing the expected outcome'):
        assert (
            'parametrize an expected outcome as its own column; otherwise bind it '
            'to a local' in str(excinfo.value)
        )


def test_a_constant_compound_interpolation_stays_inline() -> None:
    scenarios, info = _two_case_group(
        [_value_step('2.0', expression='m.balance')],
        [_value_step('2.0', expression='m.balance')],
    )
    assert [
        c.kind for c in group_parametrized(scenarios, info)[0].parameters.columns
    ] == ['param']


def test_two_same_named_derived_columns_get_distinct_ids() -> None:
    """Two steps interpolating the same expression with different values would
    cross-wire if the expression were the key."""

    def steps(a: str, b: str) -> list[Step]:
        return [_value_step(a), _value_step(b)]

    scenarios, info = _two_case_group(steps('2.0', '9.0'), steps('3.5', '9.9'))
    grouped = group_parametrized(scenarios, info)[0]
    assert [c.id for c in grouped.parameters.columns] == [
        'cup_size',
        'derived:0',
        'derived:1',
    ]
    # Same expression, so the second column's *name* is disambiguated for the
    # rendered table the way its id already is for the JSON.
    assert [c.name for c in grouped.parameters.columns] == [
        'cup_size',
        'price',
        'price #2',
    ]
    ids: list[str] = []
    for s in grouped.steps:
        part = s.narration.parts[1]
        assert isinstance(part, NarrationPlaceholder)
        ids.append(part.column_id)
    assert ids == ['derived:0', 'derived:1']


def test_derived_column_ids_are_assigned_pre_order_across_nesting() -> None:
    """`_templatize_steps` builds a step's own narration and its children's
    narrations in one `dataclasses.replace` call; swapping the `narration=`
    and `children=` keyword arguments would reorder evaluation (Python
    evaluates keyword arguments left to right) and hand the child's promotion
    `derived:0` instead of the parent's. A promotion at both the parent and a
    nested child pins pre-order id assignment."""

    def steps(parent_price: str, child_discount: str) -> list[Step]:
        return [
            Step(
                phase='then',
                narration=Narration(
                    text=f'the drink costs {parent_price} euros',
                    parts=(
                        NarrationLiteral(value='the drink costs '),
                        CapturedValue(rendered=parent_price, expression='price'),
                        NarrationLiteral(value=' euros'),
                    ),
                ),
                children=[
                    Step(
                        phase='then',
                        narration=Narration(
                            text=f'a {child_discount} discount applies',
                            parts=(
                                NarrationLiteral(value='a '),
                                CapturedValue(
                                    rendered=child_discount, expression='discount'
                                ),
                                NarrationLiteral(value=' discount applies'),
                            ),
                        ),
                    ),
                ],
            ),
        ]

    scenarios, info = _two_case_group(steps('2.0', '5%'), steps('3.5', '10%'))
    grouped = group_parametrized(scenarios, info)[0]
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('derived:0', 'price'),
        ('derived:1', 'discount'),
    ]
    parent_part = grouped.steps[0].narration.parts[1]
    child_part = grouped.steps[0].children[0].narration.parts[1]
    assert isinstance(parent_part, NarrationPlaceholder)
    assert isinstance(child_part, NarrationPlaceholder)
    assert (parent_part.column_id, child_part.column_id) == ('derived:0', 'derived:1')


def test_a_nested_steps_varying_value_reads_the_walked_step() -> None:
    """The derived comparison looks each case's step up by path too. The parent
    here interpolates a *constant* value at the same part index as the child's
    varying one, so reading `(0,)` instead of `(0, 0)` compares the child
    against the parent's constant: no column, and the child's differing value
    ships as the baseline's."""

    def steps(child_rendered: str) -> list[Step]:
        parent = _value_step('9.0', expression='fee')
        child = _value_step(child_rendered, expression='price')
        return [dataclasses.replace(parent, children=[child])]

    scenarios, info = _two_case_group(steps('2.0'), steps('3.5'))
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('derived:0', 'price'),
    ]
    assert [c.values[1] for c in grouped.parameters.cases] == ['2.0', '3.5']
    # The parent's own interpolation is constant, so it stays inline.
    assert grouped.steps[0].narration.text == 'the drink costs 9.0 euros'
    assert grouped.steps[0].children[0].narration.text == (
        'the drink costs {price} euros'
    )


def test_a_skipped_case_gets_blank_derived_cells() -> None:
    nid1, nid2, nid3 = (
        NodeId('t.py::test_brew[200]'),
        NodeId('t.py::test_brew[350]'),
        NodeId('t.py::test_brew[500]'),
    )
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_value_step('2.0')],
        ),
        captured(
            id=nid2,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_value_step('3.5')],
        ),
        captured(
            id=nid3, narration=Narration(text='brew'), suite=['m'], status='skipped'
        ),
    ]
    info = {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
        nid3: ParamSpec(names=['cup_size'], values=[500]),
    }
    assert [
        c.values for c in group_parametrized(scenarios, info)[0].parameters.cases
    ] == [
        ['200', '2.0'],
        ['350', '3.5'],
        ['500', None],
    ]


def test_a_step_placeholder_naming_an_unknown_column_raises() -> None:
    """Defense in depth for the step-level walk, mirroring
    test_templatize_scenario_title_rejects_unknown_placeholder for the scenario-title
    walk: a Template placeholder in a step's own narration that doesn't match
    any parametrize column must still raise, not silently pass through."""
    step = Step(
        phase='given',
        narration=Narration(
            text='',
            parts=(captured_placeholder(name='cup_zize', column_id='cup_zize'),),
        ),
    )
    other = Step(
        phase='given',
        narration=Narration(
            text='',
            parts=(captured_placeholder(name='cup_zize', column_id='cup_zize'),),
        ),
    )
    scenarios, info = _two_case_group([step], [other])
    with pytest.raises(PytestGivenError, match='cup_zize'):
        group_parametrized(scenarios, info)


def test_a_same_length_case_with_a_different_part_kind_refuses_the_merge() -> None:
    """Rule 6 compares part *kinds*, not part counts: a case whose parts list
    is as long as the baseline's but carries a literal where the baseline
    carries an interpolation is differently shaped all the same."""
    other_step = Step(
        phase='then',
        narration=Narration(
            text='the drink costs 2.0 euros',
            parts=(
                NarrationLiteral(value='the drink costs '),
                NarrationLiteral(value='2.0'),
                NarrationLiteral(value=' euros'),
            ),
        ),
    )
    scenarios, info = _two_case_group([_value_step('2.0')], [other_step])
    with pytest.raises(PytestGivenError, match='differently shaped'):
        group_parametrized(scenarios, info)


def test_a_grouped_steps_text_rebuild_covers_every_part_kind() -> None:
    """A step mixing all four part kinds, where only one interpolation
    promotes: the rebuilt text must still carry the constant NarrationValue's
    rendered text and both NarrationTermRefs' displays verbatim. One term ref's
    expression matches `cup_size` (the group's own param name) and the other's
    matches nothing; both pass through untouched, since rule 4 holds a term ref
    constant either way."""

    def step(price: str) -> Step:
        return Step(
            phase='then',
            narration=Narration(
                text=f'cost {price} for Alice at 1.2 with Bob tax',
                parts=(
                    NarrationLiteral(value='cost '),
                    CapturedValue(rendered=price, expression='price'),
                    NarrationLiteral(value=' for '),
                    CapturedTermRef(
                        term_id=TermId('guest'), display='Alice', expression='cup_size'
                    ),
                    NarrationLiteral(value=' at '),
                    CapturedValue(rendered='1.2', expression='tax_rate'),
                    NarrationLiteral(value=' with '),
                    CapturedTermRef(
                        term_id=TermId('host'), display='Bob', expression='unrelated'
                    ),
                    NarrationLiteral(value=' tax'),
                ),
            ),
        )

    scenarios, info = _two_case_group([step('2.0')], [step('3.5')])
    grouped = group_parametrized(scenarios, info)[0]
    step_out = grouped.steps[0]
    assert step_out.narration.text == 'cost {price} for Alice at 1.2 with Bob tax'
    assert step_out.narration.parts[3] == step('2.0').narration.parts[3]
    assert step_out.narration.parts[7] == step('2.0').narration.parts[7]


def test_templatize_scenario_title_converts_a_matching_value_to_a_placeholder() -> None:
    """The scenario-title counterpart to the step-level NarrationValue
    promotion: a bare-name interpolation matching a parametrize column becomes
    a placeholder; one that doesn't match stays an inline value."""
    narration = Narration(
        text='Brew 200 ml for $12.5',
        parts=(
            NarrationLiteral(value='Brew '),
            CapturedValue(rendered='200', expression='cup_size'),
            NarrationLiteral(value=' ml for $'),
            CapturedValue(rendered='12.5', expression='price'),
        ),
    )
    out = templatize.templatize_scenario_title(narration, _promotion(['cup_size']))
    placeholder = out.parts[1]
    assert isinstance(placeholder, NarrationPlaceholder)
    assert (placeholder.name, placeholder.column_id) == ('cup_size', 'cup_size')
    assert isinstance(out.parts[3], NarrationValue)


def _param_value_step(
    rendered: str, *, spec: str = '', conv: str | None = None
) -> Step:
    return Step(
        phase='when',
        narration=Narration(
            text=f'the machine brews {rendered} ml',
            parts=(
                NarrationLiteral(value='the machine brews '),
                CapturedValue(
                    rendered=rendered,
                    expression='cup_size',
                    format_spec=spec,
                    conversion=conv,
                ),
                NarrationLiteral(value=' ml'),
            ),
        ),
    )


def _titled_group(
    title: Narration, steps1: list[Step], steps2: list[Step]
) -> tuple[list[Scenario], ParamInfo]:
    """`_two_case_group` with a `Template`-style scenario title carrying parts."""
    scenarios, info = _two_case_group(steps1, steps2)
    for case in scenarios:
        case.narration = title
    return scenarios, info


def _price_title(spec: str) -> Narration:
    parts: list[NarrationPart] = [
        NarrationLiteral(value='charge '),
        captured_placeholder(name='cup_size', column_id='cup_size', format_spec=spec),
        NarrationLiteral(value=' ml'),
    ]
    return Narration(text=narration_text(parts), parts=parts)


@scenario(
    t'A {pg["Parameter table"].l} cell reads the way the '
    t'{pg["Scenario title"].l} formats it',
    tags=['parametrization'],
)
def test_a_scenario_title_format_spec_reaches_its_cell() -> None:
    with given('a Template scenario title formatting its parameter'):
        scenarios, info = _titled_group(_price_title('.2f'), [], [])
    with when(t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}'):
        grouped = group_parametrized(scenarios, info)
    with then('the cells carry the formatting the title declared'):
        table = grouped[0].parameters
        assert table is not None
        assert [c.values for c in table.cases] == [['200.00'], ['350.00']]


@scenario(
    t'A {pg["Scenario title"].l} formatting a parameter unlike a '
    t'{pg["Step"].l} gets its own column',
    tags=['parametrization'],
)
def test_a_scenario_title_disagreeing_with_a_step_gets_its_own_column() -> None:
    with given('a title formatting the parameter and a step reading it plainly'):
        scenarios, info = _titled_group(
            _price_title('.2f'), [_param_value_step('200')], [_param_value_step('350')]
        )
    with when(t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}'):
        grouped = group_parametrized(scenarios, info)
    with then('the title points at a column holding what it renders'):
        table = grouped[0].parameters
        assert table is not None
        assert [(c.id, c.name) for c in table.columns] == [
            ('derived:0', 'cup_size #2'),
            ('cup_size', 'cup_size'),
        ]
        assert [c.values for c in table.cases] == [
            ['200.00', '200'],
            ['350.00', '350'],
        ]
    with then('the title renders the disambiguated token, text and parts agreeing'):
        slot = grouped[0].narration.parts[1]
        assert isinstance(slot, NarrationPlaceholder)
        assert (slot.name, slot.column_id) == ('cup_size #2', 'derived:0')
        assert grouped[0].narration.text == 'charge {cup_size #2} ml'


def _placeholder_step(spec: str) -> Step:
    """A step whose narration is a `Template` slot — what an
    `Annotated[..., given(Template(...))]` label grafts in."""
    parts: list[NarrationPart] = [
        NarrationLiteral(value='a cup of '),
        captured_placeholder(name='cup_size', column_id='cup_size', format_spec=spec),
        NarrationLiteral(value=' ml'),
    ]
    return Step(
        phase='given', narration=Narration(text=narration_text(parts), parts=parts)
    )


@scenario(
    t'A {pg["Step"].l} formatting a parameter unlike the '
    t'{pg["Scenario title"].l} gets its own column',
    tags=['parametrization'],
)
def test_a_step_slot_disagreeing_with_the_title_gets_its_own_column() -> None:
    """The mirror of the scenario-title case: a `Template` slot in a *step* is a
    hover-substitution slot too, so a cell it cannot serve has to become a
    column of its own rather than leave the slot reading a value no case
    narrated.
    """
    with given('a step formatting the parameter and a title reading it plainly'):
        scenarios, info = _titled_group(
            _price_title(''),
            [_placeholder_step('.2f')],
            [_placeholder_step('.2f')],
        )
    with when(t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}'):
        grouped = group_parametrized(scenarios, info)
    with then('the step points at a column holding what it renders'):
        table = grouped[0].parameters
        assert table is not None
        assert [(c.id, c.name) for c in table.columns] == [
            ('cup_size', 'cup_size'),
            ('derived:0', 'cup_size #2'),
        ]
        assert [c.values for c in table.cases] == [
            ['200', '200.00'],
            ['350', '350.00'],
        ]
    with then('the step renders the disambiguated token, text and parts agreeing'):
        slot = grouped[0].steps[0].narration.parts[1]
        assert isinstance(slot, NarrationPlaceholder)
        assert (slot.name, slot.column_id) == ('cup_size #2', 'derived:0')
        assert grouped[0].steps[0].narration.text == 'a cup of {cup_size #2} ml'


def test_a_step_slot_agreeing_with_its_cell_keeps_pointing_at_it() -> None:
    """The ordinary case: the column already carries the one formatting every
    slot agreed on, so no second column is made."""
    scenarios, info = _titled_group(
        _price_title('.2f'), [_placeholder_step('.2f')], [_placeholder_step('.2f')]
    )
    grouped = group_parametrized(scenarios, info)[0]
    table = grouped.parameters
    assert table is not None
    assert [c.kind for c in table.columns] == ['param']
    assert [c.values for c in table.cases] == [['200.00'], ['350.00']]
    slot = grouped.steps[0].narration.parts[1]
    assert isinstance(slot, NarrationPlaceholder)
    assert slot.column_id == 'cup_size'


class _SpecRefusing:
    """A value that renders bare but rejects any format spec — `datetime`'s
    behavior for a nonsense spec, in miniature."""

    def __format__(self, spec: str) -> str:
        if spec:
            raise ValueError(f'unsupported format string: {spec}')
        return 'cup'

    def __str__(self) -> str:
        return 'cup'


def test_a_title_slot_a_value_cannot_render_keeps_the_shared_column() -> None:
    """A value whose own `__format__` refuses the spec never rendered that way
    in the title either, so there is no better column to point the slot at."""
    scenarios, info = _titled_group(_price_title('.2f'), [], [])
    for spec in info.values():
        spec.values[0] = _SpecRefusing()
    grouped = group_parametrized(scenarios, info)
    table = grouped[0].parameters
    assert table is not None
    assert [c.id for c in table.columns] == ['cup_size']
    assert [c.values for c in table.cases] == [['cup'], ['cup']]
    slot = grouped[0].narration.parts[1]
    assert isinstance(slot, NarrationPlaceholder)
    assert slot.column_id == 'cup_size'


@scenario(
    t'A {pg["Step"].l} whose narrated value differs from its parameter column '
    t'is refused',
    tags=['parametrization', 'validation'],
)
def test_a_rebound_parametrize_name_raises_rule_three() -> None:
    with given(t'two {pg["Case"].l.s} narrating a value their column lacks'):
        scenarios, info = _two_case_group(
            [_param_value_step('400')], [_param_value_step('700')]
        )
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then('the error names the column and what the case actually narrated'):
        message = str(excinfo.value)
        assert "'cup_size' in 't.py::test_brew' matches a parametrize column" in message
        assert "case [200] narrates '400'" in message
        assert message.endswith('(t.py:12)')


def test_rule_three_offers_both_remedies_it_cannot_tell_apart() -> None:
    """A mismatch proves the cell and the step disagree, not *why*: a rebound
    local and a value mutated in place before narration both land here. The
    message must not assert one cause and send the reader looking for a local
    that does not exist."""
    scenarios, info = _two_case_group(
        [_param_value_step('400')], [_param_value_step('700')]
    )
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(scenarios, info)
    message = str(excinfo.value)
    assert 'rename the local' in message
    assert 'mutates the value in place' in message


def test_rule_three_fires_on_a_single_case_parametrize() -> None:
    """A per-case check, so one case is enough — no comparison rule can do this."""
    nid = NodeId('t.py::test_brew[200]')
    scenarios = [
        captured(
            id=nid,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_param_value_step('400')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
    ]
    with pytest.raises(PytestGivenError, match='matches a parametrize column'):
        group_parametrized(
            scenarios, {nid: ParamSpec(names=['cup_size'], values=[200])}
        )


def test_a_faithful_interpolation_does_not_raise_rule_three() -> None:
    scenarios, info = _two_case_group(
        [_param_value_step('200')], [_param_value_step('350')]
    )
    assert group_parametrized(scenarios, info)[0].parameters is not None


def test_rule_three_reformats_the_raw_value_for_a_conversion_and_spec() -> None:
    """`t"{cup_size!r:>8}"` is faithful — comparing against the coerced cell
    would accuse it of rebinding."""
    scenarios, info = _two_case_group(
        [_param_value_step(format(repr(200), '>8'), spec='>8', conv='r')],
        [_param_value_step(format(repr(350), '>8'), spec='>8', conv='r')],
    )
    assert group_parametrized(scenarios, info)[0].parameters is not None


def test_rule_three_applies_the_conversion_before_comparing() -> None:
    """The int fixture above can't tell whether `!r` is actually applied —
    `repr(200) == str(200)`, so skipping the conversion entirely would still
    match. A `str` parameter is the smallest fixture where `repr` and `str`
    diverge: `repr('guest') == "'guest'"` but `str('guest') == 'guest'`."""
    nid1, nid2 = NodeId('t.py::test_greet[guest]'), NodeId('t.py::test_greet[host]')

    def step(value: str) -> Step:
        rendered = format(repr(value), '>8')
        return Step(
            phase='when',
            narration=Narration(
                text=f'the guest is {rendered}',
                parts=(
                    NarrationLiteral(value='the guest is '),
                    CapturedValue(
                        rendered=rendered,
                        expression='name',
                        format_spec='>8',
                        conversion='r',
                    ),
                ),
            ),
        )

    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='greet'),
            suite=['m'],
            status='passed',
            steps=[step('guest')],
        ),
        captured(
            id=nid2,
            narration=Narration(text='greet'),
            suite=['m'],
            status='passed',
            steps=[step('host')],
        ),
    ]
    info = {
        nid1: ParamSpec(names=['name'], values=['guest']),
        nid2: ParamSpec(names=['name'], values=['host']),
    }
    assert group_parametrized(scenarios, info)[0].parameters is not None


def test_rule_three_reformats_a_non_scalar_parameter() -> None:
    """`t"{when:%Y}"` on a datetime: formatting the *string* cell would raise
    ValueError, and `!r` would compare the string's repr."""
    when1, when2 = datetime(2026, 1, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)
    nid1, nid2 = NodeId('t.py::test_at[a]'), NodeId('t.py::test_at[b]')

    def step(value: datetime) -> Step:
        rendered = format(value, '%Y')
        return Step(
            phase='when',
            narration=Narration(
                text=f'it happens in {rendered}',
                parts=(
                    NarrationLiteral(value='it happens in '),
                    CapturedValue(
                        rendered=rendered, expression='when', format_spec='%Y'
                    ),
                ),
            ),
        )

    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='at'),
            suite=['m'],
            status='passed',
            steps=[step(when1)],
        ),
        captured(
            id=nid2,
            narration=Narration(text='at'),
            suite=['m'],
            status='passed',
            steps=[step(when2)],
        ),
    ]
    info = {
        nid1: ParamSpec(names=['when'], values=[when1]),
        nid2: ParamSpec(names=['when'], values=[when2]),
    }
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [c.kind for c in grouped.parameters.columns] == ['param']


def test_rule_three_treats_an_unformattable_raw_value_as_a_rebinding() -> None:
    """`cup_size` rebound to a datetime, then `t"{cup_size:%H:%M}"`: re-applying
    that spec to the raw int raises, which is itself evidence of a rebinding."""
    nid = NodeId('t.py::test_brew[200]')
    scenarios = [
        captured(
            id=nid,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_param_value_step('08:30', spec='%H:%M')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
    ]
    with pytest.raises(PytestGivenError, match='matches a parametrize column'):
        group_parametrized(
            scenarios, {nid: ParamSpec(names=['cup_size'], values=[200])}
        )


class _Unformattable:
    """A raw value whose type defines no `__format__` of its own — `format(x,
    spec)` falls back to `object.__format__`, which raises TypeError for any
    non-empty spec. `__str__` is defined so the value also has a stable
    display when it reaches a parameter cell via `_param_value`, rather than
    the default `<object object at 0x...>`."""

    def __str__(self) -> str:
        return 'unformattable'


def test_rule_three_treats_an_unformattable_type_as_a_rebinding() -> None:
    """Distinct arm from the ValueError case above: `cup_size` rebound to a
    plain object with no `__format__`, then narrated with a non-empty spec.
    `object.__format__` raises TypeError, not ValueError — reachable through
    exactly the rebinding rule 3 exists to catch."""
    nid = NodeId('t.py::test_brew[200]')
    scenarios = [
        captured(
            id=nid,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_param_value_step('right', spec='>6')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
    ]
    with pytest.raises(PytestGivenError, match='matches a parametrize column'):
        group_parametrized(
            scenarios, {nid: ParamSpec(names=['cup_size'], values=[_Unformattable()])}
        )


class _Exploding:
    """A raw value whose own `__format__` raises something rule 3 cannot read
    as evidence — the shape a stateful parametrize object takes once the test
    body has emptied it."""

    def __format__(self, spec: str) -> str:
        raise IndexError('list index out of range')


def test_a_raw_value_whose_format_explodes_is_skipped_not_raised() -> None:
    """A `ValueError`/`TypeError` from re-formatting is evidence of a
    rebinding; anything else is a broken value, and rule 3 cannot tell. It has
    to skip: raising would abort every sink in the session over an object the
    author may not even narrate deliberately, and letting the exception through
    escapes `pytest_sessionfinish` as a bare traceback."""
    nid = NodeId('t.py::test_brew[200]')
    scenarios = [
        captured(
            id=nid,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_param_value_step('200')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
    ]
    grouped = group_parametrized(
        scenarios, {nid: ParamSpec(names=['cup_size'], values=[_Exploding()])}
    )[0]
    assert grouped.parameters is not None


def test_rule_three_skips_a_failed_case() -> None:
    """A failed case's tree may be truncated mid-step; grouping trusts nothing
    else from it either."""
    nid1, nid2 = NodeId('t.py::test_brew[200]'), NodeId('t.py::test_brew[350]')
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_param_value_step('200')],
        ),
        captured(
            id=nid2,
            narration=Narration(text='brew'),
            suite=['m'],
            status='failed',
            steps=[_param_value_step('999')],
        ),
    ]
    info = {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
    }
    assert group_parametrized(scenarios, info)[0].parameters is not None


def test_rule_three_checks_every_passed_case_not_just_the_first() -> None:
    """Case 1's t-string is faithful; only case 2 rebinds `cup_size`. Every
    other raise-test in this file violates on the anchor (case 1), so none of
    them pins that rule 3 keeps checking past it. This also pins that the
    message names the case that actually violated, not the anchor: it must
    read case 2's tail `[350]`, not case 1's `[200]`."""
    nid1, nid2 = NodeId('t.py::test_brew[200]'), NodeId('t.py::test_brew[350]')
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_param_value_step('200')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
        captured(
            id=nid2,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_param_value_step('999')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
    ]
    info = {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
    }
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(scenarios, info)
    message = str(excinfo.value)
    assert "case [350] narrates '999'" in message
    assert 'case [200]' not in message


def test_a_single_case_group_cannot_raise_a_comparison_rule() -> None:
    nid = NodeId('t.py::test_brew[200]')
    scenarios = [
        captured(
            id=nid,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[Step(phase='when', narration=Narration(text='brews 200 ml'))],
        ),
    ]
    info = {nid: ParamSpec(names=['cup_size'], values=[200])}
    assert group_parametrized(scenarios, info)[0].steps[0].narration.text == (
        'brews 200 ml'
    )


def _term_ref_step(
    term_id: str, display: str, expression: str = "pg['Customer'](name)"
) -> Step:
    return Step(
        phase='given',
        narration=Narration(
            text=f'{display} places an order',
            parts=(
                CapturedTermRef(
                    term_id=TermId(term_id), display=display, expression=expression
                ),
                NarrationLiteral(value=' places an order'),
            ),
        ),
    )


@scenario(
    t'A {pg["Term ref"].l} whose display differs between {pg["Case"].l.s} is refused',
    tags=['parametrization', 'validation'],
)
def test_a_varying_term_ref_display_raises_rule_four() -> None:
    with given(t'two {pg["Case"].l.s} whose {pg["Term ref"].l} reads differently'):
        scenarios, info = _two_case_group(
            [_term_ref_step('customer', 'Alice')], [_term_ref_step('customer', 'Bob')]
        )
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then(t'the error names the {pg["Term ref"].l} and the split-it-out fix'):
        message = str(excinfo.value)
        assert (
            "glossary term ref {pg['Customer'](name)} in 't.py::test_brew' varies"
            in message
        )
        assert 'Split the term ref from the value' in message
        assert message.endswith('(t.py:12)')


def test_a_varying_term_ref_term_id_raises_rule_four() -> None:
    scenarios, info = _two_case_group(
        [_term_ref_step('customer', 'Alice')], [_term_ref_step('guest', 'Alice')]
    )
    with pytest.raises(PytestGivenError, match='glossary term ref'):
        group_parametrized(scenarios, info)


def test_rule_four_names_the_violating_steps_own_phase() -> None:
    """The hint must name the author's keyword, not the spec example's."""
    scenarios, info = _two_case_group(
        [dataclasses.replace(_term_ref_step('customer', 'Alice'), phase='then')],
        [dataclasses.replace(_term_ref_step('customer', 'Bob'), phase='then')],
    )
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(scenarios, info)
    message = str(excinfo.value)
    assert 'then(t"{pg[\'Term\']} {value} …")' in message


def test_an_identical_term_ref_stays_inline() -> None:
    scenarios, info = _two_case_group(
        [_term_ref_step('customer', 'Alice')], [_term_ref_step('customer', 'Alice')]
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert isinstance(grouped.steps[0].narration.parts[0], NarrationTermRef)
    assert grouped.parameters is not None
    assert [c.kind for c in grouped.parameters.columns] == ['param']


@scenario(
    t'A {pg["Term ref"].l} whose display varies is refused even when a '
    t'parametrize value binds it',
    tags=['parametrization', 'validation'],
)
def test_a_param_bound_term_ref_that_varies_raises_rule_four() -> None:
    """Rule 4 admits no exemption for a term ref a parametrize column binds.

    Letting its display vary bought a `param_column` on the pill and a per-case
    pass over the grouped tree in `compute_coverage`; `group_parametrized=False`
    gives each case its own term ref and covers the same ground with neither.
    """
    with given(
        t'two {pg["Case"].l.s} whose {pg["Term ref"].l} is the parameter itself'
    ):
        scenarios, info = _two_case_group(
            [_term_ref_step('guest', 'Alice', expression='cup_size')],
            [_term_ref_step('guest', 'Bob', expression='cup_size')],
        )
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then(t'the error points at the per-case {pg["Scenario"].l} opt-out'):
        message = str(excinfo.value)
        assert 'must name the same term and read the same in every case' in message
        assert 'group_parametrized=False' in message


def test_a_differently_shaped_term_ref_refuses_the_merge_before_rule_four() -> None:
    """A case carrying no parts where the baseline carries a term ref is caught
    as a shape difference — rule 4 speaks only for a term ref that is still a
    term ref in
    every case."""
    scenarios, info = _two_case_group(
        [_term_ref_step('customer', 'Alice')],
        [Step(phase='given', narration=Narration(text='Bob places an order'))],
    )
    with pytest.raises(PytestGivenError, match='differently shaped'):
        group_parametrized(scenarios, info)


def test_a_same_length_term_ref_with_a_different_part_kind_refuses_the_merge() -> None:
    other_step = Step(
        phase='given',
        narration=Narration(
            text='Bob places an order',
            parts=(
                NarrationLiteral(value='Bob'),
                NarrationLiteral(value=' places an order'),
            ),
        ),
    )
    scenarios, info = _two_case_group(
        [_term_ref_step('customer', 'Alice')], [other_step]
    )
    with pytest.raises(PytestGivenError, match='differently shaped'):
        group_parametrized(scenarios, info)


def test_rule_four_checks_every_comparable_case_not_just_an_end_one() -> None:
    """Every other rule-4 fixture in this file is a two-case group with the
    varying case last, so nothing distinguishes "checks all cases" from
    "checks only the first" or "checks only the last". Case 1 and case 3
    share an identical term ref; only case 2's varies, so a raise can only
    come from actually checking the middle case."""
    nid1, nid2, nid3 = (
        NodeId('t.py::test_brew[a]'),
        NodeId('t.py::test_brew[b]'),
        NodeId('t.py::test_brew[c]'),
    )
    scenarios = [
        captured(
            id=nid1,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_term_ref_step('customer', 'Alice')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
        captured(
            id=nid2,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_term_ref_step('customer', 'Carol')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
        captured(
            id=nid3,
            narration=Narration(text='brew'),
            suite=['m'],
            status='passed',
            steps=[_term_ref_step('customer', 'Alice')],
            source=SourceLocation(relpath='tests/t.py', line=12),
        ),
    ]
    info = {
        nid1: ParamSpec(names=['cup_size'], values=[200]),
        nid2: ParamSpec(names=['cup_size'], values=[350]),
        nid3: ParamSpec(names=['cup_size'], values=[500]),
    }
    with pytest.raises(PytestGivenError, match='glossary term ref'):
        group_parametrized(scenarios, info)


def test_a_varying_term_ref_in_a_nested_step_raises_rule_four() -> None:
    """`_term_at`'s comparison must read the case's step at the path it is
    actually walking, not always the first top-level step. The parent step's
    own term ref is identical across cases and, deliberately, shares the nested
    baseline term ref's identity too: a comparison that always read the parent
    (rather than the nested child it is meant to check) would find that
    coincidental match on every case and swallow the nested violation
    entirely, rather than raising for it."""

    def steps(child_display: str) -> list[Step]:
        return [
            Step(
                phase='given',
                narration=Narration(
                    text='an order for Coffee',
                    parts=(
                        CapturedTermRef(
                            term_id=TermId('item'),
                            display='Coffee',
                            expression="pg['Item'](item)",
                        ),
                        NarrationLiteral(value=' order'),
                    ),
                ),
                children=[
                    Step(
                        phase='given',
                        narration=Narration(
                            text=f'contains {child_display}',
                            parts=(
                                CapturedTermRef(
                                    term_id=TermId('item'),
                                    display=child_display,
                                    expression="pg['Item'](item)",
                                ),
                            ),
                        ),
                    )
                ],
            )
        ]

    scenarios, info = _two_case_group(steps('Coffee'), steps('Tea'))
    with pytest.raises(PytestGivenError, match='glossary term ref'):
        group_parametrized(scenarios, info)


def _att_step(*attachments: Attachment) -> Step:
    return Step(
        phase='given',
        narration=Narration(text='the machine is stocked'),
        attachments=list(attachments),
    )


@scenario(
    t'A {pg["Parameter table"].l} orders its columns the way the '
    t'{pg["Narration"].l} first shows them',
    tags=['parametrization'],
)
def test_a_parameter_table_orders_its_columns_by_first_narration() -> None:
    with given(
        t'two {pg["Case"].l.s} whose given attaches a varying log and whose '
        t'later step narrates the parameter'
    ):
        scenarios, info = _two_case_group(
            [
                _att_step(Attachment(label='brew log', content='log-for-vanilla')),
                _param_value_step('200'),
            ],
            [
                _att_step(Attachment(label='brew log', content='log-for-mocha')),
                _param_value_step('350'),
            ],
        )
    with when(t'{pg["Templatize"]("templatizing")} walks the {pg["Case"].l.s}'):
        grouped = group_parametrized(scenarios, info)[0]
    with then(t"the given's {pg['Attachment'].l} column comes first"):
        assert grouped.parameters is not None
        assert [column.id for column in grouped.parameters.columns] == [
            'attachment:0',
            'cup_size',
        ]
    with then(t'each {pg["Case"].l} row follows the same order'):
        assert [case.values[1] for case in grouped.parameters.cases] == ['200', '350']


@scenario(
    t'An {pg["Attachment"].l} whose payload varies becomes an '
    t'{pg["Attachment"].l} column',
    tags=['parametrization'],
)
def test_a_varying_attachment_becomes_a_column_and_leaves_a_content_less_badge() -> (
    None
):
    with given(t'two {pg["Case"].l.s} attaching a label with differing payloads'):
        scenarios, info = _two_case_group(
            [_att_step(Attachment(label='brew log', content='log-for-vanilla'))],
            [_att_step(Attachment(label='brew log', content='log-for-mocha'))],
        )
    with when(t'{pg["Templatize"]("templatizing")} walks the {pg["Case"].l.s}'):
        grouped = group_parametrized(scenarios, info)[0]
    with then(t'the payload moves into an {pg["Attachment"].l} column'):
        assert grouped.parameters is not None
        assert [(c.id, c.name, c.kind) for c in grouped.parameters.columns] == [
            ('cup_size', 'cup_size', 'param'),
            ('attachment:0', 'brew log', 'attachment'),
        ]
        assert [c.values[1] for c in grouped.parameters.cases] == [
            Attachment(label='brew log', content='log-for-vanilla'),
            Attachment(label='brew log', content='log-for-mocha'),
        ]
    with then(t'the {pg["Step"].l} keeps a content-less badge pointing at it'):
        badge = grouped.steps[0].attachments[0]
        assert badge == AttachmentRef(
            label='brew log', content_type='text', column_id='attachment:0'
        )
        assert not hasattr(badge, 'content')


def test_a_byte_identical_attachment_stays_inline_and_makes_no_column() -> None:
    scenarios, info = _two_case_group(
        [_att_step(Attachment(label='brew log', content='same'))],
        [_att_step(Attachment(label='brew log', content='same'))],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.steps[0].attachments == [
        Attachment(label='brew log', content='same')
    ]
    assert grouped.parameters is not None
    assert [c.kind for c in grouped.parameters.columns] == ['param']


def test_a_varying_content_type_promotes_too() -> None:
    scenarios, info = _two_case_group(
        [_att_step(Attachment(label='state', content='{}', content_type='json'))],
        [_att_step(Attachment(label='state', content='{}', content_type='text'))],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [c.kind for c in grouped.parameters.columns] == ['param', 'attachment']


@scenario(
    t'A {pg["Step"].l} whose set of {pg["Attachment"].l} labels '
    t'differs between {pg["Case"].l.s} is refused',
    tags=['parametrization', 'validation'],
)
def test_a_label_present_in_one_case_only_raises_rule_five() -> None:
    with given(t'an {pg["Attachment"].l} label only one {pg["Case"].l} attaches'):
        scenarios, info = _two_case_group(
            [_att_step(Attachment(label='vanilla log', content='x'))],
            [_att_step()],
        )
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then('the error names the label, the case, and asks for a constant one'):
        message = str(excinfo.value)
        assert (
            "attachment label 'vanilla log' in 't.py::test_brew' is attached in"
            in message
        )
        assert 'case [' in message
        assert 'attach("<constant>", …).' in message  # pins correction 4
        assert message.endswith('(t.py:12)')


def test_rule_five_fires_when_the_extra_label_is_on_the_other_case() -> None:
    """The comparison is a symmetric difference, so it must catch a label the
    baseline lacks, not only one the baseline has."""
    scenarios, info = _two_case_group(
        [_att_step()],
        [_att_step(Attachment(label='mocha log', content='x'))],
    )
    with pytest.raises(PytestGivenError, match='attachment label'):
        group_parametrized(scenarios, info)


def test_rule_five_checks_every_comparable_case_not_just_an_end_one() -> None:
    """Both other rule-5 fixtures are two-case groups, where "checks all
    cases" and "checks only the last one" are indistinguishable. Cases 1 and 3
    share a label set and only case 2 carries the extra label, so a raise can
    only come from actually checking the middle case. Without it the run
    silently emits a column with a blank cell for the offending case."""
    scenarios, info = _three_case_group(
        [_att_step()],
        [_att_step(Attachment(label='log', content='x'))],
        [_att_step()],
    )
    with pytest.raises(PytestGivenError, match='attachment label'):
        group_parametrized(scenarios, info)


def test_reordered_attach_calls_pair_by_label_rather_than_raising() -> None:
    a, b = Attachment(label='a', content='A'), Attachment(label='b', content='B')
    scenarios, info = _two_case_group([_att_step(a, b)], [_att_step(b, a)])
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.steps[0].attachments == [a, b]
    assert grouped.parameters is not None
    assert [c.kind for c in grouped.parameters.columns] == ['param']


def test_the_same_label_attached_fewer_times_blanks_the_short_case() -> None:
    scenarios, info = _two_case_group(
        [
            _att_step(
                Attachment(label='log', content='1'),
                Attachment(label='log', content='2'),
            )
        ],
        [_att_step(Attachment(label='log', content='1'))],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [c.id for c in grouped.parameters.columns] == ['cup_size', 'attachment:0']
    assert [c.values[1] for c in grouped.parameters.cases] == [
        Attachment(label='log', content='2'),
        None,
    ]
    assert grouped.steps[0].attachments == [
        Attachment(label='log', content='1'),
        AttachmentRef(label='log', content_type='text', column_id='attachment:0'),
    ]


def test_the_same_label_attached_more_times_by_a_non_baseline_case_adds_a_column() -> (
    None
):
    """I4/F1: a non-baseline case attaching a label *more* times than the
    baseline must not silently drop the extra payloads. Rule 5 only checks
    the label *set*, so this doesn't raise; occurrence 0 differs (baseline
    'X' vs the other case's 'Y'), which is what makes a real badge — pinning
    that the *extra* occurrence adds a column but no second badge."""
    scenarios, info = _two_case_group(
        [_att_step(Attachment(label='log', content='X'))],
        [
            _att_step(
                Attachment(label='log', content='Y'),
                Attachment(label='log', content='EXTRA-PAYLOAD'),
            )
        ],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [c.id for c in grouped.parameters.columns] == [
        'cup_size',
        'attachment:0',
        'attachment:1',
    ]
    assert [c.values[1:] for c in grouped.parameters.cases] == [
        [Attachment(label='log', content='X'), None],
        [
            Attachment(label='log', content='Y'),
            Attachment(label='log', content='EXTRA-PAYLOAD'),
        ],
    ]
    assert grouped.steps[0].attachments == [
        AttachmentRef(label='log', content_type='text', column_id='attachment:0'),
    ]


def test_an_extra_occurrence_on_a_middle_case_is_carried_into_the_table() -> None:
    """`_promote_extra_occurrences` sweeps `ctx.comparable` twice — once for
    `max_count`, once to fill the cells — and the only other fixture for it is
    a two-case group with the extra occurrence on the *last* case, where
    "sweeps every case" and "sweeps the last one" are indistinguishable. Here
    only the middle case attaches `log` twice: reading just the end case would
    drop the column entirely (no error, payload silently lost) or emit it with
    every cell blank."""
    scenarios, info = _three_case_group(
        [_att_step(Attachment(label='log', content='c1'))],
        [
            _att_step(
                Attachment(label='log', content='c2'),
                Attachment(label='log', content='MIDDLE-EXTRA'),
            )
        ],
        [_att_step(Attachment(label='log', content='c3'))],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('attachment:0', 'log'),
        ('attachment:1', 'log #2'),
    ]
    assert [c.values[1:] for c in grouped.parameters.cases] == [
        [Attachment(label='log', content='c1'), None],
        [
            Attachment(label='log', content='c2'),
            Attachment(label='log', content='MIDDLE-EXTRA'),
        ],
        [Attachment(label='log', content='c3'), None],
    ]


def test_the_extra_occurrence_trigger_fires_once_per_label() -> None:
    """The baseline attaches `log` twice and the other case three times — the
    only shape that separates "the extras trigger fires at the label's last
    baseline occurrence" from "it fires on every occurrence". Firing on every
    occurrence emits the third payload into two different columns and
    re-points the second badge at the wrong one."""
    scenarios, info = _two_case_group(
        [
            _att_step(
                Attachment(label='log', content='b1'),
                Attachment(label='log', content='b2'),
            )
        ],
        [
            _att_step(
                Attachment(label='log', content='o1'),
                Attachment(label='log', content='o2'),
                Attachment(label='log', content='o3'),
            )
        ],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('attachment:0', 'log'),
        ('attachment:1', 'log #2'),
        ('attachment:2', 'log #3'),
    ]
    assert [c.values[1:] for c in grouped.parameters.cases] == [
        [
            Attachment(label='log', content='b1'),
            Attachment(label='log', content='b2'),
            None,
        ],
        [
            Attachment(label='log', content='o1'),
            Attachment(label='log', content='o2'),
            Attachment(label='log', content='o3'),
        ],
    ]
    assert grouped.steps[0].attachments == [
        AttachmentRef(label='log', content_type='text', column_id='attachment:0'),
        AttachmentRef(label='log #2', content_type='text', column_id='attachment:1'),
    ]


def test_an_extra_occurrence_beside_an_identical_one_makes_an_orphan_column() -> None:
    """Deliberate shape, pinned so it is not mistaken for a regression: when
    occurrence 0 is byte-identical across cases it stays inline and gets no
    badge, yet the extra occurrence still emits a column — a parameter-table column
    nothing in the grouped tree points at.

    Promoting occurrence 0 just to manufacture a badge was considered and
    rejected: the tree is not lying (every case does attach `log` with content
    `SAME`) and a synthesized badge would have to claim an attach order no case
    ever had. What is missing is only a pointer.
    """
    scenarios, info = _two_case_group(
        [_att_step(Attachment(label='log', content='SAME'))],
        [
            _att_step(
                Attachment(label='log', content='SAME'),
                Attachment(label='log', content='EXTRA'),
            )
        ],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('attachment:0', 'log'),
    ]
    assert [c.values[1] for c in grouped.parameters.cases] == [
        None,
        Attachment(label='log', content='EXTRA'),
    ]
    # No badge anywhere: the inline attachment stands, so `attachment:0` is an
    # orphan column.
    assert grouped.steps[0].attachments == [Attachment(label='log', content='SAME')]


def test_an_extra_column_lands_after_its_own_labels_baseline_occurrences() -> None:
    """Interleaved labels: baseline `a b a`, the other case `a b a b a`. A
    label's extra columns go immediately after *that label's* last baseline
    occurrence, so `b`'s extra column sits between `a`'s two baseline columns
    rather than after them. That is what keeps badge order in the tree matching
    column order in the table — the only correlation a Markdown reader has,
    since a badge carries no column id."""
    scenarios, info = _two_case_group(
        [
            _att_step(
                Attachment(label='a', content='a1'),
                Attachment(label='b', content='b1'),
                Attachment(label='a', content='a2'),
            )
        ],
        [
            _att_step(
                Attachment(label='a', content='a1*'),
                Attachment(label='b', content='b1'),
                Attachment(label='a', content='a2*'),
                Attachment(label='b', content='b2*'),
                Attachment(label='a', content='a3*'),
            )
        ],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('attachment:0', 'a'),
        ('attachment:1', 'b'),
        ('attachment:2', 'a #2'),
        ('attachment:3', 'a #3'),
    ]
    assert [c.values[1:] for c in grouped.parameters.cases] == [
        [
            Attachment(label='a', content='a1'),
            None,
            Attachment(label='a', content='a2'),
            None,
        ],
        [
            Attachment(label='a', content='a1*'),
            Attachment(label='b', content='b2*'),
            Attachment(label='a', content='a2*'),
            Attachment(label='a', content='a3*'),
        ],
    ]
    assert grouped.steps[0].attachments == [
        AttachmentRef(label='a', content_type='text', column_id='attachment:0'),
        Attachment(label='b', content='b1'),
        AttachmentRef(label='a #2', content_type='text', column_id='attachment:2'),
    ]


def test_attachment_column_ids_are_assigned_pre_order_across_nesting() -> None:
    """`_templatize_steps` builds a step's own attachments and its children's
    in one `replace` call; swapping the `attachments=` and
    `children=` keyword arguments would reorder evaluation (Python evaluates
    keyword arguments left to right) and hand the child's promotion
    `attachment:0` instead of the parent's. A promotion at both the parent and
    a nested child pins pre-order id assignment."""

    def steps(parent_content: str, child_content: str) -> list[Step]:
        return [
            Step(
                phase='given',
                narration=Narration(text='the machine is stocked'),
                attachments=[Attachment(label='parent log', content=parent_content)],
                children=[
                    Step(
                        phase='given',
                        narration=Narration(text='the tank is filled'),
                        attachments=[
                            Attachment(label='child log', content=child_content)
                        ],
                    ),
                ],
            ),
        ]

    scenarios, info = _two_case_group(steps('p1', 'c1'), steps('p2', 'c2'))
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('attachment:0', 'parent log'),
        ('attachment:1', 'child log'),
    ]
    parent_badge = grouped.steps[0].attachments[0]
    child_badge = grouped.steps[0].children[0].attachments[0]
    assert isinstance(parent_badge, AttachmentRef)
    assert isinstance(child_badge, AttachmentRef)
    assert (parent_badge.column_id, child_badge.column_id) == (
        'attachment:0',
        'attachment:1',
    )
    # The child's promotion must read each case's step *at the nested path*.
    # Reading a fixed `(0,)` still emits the column — the parent's payload
    # carries no `child log`, which reads as "differs" — but every cell comes
    # out blank, leaving a badge that points at an empty column.
    assert [c.values[2] for c in grouped.parameters.cases] == [
        Attachment(label='child log', content='c1'),
        Attachment(label='child log', content='c2'),
    ]


def test_a_nested_steps_extra_occurrence_reads_the_walked_step() -> None:
    """`_promote_extra_occurrences` looks each case's step up by path twice —
    once to count the label, once to read the occurrence — and both must use
    the path being walked, not a fixed top-level one. The parent here attaches
    `plog` and never `clog`, so reading `(0,)` instead of the child's `(0, 0)`
    counts zero occurrences (the column vanishes, payload silently lost) or
    finds no attachment to put in the cell (the column comes out blank)."""

    def steps(*child_contents: str) -> list[Step]:
        return [
            Step(
                phase='given',
                narration=Narration(text='the machine is stocked'),
                attachments=[Attachment(label='plog', content='p')],
                children=[
                    Step(
                        phase='given',
                        narration=Narration(text='the tank is filled'),
                        attachments=[
                            Attachment(label='clog', content=content)
                            for content in child_contents
                        ],
                    ),
                ],
            ),
        ]

    scenarios, info = _two_case_group(steps('c1'), steps('c1', 'CHILD2'))
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('attachment:0', 'clog'),
    ]
    assert [c.values[1] for c in grouped.parameters.cases] == [
        None,
        Attachment(label='clog', content='CHILD2'),
    ]
    # The parent's `plog` and the child's first `clog` are both identical
    # across cases, so neither promotes — `attachment:0` is the child's extra.
    assert grouped.steps[0].attachments == [Attachment(label='plog', content='p')]
    assert grouped.steps[0].children[0].attachments == [
        Attachment(label='clog', content='c1')
    ]


def test_two_occurrences_of_one_label_get_distinct_column_names() -> None:
    """A column id disambiguates two occurrences of a label in the JSON, but a
    reader of the rendered table sees only the name — and a Markdown badge
    carries no id at all. So the *name* has to be unique too: the first
    occurrence stays bare and later ones take a ` #N` suffix."""
    scenarios, info = _two_case_group(
        [
            _att_step(
                Attachment(label='log', content='1'),
                Attachment(label='log', content='2'),
            )
        ],
        [
            _att_step(
                Attachment(label='log', content='1*'),
                Attachment(label='log', content='2*'),
            )
        ],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('attachment:0', 'log'),
        ('attachment:1', 'log #2'),
    ]


def test_the_step_tree_points_at_the_disambiguated_column_name() -> None:
    """The tree's pointers are the reader's only way back to a column: a
    `{name}` token for a derived column, a badge label for an attachment one.
    Both have to name the column they point at, so the second occurrence of a
    name reads ` #2` in the tree exactly as it does in the table header."""
    scenarios, info = _two_case_group(
        [_value_step('2.0'), _att_step(Attachment(label='price', content='1'))],
        [_value_step('3.5'), _att_step(Attachment(label='price', content='2'))],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [c.name for c in grouped.parameters.columns] == [
        'cup_size',
        'price',
        'price #2',
    ]
    placeholder = grouped.steps[0].narration.parts[1]
    assert isinstance(placeholder, NarrationPlaceholder)
    assert placeholder.name == 'price'
    ref = grouped.steps[1].attachments[0]
    assert isinstance(ref, AttachmentRef)
    assert ref.label == 'price #2'


def test_a_second_derived_column_of_one_expression_reads_its_suffixed_name() -> None:
    """Two steps interpolating the same expression give two columns, and the
    second step's token has to say which one it means — `{price}` in both steps
    points the reader at the first column twice, and the HTML palette (keyed on
    the column name) hands the token a color belonging to the other column."""
    scenarios, info = _two_case_group(
        [_value_step('2.0'), _value_step('9.0')],
        [_value_step('3.5'), _value_step('9.9')],
    )
    grouped = group_parametrized(scenarios, info)[0]
    names: list[str] = []
    for step in grouped.steps:
        part = step.narration.parts[1]
        assert isinstance(part, NarrationPlaceholder)
        names.append(part.name)
    assert names == ['price', 'price #2']
    assert grouped.steps[1].narration.text == 'the drink costs {price #2} euros'


def test_a_generated_column_name_colliding_with_a_parametrize_name_is_suffixed() -> (
    None
):
    """Disambiguation spans *all* columns, so the name registry has to be
    seeded with the parametrize names — those columns are built inline rather
    than through `new_column`. Without the seeding this table would head two
    columns `cup_size`."""
    scenarios, info = _two_case_group(
        [_att_step(Attachment(label='cup_size', content='1'))],
        [_att_step(Attachment(label='cup_size', content='2'))],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name, c.kind) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size', 'param'),
        ('attachment:0', 'cup_size #2', 'attachment'),
    ]


def test_a_label_that_already_reads_as_a_suffixed_name_still_comes_out_distinct() -> (
    None
):
    """An attachment label is arbitrary text, so a suffix can collide with a
    *literal* label: `log`, `log #2`, `log` would hand the third column the
    name the second already has. Counting occurrences per label is not enough
    — the candidate has to be checked against the names already taken."""
    scenarios, info = _two_case_group(
        [
            _att_step(
                Attachment(label='log', content='1'),
                Attachment(label='log #2', content='2'),
                Attachment(label='log', content='3'),
            )
        ],
        [
            _att_step(
                Attachment(label='log', content='1*'),
                Attachment(label='log #2', content='2*'),
                Attachment(label='log', content='3*'),
            )
        ],
    )
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    names = [c.name for c in grouped.parameters.columns]
    assert names == ['cup_size', 'log', 'log #2', 'log #3']


def test_extra_occurrences_count_from_the_baseline_not_the_first_case() -> None:
    """The baseline is the first *passed* case, which is not the first case
    when that one was skipped. Counting a label's baseline occurrences off the
    first case instead would promote occurrences the baseline already carries a
    badge for — a second column holding the same payload."""
    scenarios, info = _three_case_group(
        [],
        [_att_step(Attachment(label='log', content='b1'))],
        [
            _att_step(
                Attachment(label='log', content='c1'),
                Attachment(label='log', content='c2'),
            )
        ],
    )
    scenarios[0].status = 'skipped'
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.parameters is not None
    assert [(c.id, c.name) for c in grouped.parameters.columns] == [
        ('cup_size', 'cup_size'),
        ('attachment:0', 'log'),
        ('attachment:1', 'log #2'),
    ]
    assert [c.values[1:] for c in grouped.parameters.cases] == [
        [None, None],
        [Attachment(label='log', content='b1'), None],
        [
            Attachment(label='log', content='c1'),
            Attachment(label='log', content='c2'),
        ],
    ]


# --- `param` cells carry the formatting their placeholders render with ---


@scenario(
    t'A {pg["Parameter table"].l} cell holds the text the {pg["Step"].l} '
    t'pointing at it narrated',
    tags=['parametrization'],
    stories=adopt_pytest_given,
)
def test_a_formatted_param_cell_holds_the_text_the_step_narrated() -> None:
    with given(t'two {pg["Case"].l.s} narrating a parameter with a format spec'):
        scenarios, info = _two_case_group(
            [_param_value_step('200.00', spec='.2f')],
            [_param_value_step('350.00', spec='.2f')],
        )
    with when(
        t'{pg["Group"]("grouping")} builds the {pg["Parameter table"].l}',
        pins=adopt_pytest_given['group'],
    ):
        [grouped] = group_parametrized(scenarios, info)
    with then('each cell carries the formatted text, under one column'):
        assert grouped.parameters is not None
        assert [c.name for c in grouped.parameters.columns] == ['cup_size']
        assert [case.values for case in grouped.parameters.cases] == [
            ['200.00'],
            ['350.00'],
        ]
    with then('the step keeps its placeholder, which that cell substitutes into'):
        assert grouped.steps[0].narration.text == 'the machine brews {cup_size} ml'


def test_a_param_conversion_reaches_the_cell_too() -> None:
    """`!r` is a formatting like any other: the cell has to carry it."""
    scenarios, info = _two_case_group(
        [_param_value_step('200', conv='r')], [_param_value_step('350', conv='r')]
    )
    [grouped] = group_parametrized(scenarios, info)
    assert grouped.parameters is not None
    assert [case.values for case in grouped.parameters.cases] == [['200'], ['350']]


def test_two_steps_formatting_one_param_differently_each_get_a_column() -> None:
    """No single cell can serve both slots, so the column keeps its plain value
    and each slot is promoted like any other varying value — the ` #2` suffix
    keeping each token pointed at the column that holds its own text."""
    scenarios, info = _two_case_group(
        [
            _param_value_step('200.00', spec='.2f'),
            _param_value_step('   200', spec='>6'),
        ],
        [
            _param_value_step('350.00', spec='.2f'),
            _param_value_step('   350', spec='>6'),
        ],
    )
    [grouped] = group_parametrized(scenarios, info)
    assert grouped.parameters is not None
    assert [(c.name, c.kind) for c in grouped.parameters.columns] == [
        ('cup_size', 'param'),
        ('cup_size #2', 'derived'),
        ('cup_size #3', 'derived'),
    ]
    assert [case.values for case in grouped.parameters.cases] == [
        ['200', '200.00', '   200'],
        ['350', '350.00', '   350'],
    ]
    assert grouped.steps[0].narration.text == 'the machine brews {cup_size #2} ml'
    assert grouped.steps[1].narration.text == 'the machine brews {cup_size #3} ml'


def test_a_param_read_plainly_in_one_step_and_formatted_in_another() -> None:
    """The trivial formatting counts as one of the two disagreeing ones: the
    plain slot keeps the column and the formatted slot takes its own."""
    scenarios, info = _two_case_group(
        [_param_value_step('200'), _param_value_step('200.00', spec='.2f')],
        [_param_value_step('350'), _param_value_step('350.00', spec='.2f')],
    )
    [grouped] = group_parametrized(scenarios, info)
    assert grouped.parameters is not None
    assert [(c.name, c.kind) for c in grouped.parameters.columns] == [
        ('cup_size', 'param'),
        ('cup_size #2', 'derived'),
    ]
    assert [case.values for case in grouped.parameters.cases] == [
        ['200', '200.00'],
        ['350', '350.00'],
    ]
    assert grouped.steps[0].narration.text == 'the machine brews {cup_size} ml'
    assert grouped.steps[1].narration.text == 'the machine brews {cup_size #2} ml'


def test_a_param_cell_falls_back_when_the_value_refuses_the_format() -> None:
    """A value whose own rendering raises could not have been narrated through
    that spec either, so there is nothing for the cell to agree with — the
    plain coercion is the honest fallback rather than an aborted session."""

    class _Awkward:
        def __format__(self, spec: str) -> str:
            if spec:
                raise ValueError('no')
            return 'awkward'

        def __str__(self) -> str:
            return 'awkward'

    value = _Awkward()
    assert columns.param_cell(value, (None, '.2f')) == 'awkward'
    assert columns.param_cell(value, None) == 'awkward'


def test_a_format_that_reads_like_the_plain_cell_adds_no_column() -> None:
    """Promotion keys on the rendered text, not on the presence of a spec:
    `{cup_size:d}` reads exactly as the plain cell does, so the slot keeps
    pointing at the column it already agrees with."""
    scenarios, info = _two_case_group(
        [_param_value_step('200'), _param_value_step('200', spec='d')],
        [_param_value_step('350'), _param_value_step('350', spec='d')],
    )
    [grouped] = group_parametrized(scenarios, info)
    assert grouped.parameters is not None
    assert [(c.name, c.kind) for c in grouped.parameters.columns] == [
        ('cup_size', 'param')
    ]
    assert [case.values for case in grouped.parameters.cases] == [['200'], ['350']]
    assert [s.narration.text for s in grouped.steps] == [
        'the machine brews {cup_size} ml',
        'the machine brews {cup_size} ml',
    ]


def _formatted_step(
    phase: str,
    literal: str,
    expression: str,
    rendered: str,
    *,
    format_spec: str = '',
    conversion: str | None = None,
) -> Step:
    """`_tstring_step` with the rendering details a `PartKey`'s `detail` holds."""
    step = _tstring_step(phase, literal, expression, rendered)
    part = dataclasses.replace(
        step.narration.parts[0], format_spec=format_spec, conversion=conversion
    )
    return dataclasses.replace(
        step, narration=narration_of((part, *step.narration.parts[1:]))
    )


def _tstring_step(phase: str, literal: str, expression: str, rendered: str) -> Step:
    """A step narrated `phase(t"{expr}<literal>")`, as the recorder records it."""
    return Step(
        phase=phase,
        narration=Narration(
            text=f'{rendered}{literal}',
            parts=(
                CapturedValue(rendered=rendered, expression=expression),
                NarrationLiteral(value=literal),
            ),
        ),
    )


@scenario(
    t'{pg["Case"].s} that narrate different {pg["Step"].l.s} are '
    t'refused rather than {pg["Group"]("grouped")}',
    tags=['parametrization', 'validation'],
)
def test_divergent_step_structure_refuses_the_merge() -> None:
    with given(t'two {pg["Case"].l.s} whose {pg["Step"].l} trees differ'):
        scenarios, info = _two_case_group(
            [Step(phase='when', narration=Narration(text='it brews'))],
            [
                Step(phase='when', narration=Narration(text='it brews')),
                Step(phase='then', narration=Narration(text='it is hot')),
            ],
        )
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then('the error names the divergence and the opt-out that answers it'):
        message = str(excinfo.value)
        assert 'different step structure' in message
        assert 'group_parametrized=False' in message


def test_a_divergent_format_spec_names_the_formatting() -> None:
    """`when(t"{price:.2f}")` against `{price:.3f}` differs only in `PartKey`'s
    `detail`, so a message branching on kind alone quoted 'price' twice."""
    scenarios, info = _two_case_group(
        [_formatted_step('when', ' charged', 'price', '1.50', format_spec='.2f')],
        [_formatted_step('when', ' charged', 'price', '1.500', format_spec='.3f')],
    )
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(scenarios, info)
    message = str(excinfo.value)
    assert "a different formatting of 'price'" in message
    assert ':.2f vs :.3f' in message


def test_a_divergent_conversion_reports_no_formatting_for_the_bare_side() -> None:
    scenarios, info = _two_case_group(
        [_formatted_step('when', ' shown', 'item', 'x')],
        [_formatted_step('when', ' shown', 'item', "'x'", conversion='r')],
    )
    with pytest.raises(PytestGivenError, match='no formatting vs !r'):
        group_parametrized(scenarios, info)


def test_differently_shaped_narration_refuses_the_merge() -> None:
    """`when(t"{n} items load" if n else "nothing loads")` leaves both cases
    structurally comparable while their part lists are laid out differently."""
    scenarios, info = _two_case_group(
        [_tstring_step('when', ' items load', 'n', '3')],
        [Step(phase='when', narration=Narration(text='nothing loads'))],
    )
    with pytest.raises(PytestGivenError, match='differently shaped'):
        group_parametrized(scenarios, info)


def test_narration_differing_only_in_wording_refuses_the_merge() -> None:
    scenarios, info = _two_case_group(
        [_tstring_step('when', ' items load', 'n', '3')],
        [_tstring_step('when', ' things break', 'n', '4')],
    )
    with pytest.raises(PytestGivenError, match='different wording') as excinfo:
        group_parametrized(scenarios, info)
    message = str(excinfo.value)
    assert "' items load'" in message
    # The message names both sides of the comparison, not just the offender.
    assert 'case [350] of ' in message
    assert 'than case [200]' in message


def test_narration_interpolating_a_different_expression_refuses_the_merge() -> None:
    scenarios, info = _two_case_group(
        [_tstring_step('when', ' items load', 'n', '3')],
        [_tstring_step('when', ' items load', 'total', '4')],
    )
    with pytest.raises(PytestGivenError, match='different expression') as excinfo:
        group_parametrized(scenarios, info)
    assert "'total'" in str(excinfo.value)


def test_cases_differing_only_in_rendered_values_still_merge() -> None:
    scenarios, info = _two_case_group(
        [_tstring_step('when', ' ml is brewed', 'cup_size', '200')],
        [_tstring_step('when', ' ml is brewed', 'cup_size', '350')],
    )
    grouped = group_parametrized(scenarios, info)
    assert grouped[0].steps[0].narration.text == '{cup_size} ml is brewed'


def test_a_single_passed_case_has_nothing_to_compare() -> None:
    """A failed case may abort mid-tree, so it is never held to the baseline's
    shape."""
    scenarios, info = _two_case_group(
        [Step(phase='when', narration=Narration(text='it brews'))],
        [Step(phase='when', narration=Narration(text='it brews'))],
    )
    scenarios[1] = dataclasses.replace(scenarios[1], status='failed', steps=[])
    assert len(group_parametrized(scenarios, info)) == 1


def test_a_varying_str_narration_keeps_rule_ones_diagnosis() -> None:
    """Rule 6 stays silent on a `str` narration — both cases contribute no
    parts — so rule 1 still explains the f-string trap."""
    scenarios, info = _two_case_group(
        [Step(phase='when', narration=Narration(text='the machine brews 200 ml'))],
        [Step(phase='when', narration=Narration(text='the machine brews 350 ml'))],
    )
    with pytest.raises(PytestGivenError, match='records no parts'):
        group_parametrized(scenarios, info)


@scenario(
    t'A failed {pg["Case"].l} must narrate the {pg["Step"].l.s} it shares with '
    t'the passed ones the same way',
    tags=['parametrization', 'validation'],
)
def test_a_failed_case_with_recorded_steps_must_narrate_the_baseline() -> None:
    """The classic shape of a failing parametrized test: the case dies in its
    final `then`, so its tree is complete — and its row shows under the
    baseline's sentences."""
    with given(t'two {pg["Case"].l.s} whose {pg["Step"].l} texts differ'):
        scenarios, info = _two_case_group(
            [_tstring_step('when', ' items load', 'n', '3')],
            [_tstring_step('when', ' things break', 'n', '4')],
        )
        scenarios[1] = dataclasses.replace(scenarios[1], status='failed')
    with (
        when_then(
            t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}',
            'the grouping is refused',
        ),
        pytest.raises(PytestGivenError) as excinfo,
    ):
        group_parametrized(scenarios, info)
    with then('the error names the failed case and its difference from the baseline'):
        message = str(excinfo.value)
        assert 'case [350]' in message
        assert "different wording (' items load' vs ' things break')" in message
        assert 'than case [200]' in message


@scenario(
    t'A failed {pg["Case"].l} that stops early or takes another path still '
    t'{pg["Group"]("groups")}',
    tags=['parametrization', 'validation'],
)
@pytest.mark.parametrize(
    'retries', [False, True], ids=['stops-early', 'parts-from-the-baseline']
)
def test_a_failed_case_is_not_held_to_steps_it_does_not_share(retries: bool) -> None:
    """It may abort mid-tree, or fail down a path no passing case takes."""
    with given(t'a passed {pg["Case"].l} that loads its items, then checks it is hot'):
        passed = [
            _tstring_step('when', ' items load', 'n', '3'),
            Step(phase='then', narration=Narration(text='it is hot')),
        ]
    with given(
        t'a failed {pg["Case"].l} that loads its items, then '
        t'{retries:retries instead of checking it is hot|stops}'
    ):
        failed = [_tstring_step('when', ' items load', 'n', '4')]
        if retries:
            failed.append(Step(phase='when', narration=Narration(text='it retries')))
        attach(
            'failed steps',
            '\n'.join(f'{step.phase} {step.narration.text}' for step in failed),
        )
        scenarios, info = _two_case_group(passed, failed)
        scenarios[1] = dataclasses.replace(scenarios[1], status='failed')
    with when(t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}'):
        grouped = group_parametrized(scenarios, info)[0]
    with then('they make one scenario, with a row for each case'):
        assert grouped.parameters is not None
        assert [case.status for case in grouped.parameters.cases] == [
            'passed',
            'failed',
        ]


def test_failed_cases_aborting_at_different_steps_still_group() -> None:
    """With no passed case the baseline is the first failed one, which may
    have stopped sooner than the others."""
    scenarios, info = _two_case_group(
        [Step(phase='when', narration=Narration(text='it brews'))],
        [
            Step(phase='when', narration=Narration(text='it brews')),
            Step(phase='then', narration=Narration(text='it is hot')),
        ],
    )
    scenarios = [dataclasses.replace(case, status='failed') for case in scenarios]
    grouped = group_parametrized(scenarios, info)[0]
    assert grouped.status == 'failed'


def test_a_failed_case_with_a_varying_str_narration_keeps_rule_ones_diagnosis() -> None:
    scenarios, info = _two_case_group(
        [Step(phase='when', narration=Narration(text='the machine brews 200 ml'))],
        [Step(phase='when', narration=Narration(text='the machine brews 350 ml'))],
    )
    scenarios[1] = dataclasses.replace(scenarios[1], status='failed')
    with pytest.raises(PytestGivenError, match='records no parts'):
        group_parametrized(scenarios, info)


def test_a_failed_case_giving_the_shared_step_different_pins_is_refused() -> None:
    """Story coverage reads the grouped tree's one `pins=`, so a failed case's
    step cannot claim a sentence the baseline does not."""
    pin = (Pin(story_id=StoryId('s'), sentence_id=SentenceId(1)),)
    scenarios, info = _two_case_group(
        [Step(phase='given', narration=Narration(text='a machine'))],
        [Step(phase='given', narration=Narration(text='a machine'), pins=pin)],
    )
    scenarios[1] = dataclasses.replace(scenarios[1], status='failed')
    with pytest.raises(PytestGivenError, match='different pins='):
        group_parametrized(scenarios, info)


def test_with_no_case_passed_the_others_are_still_held_to_the_first_tree() -> None:
    scenarios, info = _two_case_group(
        [Step(phase='when', narration=Narration(text='first'))],
        [Step(phase='when', narration=Narration(text='second'))],
    )
    scenarios = [dataclasses.replace(case, status='failed') for case in scenarios]
    with pytest.raises(PytestGivenError, match='records no parts'):
        group_parametrized(scenarios, info)


def _term_group(
    steps1: list[Step], steps2: list[Step]
) -> tuple[list[Scenario], ParamInfo]:
    """`_two_case_group` over a glossary term instance rather than an int."""
    glossary = Glossary()
    guest = glossary.actor('Guest')
    scenarios, info = _two_case_group(steps1, steps2)
    return scenarios, {
        nid: ParamSpec(names=['who'], values=[guest(display)])
        for nid, display in zip(info, ('Alice', 'Bob'), strict=True)
    }


def _who_slot(text_before: str) -> list[NarrationPart]:
    return [
        NarrationLiteral(value=text_before),
        captured_placeholder(name='who', column_id='who'),
        NarrationLiteral(value=' arrives'),
    ]


def _who_step() -> Step:
    parts = _who_slot('the ')
    return Step(
        phase='given', narration=Narration(text=narration_text(parts), parts=parts)
    )


def _who_name() -> Narration:
    parts = _who_slot('')
    return Narration(text=narration_text(parts), parts=parts)


@scenario(
    t'A {pg["Step"].l} narrating a glossary term parameter keeps pointing at '
    t'its {pg["Parameter table"].l} column',
    tags=['parametrization'],
)
def test_a_step_slot_over_a_term_instance_keeps_pointing_at_its_cell() -> None:
    """The cell unwraps a term instance to its display, so what the slot
    renders has to be built the same way. Compared against a bare
    `format(value, '')` — the whole `Glossary` dataclass repr — it never
    matches, and that repr lands in a `derived` column the report then shows.
    """
    with given('a step narrating a parameter bound to a glossary term instance'):
        scenarios, info = _term_group([_who_step()], [_who_step()])
    with when(t'the {pg["Case"].l.s} are {pg["Group"]("grouped")}'):
        grouped = group_parametrized(scenarios, info)[0]
    with then(t'the {pg["Parameter table"].l} holds the term displays alone'):
        table = grouped.parameters
        assert table is not None
        assert [(c.id, c.kind) for c in table.columns] == [('who', 'param')]
        assert [c.values for c in table.cases] == [['Alice'], ['Bob']]
    with then('the step still points at that column'):
        slot = grouped.steps[0].narration.parts[1]
        assert isinstance(slot, NarrationPlaceholder)
        assert slot.column_id == 'who'


def test_a_scenario_title_slot_over_a_term_instance_keeps_pointing_at_its_cell() -> (
    None
):
    """The name half of the same rule."""
    scenarios, info = _term_group([], [])
    for case in scenarios:
        case.narration = _who_name()
    grouped = group_parametrized(scenarios, info)[0]
    table = grouped.parameters
    assert table is not None
    assert [(c.id, c.kind) for c in table.columns] == [('who', 'param')]
    slot = grouped.narration.parts[1]
    assert isinstance(slot, NarrationPlaceholder)
    assert slot.column_id == 'who'


def test_a_formatted_step_slot_over_a_term_instance_falls_back_to_the_display() -> None:
    """A slot carrying a format spec does not unwrap the term itself — but the
    term instance refuses the spec, so cell and slot both fall back to the
    plain coercion, agree, and the slot keeps the shared column."""
    parts: list[NarrationPart] = [
        NarrationLiteral(value='the '),
        captured_placeholder(name='who', column_id='who', format_spec='>8'),
        NarrationLiteral(value=' arrives'),
    ]
    step = Step(
        phase='given', narration=Narration(text=narration_text(parts), parts=parts)
    )
    scenarios, info = _term_group([step], [dataclasses.replace(step)])
    grouped = group_parametrized(scenarios, info)[0]
    table = grouped.parameters
    assert table is not None
    assert [(c.id, c.kind) for c in table.columns] == [('who', 'param')]
    assert [c.values for c in table.cases] == [['Alice'], ['Bob']]
    slot = grouped.steps[0].narration.parts[1]
    assert isinstance(slot, NarrationPlaceholder)
    assert slot.column_id == 'who'


def _sig_step(phase: str, text: str, children: list[Step] | None = None) -> Step:
    return Step(
        phase=phase,  # type: ignore[arg-type]
        narration=Narration(text=text),
        children=children or [],
    )


def _shape_of(steps: list[Step]) -> list[tuple[StepPath, str, tuple[SentenceId, ...]]]:
    """`checks.step_shape` over a freshly walked tree, the way `build_group` feeds
    it."""
    return checks.step_shape(walk_steps(steps))


def _sig_tree() -> list[Step]:
    return [
        _sig_step('given', 'a', [_sig_step('given', 'a1'), _sig_step('when', 'a2')]),
        _sig_step('then', 'b'),
    ]


def test_shape_ignores_narration() -> None:
    other = [
        _sig_step(
            'given', 'different', [_sig_step('given', 'x'), _sig_step('when', 'y')]
        ),
        _sig_step('then', 'also different'),
    ]
    assert _shape_of(_sig_tree()) == _shape_of(other)


def test_shape_separates_different_shapes() -> None:
    assert _shape_of(_sig_tree()) != _shape_of([_sig_step('given', 'a')])


def test_shape_separates_steps_claiming_different_sentences() -> None:
    """`pins=` is a per-call argument, so one case's step can claim a
    sentence another's does not — and the grouped tree keeps only one set."""
    claimed = [_sig_step('given', 'a')]
    claimed[0] = dataclasses.replace(
        claimed[0], pins=(Pin(story_id=StoryId('s'), sentence_id=SentenceId(2)),)
    )
    assert _shape_of(_sig_tree()[:1]) != _shape_of(claimed)


def test_shape_of_an_empty_tree_is_empty() -> None:
    assert _shape_of([]) == []


@pytest.mark.parametrize(
    ('first', 'second'),
    [
        (
            (Pin(story_id=StoryId('s'), sentence_id=SentenceId(1)),),
            (Pin(story_id=StoryId('s'), sentence_id=SentenceId(2)),),
        ),
        (None, ()),
    ],
    ids=['different-sentences', 'unpinned-against-opted-out'],
)
def test_cases_giving_a_step_different_pins_say_so(first, second) -> None:
    """`pins=` is a per-call argument, so two cases can genuinely give one
    step different pins, `pins=[]` against none included. The grouped tree
    keeps one step — but that is not 'a different step structure', and the fix
    is smaller than declining the grouping."""
    nid1, nid2 = NodeId('t::x[1]'), NodeId('t::x[2]')
    scenarios = [
        captured(
            id=nid,
            narration=Narration(text='x'),
            suite=['m'],
            steps=[
                Step(phase='given', narration=Narration(text='a machine'), pins=pins)
            ],
        )
        for nid, pins in ((nid1, first), (nid2, second))
    ]
    param_info = {
        nid1: ParamSpec(names=['n'], values=[1]),
        nid2: ParamSpec(names=['n'], values=[2]),
    }
    with pytest.raises(PytestGivenError, match='different pins='):
        group_parametrized(scenarios, param_info)


def test_detail_text_reads_a_part_that_carries_no_formatting() -> None:
    """`detail` is the `(conversion, format_spec)` pair, absent for a literal
    or a term ref — which the divergence message renders as prose rather than
    unpacking a pair that is not there."""
    detail_text = checks.detail_text
    key = checks.PartKey
    assert detail_text(key('literal', 'a machine')) == 'no formatting'
    assert detail_text(key('value', 'n', (None, ''))) == 'no formatting'
    assert detail_text(key('value', 'n', ('r', '>5'))) == '!r:>5'


PINS = 'pins it|does not pin it'


def _phrased_cases(
    values: list[object],
    steps: list[list[Step]],
    *,
    statuses: list[Status] | None = None,
    title: Narration | None = None,
) -> tuple[list[Scenario], ParamInfo]:
    """One case per entry of `values`, bound to a `pinned` parameter."""
    ids = [NodeId(f't.py::test_pin[{index}]') for index in range(len(values))]
    scenarios = [
        captured(
            id=node_id,
            narration=title or Narration(text='pin'),
            suite=['m'],
            status=status,
            steps=case_steps,
            source=SourceLocation(relpath='tests/t.py', line=12),
        )
        for node_id, status, case_steps in zip(
            ids, statuses or ['passed'] * len(values), steps, strict=True
        )
    ]
    param_info: ParamInfo = {
        node_id: ParamSpec(names=['pinned'], values=[value])
        for node_id, value in zip(ids, values, strict=True)
    }
    return scenarios, param_info


def _pin_step(rendered: str, format_spec: str = PINS) -> Step:
    return _value_step(rendered, 'pinned', format_spec)


def _cells(grouped: Scenario) -> list[list[object]]:
    assert grouped.parameters is not None
    return [list(case.values) for case in grouped.parameters.cases]


def _column_ids(grouped: Scenario) -> list[str]:
    assert grouped.parameters is not None
    return [column.id for column in grouped.parameters.columns]


def _placeholder(step: Step) -> NarrationPlaceholder:
    part = step.narration.parts[1]
    assert isinstance(part, NarrationPlaceholder)
    return part


def test_a_phrased_column_keeps_its_booleans() -> None:
    [grouped] = group_parametrized(
        *_phrased_cases(
            [False, True],
            [[_pin_step('does not pin it')], [_pin_step('pins it')]],
        )
    )
    assert _column_ids(grouped) == ['pinned']
    assert _cells(grouped) == [[False], [True]]
    assert _placeholder(grouped.steps[0]).column_id == 'pinned'
    assert grouped.steps[0].narration.text == (
        'the drink costs {pins it / does not pin it} euros'
    )


def test_a_local_holding_the_opposite_boolean_raises_rule_3() -> None:
    with pytest.raises(PytestGivenError, match='matches a parametrize column'):
        group_parametrized(
            *_phrased_cases(
                [False, True],
                [[_pin_step('pins it')], [_pin_step('does not pin it')]],
            )
        )


def test_a_boolean_local_over_a_column_of_strings_raises_rule_3() -> None:
    with pytest.raises(PytestGivenError, match='matches a parametrize column'):
        group_parametrized(
            *_phrased_cases(
                ['yes', 'no'],
                [[_pin_step('pins it')], [_pin_step('does not pin it')]],
            )
        )


@scenario(
    t'{pg["Step"].s} that word one Boolean with different {pg["Boolean phrase"].l.s} '
    t'share its {pg["Parameter table"].l} column',
    tags=['spec/boolean-phrases'],
)
def test_slots_with_different_phrases_share_the_param_column() -> None:
    with given(t'two {pg["Step"].l.s} wording `pinned` with different phrases'):
        cases = _phrased_cases(
            [False, True],
            [
                [_pin_step('does not pin it'), _pin_step('stays', 'moves|stays')],
                [_pin_step('pins it'), _pin_step('moves', 'moves|stays')],
            ],
        )
    with when(t'{pg["Templatize"]("templatizing")} walks the {pg["Case"].l.s}'):
        [grouped] = group_parametrized(*cases)
    with then('the table holds one column, with the Booleans'):
        assert _column_ids(grouped) == ['pinned']
        assert _cells(grouped) == [[False], [True]]
    with then(t'both {pg["Step"].l.s} point at that column'):
        assert [_placeholder(step).column_id for step in grouped.steps] == [
            'pinned',
            'pinned',
        ]


@pytest.mark.parametrize('conversion', [None, 'r'])
def test_a_slot_printing_the_boolean_beside_a_phrased_one_shares_the_param_column(
    conversion: str | None,
) -> None:
    [grouped] = group_parametrized(
        *_phrased_cases(
            [False, True],
            [
                [
                    _pin_step('does not pin it'),
                    _value_step('False', 'pinned', conversion=conversion),
                ],
                [
                    _pin_step('pins it'),
                    _value_step('True', 'pinned', conversion=conversion),
                ],
            ],
        )
    )
    assert _column_ids(grouped) == ['pinned']
    assert _cells(grouped) == [[False], [True]]


def test_a_formatted_slot_beside_a_phrased_one_leaves_the_column_its_booleans() -> None:
    [grouped] = group_parametrized(
        *_phrased_cases(
            [False, True],
            [
                [_pin_step('does not pin it'), _pin_step('    0', '>5')],
                [_pin_step('pins it'), _pin_step('    1', '>5')],
            ],
        )
    )
    assert _column_ids(grouped) == ['pinned', 'derived:0']
    assert _cells(grouped) == [[False, '    0'], [True, '    1']]
    assert [_placeholder(step).column_id for step in grouped.steps] == [
        'pinned',
        'derived:0',
    ]


@scenario(
    t'A varying local worded with {pg["Boolean phrase"].l.s} becomes a derived '
    t'column of Booleans',
    tags=['spec/boolean-phrases'],
)
def test_a_varying_boolean_local_becomes_a_derived_column_of_booleans() -> None:
    with given(t'two {pg["Case"].l.s} that word a local `flag` as "on" and "off"'):
        cases = _phrased_cases(
            [True, False],
            [
                [_value_step('off', 'flag', 'on|off')],
                [_value_step('on', 'flag', 'on|off')],
            ],
        )
    with when(t'{pg["Templatize"]("templatizing")} walks the {pg["Case"].l.s}'):
        [grouped] = group_parametrized(*cases)
    with then('the local gets a derived column beside the parametrize one'):
        assert _column_ids(grouped) == ['pinned', 'derived:0']
    with then('that column holds the Boolean behind each phrase'):
        assert _cells(grouped) == [[True, False], [False, True]]
    with then(t'the {pg["Step"].l} shows both phrases'):
        assert '{on / off}' in grouped.steps[0].narration.text


@scenario(
    t'{pg["Step"].s} that word one varying local with different '
    t'{pg["Boolean phrase"].l.s} share its derived column',
    tags=['spec/boolean-phrases'],
)
def test_slots_wording_one_varying_local_share_its_derived_column() -> None:
    with given(t'two {pg["Step"].l.s} wording a local `flag` with different phrases'):
        cases = _phrased_cases(
            [True, False],
            [
                [
                    _value_step('off', 'flag', 'on|off'),
                    _value_step('dark', 'flag', 'lit|dark'),
                ],
                [
                    _value_step('on', 'flag', 'on|off'),
                    _value_step('lit', 'flag', 'lit|dark'),
                ],
            ],
        )
    with when(t'{pg["Templatize"]("templatizing")} walks the {pg["Case"].l.s}'):
        [grouped] = group_parametrized(*cases)
    with then('the table holds one derived column, with the Booleans'):
        assert _column_ids(grouped) == ['pinned', 'derived:0']
        assert _cells(grouped) == [[True, False], [False, True]]
    with then(t'each {pg["Step"].l} still shows its own phrases'):
        assert [step.narration.text for step in grouped.steps] == [
            'the drink costs {on / off} euros',
            'the drink costs {lit / dark} euros',
        ]


def test_a_local_that_changes_between_steps_keeps_two_derived_columns() -> None:
    [grouped] = group_parametrized(
        *_phrased_cases(
            [True, False],
            [
                [
                    _value_step('off', 'flag', 'on|off'),
                    _value_step('lit', 'flag', 'lit|dark'),
                ],
                [
                    _value_step('on', 'flag', 'on|off'),
                    _value_step('dark', 'flag', 'lit|dark'),
                ],
            ],
        )
    )
    assert _column_ids(grouped) == ['pinned', 'derived:0', 'derived:1']
    assert _cells(grouped) == [[True, False, True], [False, True, False]]


def test_rule_2_advice_keeps_the_slots_phrases() -> None:
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(
            *_phrased_cases(
                [True, False],
                [
                    [_value_step('big', 'count > 1', 'big|small')],
                    [_value_step('small', 'count > 1', 'big|small')],
                ],
            )
        )
    assert 'then(t"… {value:big|small} …").' in str(excinfo.value)


def test_a_constant_boolean_local_stays_inline() -> None:
    [grouped] = group_parametrized(
        *_phrased_cases(
            [True, False],
            [
                [_value_step('on', 'flag', 'on|off')],
                [_value_step('on', 'flag', 'on|off')],
            ],
        )
    )
    assert _column_ids(grouped) == ['pinned']
    assert isinstance(grouped.steps[0].narration.parts[1], NarrationValue)
    assert grouped.steps[0].narration.text == 'the drink costs on euros'


def _template_label(template: str) -> Step:
    return Step(phase='given', narration=narration_from(Template(template)))


@pytest.mark.parametrize('bad_value', [None, 1])
@pytest.mark.parametrize('position', ['title', 'label'])
def test_rule_7_refuses_a_non_boolean_template_slot(
    position: str, bad_value: object
) -> None:
    template = 'a step that {pinned:pins it|does not pin it}'
    label = _template_label(template)
    cases = _phrased_cases(
        [True, bad_value],
        [[label], [label]] if position == 'label' else [[], []],
        title=narration_from(Template(template)) if position == 'title' else None,
    )
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(*cases)
    message = str(excinfo.value)
    assert '{pinned:pins it|does not pin it}' in message
    assert 'test_pin' in message
    assert type(bad_value).__name__ in message
    assert 't.py:12' in message


def test_rule_7_refuses_a_conversion() -> None:
    label = _template_label('a step that {pinned!r:pins it|does not pin it}')
    with pytest.raises(PytestGivenError, match='no conversion'):
        group_parametrized(*_phrased_cases([True, False], [[label], [label]]))


def test_rule_7_refuses_a_term_instance() -> None:
    guest = Glossary().actor('Guest')
    label = _template_label('a step that {pinned:pins it|does not pin it}')
    with pytest.raises(PytestGivenError, match='TermInstance'):
        group_parametrized(
            *_phrased_cases([True, guest('Alice')], [[label], [label]]),
        )


@pytest.mark.parametrize('status', ['failed', 'skipped'])
def test_a_non_boolean_row_that_did_not_pass_keeps_its_plain_value(
    status: Status,
) -> None:
    [grouped] = group_parametrized(
        *_phrased_cases(
            [True, False, None],
            [[_pin_step('pins it')], [_pin_step('does not pin it')], []],
            statuses=['passed', 'passed', status],
        )
    )
    assert _cells(grouped) == [[True], [False], ['None']]
    assert _placeholder(grouped.steps[0]).column_id == 'pinned'


@pytest.mark.parametrize('status', ['failed', 'skipped'])
def test_a_template_title_leaves_a_non_boolean_row_that_did_not_pass_alone(
    status: Status,
) -> None:
    [grouped] = group_parametrized(
        *_phrased_cases(
            [True, None],
            [[], []],
            statuses=['passed', status],
            title=narration_from(Template('it {pinned:pins it|does not pin it}')),
        )
    )
    assert _cells(grouped) == [[True], ['None']]
    assert grouped.narration.text == 'it {pins it / does not pin it}'


def test_a_group_with_no_passed_case_keeps_a_phrased_slot_on_its_column() -> None:
    [grouped] = group_parametrized(
        *_phrased_cases(
            [True, False],
            [[_pin_step('pins it')], [_pin_step('does not pin it')]],
            statuses=['failed', 'failed'],
        )
    )
    assert _placeholder(grouped.steps[0]).column_id == 'pinned'
    assert _cells(grouped) == [[True], [False]]
