"""The slugs the pytest recorder derives from its node IDs."""

from collections.abc import Sequence

from pytest_given import given, scenario, then, when
from pytest_given.model import (
    CaseId,
    CaseIdentity,
    Metadata,
    Narration,
    NodeId,
    ParameterCase,
    ParameterColumn,
    ParameterTable,
    ReportData,
    Scenario,
    Tool,
    scenario_identity,
)
from pytest_given.plugin.node_ids import with_slugs
from tests.ubiquitous_language import pg


def _meta() -> Metadata:
    return Metadata(
        project='p',
        timestamp='t',
        tools=(
            Tool(role='language', name='Python', version='3.14.0'),
            Tool(role='runner', name='pytest', version='8'),
            Tool(role='recorder', name='pytest-given', version='0'),
        ),
    )


def _scn(node_id: str) -> Scenario:
    """A plain scenario, or a per-case one where the node ID has a tail."""
    tail = node_id.find('[', node_id.find('::') + 1)
    if tail < 0:
        return Scenario(id=NodeId(node_id), narration=Narration(text='s'), suite=['m'])
    return Scenario(
        id=NodeId(node_id[:tail]),
        narration=Narration(text='s'),
        suite=['m'],
        case_identity=CaseIdentity(
            id=CaseId(node_id[tail + 1 : -1]), node_id=NodeId(node_id)
        ),
    )


def _grouped(node_id: str, *cases: str) -> Scenario:
    return Scenario(
        id=NodeId(node_id),
        narration=Narration(text='s'),
        suite=['m'],
        parameters=ParameterTable(
            columns=[ParameterColumn(id='x', name='x', kind='param')],
            cases=[
                ParameterCase(
                    id=CaseId(case), node_id=NodeId(f'{node_id}[{case}]'), values=['1']
                )
                for case in cases
            ],
        ),
    )


def build_scenario_slug_index(scenarios: Sequence[Scenario]) -> dict[str, str]:
    return {scenario_identity(s): s.slug for s in with_slugs(list(scenarios))}


@scenario(
    t'A {pg["Slug"].l} is the file and test name, gaining a case or directories '
    t'only to stay unique',
    tags=['spec/language-neutral-schema'],
)
def test_a_slug_gains_a_case_or_directories_only_to_stay_unique() -> None:
    with given(
        t'two {pg["Per-case scenario"]("per-case scenarios")} of one test, a test '
        t'beside them, and two tests named alike in two directories'
    ):
        scenarios = [
            _scn('pkg/test_pour.py::test_pour[water]'),
            _scn('pkg/test_pour.py::test_pour[fire]'),
            _scn('pkg/test_pour.py::test_drain'),
            _grouped('tests/a/test_x.py::test_y', '1'),
            _scn('tests/b/test_x.py::test_y'),
        ]
    with when(t'the {pg["Slug"].l.s} are written'):
        index = build_scenario_slug_index(scenarios)
    with then('the test beside them is its file and test name, without test_ and .py'):
        assert index['pkg/test_pour.py::test_drain'] == 'pour/drain'
    with then(t'each {pg["Per-case scenario"].l} adds its {pg["Case ID"].l}'):
        assert index['pkg/test_pour.py::test_pour[water]'] == 'pour/pour[water]'
        assert index['pkg/test_pour.py::test_pour[fire]'] == 'pour/pour[fire]'
    with then('the tests named alike each add their directory'):
        assert index['tests/a/test_x.py::test_y'] == 'a/x/y'
        assert index['tests/b/test_x.py::test_y'] == 'b/x/y'


def test_scenario_slug_strips_test_prefix_and_py_and_dir() -> None:
    rd = ReportData(
        metadata=_meta(),
        scenarios=[
            _scn('examples/hotel-booking/test_hotel_booking.py::test_complete_booking')
        ],
    )
    index = build_scenario_slug_index(rd.scenarios)
    assert index == {
        NodeId(
            'examples/hotel-booking/test_hotel_booking.py::test_complete_booking'
        ): 'hotel_booking/complete_booking',
    }


def test_scenario_slug_drops_parametrization_tail_when_unique() -> None:
    rd = ReportData(
        metadata=_meta(), scenarios=[_scn('pkg/test_pour.py::test_pour[water]')]
    )
    index = build_scenario_slug_index(rd.scenarios)
    assert index[NodeId('pkg/test_pour.py::test_pour[water]')] == 'pour/pour'


def test_scenario_slug_drops_a_tail_holding_a_double_colon() -> None:
    rd = ReportData(
        metadata=_meta(), scenarios=[_scn('pkg/test_ip.py::test_parse[::1]')]
    )
    index = build_scenario_slug_index(rd.scenarios)
    assert index[NodeId('pkg/test_ip.py::test_parse[::1]')] == 'ip/parse'


def test_scenario_slug_folds_unsafe_characters_in_the_path_too() -> None:
    """A `+` in a file or directory name would decode to a space in the
    fragment, as one in a parametrize tail would."""
    node_id = 'tests/c+d/test_a+b.py::test_x'
    rd = ReportData(metadata=_meta(), scenarios=[_scn(node_id)])
    assert build_scenario_slug_index(rd.scenarios)[NodeId(node_id)] == 'a-b/x'
    rd = ReportData(
        metadata=_meta(),
        scenarios=[_scn(node_id), _scn('tests/e/test_a+b.py::test_x')],
    )
    assert build_scenario_slug_index(rd.scenarios)[NodeId(node_id)] == 'c-d/a-b/x'


def test_scenario_slug_file_without_test_prefix_kept_verbatim() -> None:
    rd = ReportData(metadata=_meta(), scenarios=[_scn('checks.py::test_run')])
    index = build_scenario_slug_index(rd.scenarios)
    assert index[NodeId('checks.py::test_run')] == 'checks/run'


def test_scenario_slug_empty_report_is_empty() -> None:
    rd = ReportData(metadata=_meta())
    assert build_scenario_slug_index(rd.scenarios) == {}


def test_scenario_slug_duplicate_basename_gains_its_directory() -> None:
    """Two test files sharing a basename is an ordinary layout, not an error."""
    rd = ReportData(
        metadata=_meta(),
        scenarios=[
            _scn('a/test_booking.py::test_make'),
            _scn('b/test_booking.py::test_make'),
        ],
    )
    index = build_scenario_slug_index(rd.scenarios)
    assert index[NodeId('a/test_booking.py::test_make')] == 'a/booking/make'
    assert index[NodeId('b/test_booking.py::test_make')] == 'b/booking/make'


def test_a_fallback_slug_dodges_a_slug_settled_elsewhere() -> None:
    """`d/e/f/x` and `d/e/f/x.py` read the same at every depth, so both fall
    back to their node IDs — and `d/e/f/x` is the slug `d/e/test_f.py::test_x`
    already settled on."""
    rd = ReportData(
        metadata=_meta(),
        scenarios=[
            _scn('d/e/test_f.py::test_x'),
            _scn('e/test_f.py::test_x'),
            _scn('d/e/f/x'),
            _scn('d/e/f/x.py'),
        ],
    )
    index = build_scenario_slug_index(rd.scenarios)
    assert index[NodeId('d/e/test_f.py::test_x')] == 'd/e/f/x'
    assert index[NodeId('e/test_f.py::test_x')] == 'e/f/x'
    assert index[NodeId('d/e/f/x.py')] == 'd/e/f/x.py'
    assert index[NodeId('d/e/f/x')] == 'd/e/f/x-1'
    assert len(set(index.values())) == len(index)


def test_scenario_slug_escalates_only_as_far_as_it_must() -> None:
    """Directories come back one level at a time, and only for the colliding
    scenarios — a scenario that is already unique keeps its short slug."""
    rd = ReportData(
        metadata=_meta(),
        scenarios=[
            _scn('t/u/a/test_x.py::test_y'),
            _scn('t/v/a/test_x.py::test_y'),
            _scn('other/test_z.py::test_w'),
        ],
    )
    index = build_scenario_slug_index(rd.scenarios)
    assert index[NodeId('t/u/a/test_x.py::test_y')] == 'u/a/x/y'
    assert index[NodeId('t/v/a/test_x.py::test_y')] == 'v/a/x/y'
    assert index[NodeId('other/test_z.py::test_w')] == 'z/w'


def test_scenario_slug_fallback_stays_fragment_safe() -> None:
    """The fallback is still addressed as `#scenario=<slug>`, so it may not
    hand back characters `_fragment_safe` exists to remove — a `+` there
    decodes to a space and the deep link silently misses."""
    rd = ReportData(
        metadata=_meta(),
        scenarios=[_scn('test_x.py::test_y[a+b]'), _scn('test_x.py::test_y[a-b]')],
    )
    index = build_scenario_slug_index(rd.scenarios)
    for slug in index.values():
        assert not set(slug) & set('+&=# ')


def test_scenario_slug_fallback_separates_ids_that_fold_together() -> None:
    """Two node IDs differing only in a character the fold removes are still
    told apart, and which one gets which slug does not depend on the order the
    report lists them in."""
    ids = ['test_x.py::test_y[a+b]', 'test_x.py::test_y[a-b]']
    forward = build_scenario_slug_index([_scn(i) for i in ids])
    reverse = build_scenario_slug_index([_scn(i) for i in reversed(ids)])
    assert len(set(forward.values())) == 2
    assert forward == reverse


def test_scenario_slug_falls_back_to_the_node_id_when_paths_cannot_separate() -> None:
    """`test_x.py` beside `x.py` in one directory reads the same at every
    depth; the node ID is the only thing left that is unique."""
    rd = ReportData(
        metadata=_meta(),
        scenarios=[_scn('a/test_x.py::test_y'), _scn('a/x.py::test_y')],
    )
    index = build_scenario_slug_index(rd.scenarios)
    assert index[NodeId('a/test_x.py::test_y')] == 'a/test_x.py::test_y'
    assert index[NodeId('a/x.py::test_y')] == 'a/x.py::test_y'
