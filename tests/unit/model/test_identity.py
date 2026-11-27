"""A scenario's identity fields, its shown title, and the checks reading a
report runs on them."""

import dataclasses

import pytest

from pytest_given.model import (
    CaseId,
    CaseIdentity,
    ColumnId,
    Narration,
    NodeId,
    ParameterCase,
    ParameterColumn,
    ParameterTable,
    PytestGivenError,
    ReportData,
    Scenario,
    case_node_ids,
    report_from_dict,
    report_to_dict,
    scenario_identity,
    shown_title,
    slug_problem,
)
from tests.unit.delta.builders import meta


def _case(case: str, base: str = 't.py::test_y') -> CaseIdentity:
    return CaseIdentity(id=CaseId(case), node_id=NodeId(f'{base}[{case}]'))


def _scenario(
    slug: str,
    *,
    scenario_id: str = 't.py::test_y',
    case: CaseIdentity | None = None,
    parameters: ParameterTable | None = None,
) -> Scenario:
    return Scenario(
        id=NodeId(scenario_id),
        narration=Narration(text='Brew'),
        suite=['t'],
        case_identity=case,
        slug=slug,
        parameters=parameters,
    )


def _table(*cases: str) -> ParameterTable:
    return ParameterTable(
        columns=[ParameterColumn(id='x', name='x', kind='param')],
        cases=[
            ParameterCase(
                id=CaseId(case), node_id=NodeId(f't.py::test_y[{case}]'), values=['1']
            )
            for case in cases
        ],
    )


def _read(*scenarios: Scenario) -> ReportData:
    return report_from_dict(
        report_to_dict(ReportData(metadata=meta(), scenarios=list(scenarios)))
    )


def test_a_grouped_scenarios_identity_is_its_id() -> None:
    grouped = _scenario('y', parameters=_table('1', '2'))

    assert scenario_identity(grouped) == 't.py::test_y'
    assert case_node_ids(grouped) == ('t.py::test_y[1]', 't.py::test_y[2]')


def test_a_per_case_scenarios_identity_is_its_case_node_id() -> None:
    per_case = _scenario('y[hot]', case=_case('hot'))

    assert per_case.is_per_case
    assert scenario_identity(per_case) == 't.py::test_y[hot]'
    assert case_node_ids(per_case) == ('t.py::test_y[hot]',)


def test_the_shown_title_appends_the_case_id_on_a_per_case_scenario_only() -> None:
    assert shown_title(_scenario('y[hot]', case=_case('hot'))).text == 'Brew [hot]'
    assert shown_title(_scenario('y')).text == 'Brew'


def test_identity_fields_round_trip() -> None:
    per_case = _scenario('y[hot]', case=_case('hot'))
    grouped = _scenario('z', scenario_id='t.py::test_z', parameters=_table('1'))

    assert _read(per_case, grouped).scenarios == [per_case, grouped]


def test_a_report_repeating_a_slug_is_refused() -> None:
    with pytest.raises(PytestGivenError, match=r"scenarios: .*slug 'y'"):
        _read(_scenario('y'), _scenario('y', scenario_id='u.py::test_y'))


def test_a_report_repeating_a_scenario_identity_is_refused() -> None:
    with pytest.raises(PytestGivenError, match=r"scenarios: .*'t.py::test_y\[1\]'"):
        _read(
            _scenario('a', case=_case('1')),
            _scenario('b', case=_case('1')),
        )


@pytest.mark.parametrize(
    'slug', ['', 'a&b', 'a b', 'a#b', 'a=b', 'a+b', 'a%20b', 'a\tb']
)
def test_a_report_with_an_unsafe_slug_is_refused(slug: str) -> None:
    assert slug_problem(slug) is not None
    with pytest.raises(PytestGivenError, match='slug'):
        _read(_scenario(slug))


def test_a_slug_holding_brackets_slashes_and_colons_is_safe() -> None:
    assert slug_problem('a/x/y[1-2]:z') is None


def test_a_report_repeating_a_case_id_in_one_table_is_refused() -> None:
    with pytest.raises(PytestGivenError, match=r"case ID '1'"):
        _read(_scenario('y', parameters=_table('1', '1')))


@pytest.mark.parametrize('segment', ['cart \u203a Cart', ''])
def test_report_refuses_suite_segment_with_separator(segment: str) -> None:
    """A `#suite=` link joins the segments with `SUITE_SEP`, so a segment
    holding it or holding nothing could not be told apart."""
    scenario = dataclasses.replace(_scenario('y'), suite=['cart', segment])
    with pytest.raises(PytestGivenError, match='suite'):
        _read(scenario)


def test_report_refuses_empty_suite() -> None:
    with pytest.raises(PytestGivenError, match='suite'):
        _read(dataclasses.replace(_scenario('y'), suite=[]))


def _columns(*columns: tuple[str, str]) -> ParameterTable:
    return ParameterTable(
        columns=[
            ParameterColumn(id=ColumnId(column_id), name=column_id, kind=kind)
            for column_id, kind in columns
        ],
        cases=[
            ParameterCase(
                id=CaseId('1'),
                node_id=NodeId('t.py::test_y[1]'),
                values=['1'] * len(columns),
            )
        ],
    )


def test_report_refuses_repeated_column_id() -> None:
    """A placeholder and a row hover find their column by ID."""
    with pytest.raises(PytestGivenError, match=r"column ID 'x' repeats"):
        _read(_scenario('y', parameters=_columns(('x', 'param'), ('x', 'derived'))))


@pytest.mark.parametrize('column_id', ['derived:0', 'attachment:1'])
def test_report_refuses_reserved_prefix_on_param_column(column_id: str) -> None:
    with pytest.raises(PytestGivenError, match='reserved'):
        _read(_scenario('y', parameters=_columns((column_id, 'param'))))
