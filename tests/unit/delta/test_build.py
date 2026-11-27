"""Building a delta: scenario identities, pairing, what counts as a change."""

import dataclasses
from collections.abc import Sequence

import pytest

from pytest_given import given, scenario, then, when
from pytest_given.delta import DeltaData, ScenarioDelta
from pytest_given.delta.build import (
    DeltaInputs,
    DeltaResult,
    build_delta,
)
from pytest_given.delta.check import check_schema_versions, version_warnings
from pytest_given.delta.renames import RenameEntry, RenameLog
from pytest_given.delta.schema import IdentityPair
from pytest_given.model import (
    REPORT_SCHEMA_VERSION,
    Attachment,
    AttachmentLabel,
    CaseId,
    CaseIdentity,
    ColumnKind,
    ErrorInfo,
    Glossary,
    JsonObject,
    NodeId,
    Pin,
    PytestGivenError,
    ReportData,
    Scenario,
    SentenceId,
    SourceLocation,
    Step,
    StoryId,
    Tool,
    report_to_dict,
    scenario_identity,
)
from tests.ubiquitous_language import pg
from tests.unit.delta.builders import (
    lit,
    meta,
    narr,
    ph,
    python_tools,
    ref,
    report,
    scn,
    step,
    table,
    term,
)


def _delta(
    before: ReportData,
    after: ReportData,
    *moves: RenameEntry,
    before_label: str | None = None,
) -> DeltaResult:
    return build_delta(
        DeltaInputs(
            before=before,
            after=after,
            renames=RenameLog(entries=moves),
            before_label=before_label,
            tools=(Tool(role='builder', name='pytest-given', version='0.9.0'),),
            timestamp='2026-10-31T00:00:00+00:00',
        )
    )


def _move(
    old: str, new: str | None, cases: dict[str, str] | None = None
) -> RenameEntry:
    return RenameEntry(
        table='scenario', position=1, old=old, new=new, cases=cases or {}
    )


def _per_case(node_id: str, title: str, tags: Sequence[str] = ()) -> Scenario:
    """A case of a scenario with `group_parametrized` off."""
    return scn(node_id, title, tags=tags)


def _rows(delta: DeltaData) -> list[tuple[str, str | None, str | None]]:
    return [
        (
            scenario_delta.change,
            scenario_identity(scenario_delta.before) if scenario_delta.before else None,
            scenario_identity(scenario_delta.after) if scenario_delta.after else None,
        )
        for scenario_delta in delta.scenarios
    ]


def _pairs(delta: DeltaData) -> list[tuple[str, str]]:
    return [(pair.before, pair.after) for pair in delta.unchanged]


@scenario(
    t"A grouped scenario's {pg['Scenario identity'].l} survives its first "
    t'{pg["Case"].l} changing',
    tags=['delta', 'spec/delta-report'],
)
def test_a_grouped_identity_survives_its_first_case_changing() -> None:
    with given(
        t'a grouped scenario whose first {pg["Case"].l} is `t[1]` before and a new '
        t'`t[0]` after'
    ):
        before = report(
            scn(
                't.py::t[1]',
                'Counts',
                parameters=table([('n', 'param')], ('t.py::t[1]', [1])),
            )
        )
        after = report(
            scn(
                't.py::t[0]',
                'Counts',
                parameters=table(
                    [('n', 'param')], ('t.py::t[0]', [0]), ('t.py::t[1]', [1])
                ),
            )
        )
    with when(t'a {pg["Delta report"].l} is built'):
        delta = _delta(before, after).delta
    with then(t'both sides have the {pg["Scenario identity"].l} `t.py::t`'):
        assert scenario_identity(before.scenarios[0]) == 't.py::t'
        assert scenario_identity(after.scenarios[0]) == 't.py::t'
    with then('the two pair by it, changed by the added case'):
        (changed,) = delta.scenarios
        assert (changed.change, changed.paired_by) == ('changed', 'identity')
        assert changed.parameters is not None
        assert [(case.before, case.after) for case in changed.parameters.cases] == [
            (None, '0'),
            ('1', '1'),
        ]


@scenario(
    t"A {pg['Per-case scenario'].l}'s {pg['Scenario identity'].l} is its full "
    t'{pg["Node ID"].l}',
    tags=['delta', 'spec/delta-report'],
)
def test_a_per_case_identity_is_its_full_node_id() -> None:
    with given(
        t'{pg["Per-case scenario"].l.s} `t[a]` and `t[b]`, and a `t[c]` only after'
    ):
        before = report(
            _per_case('t.py::t[a]', 'Cases'), _per_case('t.py::t[b]', 'Cases')
        )
        after = report(
            _per_case('t.py::t[a]', 'Cases'),
            _per_case('t.py::t[b]', 'Cases'),
            _per_case('t.py::t[c]', 'Cases'),
        )
    with when(t'a {pg["Delta report"].l} is built'):
        delta = _delta(before, after).delta
    with then('`t[a]` and `t[b]` are unchanged, each under its own node ID'):
        assert _pairs(delta) == [
            ('t.py::t[a]', 't.py::t[a]'),
            ('t.py::t[b]', 't.py::t[b]'),
        ]
    with then('`t[c]` is added'):
        assert _rows(delta) == [('added', None, 't.py::t[c]')]


@scenario(
    t'A {pg["Case"].l} pairs by its values, unless it is a {pg["Per-case scenario"].l}',
    tags=['delta', 'parametrization', 'spec/delta-report'],
)
@pytest.mark.parametrize(
    ('group_parametrized', 'changes'),
    [(True, 'changed'), (False, 'removed and added')],
)
def test_a_per_case_scenario_never_pairs_by_values(
    group_parametrized: bool, changes: str
) -> None:
    with given(
        t'a {pg["Case"].l} whose custom {pg["Case ID"].l} `happy` becomes `happy-hour`'
    ):
        with given(t'`group_parametrized` is {group_parametrized}'):
            if group_parametrized:
                before = report(_rated('t.py::t[happy]'))
                after = report(_rated('t.py::t[happy-hour]'))
            else:
                before = report(_per_case('t.py::t[happy]', 'Rates'))
                after = report(_per_case('t.py::t[happy-hour]', 'Rates'))
    with when(t'a {pg["Delta report"].l} is built'):
        delta = _delta(before, after).delta
    with then(t'the {pg["Case"].l} pairs by its values: {group_parametrized}'):
        pairings = [
            case.paired_by
            for scenario_delta in delta.scenarios
            if scenario_delta.parameters is not None
            for case in scenario_delta.parameters.cases
        ]
        assert pairings == (['values'] if group_parametrized else [])
    with then(t'the scenario reads as {changes}'):
        assert ' and '.join(row[0] for row in _rows(delta)) == changes


def _rated(case_id: str) -> Scenario:
    """A grouped scenario of one custom-ID case, at the same rate either side."""
    return scn(
        case_id,
        'Rates',
        parameters=table([('rate', 'param')], (case_id, [0.8]), custom=True),
    )


@scenario(
    t'A moved test file pairs by its unique {pg["Scenario title"].l}',
    tags=['delta', 'spec/delta-report'],
)
def test_a_moved_test_file_pairs_by_its_unique_title() -> None:
    with given(
        t'a scenario moved from `a.py` to `b.py` with its {pg["Scenario title"].l} '
        t'kept and a tag added'
    ):
        before = report(scn('a.py::t', 'Pays the bill'))
        moved = scn('b.py::t', 'Pays the bill', tags=['billing'])
    with when(t'a {pg["Delta report"].l} is built'):
        delta = _delta(before, report(moved)).delta
    with then(t'the two pair by {pg["Scenario title"].l}'):
        (changed,) = delta.scenarios
        assert (changed.change, changed.paired_by) == ('changed', 'title')
        assert changed.tags_added == ('billing',)
    with when(t'a second after scenario has the same {pg["Scenario title"].l}'):
        twice = report(moved, scn('c.py::t', 'Pays the bill'))
        ambiguous = _delta(before, twice).delta
    with then('nothing pairs: the old one is removed and both new ones added'):
        assert _rows(ambiguous) == [
            ('removed', 'a.py::t', None),
            ('added', None, 'b.py::t'),
            ('added', None, 'c.py::t'),
        ]


@scenario(
    t'{pg["Pairing"]} on the rewritten {pg["Scenario identity"].l} keeps a '
    t'reused ID honest',
    tags=['delta', 'spec/delta-report'],
)
def test_pairing_on_the_rewritten_identity_keeps_a_reused_id_honest() -> None:
    with given(t'a {pg["Rename log"].l} entry renaming `A` to `B`'):
        renamed = _move('t.py::A', 't.py::B')
    with given(
        'before holds `A`, after holds `B` and a new test that took the name `A`'
    ):
        before = report(scn('t.py::A', 'Books a room'))
        after = report(
            scn('t.py::A', 'Sends a receipt'), scn('t.py::B', 'Books a suite')
        )
    with when(t'a {pg["Delta report"].l} is built'):
        delta = _delta(before, after, renamed).delta
    with then('the old `A` pairs with `B` through the rename log'):
        added, changed = delta.scenarios
        assert (changed.before, changed.after) == (
            before.scenarios[0],
            after.scenarios[1],
        )
        assert changed.paired_by == 'rename-log'
    with then('the new `A` is added'):
        assert (added.change, added.after) == ('added', after.scenarios[0])


@scenario(
    t"What doesn't make a scenario changed in a {pg['Delta report'].l}",
    tags=['delta', 'spec/delta-report'],
)
def test_what_does_not_make_a_scenario_changed() -> None:
    with given(
        t'a parametrized scenario, moved and renamed through the {pg["Rename log"].l}'
    ):
        renamed = _move('a.py::t', 'b.py::u')
        before = report(
            scn(
                'a.py::t[1]',
                'Prints',
                step('given', 'a page'),
                parameters=table(
                    [('n', 'param'), ('page', 'attachment')],
                    ('a.py::t[1]', [1, Attachment(AttachmentLabel('page'), 'one')]),
                ),
            )
        )
    with given(
        'its after side differs in module, source, duration, error message, '
        'fixture name, story IDs and pins'
    ):
        original = before.scenarios[0]
        after_step = dataclasses.replace(
            original.steps[0],
            fixture_name='page',
            pins=(Pin(story_id=StoryId('s'), sentence_id=SentenceId(1)),),
        )
        after = report(
            dataclasses.replace(
                original,
                id=NodeId('b.py::u'),
                suite=['b'],
                source=SourceLocation('b.py', 9),
                duration_ms=99,
                error=ErrorInfo(message='flaky'),
                story_ids=(StoryId('s'),),
                pins=(Pin(story_id=StoryId('s'), sentence_id=SentenceId(2)),),
                steps=[after_step],
                parameters=table(
                    [('n', 'param'), ('page', 'attachment')],
                    ('b.py::u[1]', [1, Attachment(AttachmentLabel('page'), 'one')]),
                ),
            )
        )
    with when(t'a {pg["Delta report"].l} is built'):
        delta = _delta(before, after, renamed).delta
    with then('the scenario is unchanged and nothing is listed'):
        assert delta.scenarios == ()
        assert _pairs(delta) == [('a.py::t', 'b.py::u')]


@scenario(
    t'What makes a scenario changed in a {pg["Delta report"].l}',
    tags=['delta', 'spec/delta-report'],
)
def test_what_makes_a_scenario_changed() -> None:
    with given(
        'seven scenarios whose after sides each differ in one of title, step, '
        'tag, status, reason, parameter table and attachment'
    ):
        cases = table([('n', 'param')], ('t.py::table[1]', [1]))
        before = report(
            scn('t.py::title', 'Old title'),
            scn('t.py::step', 'Steps', step('given', 'a room')),
            scn('t.py::tag', 'Tags', tags=['a']),
            scn('t.py::status', 'Status'),
            dataclasses.replace(
                scn('t.py::reason', 'Reason', status='skipped'), reason='slow'
            ),
            scn('t.py::table[1]', 'Table', parameters=cases),
            scn('t.py::attach', 'Attach', _logged('a')),
        )
        after = report(
            scn('t.py::title', 'New title'),
            scn('t.py::step', 'Steps', step('given', 'a suite')),
            scn('t.py::tag', 'Tags', tags=['b']),
            scn('t.py::status', 'Status', status='failed'),
            dataclasses.replace(
                scn('t.py::reason', 'Reason', status='skipped'), reason='flaky'
            ),
            scn(
                't.py::table[1]',
                'Table',
                parameters=table([('n', 'param')], ('t.py::table[1]', [2])),
            ),
            scn('t.py::attach', 'Attach', _logged('b')),
        )
    with when(t'a {pg["Delta report"].l} is built'):
        listed = _delta(before, after).delta.scenarios
        _title, steps, tags, status, reason, parameters, attached = listed
    with then(t'each is changed, and its {pg["Changed part"].l.s} name what differs'):
        assert all(scenario_delta.change == 'changed' for scenario_delta in listed)
        assert [scenario_delta.changed_in for scenario_delta in listed] == [
            ('title',),
            ('steps',),
            ('tags',),
            ('status',),
            ('status',),
            ('parameters',),
            ('attachments',),
        ]
        assert [step_delta.change for step_delta in steps.steps] == ['modified']
        assert (tags.tags_added, tags.tags_removed) == (('b',), ('a',))
        assert status.status_changed
        assert reason.reason_changed
        assert parameters.parameters is not None
        assert parameters.parameters.changed
        assert [attachment.change for attachment in attached.steps[0].attachments] == [
            'modified'
        ]


def _skipped_for(reason: str) -> ReportData:
    cases = table([('n', 'param')], ('t.py::x[1]', [1], 'skipped'))
    [case] = cases.cases
    cases = dataclasses.replace(cases, cases=[dataclasses.replace(case, reason=reason)])
    return report(scn('t.py::x[1]', 'X', status='skipped', parameters=cases))


def test_case_reason_change_counts_under_parameters_only() -> None:
    [listed] = _delta(_skipped_for('slow'), _skipped_for('flaky')).delta.scenarios

    assert listed.changed_in == ('parameters',)
    assert not listed.reason_changed
    assert listed.parameters is not None
    assert listed.parameters.cases[0].status_changed


def _hidden_and_empty(title: str) -> ReportData:
    """pytest gives a hidden case ID and an empty one both the case ID `''`."""
    hidden = dataclasses.replace(
        scn('t.py::test_brew[]', title),
        case_identity=CaseIdentity(id=CaseId(''), node_id=NodeId('t.py::test_brew')),
        slug='t/brew',
    )
    return report(hidden, scn('t.py::test_brew[]', title))


def test_two_cases_sharing_a_case_id_pair_in_order() -> None:
    delta = _delta(_hidden_and_empty('Brew'), _hidden_and_empty('Brew'))

    assert delta.delta.scenarios == ()
    assert sorted((pair.before, pair.after) for pair in delta.delta.unchanged) == [
        ('t.py::test_brew', 't.py::test_brew'),
        ('t.py::test_brew[]', 't.py::test_brew[]'),
    ]


def _logged(content: str) -> Step:
    return dataclasses.replace(
        step('given', 'a log'),
        attachments=[Attachment(AttachmentLabel('log'), content)],
    )


@scenario(
    t"A changed attachment cell counts as attachments and an added case's "
    t'cell as parameters in a {pg["Delta report"].l}',
    tags=['delta', 'spec/delta-report'],
)
def test_an_attachment_cell_change_counts_only_as_attachments() -> None:
    with given(
        t'a grouped scenario whose paired {pg["Case"].l} changes its page cell, '
        t'and one that adds a {pg["Case"].l} with a page cell'
    ):
        columns: list[tuple[str, ColumnKind]] = [('n', 'param'), ('page', 'attachment')]
        one = Attachment(AttachmentLabel('page'), 'one')
        two = Attachment(AttachmentLabel('page'), 'two')
        before = report(
            scn(
                't.py::cell[1]',
                'Cell',
                parameters=table(columns, ('t.py::cell[1]', [1, one])),
            ),
            scn(
                't.py::grown[1]',
                'Grown',
                parameters=table(columns, ('t.py::grown[1]', [1, one])),
            ),
        )
        after = report(
            scn(
                't.py::cell[1]',
                'Cell',
                parameters=table(columns, ('t.py::cell[1]', [1, two])),
            ),
            scn(
                't.py::grown[1]',
                'Grown',
                parameters=table(
                    columns, ('t.py::grown[1]', [1, one]), ('t.py::grown[2]', [2, two])
                ),
            ),
        )
    with when(t'a {pg["Delta report"].l} is built'):
        cell, grown = _delta(before, after).delta.scenarios
    with then(
        t"the first scenario's one {pg['Changed part'].l} is attachments, "
        t'and its changed cell sits under the page column'
    ):
        assert cell.changed_in == ('attachments',)
        assert cell.parameters is not None
        (changed_cell,) = cell.parameters.cases[0].changed_attachments
        after_table = after.scenarios[0].parameters
        assert after_table is not None
        assert [
            column.name
            for column in after_table.columns
            if column.id == changed_cell.column
        ] == ['page']
    with then(
        t"the second scenario's one {pg['Changed part'].l} is parameters, "
        t'from its added {pg["Case"].l}'
    ):
        assert grown.changed_in == ('parameters',)


def test_changed_parts_follow_the_listed_order() -> None:
    before = report(
        scn(
            't.py::t[1]',
            'Old title',
            tags=['a'],
            parameters=table([('n', 'param')], ('t.py::t[1]', [1])),
        )
    )
    after = report(
        scn(
            't.py::t[1]',
            'New title',
            tags=['b'],
            parameters=table([('n', 'param')], ('t.py::t[1]', [2])),
        )
    )

    (changed,) = _delta(before, after).delta.scenarios

    assert changed.changed_in == ('title', 'tags', 'parameters')


def test_added_and_removed_scenarios_have_no_changed_parts() -> None:
    before = report(scn('t.py::gone', 'Gone'))
    after = report(scn('t.py::new', 'New'))

    delta = _delta(before, after).delta

    assert [(listed.change, listed.changed_in) for listed in delta.scenarios] == [
        ('removed', ()),
        ('added', ()),
    ]


@scenario(
    t'A schema version mismatch is refused, naming both versions',
    tags=['delta', 'spec/delta-report'],
)
def test_a_schema_version_mismatch_is_refused_naming_both_versions() -> None:
    with given(
        'a before report at the current schema version and an after report without one'
    ):
        before = _versioned_dict(REPORT_SCHEMA_VERSION)
        after = _versioned_dict(None)
    with when('the reports are checked'), pytest.raises(PytestGivenError) as raised:
        check_schema_versions(before, after, 'before.json', 'after.json')
    with then(
        'the error names both versions, says to regenerate the older report with '
        'the recorder that wrote it, and points a pytest suite at the delta skill'
    ):
        message = str(raised.value)
        assert f'before.json (report schema version {REPORT_SCHEMA_VERSION})' in message
        assert 'after.json (report schema version none)' in message
        assert 'with a current release of the recorder that wrote it' in message
        assert 'for a pytest suite, the pytest-given-delta skill' in message


def _versioned_dict(schema_version: int | None) -> JsonObject:
    metadata = dataclasses.replace(meta(), schema_version=schema_version)
    return report_to_dict(ReportData(metadata=metadata))


def _versioned(schema_version: int | None, **overrides: object) -> ReportData:
    return ReportData(metadata=meta(schema_version=schema_version, **overrides))


def test_matching_schema_versions_pass() -> None:
    current = _versioned_dict(REPORT_SCHEMA_VERSION)

    check_schema_versions(current, current, 'a.json', 'b.json')


def test_a_before_report_at_another_schema_version_is_refused() -> None:
    with pytest.raises(PytestGivenError, match=r'old\.json.*0'):
        check_schema_versions(
            _versioned_dict(0),
            _versioned_dict(REPORT_SCHEMA_VERSION),
            'old.json',
            'new.json',
        )


def test_a_boolean_schema_version_is_no_version_one() -> None:
    boolean = _versioned_dict(REPORT_SCHEMA_VERSION)
    metadata = boolean['metadata']
    assert isinstance(metadata, dict)
    metadata['schema_version'] = True
    with pytest.raises(PytestGivenError, match='report schema version True'):
        check_schema_versions(
            boolean, _versioned_dict(REPORT_SCHEMA_VERSION), 'a.json', 'b.json'
        )


def test_a_report_without_metadata_counts_as_no_schema_version() -> None:
    with pytest.raises(PytestGivenError, match='report schema version none'):
        check_schema_versions(
            {}, _versioned_dict(REPORT_SCHEMA_VERSION), 'a.json', 'b.json'
        )


def test_a_delta_passes_the_schema_check_for_the_report_reader_to_name() -> None:
    delta_dict: JsonObject = {'metadata': {'kind': 'delta', 'schema_version': 0}}

    check_schema_versions(
        delta_dict, _versioned_dict(REPORT_SCHEMA_VERSION), 'a.json', 'b.json'
    )


def test_matching_versions_warn_about_nothing() -> None:
    current = _versioned(REPORT_SCHEMA_VERSION)

    assert version_warnings(current, current, 'a.json', 'b.json') == ()


def test_a_changed_runner_and_recorder_each_warn_once_naming_both_versions() -> None:
    before = _versioned(REPORT_SCHEMA_VERSION)
    after = _versioned(
        REPORT_SCHEMA_VERSION, tools=python_tools(pytest='9.2.0', pytest_given='0.2.0')
    )

    runner, recorder = version_warnings(before, after, 'a.json', 'b.json')

    assert 'a.json comes from pytest 9.0.0 and b.json from pytest 9.2.0' in runner
    assert (
        'a.json comes from pytest-given 0.1.0 and b.json from pytest-given 0.2.0'
        in recorder
    )


def _csharp_tools(given_net: str, pytest_given: str) -> tuple[Tool, ...]:
    return (
        Tool(role='language', name='C#', version='14.0'),
        Tool(role='runner', name='xunit.v3', version='4.0.2'),
        Tool(role='recorder', name='GivenNet', version=given_net),
        Tool(role='builder', name='pytest-given', version=pytest_given),
    )


def test_a_recorder_and_the_pytest_given_that_built_the_report_warn_apart() -> None:
    before = _versioned(REPORT_SCHEMA_VERSION, tools=_csharp_tools('0.1.0', '0.1.0'))
    after = _versioned(REPORT_SCHEMA_VERSION, tools=_csharp_tools('0.2.0', '0.2.0'))

    recorder, builder = version_warnings(before, after, 'a.json', 'b.json')

    assert 'GivenNet 0.1.0' in recorder
    assert 'pytest-given 0.2.0' in builder


def test_another_language_version_alone_warns_nothing() -> None:
    before = _versioned(REPORT_SCHEMA_VERSION)
    after = _versioned(
        REPORT_SCHEMA_VERSION,
        tools=(
            Tool(role='language', name='Python', version='3.15.0'),
            *python_tools()[1:],
        ),
    )

    assert version_warnings(before, after, 'a.json', 'b.json') == ()


def _jgiven_tools(name: str, version: str | None) -> tuple[Tool, ...]:
    return (
        Tool(role='language', name='Java', version='25'),
        Tool(role='runtime', name='JDK', version='25.0.1'),
        Tool(role='runner', name='JUnit', version='6.0.0'),
        Tool(role='recorder', name=name, version=version),
        Tool(role='builder', name='pytest-given', version='0.1.0'),
    )


def test_null_version_warns_only_on_name() -> None:
    known = _versioned(REPORT_SCHEMA_VERSION, tools=_jgiven_tools('JGiven', '2.0.3'))
    unknown = _versioned(REPORT_SCHEMA_VERSION, tools=_jgiven_tools('JGiven', None))
    other = _versioned(REPORT_SCHEMA_VERSION, tools=_jgiven_tools('Serenity', None))

    assert version_warnings(known, unknown, 'a.json', 'b.json') == ()
    [renamed] = version_warnings(known, other, 'a.json', 'b.json')
    assert 'a.json comes from JGiven 2.0.3 and b.json from Serenity:' in renamed


def test_a_changed_runtime_warns_like_the_runner() -> None:
    before = _versioned(REPORT_SCHEMA_VERSION, tools=_jgiven_tools('JGiven', '2.0.3'))
    tools = list(_jgiven_tools('JGiven', '2.0.3'))
    tools[1] = Tool(role='runtime', name='JDK', version='26.0.0')
    after = _versioned(REPORT_SCHEMA_VERSION, tools=tuple(tools))

    [runtime] = version_warnings(before, after, 'a.json', 'b.json')
    assert 'a.json comes from JDK 25.0.1 and b.json from JDK 26.0.0' in runtime


def test_identical_reports_list_nothing_and_keep_every_pair_unchanged() -> None:
    glossary = Glossary([term('room', 'Room')])
    same = report(
        scn('t.py::a', narr(lit('Books a '), ref('room', 'room'))),
        scn('t.py::b[1]', 'B', parameters=table([('n', 'param')], ('t.py::b[1]', [1]))),
        _per_case('t.py::c[x]', 'C'),
        glossary=glossary,
    )

    delta = _delta(same, same).delta

    assert delta.scenarios == ()
    assert _pairs(delta) == [
        ('t.py::a', 't.py::a'),
        ('t.py::b', 't.py::b'),
        ('t.py::c[x]', 't.py::c[x]'),
    ]
    assert delta.glossary.terms == ()
    assert delta.suggestions == ()


def test_a_before_report_without_a_glossary_compares_against_one_with() -> None:
    before = report(scn('t.py::a', 'Books a room'))
    after = report(
        scn('t.py::a', narr(lit('Books a '), ref('room', 'room'))),
        glossary=Glossary([term('room', 'Room')]),
    )

    result = _delta(before, after)

    assert _rows(result.delta) == [('changed', 't.py::a', 't.py::a')]
    assert [term_delta.change for term_delta in result.delta.glossary.terms] == [
        'added'
    ]
    assert result.delta.glossary.before is None
    assert result.warnings == ()


def test_scenarios_follow_the_after_order_with_removed_ones_in_place() -> None:
    before = report(scn('t.py::a', 'A'), scn('t.py::gone', 'Gone'), scn('t.py::c', 'C'))
    after = report(scn('t.py::new', 'New'), scn('t.py::a', 'A2'), scn('t.py::c', 'C2'))

    delta = _delta(before, after).delta

    assert _rows(delta) == [
        ('added', None, 't.py::new'),
        ('changed', 't.py::a', 't.py::a'),
        ('removed', 't.py::gone', None),
        ('changed', 't.py::c', 't.py::c'),
    ]


def test_duplicate_identities_never_pair_one_after_scenario_twice() -> None:
    before = report(scn('t.py::a', 'A'), scn('t.py::a', 'A'))
    after = report(scn('t.py::a', 'A'))

    delta = _delta(before, after).delta

    assert _pairs(delta) == [('t.py::a', 't.py::a')]
    assert _rows(delta) == [('removed', 't.py::a', None)]


def test_a_title_pairing_rewrites_term_refs_and_reads_placeholders_by_name() -> None:
    before = report(
        scn(
            'a.py::t[1]',
            narr(lit('A '), ref('guest', 'guest'), lit(' pays '), ph('price')),
            parameters=table([('price', 'param')], ('a.py::t[1]', [1])),
        ),
        glossary=Glossary([term('guest', 'Guest')]),
    )
    after = report(
        scn(
            'b.py::t[1]',
            narr(lit('A '), ref('visitor', 'visitor'), lit(' pays '), ph('price')),
            parameters=table([('price', 'param')], ('b.py::t[1]', [1])),
        ),
        glossary=Glossary([term('visitor', 'Visitor')]),
    )
    log = RenameEntry(table='term', position=1, old='guest', new='visitor')

    delta = _delta(before, after, log).delta

    assert delta.scenarios == ()
    assert _pairs(delta) == [('a.py::t', 'b.py::t')]


def test_a_title_equal_on_two_before_scenarios_pairs_neither() -> None:
    before = report(scn('a.py::t', 'Pays  the bill'), scn('a.py::u', 'Pays the  bill'))
    after = report(scn('b.py::t', 'Pays the bill'))

    delta = _delta(before, after).delta

    assert [row[0] for row in _rows(delta)] == ['removed', 'removed', 'added']


def test_a_title_whose_term_ref_reads_in_another_form_does_not_pair() -> None:
    glossary = Glossary([term('room', 'Room')])
    before = report(
        scn('a.py::t', narr(lit('Books '), ref('room', 'rooms'))), glossary=glossary
    )
    after = report(
        scn('b.py::t', narr(lit('Books '), ref('room', 'room'))), glossary=glossary
    )

    delta = _delta(before, after).delta

    assert [row[0] for row in _rows(delta)] == ['removed', 'added']


def test_a_renamed_column_keeps_its_placeholders_equal() -> None:
    before = report(
        scn(
            't.py::t[1]',
            'Prices',
            step('given', narr(lit('a price of '), ph('cost'))),
            parameters=table([('cost', 'param')], ('t.py::t[1]', [1])),
        )
    )
    after = report(
        scn(
            't.py::t[1]',
            'Prices',
            step('given', narr(lit('a price of '), ph('price'))),
            parameters=table([('price', 'param')], ('t.py::t[1]', [1])),
        )
    )

    (changed,) = _delta(before, after).delta.scenarios

    assert [step_delta.change for step_delta in changed.steps] == ['equal']
    assert changed.parameters is not None
    assert [column.paired_by for column in changed.parameters.columns] == ['values']


def test_a_placeholder_of_an_unpaired_column_reads_as_changed() -> None:
    before = report(
        scn(
            't.py::t[1]',
            'Prices',
            step('given', narr(lit('a price of '), ph('cost'))),
            parameters=table(
                [('cost', 'param'), ('size', 'param')], ('t.py::t[1]', [1, 2])
            ),
        )
    )
    after = report(
        scn(
            't.py::t[1]',
            'Prices',
            step('given', narr(lit('a price of '), ph('price'))),
            parameters=table(
                [('price', 'param'), ('weight', 'param')], ('t.py::t[1]', [3, 4])
            ),
        )
    )

    (changed,) = _delta(before, after).delta.scenarios

    assert [step_delta.change for step_delta in changed.steps] == ['modified']


def test_a_table_on_one_side_only_is_a_change() -> None:
    before = report(scn('t.py::t', 'Counts'))
    after = report(
        scn(
            't.py::t[1]',
            'Counts',
            parameters=table([('n', 'param')], ('t.py::t[1]', [1])),
        )
    )

    (changed,) = _delta(before, after).delta.scenarios

    assert (changed.change, changed.paired_by, changed.parameters) == (
        'changed',
        'identity',
        None,
    )


def test_a_cases_map_pairs_cases_of_a_grouped_scenario() -> None:
    before = report(
        scn('t.py::t[x]', 'T', parameters=table([('n', 'param')], ('t.py::t[x]', [1])))
    )
    after = report(
        scn('t.py::t[y]', 'T', parameters=table([('n', 'param')], ('t.py::t[y]', [2])))
    )

    (changed,) = _delta(
        before, after, _move('t.py::t', None, {'x': 'y'})
    ).delta.scenarios

    assert changed.paired_by == 'identity'
    assert changed.parameters is not None
    (case,) = changed.parameters.cases
    assert (case.before, case.after, case.paired_by) == (
        'x',
        'y',
        'rename-log',
    )


def test_a_cases_map_onto_a_grouped_case_that_stays_is_a_merge() -> None:
    before = report(
        scn(
            't.py::t[a]',
            'T',
            parameters=table(
                [('n', 'param')], ('t.py::t[a]', [1]), ('t.py::t[b]', [2])
            ),
        )
    )
    after = report(
        scn(
            't.py::t[b]',
            'T',
            parameters=table(
                [('n', 'param')], ('t.py::t[b]', [2]), ('t.py::t[c]', [3])
            ),
        )
    )

    result = _delta(before, after, _move('t.py::t', None, {'a': 'b'}))

    (changed,) = result.delta.scenarios
    assert changed.parameters is not None
    assert [(case.before, case.after) for case in changed.parameters.cases] == [
        ('a', None),
        ('b', 'b'),
        (None, 'c'),
    ]
    (warning,) = result.warnings
    assert '"t.py::t[a]", "t.py::t[b]" would all end at "t.py::t" case "b"' in warning


def test_a_cases_map_onto_a_per_case_scenario_that_stays_is_a_merge() -> None:
    before = report(_per_case('t.py::t[a]', 'Cases'), _per_case('t.py::t[b]', 'Cases'))
    after = report(_per_case('t.py::t[b]', 'Cases'), _per_case('t.py::t[c]', 'Cases'))

    result = _delta(before, after, _move('t.py::t', None, {'a': 'b'}))

    assert _pairs(result.delta) == [('t.py::t[b]', 't.py::t[b]')]
    assert _rows(result.delta) == [
        ('removed', 't.py::t[a]', None),
        ('added', None, 't.py::t[c]'),
    ]
    (warning,) = result.warnings
    assert '"t.py::t[a]", "t.py::t[b]" would all end at "t.py::t" case "b"' in warning


def test_two_cases_mapped_onto_one_are_a_merge() -> None:
    before = report(_per_case('t.py::t[a]', 'Cases'), _per_case('t.py::t[b]', 'Cases'))
    after = report(_per_case('t.py::u[c]', 'Cases'))

    result = _delta(before, after, _move('t.py::t', 't.py::u', {'a': 'c', 'b': 'c'}))

    assert _pairs(result.delta) == []
    (warning,) = result.warnings
    assert '"t.py::t[a]", "t.py::t[b]" would all end at "t.py::u" case "c"' in warning


def test_a_per_case_scenario_follows_its_base_and_case_through_the_log() -> None:
    before = report(_per_case('t.py::t[x]', 'Cases'))
    after = report(_per_case('t.py::u[y]', 'Cases'), _per_case('t.py::u[z]', 'Cases'))

    delta = _delta(before, after, _move('t.py::t', 't.py::u', {'x': 'y'})).delta

    assert _pairs(delta) == [('t.py::t[x]', 't.py::u[y]')]
    assert _rows(delta) == [('added', None, 't.py::u[z]')]


def test_a_per_case_scenario_whose_case_alone_is_mapped_pairs_by_rename_log() -> None:
    before = report(_per_case('t.py::t[x]', 'Cases', tags=['a']))
    after = report(_per_case('t.py::t[y]', 'Cases'))

    (changed,) = _delta(
        before, after, _move('t.py::t', None, {'x': 'y'})
    ).delta.scenarios

    assert (changed.paired_by, changed.changed_in) == ('rename-log', ('tags',))


def test_a_rename_log_merge_is_warned_and_pairs_nothing_through_it() -> None:
    before = report(scn('t.py::a', 'A'), scn('t.py::b', 'B'))
    after = report(scn('t.py::c', 'C'))

    result = _delta(
        before, after, _move('t.py::a', 't.py::c'), _move('t.py::b', 't.py::c')
    )

    assert [row[0] for row in _rows(result.delta)] == ['removed', 'removed', 'added']
    (warning,) = result.warnings
    assert '"t.py::c"' in warning


def test_each_side_carries_its_metadata_label_and_suites_in_order() -> None:
    before = report(
        scn('b.py::t', 'B'), scn('a.py::t', 'A'), scn('b.py::u', 'U'), sha='abc'
    )
    after = report(scn('c.py::t', 'C'))

    metadata = _delta(before, after, before_label='v1').delta.metadata

    assert metadata.before.metadata == before.metadata
    assert (metadata.before.label, metadata.before.suites) == ('v1', (('b',), ('a',)))
    assert (metadata.after.label, metadata.after.suites) == (None, (('c',),))
    assert (metadata.tools, metadata.timestamp) == (
        (Tool(role='builder', name='pytest-given', version='0.9.0'),),
        '2026-10-31T00:00:00+00:00',
    )


def test_identity_and_per_case_of_each_kind_of_scenario() -> None:
    plain = scn('t.py::t', 'Plain')
    grouped = scn(
        't.py::g[1]', 'Grouped', parameters=table([('n', 'param')], ('t.py::g[1]', [1]))
    )
    per_case = _per_case('t.py::p[1]', 'Per case')

    assert [scenario_identity(item) for item in (plain, grouped, per_case)] == [
        't.py::t',
        't.py::g',
        't.py::p[1]',
    ]
    assert [item.is_per_case for item in (plain, grouped, per_case)] == [
        False,
        False,
        True,
    ]


def test_unchanged_identity_pairs_name_identities_not_node_ids() -> None:
    before = report(
        scn('t.py::t[1]', 'T', parameters=table([('n', 'param')], ('t.py::t[1]', [1])))
    )

    assert _delta(before, before).delta.unchanged == (
        IdentityPair(before='t.py::t', after='t.py::t'),
    )


def test_a_removed_scenario_carries_its_before_side_only() -> None:
    (removed,) = _delta(report(scn('t.py::t', 'T')), report()).delta.scenarios

    assert removed == ScenarioDelta(change='removed', before=scn('t.py::t', 'T'))


def test_a_per_case_title_pairs_only_with_its_case_suffix() -> None:
    before = report(_per_case('t.py::t[b]', 'Cases'))
    after = report(_per_case('t.py::t[c]', 'Cases'))

    delta = _delta(before, after).delta

    assert _pairs(delta) == []
    assert _rows(delta) == [
        ('removed', 't.py::t[b]', None),
        ('added', None, 't.py::t[c]'),
    ]


def test_a_per_case_scenario_that_became_grouped_is_removed_and_added() -> None:
    before = report(_per_case('t.py::t[1]', 'Counts'))
    after = report(
        scn(
            't.py::t[1]',
            'Counts',
            parameters=table([('n', 'param')], ('t.py::t[1]', [1])),
        )
    )

    delta = _delta(before, after).delta

    assert _rows(delta) == [
        ('removed', 't.py::t[1]', None),
        ('added', None, 't.py::t'),
    ]


def test_a_moved_per_case_scenario_pairs_by_its_title() -> None:
    before = report(_per_case('a.py::t[x]', 'Cases'))
    after = report(_per_case('b.py::t[x]', 'Cases', tags=['moved']))

    (changed,) = _delta(before, after).delta.scenarios

    assert (changed.change, changed.paired_by) == ('changed', 'title')


def test_delta_side_lists_suites_first_seen() -> None:
    """Whole suites, each once, in the order the report first shows it."""
    before = report(
        scn('b.py::test_1', 'One', suite=['tests', 'b']),
        scn('a.py::test_2', 'Two', suite=['tests', 'a']),
        scn('b.py::test_3', 'Three', suite=['tests', 'b']),
    )
    result = _delta(before, report())
    assert result.delta.metadata.before.suites == (('tests', 'b'), ('tests', 'a'))
