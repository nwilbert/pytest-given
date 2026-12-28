import json
import platform
import re
import textwrap
from importlib.metadata import version
from pathlib import Path

import pytest

from pytest_given import attach, given, scenario, then, when
from pytest_given.model import REPORT_SCHEMA_VERSION, JsonObject, report_from_dict
from pytest_given.plugin import session
from pytest_given.report import build_coverage_records, sink_format
from pytest_given.report.story_view import CoverageRecord
from tests.ubiquitous_language import adopt_pytest_given, pg

# --- Capture to report: the basic shapes ---


@scenario(
    t'A {pg["scenario"]} reaches the {pg["report"]} with its {pg["tag"].s} '
    t'and {pg["term ref"].s}',
    stories=adopt_pytest_given,
)
def test_a_scenario_reaches_the_report_with_its_tags_and_term_refs(pytester, tmp_path):
    with given(
        t'a {pg["scenario"]} with a {pg["tag"]}, whose {pg["step"]} names a '
        t'{pg["glossary"]} term'
    ):
        suite = """
            from pytest_given import Glossary, scenario, given, when, then

            g = Glossary()
            guest = g.actor('Guest')

            @scenario("Check in", tags=["smoke"])
            def test_check_in():
                with given(t"a {guest} at the desk"):
                    keys = 0
                with when("the desk hands over a key"):
                    keys += 1
                with then("the guest holds one key"):
                    assert keys == 1
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['write']
    ):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('the test passes'):
        result.assert_outcomes(passed=1)
    with then(
        t'the {pg["scenario"]} carries its title, its {pg["tag"]} and its '
        t'three {pg["step"].s}'
    ):
        s = json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0]
        assert s['narration']['text'] == 'Check in'
        assert s['tags'] == ['smoke']
        assert [step['phase'] for step in s['steps']] == ['given', 'when', 'then']
    with then(t'the given {pg["step"]} holds a {pg["term ref"]} to the term'):
        parts = s['steps'][0]['narration']['parts']
        assert [part['term_id'] for part in parts if 'term_id' in part] == ['guest']


@scenario(
    t'A JSON {pg["report"]} records its kind and the schema version of its shape',
    tags=['delta', 'spec/delta-report'],
)
def test_the_json_report_records_its_kind_and_schema_version(pytester, tmp_path):
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(
            """
            from pytest_given import scenario, when

            @scenario("Versioned")
            def test_versioned():
                with when("it runs"):
                    pass
            """
        )
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then(
        t"the {pg['report']}'s `metadata.kind` is `report` and its "
        t"`metadata.schema_version` is this pytest-given's `REPORT_SCHEMA_VERSION`"
    ):
        result.assert_outcomes(passed=1)
        metadata = json.loads(json_path.read_text(encoding='utf-8'))['metadata']
        assert (metadata['kind'], metadata['schema_version']) == (
            'report',
            REPORT_SCHEMA_VERSION,
        )


def test_report_metadata_lists_python_pytest_and_pytest_given(pytester, tmp_path):
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("Runs")
        def test_runs():
            with when("it runs"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'

    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(passed=1)

    metadata = json.loads(json_path.read_text(encoding='utf-8'))['metadata']
    assert metadata['tools'] == [
        {'role': 'language', 'name': 'Python', 'version': platform.python_version()},
        {'role': 'runner', 'name': 'pytest', 'version': pytest.__version__},
        {
            'role': 'recorder',
            'name': 'pytest-given',
            'version': version('pytest-given'),
        },
    ]


def test_nested_steps(pytester, tmp_path):
    """Nested context managers produce nested steps."""
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("Nested test")
        def test_nested():
            with when("outer"):
                with when("inner"):
                    pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    steps = data['scenarios'][0]['steps']
    assert len(steps) == 1
    assert steps[0]['narration']['text'] == 'outer'
    assert len(steps[0]['children']) == 1
    assert steps[0]['children'][0]['narration']['text'] == 'inner'


def test_failed_scenario(pytester, tmp_path):
    """A failing assertion is captured in the step error."""
    pytester.makepyfile(
        """
        from pytest_given import scenario, then

        @scenario("Failing test")
        def test_fail():
            with then("this fails"):
                assert 1 == 2
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(failed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    s = data['scenarios'][0]
    assert s['status'] == 'failed'
    error = s['error']
    assert error is not None
    assert isinstance(error['frames'], list)
    assert error['frames'], 'expected at least one frame'
    user_frames = [f for f in error['frames'] if not f['is_internal']]
    assert any(f['func'] == 'test_fail' for f in user_frames), (
        f'expected a user frame for test_fail, got {error["frames"]!r}'
    )
    assert error['error_tail'] is not None
    assert 'assert 1 == 2' in error['error_tail']


def _failing_scenario_error(pytester, tmp_path, *extra):
    pytester.makepyfile(
        """
        from pytest_given import scenario, then

        @scenario("Failing test")
        def test_fail():
            with then("this fails"):
                assert 1 == 2
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}', *extra)
    result.assert_outcomes(failed=1)
    return json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0]['error']


def test_internal_frames_dropped_by_default(pytester, tmp_path):
    """The pluggy/_pytest/decorator frames are filtered before getrepr, so they
    never reach the JSON — only user frames survive."""
    error = _failing_scenario_error(pytester, tmp_path)
    assert error['frames'], 'expected the user frame to survive'
    assert all(not f['is_internal'] for f in error['frames']), (
        f'expected only user frames, got {error["frames"]!r}'
    )
    assert any(f['func'] == 'test_fail' for f in error['frames'])


def test_given_all_frames_retains_internal_frames(pytester, tmp_path):
    """--given-all-frames skips the pre-filter, so internal frames ride in the
    JSON classified as is_internal=True for the renderer's toggle."""
    error = _failing_scenario_error(pytester, tmp_path, '--given-all-frames')
    assert any(f['is_internal'] for f in error['frames']), (
        f'expected internal frames to be retained, got {error["frames"]!r}'
    )
    assert any(f['func'] == 'test_fail' for f in error['frames'])


_CHAINED_FAILURE = """
    from pytest_given import scenario, then

    @scenario('Chained failure')
    def test_chained():
        with then('the values agree'):
            try:
                raise ValueError('the cause')
            except ValueError as cause:
                raise AssertionError('the actual error') from cause
"""


@scenario(
    t'A chained failure reports the frames of its own error, and its cause apart',
    tags=['validation'],
)
def test_chained_failure_keeps_the_frames_of_its_own_error(pytester, tmp_path):
    """`getrepr` chains by default: a `raise … from …` renders the cause's
    block first. The error's frames must be its own, not its cause's — the
    Markdown's failure location reads them."""
    with given(t'a {pg["scenario"]} failing through a cause'):
        pytester.makepyfile(_CHAINED_FAILURE)
        json_path = tmp_path / 'report.json'
    with when('the suite fails and the report is written'):
        result = pytester.runpytest(f'--given-report={json_path}')
        result.assert_outcomes(failed=1)
        error = json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0][
            'error'
        ]
    with then("the error's frames hold the line that raised it"):
        [frame] = error['frames']
        assert 'the actual error' in frame['code']
        assert error['error_tail'] == 'E   AssertionError: the actual error'
    with then('the cause is reported apart, with the sentence leading on to the error'):
        [cause] = error['causes']
        assert cause['error_tail'] == 'E   ValueError: the cause'
        assert cause['connector'].startswith('The above exception was the direct')


_FAILURE_CAUSED_INSIDE_PYTEST_GIVEN = """
    from pytest_given import PytestGivenError, scenario, then

    @scenario('Caused inside pytest-given')
    def test_chained():
        with then('the title reads'):
            try:
                scenario(3)
            except PytestGivenError as cause:
                raise AssertionError('the actual error') from cause
"""


@pytest.mark.parametrize(
    ('flags', 'internal'), [((), False), (('--given-all-frames',), True)]
)
def test_a_causes_internal_frames_follow_the_all_frames_flag(
    pytester, tmp_path, flags, internal
):
    pytester.makepyfile(_FAILURE_CAUSED_INSIDE_PYTEST_GIVEN)
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}', *flags).assert_outcomes(failed=1)
    [cause] = json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0][
        'error'
    ]['causes']
    assert any(frame['func'] == 'test_chained' for frame in cause['frames'])
    assert any(frame['is_internal'] for frame in cause['frames']) is internal


_AUTHORING_MISTAKES = """
    from pytest_given import Glossary, given, scenario, when

    g = Glossary()
    g.actor('Guest')

    @scenario('nested across phases')
    def test_nest():
        with given('a machine'):
            with when('it brews'):
                pass

    @scenario('a mistyped term')
    def test_lookup():
        with given('a guest'):
            g['Gust']
"""


@scenario(
    t"A {pg['scenario']} failing on a pytest-given refusal points pytest's "
    t'one-line traceback at the test, not at pytest-given',
    tags=['validation'],
)
def test_refusal_frame_points_at_the_test(pytester: pytest.Pytester) -> None:
    with given('a suite that nests across phases and mistypes a term'):
        pytester.makepyfile(_AUTHORING_MISTAKES)
        attach('suite', _AUTHORING_MISTAKES)
    with when("the suite runs with pytest's one-line tracebacks"):
        result = pytester.runpytest('--tb=line')
    with then('both scenarios fail'):
        result.assert_outcomes(failed=2, errors=1)
    with then("each failure's line is in the test module"):
        crash_lines = [
            line
            for line in result.stdout.lines
            if re.search(r'test_refusal_frame_points_at_the_test\.py:\d+: ', line)
        ]
        assert any('Cannot nest' in line for line in crash_lines)
        assert any('Gust' in line for line in crash_lines)


_CLASS_ABOVE_FUNCTION = """
    from pytest_given import scenario, then

    class TestX:
        @scenario('Method declared first')
        def test_m(self):
            with then('it passes'):
                assert True

    @scenario('Function declared second')
    def test_f():
        with then('it passes'):
            assert True
"""


@scenario(
    t'The {pg["report"]} lists {pg["scenario"]}s by file, then by line, '
    t'whatever order pytest ran them in',
    tags=['spec/xdist-reports'],
)
def test_the_report_lists_scenarios_by_file_and_line(pytester, tmp_path):
    with given('test_b.py with one scenario'):
        pytester.makepyfile(
            test_b="""
                from pytest_given import scenario, then

                @scenario('In the second file')
                def test_g():
                    with then('it passes'):
                        assert True
            """
        )
    with given('test_a.py with a scenario method above a scenario function'):
        pytester.makepyfile(test_a=_CLASS_ABOVE_FUNCTION)
    with when('the suite runs with test_b.py named before test_a.py'):
        json_path = tmp_path / 'report.json'
        pytester.runpytest('test_b.py', 'test_a.py', f'--given-report={json_path}')
        scenarios = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
    with then("test_a.py's scenarios come first, in the order the file declares them"):
        assert [scenario['id'] for scenario in scenarios] == [
            'test_a.py::TestX::test_m',
            'test_a.py::test_f',
            'test_b.py::test_g',
        ]


def test_a_reordering_plugin_leaves_the_order_of_shared_lines(pytester, tmp_path):
    pytester.makeconftest(
        """
        def pytest_collection_modifyitems(items):
            items.reverse()
        """
    )
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, then

        @scenario('Case', group_parametrized=False)
        @pytest.mark.parametrize('n', [1, 2, 3])
        def test_case(n):
            with then('it passes'):
                assert n
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(passed=3)
    scenarios = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
    assert [s['case_identity']['node_id'].split('::')[1] for s in scenarios] == [
        'test_case[1]',
        'test_case[2]',
        'test_case[3]',
    ]


def test_an_item_a_plugin_adds_after_collection_sorts_last_among_ties(
    pytester, tmp_path
):
    pytester.makeconftest(
        """
        import pytest

        def pytest_collection_modifyitems(items):
            items.insert(0, pytest.Function.from_parent(
                items[0].parent, name='test_case[added]', callobj=items[0].obj,
            ))
        """
    )
    pytester.makepyfile(
        """
        from pytest_given import scenario, then

        @scenario('Case')
        def test_case():
            with then('it passes'):
                assert True
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(passed=2)
    scenarios = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
    assert [scenario['id'].split('::')[1] for scenario in scenarios] == [
        'test_case',
        'test_case[added]',
    ]


@scenario(t'A test without `@scenario` stays out of the {pg["report"]}')
def test_unannotated_test_not_in_report(pytester, tmp_path):
    with given('a suite whose only test is undecorated'):
        pytester.makepyfile(
            """
            def test_plain():
                assert True
            """
        )
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('the test itself passes'):
        result.assert_outcomes(passed=1)
    with then(t'the {pg["report"]} holds no {pg["scenario"]}'):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        assert len(data['scenarios']) == 0


# --- Attachments ---


def test_attachment_in_report(pytester, tmp_path):
    """Attachments on steps appear in the JSON."""
    pytester.makepyfile(
        """
        from pytest_given import scenario, then, attach

        @scenario("Attach test")
        def test_attach():
            with then("check"):
                attach("my log", "log content")
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    att = data['scenarios'][0]['steps'][0]['attachments']
    assert len(att) == 1
    assert att[0]['label'] == 'my log'


def test_attach_outside_a_step_fails_the_test(pytester, tmp_path):
    """Attaching from the test body, before any step is open, fails loudly.

    The payload has no step to bind to, and the report would otherwise come out
    complete-looking with the attachment silently missing.
    """
    pytester.makepyfile(
        """
        from pytest_given import scenario, then, attach

        @scenario("Attach test")
        def test_attach():
            attach("my log", "log content")
            with then("check"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(failed=1, errors=1)
    result.stdout.fnmatch_lines(['*no step is open*'])
    assert not json_path.exists()


# --- Step fixtures grafted into the scenario ---


@scenario(
    t'A {pg["step fixture"]} is {pg["Graft"]("grafted")} in as a given {pg["step"]}',
    stories=adopt_pytest_given,
)
def test_step_fixture_appears_as_given_step(pytester, tmp_path):
    with given(t'a {pg["scenario"]} consuming a {pg["step fixture"]}'):
        suite = """
            import pytest
            from pytest_given import scenario, given, then

            @pytest.fixture
            @given("a prepared value")
            def value():
                return 42

            @scenario("Fixture test")
            def test_fixture(value):
                with then(f"value is {value}"):
                    assert value == 42
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['graft']
    ):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('the test passes'):
        result.assert_outcomes(passed=1)
    with then(t'the {pg["step"]} from the fixture leads the recorded steps'):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        steps = data['scenarios'][0]['steps']
        assert steps[0]['phase'] == 'given'
        assert steps[0]['narration']['text'] == 'a prepared value'


@scenario(
    t'A {pg["scenario"]} is timed from past its {pg["step fixture"]} setup',
)
def test_a_scenario_is_timed_from_past_its_step_fixture_setup(pytester, tmp_path):
    with given(t'a {pg["scenario"]} whose {pg["step fixture"]} takes half a second'):
        suite = """
            import time
            import pytest
            from pytest_given import scenario, given, then

            @pytest.fixture
            @given("a slow arrangement")
            def slow():
                time.sleep(0.5)
                return 1

            @scenario("Quick body")
            def test_quick(slow):
                with then("it is one"):
                    assert slow == 1
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('the test passes'):
        result.assert_outcomes(passed=1)
    with then('the recorded duration leaves out the half second of setup'):
        scenario_ = json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0]
        assert scenario_['duration_ms'] < 500


# --- Parametrize capture and the parameter table ---


@scenario(
    t'The {pg["case"].s} of a {pg["parametrized scenario"]} become one '
    t'{pg["scenario"]} with a {pg["parameter table"]}',
    tags=['parametrization'],
    stories=adopt_pytest_given,
)
def test_parametrized_test_as_table(pytester, tmp_path):
    with given(t'a {pg["parametrized scenario"]} over two {pg["case"].s}'):
        suite = """
            import pytest
            from pytest_given import scenario, given, when, then

            @scenario("Param test", tags=["math"])
            @pytest.mark.parametrize("a,b,expected", [(1, 2, 3), (2, 3, 5)])
            def test_add(a, b, expected):
                with given(t"a={a} and b={b}"):
                    pass
                with then(t"sum is {expected}"):
                    assert a + b == expected
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['group']
    ):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('both cases pass'):
        result.assert_outcomes(passed=2)
    with then(t'the two runs collapse into one {pg["scenario"]}'):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        assert len(data['scenarios']) == 1
        s = data['scenarios'][0]
        assert s['narration']['text'] == 'Param test'
    with then(t'the {pg["parameter table"]} holds a param column per argument'):
        assert s['parameters'] is not None
        columns = s['parameters']['columns']
        assert [c['name'] for c in columns] == ['a', 'b', 'expected']
        assert all(c['kind'] == 'param' for c in columns)
        assert all(c['id'] == c['name'] for c in columns)
    with then(t"it holds one row per {pg['case']}, with that row's values"):
        assert len(s['parameters']['cases']) == 2
        assert s['parameters']['cases'][0]['values'] == ['1', '2', '3']
        assert s['parameters']['cases'][0]['status'] == 'passed'
        assert s['parameters']['cases'][1]['values'] == ['2', '3', '5']
    with then('the grouped steps carry a placeholder per matching name'):
        given_parts = s['steps'][0]['narration']['parts']
        assert [p['name'] for p in given_parts if 'name' in p] == ['a', 'b']
        then_parts = s['steps'][1]['narration']['parts']
        assert [p['name'] for p in then_parts if 'name' in p] == ['expected']


@scenario(
    t'A {pg["parameter table"]} names its rows by their {pg["case ID"].s} '
    t'when any is custom',
    tags=['parametrization', 'spec/parameter-table-case-ids'],
)
@pytest.mark.parametrize(
    ('first_case', 'id_column'),
    [
        ('pytest.param(20, False, id="touching-edges")', 'shown'),
        ('(20, False)', 'omitted'),
    ],
)
def test_a_parameter_table_names_its_rows_by_their_case_ids(
    pytester, tmp_path, first_case, id_column
):
    with given(
        t'a {pg["parametrized scenario"]} whose first {pg["case"]} is written '
        t'{first_case}, the other left to pytest'
    ):
        suite = f"""
            import pytest
            from pytest_given import scenario, then

            @scenario("Bookings clash")
            @pytest.mark.parametrize("start, clashes", [{first_case}, (19, True)])
            def test_overlap(start, clashes):
                with then(t"a booking from {{start}} clashes: {{clashes}}"):
                    assert (start < 20) == clashes
            """
        pytester.makepyfile(suite)
        md_path = tmp_path / 'report.md'
    with when('the suite runs with a Markdown `--given-report`'):
        result = pytester.runpytest(f'--given-report={md_path}')
        md = md_path.read_text(encoding='utf-8')
    with then('both cases pass'):
        result.assert_outcomes(passed=2)
    with then(t'the {pg["parameter table"]} case ID column is {id_column}'):
        header = next(line for line in md.splitlines() if 'start | clashes' in line)
        assert header.startswith('| case ID |') == (id_column == 'shown')
    with then(
        t'a shown column puts the custom {pg["case ID"]} beside the generated one'
    ):
        assert id_column == 'omitted' or (
            '| touching-edges | 20 | false |' in md and '| 19-True | 19 | true |' in md
        )


def test_generated_case_ids_leave_the_table_without_an_id_column(pytester, tmp_path):
    result, scenario_json = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("Bookings clash")
        @pytest.mark.parametrize("start", [19, 20], ids=[None, None])
        def test_overlap(start):
            with then(t"a booking from {start}"):
                pass
        """,
    )
    result.assert_outcomes(passed=2)
    assert not any(case['custom_id'] for case in scenario_json['parameters']['cases'])


def test_parametrized_non_json_values_are_captured_as_str(pytester, tmp_path):
    """Non-JSON-primitive parametrize values (dates, objects) must not crash
    the JSON sink; they are captured as their str() while primitives keep
    their type."""
    pytester.makepyfile(
        """
        from datetime import date
        import pytest
        from pytest_given import scenario, then

        @scenario("Date param")
        @pytest.mark.parametrize("day,fee", [(date(2026, 3, 15), 0)])
        def test_fee(day, fee):
            with then(t"the fee on {day} is {fee}"):
                assert fee == 0
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    cases = data['scenarios'][0]['parameters']['cases']
    assert cases[0]['values'] == ['2026-03-15', '0']


def test_indirect_parametrize_narrates_the_fixture_value(pytester, tmp_path):
    """Comparing the narration against `callspec.params` instead would accuse a
    faithful interpolation of rebinding the name — with no local to rename,
    since the name is the fixture's argname."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, when

        @pytest.fixture
        def cup_size(request):
            return request.param * 2

        @scenario("Brew indirectly")
        @pytest.mark.parametrize("cup_size", [200, 350], indirect=True)
        def test_brew(cup_size):
            with when(t"it brews {cup_size} ml"):
                assert cup_size > 0
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    assert 'report not written' not in result.stdout.str()
    data = json.loads(json_path.read_text(encoding='utf-8'))
    cases = data['scenarios'][0]['parameters']['cases']
    # The cell holds the test argument as printed, so row hover substitutes the
    # value the step actually narrated.
    assert [c['values'] for c in cases] == [['400'], ['700']]


def test_a_mutated_parametrize_value_is_captured_as_it_was_at_setup(pytester, tmp_path):
    """Parametrize values are read again at session finish, after a test body
    may have mutated one in place."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given, when

        @scenario("Fill a cart")
        @pytest.mark.parametrize("cart", [['latte'], ['mocha']])
        def test_cart(cart):
            with given(t"a cart holding {cart}"):
                pass
            with when("a cup is added"):
                cart.append('cup')
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    assert 'report not written' not in result.stdout.str()
    data = json.loads(json_path.read_text(encoding='utf-8'))
    cases = data['scenarios'][0]['parameters']['cases']
    assert [c['values'] for c in cases] == [["['latte']"], ["['mocha']"]]


@scenario(
    t'A {pg["parameter table"]} shows a value as it was before the test changed '
    t'something inside it',
    tags=['parametrization'],
)
def test_a_value_changed_in_its_nested_contents_is_shown_as_it_was_at_setup(
    pytester, tmp_path
):
    """The given annotation has rendered the value before the test body runs, so
    a later state in the cell would also read as a rebound name."""
    with given(
        t'a {pg["parametrized scenario"]} whose {pg["given annotation"]} shows an '
        t'order, and whose body adds an item to the list in that order'
    ):
        suite = """
            from typing import Annotated

            @scenario('Ordering')
            @pytest.mark.parametrize('order', [{'items': []}, {'items': ['mocha']}])
            def test_order(
                order: Annotated[dict, given(lambda order: t'the order {order}')],
            ):
                with then('it takes another item'):
                    order['items'].append('latte')
            """
        attach('suite', textwrap.dedent(suite).strip())
    with when('the suite runs with a JSON `--given-report`'):
        result, grouped = _run_one_scenario(pytester, tmp_path, suite)
        result.assert_outcomes(passed=2)
    with then('the table shows the orders without the added item'):
        rows = [case['values'] for case in grouped['parameters']['cases']]
        assert rows == [["{'items': []}"], ["{'items': ['mocha']}"]]
    with then(t'the given {pg["step"]} points at their column'):
        assert _first_step_text(grouped) == 'the order {order}'


# --- Report writing is all-or-nothing ---


@scenario(
    t'A refusal on a run that writes no {pg["report"]} does not claim one was skipped',
    tags=['validation'],
)
def test_a_grouping_error_without_sinks_does_not_say_report_not_written(pytester):
    """Grouping runs on every session, so a bare `pytest` can be refused with no
    sink configured. Saying "report not written" there names an outcome the run
    was never heading for."""
    with given('a suite whose narration varies across parametrize cases'):
        suite = """
            import pytest
            from pytest_given import scenario, when

            @scenario("Brew")
            @pytest.mark.parametrize("cup_size", [200, 350])
            def test_brew(cup_size):
                with when(f"it brews {cup_size} ml"):
                    assert cup_size > 0
            """
        pytester.makepyfile(suite)
    with when('the suite runs with no --given-* output flag'):
        result = pytester.runpytest()
    with then('the refusal is reported without claiming a report was skipped'):
        assert 'scenario refused' in result.stdout.str()
        assert 'varies across parametrize cases' in result.stdout.str()
        assert 'report not written' not in result.stdout.str()


@scenario(
    t"A refused run discards the previous run's {pg['report']}",
    tags=['validation'],
)
def test_a_grouping_error_discards_the_previous_report(pytester, tmp_path):
    """The run writes no sink because the report would be false — but the sink
    from the last run is still on disk, and a reader who opens it (or a CI step
    that publishes it) gets a report that looks current and says nothing about
    the failure."""
    with given('a suite whose narration varies across parametrize cases'):
        suite = """
            import pytest
            from pytest_given import scenario, when

            @scenario("Brew")
            @pytest.mark.parametrize("cup_size", [200, 350])
            def test_brew(cup_size):
                with when(f"it brews {cup_size} ml"):
                    assert cup_size > 0
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
    with given(t'a {pg["report"]} on disk from a previous run'):
        json_path = tmp_path / 'report.json'
        html_path = tmp_path / 'report.html'
        json_path.write_text('{"stale": true}')
        html_path.write_text('<html>stale</html>')
    with when('the suite runs with those output flags'):
        result = pytester.runpytest(
            f'--given-report={json_path}', f'--given-report={html_path}'
        )
    with then('the run says no report was written, naming the file'):
        assert 'report not written' in result.stdout.str()
        assert 'report.json' in result.stdout.str()
    with then('the stale files are gone rather than left reading as current'):
        assert not json_path.exists()
        assert not html_path.exists()


@scenario(
    t'A pytest-given refusal fails the run and writes no {pg["report"]}, also '
    t'where pytest counts the test as an expected failure',
    tags=['validation'],
)
def test_a_refusal_under_xfail_fails_the_run_and_writes_no_report(pytester, tmp_path):
    with given(
        t'a {pg["scenario"]} marked xfail that attaches outside every {pg["step"]}'
    ):
        suite = """
            import pytest
            from pytest_given import attach, scenario

            @scenario("Attaches too early")
            @pytest.mark.xfail(reason="planned")
            def test_early():
                attach("log", "too early")
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('pytest counts the test xfailed, and the run fails all the same'):
        result.assert_outcomes(xfailed=1, errors=1)
        assert result.ret == pytest.ExitCode.TESTS_FAILED
    with then(
        t'no {pg["report"]} is written, and the summary names the test and '
        t'what pytest-given refused'
    ):
        assert not json_path.exists()
        result.stdout.fnmatch_lines(
            [
                '*pytest-given: report not written*',
                'these tests raised a PytestGivenError*',
                '*::test_early: *no step is open*',
            ]
        )


def test_a_refusal_hidden_by_a_passing_rerun_fails_the_run(pytester, tmp_path):
    """Every attempt that refuses is kept: the last attempt alone passed, and
    the report would show a scenario recorded without the attachment."""
    pytester.makepyfile(
        """
        from pytest_given import attach, scenario, then

        attempts = []

        @scenario("Flaky")
        def test_flaky():
            attempts.append(1)
            if len(attempts) < 3:
                attach("log", "too early")
            with then("ok"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest('--reruns=2', f'--given-report={json_path}')
    assert result.parseoutcomes() == {'passed': 1, 'rerun': 2, 'errors': 1}
    assert not json_path.exists()
    output = result.stdout.str()
    assert output.count('::test_flaky: ') == 1


def test_a_refusal_in_a_plain_test_fails_a_run_with_no_sink(pytester):
    """pytest-given's own error is a mistake in using it wherever it is raised,
    so a test without @scenario counts too."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario

        @pytest.mark.xfail
        def test_plain():
            scenario(3)
        """
    )
    result = pytester.runpytest()
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(
        ['*pytest-given: scenario refused*', '*::test_plain: *']
    )


@scenario(
    t'A {pg["step"]} written without its `with` fails the {pg["scenario"]}',
    tags=['validation'],
)
def test_a_step_that_is_never_opened_fails_the_scenario(pytester, tmp_path):
    with given(
        t'a {pg["scenario"]} whose body calls `given(...)` without a `with`, '
        t'and whose assertions hold'
    ):
        suite = """
            from pytest_given import given, scenario, then, when

            @scenario("Buying a coffee")
            def test_buy():
                given("a machine with 10 coffees")
                coffees = 10
                with when("I buy a coffee"):
                    coffees -= 1
                with then("9 coffees are left"):
                    assert coffees == 9
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then(t'the test fails, naming the {pg["step"]} and the missing `with`'):
        result.assert_outcomes(failed=1, errors=1)
        result.stdout.fnmatch_lines(
            ["*'given: a machine with 10 coffees' was never opened*with given(*"]
        )
    with then(t'no {pg["report"]} is written'):
        assert not json_path.exists()


@pytest.mark.parametrize(
    ('body', 'named'),
    [
        ('when_then("I buy one", "it is sold")', 'when: I buy one'),
        ('given("first"); then("second")', 'given: first'),
        ('pour()', 'given: a cup'),
    ],
    ids=['when-then', 'first-of-two', 'in-a-fixture-body'],
)
def test_every_unopened_step_is_refused(pytester, body, named):
    pytester.makepyfile(
        f"""
        import pytest
        from pytest_given import given, scenario, then, when_then

        @pytest.fixture
        def pour(request):
            return lambda: request.getfixturevalue('cup')

        @pytest.fixture
        @given("a tray")
        def cup():
            given("a cup")

        @scenario("Stray")
        def test_stray(pour):
            {body}
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(failed=1, errors=1)
    result.stdout.fnmatch_lines([f"*'{named}' was never opened*"])


def test_an_unopened_step_in_a_fixture_set_up_before_the_test_is_refused(pytester):
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import given, scenario, then

        @pytest.fixture
        @given("a tray")
        def tray():
            given("a cup")

        @scenario("Stray")
        def test_stray(tray):
            with then("it holds"):
                pass
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(failed=1, errors=1)
    result.stdout.fnmatch_lines(["*'given: a cup' was never opened*"])


def test_an_unopened_step_does_not_hide_the_error_that_failed_the_test(pytester):
    pytester.makepyfile(
        """
        from pytest_given import given, scenario

        @scenario("Stray")
        def test_stray():
            given("a cup")
            raise ValueError("the real problem")

        def test_plain():
            pass
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(failed=1, passed=1)
    result.stdout.fnmatch_lines(['*ValueError: the real problem*'])
    result.stdout.no_fnmatch_line('*never opened*')


def test_a_step_opened_later_or_decorating_a_local_helper_is_no_stray(pytester):
    pytester.makepyfile(
        """
        from typing import Annotated

        import pytest
        from pytest_given import given, scenario, then, when

        @scenario("Opened")
        @pytest.mark.parametrize("size", [1])
        def test_opened(size: Annotated[int, given(lambda size: t"a {size} ml cup")]):
            cup = given("a cup")
            with cup:
                pass

            @when("it is filled")
            def fill(): ...

            with then("it holds"):
                pass
        """
    )
    pytester.runpytest().assert_outcomes(passed=1)


@pytest.mark.parametrize('scope', ['function', 'module'])
def test_an_unopened_step_that_a_fixture_returned_is_no_stray(pytester, scope):
    """Which tests open it is theirs to choose, and with a wider scope the
    first one to request it would answer for the others."""
    pytester.makepyfile(
        f"""
        import pytest
        from pytest_given import given, scenario, then, when_then

        @pytest.fixture(scope={scope!r})
        def cup():
            return given("a cup")

        @pytest.fixture(scope={scope!r})
        def sale():
            return when_then("I buy one", "it is sold")

        @scenario("Not opened")
        def test_not_opened(cup, sale):
            with then("it holds"):
                pass

        @scenario("Opened")
        def test_opened(cup, sale):
            with cup:
                pass
        """
    )
    pytester.runpytest().assert_outcomes(passed=2)


def test_an_unopened_step_kept_in_a_local_variable_is_refused(pytester):
    pytester.makepyfile(
        """
        from pytest_given import given, scenario

        @scenario("Picking")
        def test_picking():
            steps = {"tea": given("a tea"), "coffee": given("a coffee")}
            with steps["tea"]:
                pass
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(failed=1, errors=1)
    result.stdout.fnmatch_lines(["*'given: a coffee' was never opened*"])


@pytest.mark.parametrize('first', ['', '@scenario("First")'], ids=['plain', 'scenario'])
def test_an_unopened_step_in_a_shared_fixture_is_refused_in_any_order(pytester, first):
    """The fixture is set up once, for the first test, which may be no scenario."""
    pytester.makepyfile(
        f"""
        import pytest
        from pytest_given import given, scenario, then

        @pytest.fixture(scope="module")
        @given("a tray")
        def tray():
            given("a cup")

        {first}
        def test_first(tray):
            pass

        @scenario("Second")
        def test_second(tray):
            with then("it holds"):
                pass
        """
    )
    result = pytester.runpytest()
    result.stdout.fnmatch_lines(["*::test_second: 'given: a cup' was never opened*"])


def test_a_step_from_a_shared_fixture_may_be_opened_by_another_fixture(pytester):
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import given, scenario, then

        @pytest.fixture(scope="module")
        @given("a tray")
        def tray():
            return [given("a cup")]

        @pytest.fixture
        @given("a table")
        def table(tray):
            with tray.pop():
                pass

        @scenario("First")
        def test_first(table):
            pass

        @scenario("Second")
        def test_second(tray):
            pass
        """
    )
    pytester.runpytest().assert_outcomes(passed=2)


def test_two_test_files_sharing_a_basename_render_fine(pytester, tmp_path):
    """`tests/unit/test_x.py` beside `tests/integration/test_x.py` is an
    ordinary layout, and their slugs must not collide."""
    pytester.makepyfile(
        test_dup="""
        from pytest_given import scenario, then

        @scenario("A")
        def test_thing():
            with then("it holds"):
                assert True
        """,
    )
    sub = pytester.mkpydir('pkg')
    (sub / 'test_dup.py').write_text(
        'from pytest_given import scenario, then\n'
        '\n'
        '@scenario("B")\n'
        'def test_thing():\n'
        '    with then("it holds"):\n'
        '        assert True\n'
    )
    html_path = tmp_path / 'report.html'
    result = pytester.runpytest(f'--given-report={html_path}')
    result.assert_outcomes(passed=2)
    assert html_path.exists()
    assert 'pkg/dup/thing' in html_path.read_text(encoding='utf-8')


@scenario(
    t'A {pg["source link"]} value that cannot work stops the run before it collects',
    tags=['validation'],
)
@pytest.mark.parametrize(
    ('value', 'error'),
    [
        ('bogus', 'Unknown --given-source-link preset'),
        ('{bogus}', 'Unknown source-link template variable'),
    ],
    ids=['misspelled-preset', 'unknown-variable'],
)
def test_a_source_link_that_cannot_work_fails_before_the_suite_runs(
    pytester, value, error
):
    """A typo in --given-source-link is a usage error, caught at configure time.

    Learning about it only at session finish means paying for the whole suite
    first, and the error arrived as a bare traceback with no summary line.
    """
    with given('a suite that would otherwise pass'):
        suite = """
            from pytest_given import scenario, then

            @scenario("Brew")
            def test_brew():
                with then("it brews"):
                    assert True
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
    with when(t'the suite runs with {value} for `--given-source-link`'):
        result = pytester.runpytest(
            '--given-report=report.html', f'--given-source-link={value}'
        )
    with then(t'the run ends as a usage error, saying {error}'):
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        assert error in result.stderr.str()
    with then('no test ran'):
        assert 'passed' not in result.stdout.str()


@scenario(
    t'An unknown {pg["source link"]} preset in an ini reports the ini name',
    tags=['validation'],
)
def test_an_unknown_source_link_preset_in_an_ini_names_the_ini(pytester):
    """The flag and the ini feed one resolver, so the error has to name
    whichever the user actually wrote."""
    with given('a suite configured through the ini rather than the flag'):
        pytester.makepyfile(
            """
            from pytest_given import scenario, then

            @scenario("Brew")
            def test_brew():
                with then("it brews"):
                    assert True
            """
        )
        pytester.makepyprojecttoml('[tool.pytest]\ngiven_source_link = "bogus"\n')
    with when('the suite runs with an HTML report'):
        result = pytester.runpytest('--given-report=report.html')
    with then('the error names the ini setting, not a flag the user never typed'):
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        result.stderr.fnmatch_lines(['*Unknown given_source_link preset*'])


@pytest.mark.parametrize('template', ['{line:>{width}}', '{relpath'])
def test_a_bad_source_link_template_fails_before_the_tests_run(pytester, template):
    pytester.makepyfile(_SUITE)
    result = pytester.runpytest(
        '--given-report=report.html', f'--given-source-link={template}'
    )
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(['*Source-link template*'])


@scenario(
    t'A {pg["report"]} that fails to render leaves no report behind, not even '
    t'the previous one',
    tags=['validation'],
)
def test_a_render_failure_leaves_no_half_replaced_report(
    pytester, tmp_path, monkeypatch
):
    """Every sink is rendered before any is written.

    Otherwise the JSON lands, the HTML render raises, and the pair on disk
    describes two different runs with nothing saying so.
    """
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(
            """
            from pytest_given import scenario, then

            @scenario("Brew")
            def test_brew():
                with then("it brews"):
                    assert True
            """
        )
    with given(t'a {pg["report"]} pair on disk from a previous run'):
        json_path = tmp_path / 'report.json'
        html_path = tmp_path / 'report.html'
        json_path.write_text('{"stale": true}')
        html_path.write_text('<html>stale</html>')
    with when(t'the run trips a {pg["renderer"]} failure'):
        # `{sha}` passes validation at configure time and fails only when the
        # renderer finds no commit to fill in — the last point a sink can raise.
        monkeypatch.setattr(session, 'detect_commit_sha', lambda: None)
        result = pytester.runpytest(
            f'--given-report={json_path}',
            f'--given-report={html_path}',
            '--given-source-link=https://x/{sha}/{relpath}',
        )
    with then('the run fails, saying no report was written'):
        assert result.ret == pytest.ExitCode.TESTS_FAILED
        result.stdout.fnmatch_lines(['*report not written*'])
    with then('neither the stale pair nor a half-written new one survives'):
        assert not json_path.exists()
        assert not html_path.exists()


def test_a_write_failure_leaves_no_half_written_report(pytester, tmp_path):
    """A sink that cannot be written fails the run the way one that cannot be
    rendered does, with no JSON left behind that reads as a complete report.

    The HTML's parent is a regular file, so
    `mkdir(parents=True, exist_ok=True)` raises on every platform — unlike a
    permission bit, which native Windows does not honor this way.
    """
    pytester.makepyfile(
        """
        from pytest_given import scenario, then

        @scenario("Brew")
        def test_brew():
            with then("it brews"):
                assert True
        """
    )
    json_path = tmp_path / 'report.json'
    blocker = tmp_path / 'blocker'
    blocker.write_text('not a directory')
    result = pytester.runpytest(
        f'--given-report={json_path}',
        f'--given-report={blocker / "report.html"}',
        '-ra',
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(['*report not written*'])
    # The summary line counts it, so the run cannot read green while exiting
    # non-zero — and the JSON that did land is discarded with the one that
    # did not.
    result.stdout.fnmatch_lines(['*1 passed*1 error*'])
    assert not json_path.exists()


def test_an_unwritable_report_shows_in_the_summary_line(
    pytester, tmp_path, monkeypatch
):
    """A run that writes no report must not print a green summary. `-ra` is
    passed because the short summary renders whatever the failure was
    registered as, so this covers that path too."""
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario('brews')
        def test_brew():
            with when('it brews'):
                pass
        """
    )
    monkeypatch.setattr(session, 'detect_commit_sha', lambda: None)
    result = pytester.runpytest(
        '-ra',
        f'--given-report={tmp_path / "report.html"}',
        '--given-source-link=https://x/{sha}/{relpath}',
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(['*1 passed*1 error*'])


def test_parametrized_with_failure(pytester, tmp_path):
    """A parametrized test with a failing case marks the scenario as failed."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, then

        @scenario("Fail param")
        @pytest.mark.parametrize("n", [1, 2])
        def test_check(n):
            with then(t"n={n} is 1"):
                assert n == 1
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1, failed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert len(data['scenarios']) == 1
    s = data['scenarios'][0]
    assert s['status'] == 'failed'
    assert s['parameters']['cases'][0]['status'] == 'passed'
    assert s['parameters']['cases'][1]['status'] == 'failed'
    assert s['parameters']['cases'][1]['values'] == ['2']


def test_full_html_report_generation(pytester, tmp_path):
    """Full pipeline: tests -> JSON -> HTML."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given, when, then, attach

        @pytest.fixture
        @given("a calculator")
        def calc():
            return {"value": 0}

        @scenario("Basic addition", tags=["math"])
        def test_add(calc):
            with when("I add 2 and 3"):
                calc["value"] = 2 + 3
            with then("the result is 5"):
                assert calc["value"] == 5
                attach("debug", f"result was {calc['value']}")

        @scenario("Failing test", tags=["math"])
        def test_fail(calc):
            with then("this will fail"):
                assert 1 == 2
        """
    )
    json_path = tmp_path / 'report.json'
    html_path = tmp_path / 'report.html'
    result = pytester.runpytest(
        f'--given-report={json_path}',
        f'--given-report={html_path}',
    )
    result.assert_outcomes(passed=1, failed=1)
    assert json_path.exists()
    assert html_path.exists()

    # Verify JSON structure
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert len(data['scenarios']) == 2
    names = {s['narration']['text'] for s in data['scenarios']}
    assert names == {'Basic addition', 'Failing test'}

    # Verify HTML content
    html = html_path.read_text(encoding='utf-8')
    assert 'Basic addition' in html
    assert 'Failing test' in html
    assert 'a calculator' in html
    assert 'x-data' in html  # Alpine.js reactive


# --- Fixture failures, and what may record in a fixture ---


@scenario(
    t'A fixture failing in setup or teardown records an error on its {pg["scenario"]}',
    tags=['spec/language-neutral-schema'],
)
@pytest.mark.parametrize(('phase', 'passed'), [('setup', 0), ('teardown', 1)])
def test_a_failing_fixture_records_an_error(pytester, tmp_path, phase, passed):
    """A setup error leaves no call phase to finish the scenario, and a teardown
    error arrives after `finish_scenario` cleared it: each needs its own path,
    or the scenario is dropped or stays `passed`."""
    with given(t'a {pg["scenario"]} whose fixture raises in {phase}'):
        fixture_body = ['yield 1', 'raise RuntimeError("fixture boom")']
        if phase == 'setup':
            fixture_body.reverse()
        suite = f"""
            import pytest
            from pytest_given import scenario, given, then

            @pytest.fixture
            def resource():
                {fixture_body[0]}
                {fixture_body[1]}

            @scenario("Fixture fails")
            def test_a(resource):
                with given("a resource"):
                    value = resource
                with then("it is one"):
                    assert value == 1
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then(t'pytest counts {passed} passed and one error'):
        result.assert_outcomes(passed=passed, errors=1)
    with then(
        t'the {pg["report"]} holds the {pg["scenario"]}, marked an error with '
        t"the fixture's error"
    ):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        [recorded] = data['scenarios']
        assert recorded['narration']['text'] == 'Fixture fails'
        assert recorded['status'] == 'error'
        assert recorded['error'] is not None
        assert 'fixture boom' in recorded['error']['message']


def test_unannotated_after_setup_failure_is_not_contaminated(pytester, tmp_path):
    """When a @scenario test's fixture fails and is followed by an unannotated
    test, the next test's `with given(...)` must warn (not push into the
    orphaned scenario)."""
    pytester.makepyfile(
        """
        import warnings
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture
        def broken():
            raise RuntimeError("boom")

        @scenario("Failing scenario")
        def test_a(broken):
            with then("never runs"):
                pass

        def test_b():
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                with given('a thing'):
                    pass
                assert any('without @scenario' in str(w.message) for w in caught)
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    failing = [
        s for s in data['scenarios'] if s['narration']['text'] == 'Failing scenario'
    ]
    assert len(failing) == 1
    assert failing[0]['steps'] == []


def test_given_inside_unannotated_test_warns(pytester, tmp_path):
    """A `with given(...)` inside a non-@scenario test warns, doesn't crash."""
    pytester.makepyfile(
        """
        import warnings
        from pytest_given import given

        def test_plain():
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                with given('a thing'):
                    pass
                assert any('without @scenario' in str(w.message) for w in caught)
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)


_FIXTURE_ORDERS = {
    'fixture first': '@pytest.fixture\n@given("a shop")',
    'given first': '@given("a shop")\n@pytest.fixture',
}


@scenario(
    t'`@given` and `@pytest.fixture` make a {pg["step fixture"]} in either order',
)
@pytest.mark.parametrize('order', _FIXTURE_ORDERS)
@pytest.mark.parametrize('body', ['return 3', 'yield 3'])
def test_given_and_pytest_fixture_stack_in_either_order(
    pytester, tmp_path, order, body
):
    with given(t'a fixture decorated {order}, whose body ends in {body}'):
        decorators = _FIXTURE_ORDERS[order]
        suite = f"""
import pytest
from pytest_given import given, scenario, then

{decorators}
def shop():
    with given("3 items on the shelf"):
        pass
    {body}

@scenario("Shopping")
def test_shop(shop):
    with then("there are 3 items"):
        assert shop == 3
"""
        pytester.makepyfile(suite)
        attach('suite', suite.strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
        result.assert_outcomes(passed=1)
    with then(t'the {pg["scenario"]} starts with the given {pg["step"]} and its child'):
        s = json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0]
        first, second = s['steps']
        assert first['narration']['text'] == 'a shop'
        assert [c['narration']['text'] for c in first['children']] == [
            '3 items on the shelf'
        ]
        assert second['phase'] == 'then'


@pytest.mark.parametrize(
    ('decorator', 'error'),
    [
        ('@when("a shop")', "*Fixture 'shop' is decorated with @when*"),
        ('@given(lambda shop: t"a {shop}")', '*not a named parameter of shop*'),
        ('@given(t"a {1 + 1}")', '*interpolates non-glossary value*'),
    ],
    ids=['when', 'lambda', 'value-tstring'],
)
def test_a_step_above_pytest_fixture_is_held_to_the_same_rules(
    pytester, decorator, error
):
    pytester.makepyfile(
        f"""
        import pytest
        from pytest_given import given, scenario, when

        {decorator}
        @pytest.fixture
        def shop():
            return 3

        @scenario("Shopping")
        def test_shop(shop):
            pass
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(errors=2 if 'when' in decorator else 1)
    result.stdout.fnmatch_lines([error])


def test_a_function_labelled_twice_above_pytest_fixture_is_refused(pytester):
    """Both fixtures share the function that carries the label."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import given

        def make():
            return 1

        cup = given("a cup")(pytest.fixture(name="cup")(make))
        mug = given("a mug")(pytest.fixture(name="mug")(make))
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*'given: a mug'*make*already*'given: a cup'*"])


def test_given_above_pytest_fixture_works_on_a_method(pytester):
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import given, scenario, then

        class TestShop:
            @given("a shop")
            @pytest.fixture
            def shop(self):
                return self

            @scenario("Shopping")
            def test_shop(self, shop):
                with then("it is this class's"):
                    assert isinstance(shop, TestShop)
        """
    )
    result = pytester.runpytest('--given-report=-')
    result.assert_outcomes(passed=1)
    result.stdout.fnmatch_lines(['- *given* a shop'])


def test_with_given_inside_fixture_body_is_captured(pytester, tmp_path):
    """Nested `with given(...)` in a step fixture body lands under its step."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture
        @given("a shop")
        def shop():
            with given("with 3 items"):
                pass
            return {"items": 3}

        @scenario("Fixture body recording")
        def test_shop(shop):
            with then("items == 3"):
                assert shop["items"] == 3
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    steps = data['scenarios'][0]['steps']
    assert steps[0]['narration']['text'] == 'a shop'
    assert len(steps[0]['children']) == 1
    assert steps[0]['children'][0]['narration']['text'] == 'with 3 items'
    assert steps[1]['narration']['text'] == 'items == 3'


_LATE_TEARDOWN_CALLS = {
    'step': 'with given("a late step"): pass',
    'attachment': 'attach("late", "data")',
}


@scenario(
    t'A {pg["step fixture"]} refuses {pg["step"].s} and '
    t'{pg["attachment"].s} in its teardown',
    tags=['validation'],
)
@pytest.mark.parametrize('late', list(_LATE_TEARDOWN_CALLS))
def test_step_fixture_teardown_refuses_steps_and_attachments(pytester, late):
    with given(t'a {pg["step fixture"]} that adds a {late} after its yield'):
        suite = f"""
            import pytest
            from pytest_given import scenario, given, then, attach

            @pytest.fixture
            @given("a thing")
            def thing():
                yield 1
                {_LATE_TEARDOWN_CALLS[late]}

            @scenario("Teardown raises")
            def test_use(thing):
                with then("it is one"):
                    assert thing == 1
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
    with when('the suite runs'):
        result = pytester.runpytest()
    with then('the test passes but its teardown errors with a PytestGivenError'):
        result.assert_outcomes(passed=1, errors=2)
        result.stdout.fnmatch_lines(['*PytestGivenError*'])


def test_step_fixture_yielding_twice_keeps_pytests_error(pytester):
    """The teardown wrapper must not swallow the second yield pytest refuses —
    in a scenario, nor in a later unannotated test reusing the wrapped def."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture
        @given("a thing")
        def thing():
            yield 1
            yield 2

        @scenario("Uses the thing")
        def test_scenario(thing):
            with then("it is one"):
                assert thing == 1

        def test_plain(thing):
            assert thing == 1
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=2, errors=2)
    result.stdout.fnmatch_lines(["*fixture function has more than one 'yield'*"])


@scenario(
    'A fixture takes only `@given`, never `@when` or `@then`',
    tags=['validation'],
)
@pytest.mark.parametrize('decorator', ['when', 'then'])
def test_a_fixture_takes_only_given(pytester, decorator):
    """Fixtures are setup, so only @given fits them."""
    with given(t'a fixture decorated with @{decorator}'):
        suite = f"""
            import pytest
            from pytest_given import scenario, then, {decorator}

            @pytest.fixture
            @{decorator}("a coin is inserted")
            def coin():
                return 2

            @scenario("uses the fixture")
            def test_use(coin):
                with then("the coin is 2"):
                    assert coin == 2
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
    with when('the suite runs'):
        result = pytester.runpytest()
    with then('a PytestGivenError points at @given'):
        output = result.stdout.str()
        assert result.ret != 0
        assert 'PytestGivenError' in output
        assert 'only @given is allowed' in output


def test_session_scoped_fixture_records_for_each_consumer(pytester, tmp_path):
    """A session-scoped step fixture body runs once but each consumer's
    scenario shows the recorded subtree."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture(scope='session')
        @given("a database")
        def db():
            with given("seeded with 2 users"):
                pass
            return {"users": 2}

        @scenario("First consumer")
        def test_a(db):
            with then("ok"):
                assert db["users"] == 2

        @scenario("Second consumer")
        def test_b(db):
            with then("ok"):
                assert db["users"] == 2
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    scenarios = {s['narration']['text']: s for s in data['scenarios']}
    for name in ('First consumer', 'Second consumer'):
        steps = scenarios[name]['steps']
        assert steps[0]['narration']['text'] == 'a database'
        assert steps[0]['children'][0]['narration']['text'] == 'seeded with 2 users'


def test_class_scoped_fixture_records_for_each_consumer(pytester, tmp_path):
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture(scope='class')
        @given("a browser")
        def browser():
            with given("navigated to /"):
                pass
            return "browser"

        class TestUI:
            @scenario("Click A")
            def test_a(self, browser):
                with then("ok"):
                    assert browser == "browser"

            @scenario("Click B")
            def test_b(self, browser):
                with then("ok"):
                    assert browser == "browser"
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    for s in data['scenarios']:
        assert s['steps'][0]['children'][0]['narration']['text'] == 'navigated to /'


def test_module_scoped_fixture_attachment_reaches_every_case(pytester, tmp_path):
    """Every case of a grouped scenario carries the wide fixture's step and
    attachment, so the cases group without a divergence error or an
    attachment column."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import attach, scenario, given, then

        @pytest.fixture(scope='module')
        @given("a catalog")
        def catalog():
            with given("loaded from disk"):
                attach("catalog", "3 items")
            return 3

        @scenario("Counts the catalog")
        @pytest.mark.parametrize('n', [1, 2])
        def test_count(catalog, n):
            with then("it holds more items than n"):
                assert catalog > n
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    [grouped] = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
    [loaded] = grouped['steps'][0]['children']
    assert [att['label'] for att in loaded['attachments']] == ['catalog']
    assert [c['kind'] for c in grouped['parameters']['columns']] == ['param']
    assert len(grouped['parameters']['cases']) == 2


@pytest.mark.parametrize('scope', ['function', 'module'])
def test_step_fixture_with_unhashable_params_records_each_instance(
    pytester, tmp_path, scope
):
    """A param pytest cannot hash — a list here — still keys one recording
    per fixture instance."""
    pytester.makepyfile(
        f"""
        import pytest
        from pytest_given import scenario, given, when, then

        @pytest.fixture(scope={scope!r}, params=[[1, 2], [3]])
        @given("a list")
        def items(request):
            items = request.param
            with given(t"holding {{items}}"):
                pass
            return items

        @scenario("Sums a list")
        def test_sum(items):
            with when("summing"):
                total = sum(items)
            with then("it is positive"):
                assert total > 0
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    [grouped] = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
    assert grouped['steps'][0]['narration']['text'] == 'a list'
    assert grouped['steps'][0]['children'][0]['narration']['text'] == 'holding {items}'
    assert [case['values'] for case in grouped['parameters']['cases']] == [
        ['[1, 2]'],
        ['[3]'],
    ]


def test_nested_step_fixtures_appear_as_siblings(pytester, tmp_path):
    """Fixture B depending on fixture A: both recordings graft as top-level."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture
        @given("a database")
        def db():
            with given("seeded"):
                pass
            return "db"

        @pytest.fixture
        @given("an authenticated user")
        def user(db):
            with given("with admin role"):
                pass
            return f"user@{db}"

        @scenario("Nested")
        def test_uses_both(user):
            with then("ok"):
                assert "user@db" in user
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    steps = data['scenarios'][0]['steps']
    top_texts = [s['narration']['text'] for s in steps]
    assert 'a database' in top_texts
    assert 'an authenticated user' in top_texts
    # `db` is set up before `user`, so its recording grafts first.
    assert top_texts.index('a database') < top_texts.index('an authenticated user')
    db_step = next(s for s in steps if s['narration']['text'] == 'a database')
    user_step = next(
        s for s in steps if s['narration']['text'] == 'an authenticated user'
    )
    assert db_step['children'][0]['narration']['text'] == 'seeded'
    assert user_step['children'][0]['narration']['text'] == 'with admin role'


# --- Step text: t-strings, lambdas, literal braces ---


def test_tstring_in_non_parametrized_scenario_renders_value_with_no_placeholder(
    pytester, tmp_path
):
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario('Static')
        def test_one():
            cup_size = 200
            with when(t'a {cup_size} ml cup'):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    step = data['scenarios'][0]['steps'][0]
    assert step['narration']['text'] == 'a 200 ml cup'
    parts = step['narration']['parts']
    # Three parts: literal / value / literal — value preserved (no parametrize match)
    assert len(parts) == 3
    assert parts[1] == {'rendered': '200'}


def test_tstring_expression_not_a_param_but_constant_stays_as_value(pytester, tmp_path):
    """An expression that doesn't match any param name renders as a plain value,
    not a placeholder — as long as it doesn't vary across cases (see rule 2 for
    the varying case, below)."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, when

        @scenario('Cost')
        @pytest.mark.parametrize('price', [10, 20])
        def test_cost(price):
            with when(t'cost: {1.2}'):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    parts = data['scenarios'][0]['steps'][0]['narration']['parts']
    val_parts = [p for p in parts if 'rendered' in p]
    assert len(val_parts) == 1
    assert val_parts[0] == {'rendered': '1.2'}


def test_tstring_varying_compound_expression_fails_the_run(pytester, tmp_path):
    """A varying interpolation whose expression is not a bare parametrize name
    cannot be honestly promoted to a column (there is no sensible name to give
    it) — rule 2 rejects the run instead of silently freezing case 1's value."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, when

        @scenario('Cost')
        @pytest.mark.parametrize('price', [10, 20])
        def test_cost(price):
            with when(t'cost: {price * 1.2}'):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    assert result.ret != 0
    result.stdout.fnmatch_lines(['*varies across parametrize cases*'])
    assert not json_path.exists()


def test_tstring_same_value_different_names_disambiguates(pytester, tmp_path):
    """Two params with the same value get distinguished — str.replace couldn't."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, when

        @scenario('Dual')
        @pytest.mark.parametrize('cup_size,beans_g', [(200, 200)])
        def test_dual(cup_size, beans_g):
            with when(t'{cup_size}, {beans_g}'):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    parts = data['scenarios'][0]['steps'][0]['narration']['parts']
    placeholder_names = [p['name'] for p in parts if 'name' in p]
    assert placeholder_names == ['cup_size', 'beans_g']


def test_a_title_over_a_parametrize_argument_groups_and_renders(pytester, tmp_path):
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import case, scenario, then

        @scenario(t'Brew {case.cup_size} ml')
        @pytest.mark.parametrize('cup_size', [200, 300])
        def test_brew(cup_size):
            with then('ok'):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    # All cases share the title's slotted text as grouping key → one scenario
    assert len(data['scenarios']) == 1
    s = data['scenarios'][0]
    assert s['narration']['text'] == 'Brew {cup_size} ml'
    assert s['narration']['parts'] != []
    columns = s['parameters']['columns']
    assert [c['name'] for c in columns] == ['cup_size']
    assert all(c['kind'] == 'param' for c in columns)
    assert all(c['id'] == c['name'] for c in columns)
    assert [c['values'] for c in s['parameters']['cases']] == [['200'], ['300']]


def test_given_with_tstring_on_fixture_works(pytester, tmp_path):
    """T-strings on fixture @given decorators evaluate at module load time.
    Module-level values (e.g. Glossary handles) are in scope and interpolate."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import Glossary, scenario, given, then

        g = Glossary()
        guest = g.actor('Guest')

        @pytest.fixture
        @given(t'our guest {guest("Alice")}')
        def alice():
            return 'Alice'

        @scenario('x')
        def test_x(alice):
            with then('ok'):
                pass
        """
    )
    result = pytester.runpytest('-v')
    assert result.ret == 0


def test_attach_with_lambda_label_raises(pytester, tmp_path):
    pytester.makepyfile(
        """
        from pytest_given import scenario, then, attach

        @scenario('x')
        def test_x():
            with then('ok'):
                attach(lambda x: t'label {x}', 'content')
        """
    )
    result = pytester.runpytest('-v')
    assert result.ret != 0
    result.stdout.fnmatch_lines(['*attachment labels are plain text*'])


def test_static_str_with_literal_braces_renders_verbatim(pytester, tmp_path):
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario('Static braces')
        def test_static():
            with when('config: {key: value}'):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    step = data['scenarios'][0]['steps'][0]
    assert step['narration']['text'] == 'config: {key: value}'
    assert step['narration']['parts'] == []


_PARAMETRIZE_LINES = {
    'nothing': '',
    'cup': "@pytest.mark.parametrize('cup', [200])",
}


@scenario(
    t'A {pg["scenario title"]} naming an argument the test does not parametrize '
    t'stops the run before any test',
    tags=['parametrization', 'spec/lambda-text', 'validation'],
)
@pytest.mark.parametrize(
    ('parametrized', 'error'),
    [
        ('nothing', 'the test is not parametrized'),
        ('cup', "does not match any parametrize column (have: ['cup'])"),
    ],
)
def test_a_title_naming_no_parametrize_argument_stops_the_run(
    pytester, parametrized, error
):
    with given(
        t'a {pg["scenario title"]} that names `case.cup_size`, on a test that '
        t'parametrizes {parametrized}'
    ):
        suite = f"""
import pytest
from pytest_given import case, scenario, then

@scenario(t'Brew {{case.cup_size}} ml')
{_PARAMETRIZE_LINES[parametrized]}
def test_brew({'' if parametrized == 'nothing' else parametrized}):
    with then('it brews'):
        pass
"""
        pytester.makepyfile(suite)
        attach('suite', suite.strip())
    with when('the suite runs'):
        result = pytester.runpytest()
    with then(t'the run ends as a usage error, saying {error}'):
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        assert error in result.stderr.str()
    with then('the error names the argument and the test'):
        assert 'cup_size' in result.stderr.str()
        assert '::test_brew' in result.stderr.str()
    with then('no test ran'):
        assert 'passed' not in result.stdout.str()
        assert 'INTERNALERROR' not in result.stdout.str()


_CONNECTION_VALUES = {
    'the value itself': 'connection',
    'inside a dict': "{'name': 'shop', 'connection': connection}",
}


@scenario(
    'A parametrized value that closes a resource when it is deleted is not copied, '
    'so the test can still use it',
    tags=['parametrization'],
)
@pytest.mark.parametrize('place', _CONNECTION_VALUES)
def test_a_value_owning_a_resource_is_not_copied(pytester, place):
    """A copy made for the parameter table would share the descriptor, and
    close it on being discarded."""
    with given(
        t'a test over a fixture value with a connection {place}, which closes its '
        t'descriptor when deleted'
    ):
        suite = f"""
import os
import pytest
from pytest_given import scenario, then

class Connection:
    def __init__(self):
        self.descriptor = os.open(os.devnull, os.O_RDONLY)

    def __del__(self):
        os.close(self.descriptor)

@pytest.fixture
def shop(request):
    connection = Connection()
    return {_CONNECTION_VALUES[place]}

@scenario('Reading from the shop')
@pytest.mark.parametrize('shop', ['a'], indirect=True)
def test_read(shop):
    connection = shop['connection'] if isinstance(shop, dict) else shop
    with then('its connection is open'):
        assert os.fstat(connection.descriptor)
"""
        pytester.makepyfile(suite)
        attach('suite', suite.strip())
    with when('the suite runs'):
        result = pytester.runpytest()
    with then('the test passes, its connection still open'):
        result.assert_outcomes(passed=1)


# --- Skips and their reasons ---


def test_skipped_scenario_captures_mark_reason(pytester, tmp_path):
    """@pytest.mark.skip(reason=...) surfaces the reason in JSON."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, then

        @scenario("Skipped with reason")
        @pytest.mark.skip(reason="awaiting fixture")
        def test_skip():
            with then("never runs"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(skipped=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['scenarios'][0]['status'] == 'skipped'
    assert data['scenarios'][0]['reason'] == 'awaiting fixture'
    # A skip carries a structured reason, never a traceback — makereport
    # short-circuits before getrepr so no error/frames are captured.
    assert data['scenarios'][0]['error'] is None


def test_skipped_scenario_without_reason_has_none(pytester, tmp_path):
    """@pytest.mark.skip with no reason leaves skip_reason as None."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, then

        @scenario("Skipped no reason")
        @pytest.mark.skip
        def test_skip():
            with then("never runs"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(skipped=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['scenarios'][0]['reason'] is None


def test_call_time_pytest_skip_captures_reason(pytester, tmp_path):
    """An in-body pytest.skip('msg') surfaces 'msg' as skip_reason."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, when

        @scenario("Skipped mid-test")
        def test_skip():
            with when("we bail"):
                pytest.skip("missing prerequisite")
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(skipped=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['scenarios'][0]['reason'] == 'missing prerequisite'


@pytest.mark.parametrize('phase', ['setup', 'call'])
def test_an_outcome_a_hook_made_up_is_reported_as_skipped(pytester, tmp_path, phase):
    """An outcome pytest itself never sets is no status the report may hold, so
    passing it on would cost the whole report."""
    pytester.makeconftest(f"""
        import pytest

        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_makereport(item, call):
            report = yield
            if report.when == {phase!r}:
                report.outcome = 'known-issue'
            return report
    """)
    pytester.makepyfile("""
        from pytest_given import given, scenario

        @scenario('A known issue')
        def test_known_issue():
            with given('a step'):
                pass
    """)
    json_path = tmp_path / 'report.json'

    pytester.runpytest(f'--given-report={json_path}')

    [reported] = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
    assert reported['status'] == 'skipped'


def test_parametrized_all_cases_skipped_groups_as_skipped(pytester, tmp_path):
    """A parametrize where every case is skipped groups to status='skipped'."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, then

        @scenario("All cases skipped")
        @pytest.mark.parametrize(
            "n",
            [
                pytest.param(1, marks=pytest.mark.skip(reason="not yet")),
                pytest.param(2, marks=pytest.mark.skip(reason="not yet")),
            ],
        )
        def test_all_skipped(n):
            with then("never runs"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(skipped=2)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert len(data['scenarios']) == 1
    assert data['scenarios'][0]['status'] == 'skipped'


# --- Expected failures ---


@scenario(
    t'A {pg["scenario"]} that fails as expected keeps its steps, error '
    t'and reason under its own status',
)
def test_marked_expected_failure_is_xfailed(pytester, tmp_path):
    with given(t'a {pg["scenario"]} marked xfail whose body fails'):
        suite = """
            import pytest
            from pytest_given import scenario, given, then

            @scenario("Planned")
            @pytest.mark.xfail(reason="not implemented yet")
            def test_planned():
                with given("a value"):
                    value = 1
                with then("it is two"):
                    assert value == 2
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('pytest counts the test xfailed'):
        result.assert_outcomes(xfailed=1)
    with then(
        t'the {pg["report"]} marks the {pg["scenario"]} xfailed with '
        t'its reason, its steps and the error that broke it'
    ):
        s = json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0]
        assert s['status'] == 'xfailed'
        assert s['reason'] == 'not implemented yet'
        assert [step['phase'] for step in s['steps']] == ['given', 'then']
        assert 'assert 1 == 2' in s['error']['message']


_TEARDOWN_BOOM = """
    @pytest.fixture
    def boom():
        yield
        raise RuntimeError("teardown boom")
"""


def _run_one_scenario(
    pytester: pytest.Pytester,
    tmp_path: Path,
    body: str,
    *args: str,
    fixtures: str = '',
) -> tuple[pytest.RunResult, dict[str, object]]:
    """Run a one-scenario suite whose module imports pytest, `scenario`,
    `given` and `then`; return pytest's result and the scenario's JSON."""
    header = 'import pytest\nfrom pytest_given import scenario, given, then\n'
    source = header + textwrap.dedent(fixtures) + textwrap.dedent(body)
    pytester.makepyfile(source)
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}', *args)
    [scenario_json] = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
    return result, scenario_json


@pytest.mark.parametrize(
    'body',
    [
        """
        @scenario("X")
        @pytest.mark.xfail
        def test_x():
            assert False
        """,
        """
        @scenario("X")
        def test_x():
            pytest.xfail("")
        """,
        """
        @scenario("X")
        @pytest.mark.xfail(run=False)
        def test_x():
            pass
        """,
    ],
    ids=['mark', 'imperative', 'run-false'],
)
def test_an_expected_failure_without_a_reason_has_none(pytester, tmp_path, body):
    """`run=False` without a reason still reaches us as `'[NOTRUN] '`."""
    result, s = _run_one_scenario(pytester, tmp_path, body)
    result.assert_outcomes(xfailed=1)
    assert s['status'] == 'xfailed'
    assert s['reason'] is None


def test_in_body_pytest_xfail_records_steps_and_reason_without_error(
    pytester, tmp_path
):
    """The imperative call's traceback is xfail machinery, not a failure."""
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        def test_x():
            with given("a precondition"):
                pass
            pytest.xfail("blocked upstream")
        """,
    )
    result.assert_outcomes(xfailed=1)
    assert s['status'] == 'xfailed'
    assert s['reason'] == 'blocked upstream'
    assert s['error'] is None
    assert [step['phase'] for step in s['steps']] == ['given']


def test_pytest_xfail_in_a_fixture_is_xfailed(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @pytest.fixture
        def blocked():
            pytest.xfail("fixture says so")

        @scenario("X")
        def test_x(blocked):
            pass
        """,
    )
    result.assert_outcomes(xfailed=1)
    assert s['status'] == 'xfailed'
    assert s['reason'] == 'fixture says so'
    assert s['error'] is None


def test_xfail_run_false_drops_the_notrun_prefix(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(run=False, reason="crashes the interpreter")
        def test_x():
            with then("never runs"):
                pass
        """,
    )
    result.assert_outcomes(xfailed=1)
    assert s['status'] == 'xfailed'
    assert s['reason'] == 'crashes the interpreter'
    assert s['error'] is None
    assert s['steps'] == []


def test_non_strict_xpass_stays_passed(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(reason="r")
        def test_x():
            with then("it holds"):
                pass
        """,
    )
    result.assert_outcomes(xpassed=1)
    assert s['status'] == 'passed'
    assert s['reason'] is None
    assert s['error'] is None


def test_strict_xpass_fails_with_pytests_message(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(strict=True, reason="r")
        def test_x():
            with then("it holds"):
                pass
        """,
    )
    result.assert_outcomes(failed=1)
    assert s['status'] == 'failed'
    assert s['reason'] is None
    assert s['error']['message'].startswith('[XPASS(strict)]')


def test_raises_mismatch_is_failed(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(raises=KeyError)
        def test_x():
            raise ValueError("v")
        """,
    )
    result.assert_outcomes(failed=1)
    assert s['status'] == 'failed'
    assert 'v' in s['error']['message']


def test_runxfail_reports_a_marked_failure_as_failed(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(reason="r")
        def test_x():
            assert False
        """,
        '--runxfail',
    )
    result.assert_outcomes(failed=1)
    assert s['status'] == 'failed'
    assert s['reason'] is None
    assert s['error'] is not None


def test_teardown_error_under_the_mark_stays_xfailed(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(reason="planned")
        def test_x(boom):
            assert False
        """,
        fixtures=_TEARDOWN_BOOM,
    )
    result.assert_outcomes(xfailed=2)
    assert s['status'] == 'xfailed'
    assert s['reason'] == 'planned'
    assert 'assert False' in s['error']['message']


def test_teardown_error_after_an_xpass_under_the_mark_is_xfailed(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(reason="planned")
        def test_x(boom):
            pass
        """,
        fixtures=_TEARDOWN_BOOM,
    )
    result.assert_outcomes(xpassed=1, xfailed=1)
    assert s['status'] == 'xfailed'
    assert s['reason'] == 'planned'
    assert 'teardown boom' in s['error']['message']


def test_teardown_error_after_a_strict_xpass_stays_failed(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(strict=True, reason="planned")
        def test_x(boom):
            pass
        """,
        fixtures=_TEARDOWN_BOOM,
    )
    result.assert_outcomes(failed=1, xfailed=1)
    assert s['status'] == 'failed'
    assert s['reason'] is None
    assert s['error']['message'].startswith('[XPASS(strict)]')


def test_teardown_error_after_an_imperative_xfail_is_an_error(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        def test_x(boom):
            pytest.xfail("imperative")
        """,
        fixtures=_TEARDOWN_BOOM,
    )
    result.assert_outcomes(xfailed=1, errors=1)
    assert s['status'] == 'error'
    assert s['reason'] is None
    assert 'teardown boom' in s['error']['message']


_SETUP_BOOM = """
    @pytest.fixture
    def broken():
        raise RuntimeError("setup boom")
"""


def test_setup_error_under_the_mark_is_xfailed(pytester, tmp_path):
    """pytest counts it as the expected failure, and so does the report."""
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.xfail(reason="planned")
        def test_x(broken):
            pass
        """,
        fixtures=_SETUP_BOOM,
    )
    result.assert_outcomes(xfailed=1)
    assert s['status'] == 'xfailed'
    assert 'setup boom' in s['error']['message']


def test_teardown_error_after_a_passing_call_carries_the_teardown_traceback(
    pytester, tmp_path
):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        def test_x(boom):
            pass
        """,
        fixtures=_TEARDOWN_BOOM,
    )
    result.assert_outcomes(passed=1, errors=1)
    assert s['status'] == 'error'
    assert (
        s['error']['frames'][-1]['code'].strip()
        == 'raise RuntimeError("teardown boom")'
    )


def test_teardown_error_after_a_skip_is_an_error_without_a_reason(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        def test_x(boom):
            pytest.skip("not today")
        """,
        fixtures=_TEARDOWN_BOOM,
    )
    result.assert_outcomes(skipped=1, errors=1)
    assert s['status'] == 'error'
    assert s['reason'] is None
    assert 'teardown boom' in s['error']['message']


def test_teardown_error_after_a_failing_call_stays_failed_with_the_calls_traceback(
    pytester, tmp_path
):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        def test_x(boom):
            assert 1 == 2
        """,
        fixtures=_TEARDOWN_BOOM,
    )
    result.assert_outcomes(failed=1, errors=1)
    assert s['status'] == 'failed'
    assert '1 == 2' in s['error']['message']


def test_parametrized_group_with_one_xfailed_row_is_xfailed(pytester, tmp_path):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario("X")
        @pytest.mark.parametrize(
            "n", [1, pytest.param(2, marks=pytest.mark.xfail(reason="two is planned"))]
        )
        def test_x(n):
            with then(t"{n} is one"):
                assert n == 1
        """,
    )
    result.assert_outcomes(passed=1, xfailed=1)
    assert s['status'] == 'xfailed'
    assert s['reason'] is None
    assert s['error'] is None
    assert [case['reason'] for case in s['parameters']['cases']] == [
        None,
        'two is planned',
    ]
    assert [case['status'] for case in s['parameters']['cases']] == [
        'passed',
        'xfailed',
    ]


# --- Reruns ---


@scenario(t'A rerun {pg["scenario"]} is reported as its last attempt ran')
def test_a_rerun_scenario_is_reported_as_its_last_attempt(pytester, tmp_path):
    with given(t'a {pg["scenario"]} that fails its first attempt and passes the next'):
        suite = """
            from pytest_given import scenario, given, then

            attempts = []

            @scenario("Flaky")
            def test_flaky():
                attempts.append(1)
                with given(t"attempt {len(attempts)}"):
                    pass
                with then("it passes on a rerun"):
                    assert len(attempts) > 1
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with pytest-rerunfailures and a JSON `--given-report`'):
        result = pytester.runpytest('--reruns=1', f'--given-report={json_path}')
    with then('pytest counts one rerun and one pass'):
        assert result.parseoutcomes() == {'passed': 1, 'rerun': 1}
    with then(
        t'the {pg["report"]} shows the {pg["scenario"]} passed, with the steps '
        t'of its second attempt'
    ):
        [s] = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
        assert s['status'] == 'passed'
        assert s['error'] is None
        assert s['steps'][0]['narration']['text'] == 'attempt 2'


@pytest.mark.parametrize(
    ('body', 'outcomes', 'status'),
    [
        (
            """
            @scenario("X")
            def test_x():
                with then("ok"):
                    pass
            """,
            {'passed': 1},
            'passed',
        ),
        (
            """
            @scenario("X")
            def test_x():
                with then("it fails"):
                    assert False
            """,
            {'failed': 1, 'rerun': 1},
            'failed',
        ),
        (
            """
            @pytest.fixture
            def broken():
                raise RuntimeError("setup boom")

            @scenario("X")
            def test_x(broken):
                pass
            """,
            {'errors': 1, 'rerun': 1},
            'error',
        ),
    ],
    ids=['first-attempt-passes', 'every-attempt-fails', 'setup-errors'],
)
def test_a_scenario_under_reruns_is_reported(
    pytester, tmp_path, body, outcomes, status
):
    """pytest-rerunfailures logs every report only after teardown, also for an
    attempt it does not rerun."""
    result, s = _run_one_scenario(pytester, tmp_path, body, '--reruns=1')
    assert result.parseoutcomes() == outcomes
    assert s['status'] == status


# --- Helper-function step decorators ---


@scenario(
    t'A helper decorated with a lambda records a {pg["step"]} per call, worded with '
    t"that call's arguments",
    tags=['spec/lambda-text'],
)
def test_a_helper_decorated_with_a_lambda_words_each_call(pytester, tmp_path):
    with given(
        t'a {pg["scenario"]} that calls a helper twice, whose `@when` takes a lambda '
        t'over `coins`'
    ):
        suite = """
            from pytest_given import scenario, then, when

            @when(lambda coins: t'I insert ${sum(coins)}')
            def insert(coins):
                return sum(coins)

            @scenario('Paying in two steps')
            def test_buy():
                paid = insert([1, 1]) + insert([2, 1])
                with then('the coffee is paid'):
                    assert paid == 5
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
        result.assert_outcomes(passed=1)
    with then(t'the {pg["scenario"]} has a when {pg["step"]} for each call'):
        [scn] = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
        first, second, _ = scn['steps']
        assert first['phase'] == second['phase'] == 'when'
    with then('each step reads the sum of the coins of its call, recorded as a value'):
        assert first['narration']['text'] == 'I insert $2'
        assert second['narration']['text'] == 'I insert $3'
        assert first['narration']['parts'] == [
            {'value': 'I insert $'},
            {'rendered': '2'},
        ]


_MISNAMED_LAMBDAS = {
    "a helper's decorator": """
        from pytest_given import scenario, then, when

        @when(lambda gest: t'{gest} books a room')
        def book(guest):
            return guest

        @scenario('Booking a room')
        def test_book():
            booked = book('Ada')
            with then('it is booked'):
                assert booked
        """,
    'a given annotation': """
        from typing import Annotated
        import pytest
        from pytest_given import given, scenario, then

        @scenario('Booking a room')
        @pytest.mark.parametrize('guest', ['Ada'])
        def test_book(guest: Annotated[str, given(lambda gest: t'a guest {gest}')]):
            with then('it is booked'):
                assert guest
        """,
}


@scenario(
    'A lambda parameter that is not one of its helper or test is refused',
    tags=['spec/lambda-text', 'validation'],
)
@pytest.mark.parametrize(
    ('place', 'function'),
    [("a helper's decorator", 'book'), ('a given annotation', 'test_book')],
)
def test_a_lambda_parameter_naming_nothing_is_refused(
    pytester, tmp_path, place, function
):
    with given(t'a lambda in {place}, whose parameter misspells `guest` as `gest`'):
        suite = textwrap.dedent(_MISNAMED_LAMBDAS[place]).strip()
        pytester.makepyfile(suite)
        attach('suite', suite)
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then(
        t'the error names `gest`, and `guest` as the parameter {function} does have'
    ):
        assert (
            f"takes 'gest', which is not a named parameter of {function}. "
            f"Available parameters: ['guest']"
        ) in result.stdout.str()
    with then('no test passes'):
        assert 'passed' not in result.outlines[-1]
        assert result.ret not in (pytest.ExitCode.OK, pytest.ExitCode.INTERNAL_ERROR)
    with then(t'no {pg["report"]} is written'):
        assert not json_path.exists()


def test_lambda_on_fixture_raises(pytester, tmp_path):
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture
        @given(lambda initial: t'a balance of ${initial}')
        def balance(initial=10):
            return initial

        @scenario('x')
        def test_x(balance):
            with then('ok'):
                pass
        """
    )
    result = pytester.runpytest('-v')
    assert result.ret != 0
    result.stdout.fnmatch_lines(['*fixture*balance*is not supported*'])


def test_helper_function_decorator_called_outside_scenario_is_silent(pytester):
    """A @when helper called from a non-@scenario test runs without warning or error."""
    pytester.makepyfile(
        """
        from pytest_given import when

        @when('does work')
        def do_work():
            return 42

        def test_plain():
            assert do_work() == 42
        """
    )
    result = pytester.runpytest('-W', 'error', '-v')
    assert result.ret == 0


# --- Source capture and source links ---


def test_scenario_source_captured_in_json(pytester, tmp_path):
    """Each scenario in the JSON carries a source {relpath, line}."""
    pytester.makepyfile(
        test_src_link="""
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    src = data['scenarios'][0]['source']
    assert src is not None
    assert src['relpath'].endswith('test_src_link.py')
    assert isinstance(src['line'], int)
    assert src['line'] >= 1


def test_parametrized_scenario_source_captured_in_json(pytester, tmp_path):
    """Parametrized scenarios survive grouping with their source intact."""
    pytester.makepyfile(
        test_src_link_param="""
        import pytest
        from pytest_given import scenario, when

        @scenario("A")
        @pytest.mark.parametrize("x", [1, 2])
        def test_a(x):
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=2)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert len(data['scenarios']) == 1
    src = data['scenarios'][0]['source']
    assert src is not None
    assert src['relpath'].endswith('test_src_link_param.py')
    assert isinstance(src['line'], int)
    assert src['line'] >= 1


def test_story_source_captured_in_json(pytester, tmp_path):
    """story() records the source location of its construction site."""
    pytester.makepyfile(
        test_story_src="""
        from pytest_given import Glossary, scenario, sentence, story, when

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Booking', [sentence(guest, search, room)])

        @scenario('A', pins=s[1])
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert len(data['stories']) == 1
    src = data['stories'][0]['source']
    assert src is not None
    assert src['relpath'].endswith('test_story_src.py')
    assert isinstance(src['line'], int)
    assert src['line'] >= 1


def test_glossary_term_source_captured_in_json(pytester, tmp_path):
    """Glossary terms record the source location of first registration."""
    pytester.makepyfile(
        test_glossary_src="""
        from pytest_given import Glossary, scenario, sentence, story, when

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Booking', [sentence(guest, search, room)])

        @scenario('A', pins=s[1])
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    terms = data['glossary']['terms']
    assert terms, 'expected at least one glossary term'
    for term in terms:
        src = term['source']
        assert src is not None, f'term {term["canonical"]} missing source'
        assert src['relpath'].endswith('test_glossary_src.py')
        assert isinstance(src['line'], int)
        assert src['line'] >= 1


@scenario(
    t'The {pg["report"]} stores a definition as written, each '
    t'{pg["definition ref"]} a {pg["term ref"]} part',
    tags=['spec/definition-refs'],
)
def test_the_report_stores_a_definition_as_written_with_its_refs_as_parts(
    pytester, tmp_path
):
    with given(
        t'a {pg["glossary"]} declared in code whose Guest definition bolds Room, '
        t'a {pg["term"]} declared after it'
    ):
        conftest = """
            from pytest_given import Glossary

            g = Glossary()
            guest = g.actor('Guest', 'Books a **Room** for a stay.')
            room = g.work_object('Room')
            """
        pytester.makeconftest(conftest)
        attach('conftest', textwrap.dedent(conftest).strip())
        pytester.makepyfile(
            """
            from conftest import guest
            from pytest_given import scenario, when

            @scenario(t'A {guest} books')
            def test_a():
                with when('x'):
                    pass
            """
        )
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
        result.assert_outcomes(passed=1)
        [guest, _] = json.loads(json_path.read_text(encoding='utf-8'))['glossary'][
            'terms'
        ]
        attach('definition', guest['definition'])
    with then("the definition's text is as written, bold included"):
        assert guest['definition']['text'] == 'Books a **Room** for a stay.'
    with then(
        t'its parts hold the {pg["definition ref"]} as a {pg["term ref"]} to Room'
    ):
        assert guest['definition']['parts'] == [
            {'value': 'Books a '},
            {'term_id': 'room', 'display': 'Room'},
            {'value': ' for a stay.'},
        ]


def test_glossary_term_source_captured_when_declared_in_conftest(pytester, tmp_path):
    """Glossary terms registered at the top level of conftest.py — a common
    shared-fixture pattern — must capture source even though conftest is
    imported before `pytest_configure`."""
    pytester.makeconftest(
        """
        from pytest_given import Glossary, sentence, story
        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('ConftestStory', [sentence(guest, search, room)])
        """
    )
    pytester.makepyfile(
        test_conf_src="""
        from conftest import s
        from pytest_given import scenario, when

        @scenario('A', pins=s[1])
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    terms = data['glossary']['terms']
    assert terms, 'expected at least one glossary term'
    for term in terms:
        src = term['source']
        assert src is not None, f'term {term["canonical"]} missing source'
        assert src['relpath'].endswith('conftest.py')
    assert data['stories']
    story_src = data['stories'][0]['source']
    assert story_src is not None
    assert story_src['relpath'].endswith('conftest.py')


def test_metadata_commit_sha_captured(pytester, tmp_path, monkeypatch):
    """metadata.commit_sha is populated from env vars."""
    monkeypatch.setenv('GITHUB_SHA', 'integration-sha')
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['metadata']['commit_sha'] == 'integration-sha'


def test_given_source_link_cli_flag_emits_anchor(pytester, tmp_path):
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    html_path = tmp_path / 'report.html'
    result = pytester.runpytest(
        f'--given-report={json_path}',
        f'--given-report={html_path}',
        '--given-source-link=vscode',
    )
    result.assert_outcomes(passed=1)
    content = html_path.read_text(encoding='utf-8')
    assert '<a href="vscode://file/' in content
    assert '<div class="scenario-source">' in content


@scenario(
    t'An editor {pg["source link"]} opens the file under the rootdir, '
    t'wherever pytest runs from'
)
def test_editor_source_link_resolves_against_the_rootdir(
    pytester, monkeypatch, tmp_path
):
    with given('a suite whose test sits in a subdirectory, run from inside it'):
        pytester.makepyprojecttoml('[tool.pytest]\n')
        suite = """
            from pytest_given import scenario, when

            @scenario("A")
            def test_a():
                with when("x"):
                    pass
            """
        subdir = pytester.path / 'sub'
        subdir.mkdir()
        (subdir / 'test_a.py').write_text(textwrap.dedent(suite), encoding='utf-8')
        monkeypatch.chdir(subdir)
    with when('the HTML report renders with the vscode preset'):
        html_path = tmp_path / 'report.html'
        result = pytester.runpytest(
            f'--given-report={html_path}', '--given-source-link=vscode'
        )
    with then("the link names the test file's path from the rootdir"):
        result.assert_outcomes(passed=1)
        expected = (subdir / 'test_a.py').resolve().as_posix()
        assert f'vscode://file/{expected}:' in html_path.read_text(encoding='utf-8')


def test_given_source_link_ini_value(pytester, tmp_path):
    pytester.makeini(
        """
        [pytest]
        given_source_link = zed
        """
    )
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    html_path = tmp_path / 'report.html'
    pytester.runpytest(
        f'--given-report={json_path}',
        f'--given-report={html_path}',
    )
    content = html_path.read_text(encoding='utf-8')
    assert '<a href="zed://file/' in content


def test_given_source_link_cli_overrides_ini(pytester, tmp_path):
    pytester.makeini(
        """
        [pytest]
        given_source_link = zed
        """
    )
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    html_path = tmp_path / 'report.html'
    pytester.runpytest(
        f'--given-report={json_path}',
        f'--given-report={html_path}',
        '--given-source-link=vscode',
    )
    content = html_path.read_text(encoding='utf-8')
    assert '<a href="vscode://file/' in content
    assert 'zed://file/' not in content


def test_given_source_link_unknown_preset_raises(pytester, tmp_path):
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(
        f'--given-report={json_path}',
        '--given-report=report.html',
        '--given-source-link=emacs',
    )
    assert 'emacs' in (result.stderr.str() + result.stdout.str())


def test_step_pins_propagate_to_report(pytester):
    pytester.makepyfile("""
        from pytest_given import Glossary, given, scenario, sentence, story, when

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Pin Propagation', [
            sentence(guest, search, room),
            sentence(guest('Alice'), search, room),
            sentence(guest, search, room('Suite'))])

        @scenario('a scenario', stories=s)
        def test_x():
            with given('setup', pins=s[1]):
                pass
            with when('action', pins=[s[2], s[3]]):
                pass
    """)
    result = pytester.runpytest('--given-report=report.json')
    result.assert_outcomes(passed=1)
    data = json.loads(pytester.path.joinpath('report.json').read_text(encoding='utf-8'))
    steps = data['scenarios'][0]['steps']
    assert steps[0]['pins'] == [{'story_id': 'pin-propagation', 'sentence_id': 1}]
    assert steps[1]['pins'] == [
        {'story_id': 'pin-propagation', 'sentence_id': 2},
        {'story_id': 'pin-propagation', 'sentence_id': 3},
    ]


# --- Story binding recorded on the scenario ---


def test_scenario_story_ids_and_pins_appear_in_report(pytester):
    pytester.makepyfile("""
        from pytest_given import Glossary, given, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Book', [sentence(guest, search, room)])

        @scenario('x', pins=s[1])
        def test_x():
            with given('setup'):
                pass
            with given('opted out', pins=[]):
                pass
    """)
    pytester.runpytest('--given-report=report.json')
    data = json.loads(pytester.path.joinpath('report.json').read_text(encoding='utf-8'))
    scn = data['scenarios'][0]
    # A scenario pin covers its story without naming it in stories=.
    assert scn['story_ids'] == []
    assert scn['pins'] == [{'story_id': 'book', 'sentence_id': 1}]
    assert [step['pins'] for step in scn['steps']] == [None, []]


@scenario(
    t'A {pg["scenario"]} is matched against each of its {pg["story"].s}',
    stories=adopt_pytest_given,
)
def test_scenario_matched_against_two_stories(pytester, tmp_path):
    with given(
        t'a {pg["scenario"]} binding two {pg["story"].s} whose '
        t'{pg["sentence"]} its {pg["narration"]} fits'
    ):
        suite = """
            from pytest_given import Glossary, scenario, sentence, story, when

            g = Glossary()
            guest = g.actor('Guest')
            search = g.activity('search')
            room = g.work_object('Room')
            a = story('Book', [sentence(guest, search, room)])
            b = story('Stay', [sentence(guest, search, room)])

            @scenario('both', stories=[a, b])
            def test_both():
                with when(t'the {guest} does a {search} for a {room}'):
                    pass
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['match']
    ):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('the test passes'):
        result.assert_outcomes(passed=1)
    with then(
        t'the {pg["scenario"]} binds both '
        t'{pg["story"].s} and covers the {pg["sentence"]} of each'
    ):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        scenario_id = data['scenarios'][0]['id']
        assert data['scenarios'][0]['story_ids'] == ['book', 'stay']
        assert [
            (record['story_id'], record['sentence_id'], record['scenario_ids'])
            for record in _coverage(data)
        ] == [('book', 1, [scenario_id]), ('stay', 1, [scenario_id])]


# --- Story binding validated at import ---


def test_scenario_pin_missing_from_its_story_raises_at_import(pytester):
    pytester.makepyfile("""
        from pytest_given import Glossary, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Book', [sentence(guest, search, room)])

        @scenario('x', pins=s['cancel'])
        def test_x():
            pass
    """)
    result = pytester.runpytest('--collect-only')
    assert result.ret != 0
    # The handle is looked up where it is written, so the traceback points at
    # the `@scenario(...)` line rather than naming a node ID.
    result.stdout.fnmatch_lines(["*story 'Book' has no sentence 'cancel'*"])
    assert 'INTERNALERROR' not in result.stdout.str()


# --- Which stories a report shows, and which pins count ---


@scenario(
    t'A declared {pg["story"]} appears in the report even when no '
    t'{pg["scenario"]} covers it',
    stories=adopt_pytest_given,
)
def test_a_declared_story_no_scenario_covers_appears(pytester, tmp_path):
    with given(
        t'a suite declaring a {pg["story"]} that no {pg["scenario"]} '
        t'names or {pg["pin"].s}'
    ):
        suite = """
            from pytest_given import Glossary, given, scenario, sentence, story

            g = Glossary()
            guest = g.actor('Guest')
            search = g.activity('search')
            room = g.work_object('Room')
            story('Unread', [sentence(guest, search, room)])

            @scenario('x')
            def test_x():
                with given('something'):
                    pass
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['match']
    ):
        pytester.runpytest(f'--given-report={json_path}')
    with then(
        t'the report lists the {pg["story"]}, its {pg["sentence"]} covered by nothing'
    ):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        assert [one['title'] for one in data['stories']] == ['Unread']
        assert [record['scenario_ids'] for record in _coverage(data)] == [[]]


@scenario(
    t'A pinned {pg["scenario"]} still counts its {pg["step"]} {pg["pin"].s}',
    stories=adopt_pytest_given,
)
def test_a_pinned_scenario_still_counts_its_step_pins(pytester, tmp_path):
    with given(
        t'a {pg["scenario"]} pinning one {pg["sentence"]}, whose '
        t'{pg["step"].s} pin a second and narrate a third'
    ):
        suite = """
            from pytest_given import Glossary, given, scenario, sentence, story

            g = Glossary()
            guest = g.actor('Guest')
            search = g.activity('search')
            room = g.work_object('Room')
            s = story('Book', [
                sentence(guest('Alice'), search, room),
                sentence(guest('Bob'), search, room),
                sentence(guest, search, room)])

            @scenario('x', stories=s, pins=s[1])
            def test_x():
                with given('a pinned step', pins=s[2]):
                    pass
                with given(t'the {guest} does a {search} for a {room}'):
                    pass
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['match']
    ):
        pytester.runpytest(f'--given-report={json_path}')
    with then(
        t'the {pg["scenario"]} covers both pinned {pg["sentence"].s} '
        t'and not the one its narration would match'
    ):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        scenario_id = data['scenarios'][0]['id']
        assert [
            record['sentence_id']
            for record in _coverage(data)
            if scenario_id in record['scenario_ids']
        ] == [1, 2]


@scenario(
    t'A {pg["step"]} {pg["pin"]} into a {pg["story"]} outside stories= covers it',
    stories=adopt_pytest_given,
)
def test_a_step_pin_into_a_story_outside_stories_covers_it(pytester, tmp_path):
    with given(
        t'a {pg["step"]} pinning a {pg["story"]} its {pg["scenario"]} does not name'
    ):
        suite = """
            from pytest_given import Glossary, given, scenario, sentence, story

            g = Glossary()
            guest = g.actor('Guest')
            search = g.activity('search')
            room = g.work_object('Room')
            a = story('Book', [sentence(guest, search, room)])
            b = story('Stay', [sentence(guest, search, room)])

            @scenario('x', stories=a)
            def test_x():
                with given('thing', pins=b[1]):
                    pass
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['match']
    ):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then(
        t'the {pg["scenario"]} passes and covers the pinned '
        t'{pg["sentence"]}, in the {pg["story"]} it did not name'
    ):
        result.assert_outcomes(passed=1)
        data = json.loads(json_path.read_text(encoding='utf-8'))
        scenario_id = data['scenarios'][0]['id']
        assert [
            (record['story_id'], record['scenario_ids']) for record in _coverage(data)
        ] == [('book', []), ('stay', [scenario_id])]


@scenario(
    t'A wide {pg["fixture recording"]} keeps its {pg["pin"].s} in every '
    t'{pg["scenario"]} it is grafted into',
    stories=adopt_pytest_given,
)
def test_a_wide_fixture_pin_counts_in_every_scenario_it_reaches(pytester, tmp_path):
    with given(
        t'a module-scoped {pg["step fixture"]} pinning a {pg["sentence"]}, '
        t'set up first by an unannotated test'
    ):
        suite = """
            import pytest
            from pytest_given import Glossary, given, scenario, sentence, story

            g = Glossary()
            guest = g.actor('Guest')
            search = g.activity('search')
            room = g.work_object('Room')
            a = story('Book', [sentence(guest, search, room)])
            b = story('Stay', [sentence(guest, search, room)])

            @pytest.fixture(scope='module')
            @given('a module-scoped arrangement')
            def wide():
                with given('an inner step', pins=a[1]):
                    pass
                yield 1

            def test_unannotated(wide):
                assert wide == 1

            @scenario('first', stories=a)
            def test_first(wide):
                pass

            @scenario('second', stories=b)
            def test_second(wide):
                pass
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['graft']
    ):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then(
        t'every test passes, and both {pg["scenario"].s} cover the pinned '
        t'{pg["sentence"]}, whichever {pg["story"]} they name'
    ):
        result.assert_outcomes(passed=3)
        data = json.loads(json_path.read_text(encoding='utf-8'))
        covering = {
            record['story_id']: record['scenario_ids'] for record in _coverage(data)
        }
        assert [node_id.rsplit('::', 1)[1] for node_id in covering['book']] == [
            'test_first',
            'test_second',
        ]


# --- Given annotations and fixture labels carry pins ---


@scenario(
    t"A {pg['given annotation']}'s {pg['pin']} lands on the {pg['step']} it adds",
    stories=adopt_pytest_given,
)
def test_a_pin_on_a_given_annotation_pins_its_step(pytester):
    with given(
        t'a {pg["scenario"]} whose {pg["given annotation"]} on a '
        t'{pg["plain fixture"]} carries a {pg["pin"]}'
    ):
        suite = """
            from typing import Annotated
            import pytest
            from pytest_given import Glossary, given, scenario, sentence, story

            g = Glossary()
            guest = g.actor('Guest')
            search = g.activity('search')
            room = g.work_object('Room')
            s = story('Book', [sentence(guest, search, room)])

            @pytest.fixture
            def room_number():
                return 7

            @scenario('x', stories=s)
            def test_x(room_number: Annotated[int, given('a room', pins=s[1])]):
                pass
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
    with when('the suite runs', pins=adopt_pytest_given['graft']):
        result = pytester.runpytest('--given-report=report.json')
    with then(t"the annotation's {pg['step']} carries the {pg['pin']}"):
        result.assert_outcomes(passed=1)
        data = json.loads(
            pytester.path.joinpath('report.json').read_text(encoding='utf-8')
        )
        assert data['scenarios'][0]['steps'][0]['pins'] == [
            {'story_id': 'book', 'sentence_id': 1}
        ]


@scenario(
    t'A {pg["given annotation"]} retells the {pg["pin"].s} of the '
    t'{pg["step fixture"]} label it replaces',
    stories=adopt_pytest_given,
)
@pytest.mark.parametrize(
    ('annotation_pins', 'root_sentences'),
    [('None', [1]), ('[]', []), ('[a[2]]', [2])],
    ids=['none-keeps', 'empty-clears', 'list-replaces'],
)
def test_a_given_annotation_retells_the_step_fixture_pins(
    pytester, annotation_pins, root_sentences
):
    with given(
        t'a {pg["story"]} `a`, and a {pg["given annotation"]} with '
        t'pins={annotation_pins} over a {pg["step fixture"]} pinning a[1]'
    ):
        suite = f"""
            from typing import Annotated
            import pytest
            from pytest_given import Glossary, given, scenario, sentence, story

            g = Glossary()
            guest = g.actor('Guest')
            search = g.activity('search')
            room = g.work_object('Room')
            a = story('Book', [
                sentence(guest, search, room),
                sentence(guest('Alice'), search, room),
                sentence(guest('Bob'), search, room)])

            @pytest.fixture
            @given('a fixture label', pins=a[1])
            def arranged():
                with given('an inner step', pins=a[3]):
                    pass
                return 1

            @scenario('x', stories=a)
            def test_x(
                arranged: Annotated[
                    int, given('a retold label', pins={annotation_pins})
                ],
            ):
                pass
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
    with when('the suite runs', pins=adopt_pytest_given['graft']):
        result = pytester.runpytest('--given-report=report.json')
    with then(t'the grafted root pins the sentences {root_sentences} of `a`'):
        result.assert_outcomes(passed=1)
        data = json.loads(
            pytester.path.joinpath('report.json').read_text(encoding='utf-8')
        )
        root = data['scenarios'][0]['steps'][0]
        assert root['narration']['text'] == 'a retold label'
        assert root['pins'] == [
            {'story_id': 'book', 'sentence_id': sentence_id}
            for sentence_id in root_sentences
        ]
    with then(t'the inner {pg["step"]} keeps its own {pg["pin"]}, a[3]'):
        assert root['children'][0]['pins'] == [{'story_id': 'book', 'sentence_id': 3}]


def test_fixture_label_pin_reaches_the_grafted_step_and_coverage(pytester):
    pytester.makepyfile("""
        import pytest
        from pytest_given import Glossary, given, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        a = story('Book', [
            sentence(guest, search, room),
            sentence(guest('Alice'), search, room)])

        @pytest.fixture
        @given('a fixture label', pins=a[2])
        def arranged():
            return 1

        @scenario('x', stories=a)
        def test_x(arranged):
            pass
    """)
    result = pytester.runpytest('--given-report=report.json')
    result.assert_outcomes(passed=1)
    data = json.loads(pytester.path.joinpath('report.json').read_text(encoding='utf-8'))
    scenario_record = data['scenarios'][0]
    assert scenario_record['steps'][0]['pins'] == [
        {'story_id': 'book', 'sentence_id': 2}
    ]
    covering = {
        record['sentence_id']: record['scenario_ids'] for record in _coverage(data)
    }
    assert covering[2] == [scenario_record['id']]


# --- Session-finish discovery, and what serde leaves out ---


def test_session_finish_populates_report_stories_and_glossary(pytester):
    pytester.makepyfile("""
        from pytest_given import Glossary, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Book', [sentence(guest, search, room)])

        @scenario('x', stories=s)
        def test_x():
            pass
    """)
    pytester.runpytest('--given-report=report.json')
    data = json.loads(pytester.path.joinpath('report.json').read_text(encoding='utf-8'))
    assert len(data['stories']) == 1
    assert data['stories'][0]['title'] == 'Book'
    assert data['glossary'] is not None
    assert {t['id'] for t in data['glossary']['terms']} == {'guest', 'search', 'room'}


@pytest.mark.usefixtures('isolated_story_registry')
def test_session_finish_warns_of_a_story_declared_before_the_session(pytester):
    """A module imported before the session starts — a `-p` plugin here, a
    cached test module on a repeated `pytest.main()` — declared its story into
    a registry the session then cleared, so the report cannot carry it. The
    plugin declares into this outer session's registry too, hence the
    isolation."""
    pytester.makepyfile(
        early_stories="""
            from pytest_given import Glossary, sentence, story

            g = Glossary()
            guest = g.actor('Guest')
            search = g.activity('search')
            room = g.work_object('Room')
            flow = story('Early', [sentence(guest, search, room)])
        """,
        test_early="""
            from early_stories import flow
            from pytest_given import scenario

            @scenario('pinned', pins=flow[1])
            def test_pinned():
                pass

            @scenario('matched', stories=flow)
            def test_matched():
                pass
        """,
    )
    pytester.syspathinsert()
    result = pytester.runpytest('-p', 'early_stories', '--given-report=report.json')
    result.assert_outcomes(passed=2)
    result.stdout.fnmatch_lines(
        ["*scenarios name stories this run never declared: 'early'*"]
    )
    data = json.loads(pytester.path.joinpath('report.json').read_text(encoding='utf-8'))
    assert data['stories'] == []


@scenario(
    t'A plugin registered from a conftest warns instead of degrading silently',
    tags=['validation'],
)
def test_a_conftest_registered_plugin_warns_instead_of_degrading_silently(
    pytester, tmp_path
):
    """Its conftest's import-time Story and GlossaryTerm declarations lose
    their source links, which would otherwise go unnoticed."""
    with given(t'a {pg["scenario"]} and a conftest that registers the plugin'):
        pytester.makeconftest("pytest_plugins = ['pytest_given.plugin']")
        pytester.makepyfile(_SUITE)
        json_path = tmp_path / 'report.json'
    with when('the suite runs with plugin autoload disabled'):
        # In a subprocess, like every late-load test: a late-loaded plugin
        # keeps the registries it finds, and in-process those hold the outer
        # session's glossaries.
        result = pytester.runpytest_subprocess(
            '--disable-plugin-autoload', f'--given-report={json_path}'
        )
    with then('the run passes and the report is still written'):
        result.assert_outcomes(passed=1)
        data = json.loads(json_path.read_text(encoding='utf-8'))
        assert data['scenarios'][0]['narration']['text'] == 'Buy coffee'
    with then(t'the {pg["scenario"]} keeps its rootdir-relative source'):
        assert data['scenarios'][0]['source']['relpath'] == (
            'test_a_conftest_registered_plugin_warns_instead_of_degrading_silently.py'
        )
    with then("pytest's warnings summary says it loaded too late to prepare capture"):
        assert 'PytestGivenWarning: pytest-given loaded too late' in result.stdout.str()


def test_a_p_flag_registration_needs_no_late_bootstrap(pytester, tmp_path):
    pytester.makepyfile(_SUITE)
    result = pytester.runpytest(
        '-p',
        'given',
        '--disable-plugin-autoload',
        f'--given-report={tmp_path / "r.json"}',
    )
    result.assert_outcomes(passed=1)
    assert 'too late' not in result.stdout.str()


def test_the_late_load_warning_obeys_filterwarnings(pytester):
    pytester.makeconftest("pytest_plugins = ['pytest_given.plugin']")
    pytester.makepyfile(_SUITE)
    result = pytester.runpytest_subprocess(
        '--disable-plugin-autoload',
        '-W',
        'ignore::pytest_given.PytestGivenWarning',
    )
    result.assert_outcomes(passed=1)
    assert 'too late' not in result.stdout.str()


def test_session_finish_with_no_stories_leaves_glossary_none(pytester):
    pytester.makepyfile("""
        from pytest_given import scenario

        @scenario('x')
        def test_x():
            pass
    """)
    pytester.runpytest('--given-report=report.json')
    data = json.loads(pytester.path.joinpath('report.json').read_text(encoding='utf-8'))
    assert data['stories'] == []
    assert data['glossary'] is None


def test_report_json_excludes_underscore_fields(pytester):
    """`_by_id` on Glossary must not appear in the JSON output."""
    pytester.makepyfile("""
        from pytest_given import Glossary, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Book JSON Filter', [sentence(guest, search, room)])

        @scenario('x', stories=s)
        def test_x():
            pass
    """)
    pytester.runpytest('--given-report=report.json')
    raw = pytester.path.joinpath('report.json').read_text(encoding='utf-8')
    assert '_by_id' not in raw


# --- Glossary discovery: every glossary registers when constructed ---


GLOSSARY_IN_TEST_MODULE = """
from pytest_given import Glossary, scenario, when

g = Glossary()
guest = g.actor('Guest')


@scenario('A guest arrives')
def test_guest_arrives():
    with when(t'the {guest} arrives'):
        pass
"""


@scenario(
    t'A {pg["glossary"]} declared in a test module reaches the {pg["report"]} '
    t'without a {pg["story"]}'
)
def test_glossary_in_a_test_module_is_discovered_without_a_story(pytester):
    with given(
        t'a test module that declares a {pg["glossary"]}, with no '
        t'{pg["story"]} and no conftest'
    ):
        pytester.makepyfile(GLOSSARY_IN_TEST_MODULE)
        attach('test_module.py', GLOSSARY_IN_TEST_MODULE.strip())
    with when('the suite runs with a JSON `--given-report`'):
        pytester.runpytest('--given-report=report.json')
    with then(t'the {pg["report"]} carries the {pg["glossary"]}'):
        data = json.loads(
            pytester.path.joinpath('report.json').read_text(encoding='utf-8')
        )
        assert [term['id'] for term in data['glossary']['terms']] == ['guest']


GLOSSARY_BUILT_IN_A_TEST = """
from pytest_given import Glossary, scenario

g = Glossary()
g.actor('Guest')


@scenario('x')
def test_x():
    Glossary().actor('Host')
"""


@scenario(
    t"A {pg['glossary']} a test constructs while it runs is not the suite's "
    t'{pg["glossary"]}'
)
def test_a_glossary_constructed_in_a_test_does_not_count(pytester):
    with given(
        t'a test module with a {pg["glossary"]}, whose test constructs another one'
    ):
        pytester.makepyfile(GLOSSARY_BUILT_IN_A_TEST)
        attach('test_module.py', GLOSSARY_BUILT_IN_A_TEST.strip())
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest('--given-report=report.json')
    with then(t"the {pg['report']} carries the module's {pg['glossary']}"):
        assert result.ret == pytest.ExitCode.OK
        data = json.loads(
            pytester.path.joinpath('report.json').read_text(encoding='utf-8')
        )
        assert [term['id'] for term in data['glossary']['terms']] == ['guest']


TWO_GLOSSARIES_CONFTEST = """
from pytest_given import Glossary

g1 = Glossary()
"""

TWO_GLOSSARIES_TEST_MODULE = """
from pytest_given import Glossary, scenario

g2 = Glossary()


@scenario('x')
def test_x():
    pass
"""


@scenario(
    t"A suite's modules may construct only one {pg['glossary']}",
    tags=['validation'],
)
def test_two_glossaries_raise_naming_where_each_was_constructed(pytester):
    with given(t'a conftest and a test module that each construct a {pg["glossary"]}'):
        pytester.makeconftest(TWO_GLOSSARIES_CONFTEST)
        pytester.makepyfile(TWO_GLOSSARIES_TEST_MODULE)
        attach('conftest.py', TWO_GLOSSARIES_CONFTEST.strip())
        attach('test_module.py', TWO_GLOSSARIES_TEST_MODULE.strip())
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest('--given-report=report.json')
    # Reported through the terminal summary and the exit code, not as a bare
    # traceback out of console_main: the tests themselves all passed, and the
    # run has to say what went wrong with the report instead of dumping a stack.
    with then(
        t'the run fails without a {pg["report"]}, naming where each '
        t'{pg["glossary"]} was constructed'
    ):
        assert result.ret == pytest.ExitCode.TESTS_FAILED
        result.stdout.fnmatch_lines(
            [
                '*report not written*',
                (
                    '*2 distinct glossaries*conftest.py:3*'
                    'test_two_glossaries_raise_naming_where_each_was_constructed.py:3*'
                ),
            ]
        )
        assert not (pytester.path / 'report.json').exists()


# --- Annotated[..., given(...)] on a parameter ---


def test_annotated_given_on_parametrize_value_synthesizes_leaf(pytester, tmp_path):
    """A parametrize column annotated with given(lambda ...) grows a leaf
    given step; grouped view carries a placeholder for the column."""
    pytester.makepyfile(
        """
        from typing import Annotated
        import pytest
        from pytest_given import scenario, given, when

        @scenario('slug rejects empties')
        @pytest.mark.parametrize('text', ['---', ''])
        def test_it(text: Annotated[str, given(lambda text: t'the name {text}')]):
            with when('it is slugified'):
                pass
        """
    )
    json_path = tmp_path / 'out.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    (grouped,) = data['scenarios']
    given_step = grouped['steps'][0]
    assert given_step['phase'] == 'given'
    parts = given_step['narration']['parts']
    names = [p.get('name') for p in parts]
    assert 'text' in names
    placeholder = next(p for p in parts if p.get('name') == 'text')
    assert placeholder['column_id'] == 'text'
    columns = grouped['parameters']['columns']
    assert [c['name'] for c in columns] == ['text']
    assert all(c['kind'] == 'param' for c in columns)
    assert all(c['id'] == c['name'] for c in columns)


def test_annotated_given_on_multiple_param_columns(pytester, tmp_path):
    """Each annotated column of a multi-name parametrize gets its own leaf."""
    pytester.makepyfile(
        """
        from typing import Annotated
        import pytest
        from pytest_given import scenario, given, when

        @scenario('two inputs')
        @pytest.mark.parametrize('a,b', [(1, 2)])
        def test_it(
            a: Annotated[int, given(lambda a: t'a is {a}')],
            b: Annotated[int, given(lambda b: t'b is {b}')],
        ):
            with when('added'):
                pass
        """
    )
    json_path = tmp_path / 'out.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    (grouped,) = data['scenarios']
    given_texts = [
        s['narration']['text'] for s in grouped['steps'] if s['phase'] == 'given'
    ]
    assert given_texts == ['a is {a}', 'b is {b}']


def test_annotated_given_plain_string_on_param_renders_verbatim(pytester, tmp_path):
    pytester.makepyfile(
        """
        from typing import Annotated
        import pytest
        from pytest_given import scenario, given, when

        @scenario('verbatim')
        @pytest.mark.parametrize('cup', [200])
        def test_it(cup: Annotated[int, given('a {cup} ml cup')]):
            with when('brewed'):
                pass
        """
    )
    json_path = tmp_path / 'out.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    (grouped,) = data['scenarios']
    assert grouped['steps'][0]['narration']['text'] == 'a {cup} ml cup'


def test_annotated_given_on_builtin_fixture_synthesizes_leaf(pytester, tmp_path):
    pytester.makepyfile(
        """
        from pathlib import Path
        from typing import Annotated
        from pytest_given import scenario, given, when

        @scenario('uses a temp dir')
        def test_it(tmp_path: Annotated[Path, given('a temporary directory')]):
            with when('something happens'):
                pass
        """
    )
    json_path = tmp_path / 'out.json'
    result = pytester.runpytest(f'--given-report={json_path}')
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    (s,) = data['scenarios']
    assert s['steps'][0]['phase'] == 'given'
    assert s['steps'][0]['narration']['text'] == 'a temporary directory'


def test_annotated_given_overrides_decorated_fixture_label_keeps_body(
    pytester, tmp_path
):
    pytester.makepyfile(
        """
        from typing import Annotated
        import pytest
        from pytest_given import scenario, given, when

        @pytest.fixture
        @given('the default label')
        def machine():
            with given('a recorded child'):
                pass
            return object()

        @scenario('override')
        def test_it(machine: Annotated[object, given('a fancy machine')]):
            with when('used'):
                pass
        """
    )
    json_path = tmp_path / 'out.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    (s,) = data['scenarios']
    root = s['steps'][0]
    assert root['narration']['text'] == 'a fancy machine'
    assert [c['narration']['text'] for c in root['children']] == ['a recorded child']


def test_annotated_given_indirect_parametrize_override_keeps_body(pytester, tmp_path):
    pytester.makepyfile(
        """
        from typing import Annotated
        import pytest
        from pytest_given import scenario, given, when

        @pytest.fixture
        @given('the default label')
        def machine(request):
            with given('a recorded child'):
                pass
            return request.param

        @scenario('indirect override')
        @pytest.mark.parametrize('machine', ['m1'], indirect=True)
        def test_it(machine: Annotated[object, given('an overridden machine')]):
            with when('used'):
                pass
        """
    )
    json_path = tmp_path / 'out.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    (s,) = data['scenarios']
    root = s['steps'][0]
    assert root['narration']['text'] == 'an overridden machine'
    assert [c['narration']['text'] for c in root['children']] == ['a recorded child']


def test_annotated_when_on_param_fails_scenario(pytester, tmp_path):
    pytester.makepyfile(
        """
        from typing import Annotated
        import pytest
        from pytest_given import scenario, when

        @scenario('bad')
        @pytest.mark.parametrize('x', [1])
        def test_it(x: Annotated[int, when('nope')]):
            pass
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(errors=2)
    result.stdout.fnmatch_lines(['*only given*'])


def test_annotated_given_tstring_on_param_fails_scenario(pytester, tmp_path):
    pytester.makepyfile(
        """
        from typing import Annotated
        import pytest
        from pytest_given import scenario, given

        NAME = 'frozen'

        @scenario('bad')
        @pytest.mark.parametrize('x', [1])
        def test_it(x: Annotated[int, given(t'a {NAME} label')]):
            pass
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(errors=2)
    result.stdout.fnmatch_lines(['*t-string*'])


@scenario(
    t'A {pg["given annotation"]} whose t-string names its own parameter is refused, '
    t'since only a lambda can read it',
    tags=['spec/lambda-text', 'validation'],
)
def test_a_tstring_given_annotation_cannot_read_its_parameter(pytester, tmp_path):
    with given(
        t'a {pg["parametrized scenario"]} with a {pg["given annotation"]} on `size`, '
        t'whose t-string holds `size`'
    ):
        suite = """
            from typing import Annotated
            import pytest
            from pytest_given import given, scenario, then

            @scenario('Ordering a cup')
            @pytest.mark.parametrize('size', [200])
            def test_order(size: Annotated[int, given(t'an order for {size} ml')]):
                with then('it is taken'):
                    assert size
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('the test errors, naming the parameter and the lambda to write'):
        result.assert_outcomes(errors=2)
        result.stdout.fnmatch_lines(["*parameter 'size'*t-string*given(lambda size: *"])
    with then(t'no {pg["report"]} is written'):
        assert not json_path.exists()


@pytest.mark.parametrize(
    'label',
    ["t'a {size} ml cup'", "t'a {size.unit} cup'", "t'a {size} cup for {guest}'"],
)
@pytest.mark.parametrize('kind', ['int', 'Missing'])
def test_a_given_annotation_naming_its_own_parameter_in_a_tstring_is_refused(
    pytester, label, kind
):
    """The parameter is no name the annotation can see, so evaluating it fails
    before the t-string reaches `given`."""
    pytester.makepyfile(
        f"""
        from typing import Annotated
        import pytest
        from pytest_given import scenario, given

        @scenario('bad')
        @pytest.mark.parametrize('size', [1])
        def test_it(size: Annotated[{kind}, given({label})]):
            pass
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(errors=2)
    result.stdout.fnmatch_lines(["*parameter 'size'*t-string*given(lambda size: *"])


@scenario(
    t'A {pg["given annotation"]} is narrated even when a type in the '
    t'signature cannot be resolved',
)
def test_a_given_annotation_survives_a_type_only_import(pytester, tmp_path):
    with given(
        t'a {pg["scenario"]} with a {pg["given annotation"]} on two parameters, '
        t'one of them typed with a class imported under `TYPE_CHECKING`'
    ):
        suite = """
            from typing import TYPE_CHECKING, Annotated
            import pytest
            from pytest_given import given, scenario, then

            if TYPE_CHECKING:
                from shop import Shop

            @pytest.fixture
            def shop():
                return 'shop'

            @scenario('Ordering a cup')
            @pytest.mark.parametrize('size', [200])
            def test_order(
                shop: Annotated[Shop, given('an open shop')],
                size: Annotated[int, given(lambda size: t'an order for {size} ml')],
            ):
                with then('it is taken'):
                    assert shop
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
        result.assert_outcomes(passed=1)
    with then(t'both given {pg["step"].s} are in the {pg["report"]}'):
        s = json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0]
        assert [step['narration']['text'] for step in s['steps'][:2]] == [
            'an open shop',
            'an order for {size} ml',
        ]


@scenario(
    t'A {pg["given annotation"]} written as a lambda reads any argument of the test',
    tags=['spec/lambda-text'],
)
def test_a_lambda_given_annotation_reads_any_argument_of_the_test(pytester, tmp_path):
    with given(
        t'a {pg["parametrized scenario"]} with a {pg["given annotation"]} on a '
        t'{pg["plain fixture"]}, whose lambda also takes the parametrized `nights`'
    ):
        suite = """
            from typing import Annotated
            import pytest
            from pytest_given import Glossary, given, scenario, then

            g = Glossary()
            g.work_object("Room")

            @pytest.fixture
            def room():
                return {"number": 101}

            @scenario("Booking a room")
            @pytest.mark.parametrize("nights", [1, 2])
            def test_book(
                nights,
                room: Annotated[
                    dict,
                    given(lambda room, nights:
                        t'{g["room"]} {room["number"]} is free for {nights} nights'),
                ],
            ):
                with then("it is booked"):
                    assert room
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest(f'--given-report={json_path}')
        result.assert_outcomes(passed=2)
    with then(
        t'the given {pg["step"]} reads the fixture value and points `nights` at its '
        t'column'
    ):
        s = json.loads(json_path.read_text(encoding='utf-8'))['scenarios'][0]
        narration = s['steps'][0]['narration']
        assert narration['text'] == 'room 101 is free for {nights} nights'
    with then(t'it holds the {pg["term ref"]}'):
        assert narration['parts'][0]['term_id'] == 'room'


@scenario(
    'A lambda takes the parameters its text needs, by name',
    tags=['spec/lambda-text'],
)
def test_a_lambda_takes_the_parameters_its_text_needs_by_name(pytester, tmp_path):
    with given('a helper whose lambda leaves out one parameter and swaps the others'):
        helper = """
            @when(lambda nights, guest: t'{guest} books {nights} nights')
            def book(guest, room, nights):
                return f'{guest}, {room}, {nights}'
            """
        attach('helper', textwrap.dedent(helper).strip())
    with given(
        t'a test that calls it, whose {pg["given annotation"]} takes one of two '
        t'parametrized values'
    ):
        test = """
            @scenario('Booking a room')
            @pytest.mark.parametrize(('room', 'floor'), [('suite', 3)])
            def test_book(
                room,
                floor: Annotated[int, given(lambda floor: t'a room on floor {floor}')],
            ):
                booking = book('Ada', room, 2)
                with then('it is booked'):
                    assert booking == 'Ada, suite, 2'
            """
        attach('test', textwrap.dedent(test).strip())
    with when('the suite runs with a JSON `--given-report`'):
        imports = 'from typing import Annotated\nfrom pytest_given import when\n'
        result, s = _run_one_scenario(
            pytester, tmp_path, test, fixtures=imports + textwrap.dedent(helper)
        )
        result.assert_outcomes(passed=1)
    with then(t'the {pg["step"]} of the helper reads "Ada books 2 nights"'):
        given_step, when_step, _ = s['steps']
        assert when_step['narration']['text'] == 'Ada books 2 nights'
    with then(t'the {pg["given annotation"]} points at the column it names'):
        assert given_step['narration']['text'] == 'a room on floor {floor}'


_ANNOTATED_SUITE = """
from typing import Annotated

@pytest.fixture
def room(request):
    OUTCOME
    return {"number": 101}

@scenario('Booking a room')
def test_it(room: Annotated[dict, given(LAMBDA)], nights=3):
    with then('it is booked'):
        pass
"""


def _run_annotated(pytester, tmp_path, lambda_text, outcome='pass'):
    suite = _ANNOTATED_SUITE.replace('LAMBDA', lambda_text).replace('OUTCOME', outcome)
    return _run_one_scenario(pytester, tmp_path, suite)


def _first_step_text(scenario_json):
    return scenario_json['steps'][0]['narration']['text']


def test_a_lambda_given_annotation_works_without_parametrize(pytester, tmp_path):
    result, s = _run_annotated(
        pytester, tmp_path, 'lambda room: t\'room {room["number"]}\''
    )
    result.assert_outcomes(passed=1)
    assert _first_step_text(s) == 'room 101'


@pytest.mark.parametrize(
    'fixture', ['@pytest.fixture', '@pytest.fixture(autouse=True)']
)
def test_a_given_annotation_shows_the_default_a_fixture_does_not_replace(
    pytester, tmp_path, fixture
):
    """pytest passes no fixture to a parameter with a default."""
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        f"""
        from typing import Annotated

        {fixture}
        def size():
            return 7

        @scenario('Brewing')
        @pytest.mark.usefixtures('size')
        def test_it(size: Annotated[int, given(lambda size: t'{{size}} ml')] = 5):
            with then('it is the default'):
                assert size == 5
        """,
    )
    result.assert_outcomes(passed=1)
    assert _first_step_text(s) == '5 ml'


@pytest.mark.parametrize(
    'parameters',
    [
        "tmp_path: Annotated[numpy.ndarray, given('an array')]",
        (
            "tmp_path: Annotated[object, given(lambda tmp_path: t'in {tmp_path}')], "
            'capsys: numpy.ndarray'
        ),
    ],
    ids=['in-the-annotation', 'beside-a-lambda'],
)
def test_a_skipped_test_may_lack_what_its_annotations_need(
    pytester, tmp_path, parameters
):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        f"""
        from typing import Annotated

        numpy = None  # as after a failed import

        @scenario('Summing')
        @pytest.mark.skipif(numpy is None, reason='no numpy')
        def test_it(
            {parameters},
            monkeypatch: Annotated[object, given('a patch')],
        ):
            pass
        """,
    )
    result.assert_outcomes(skipped=1)
    assert s['status'] == 'skipped'
    assert [step['narration']['text'] for step in s['steps']] == ['a patch']


def test_a_lambda_given_annotation_that_raises_is_an_error(pytester, tmp_path):
    result, _s = _run_annotated(
        pytester, tmp_path, "lambda room: t'room {room.number}'"
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(["*AttributeError: *'number'*"])


@pytest.mark.parametrize(
    ('outcome', 'status'),
    [('raise ValueError("no room")', 'error'), ('pytest.skip("no room")', 'skipped')],
)
def test_a_lambda_given_annotation_is_left_out_when_setup_did_not_pass(
    pytester, tmp_path, outcome, status
):
    """The fixture value it reads does not exist, and the setup's own outcome is
    the one to show."""
    result, s = _run_annotated(
        pytester, tmp_path, "lambda room: t'room {room}'", outcome
    )
    assert 'KeyError' not in result.stdout.str()
    assert s['status'] == status
    assert s['steps'] == []


@pytest.mark.parametrize(
    ('mark', 'params'),
    [
        ("@pytest.mark.parametrize('room', [101], indirect=True)", ''),
        ('', '(params=[101])'),
    ],
    ids=['indirect', 'fixture-params'],
)
def test_a_lambda_given_annotation_does_not_read_the_param_of_a_failed_fixture(
    pytester, tmp_path, mark, params
):
    """The test would have seen what the fixture makes of it, never the param
    itself. A directly parametrized value is the test's own, reached or not."""
    _result, s = _run_one_scenario(
        pytester,
        tmp_path,
        f"""
        from typing import Annotated

        @pytest.fixture{params}
        def room(request):
            raise ValueError('no room')

        @scenario('Booking a room')
        {mark}
        @pytest.mark.parametrize('nights', [3])
        def test_it(
            room: Annotated[int, given(lambda room: t'room {{room}}')],
            nights: Annotated[int, given(lambda nights: t'{{nights}} nights')],
        ):
            with then('it is booked'):
                pass
        """,
    )
    assert s['status'] == 'error'
    assert [step['narration']['text'] for step in s['steps']] == ['{nights} nights']


def test_a_lambda_given_annotation_reads_a_parameter_with_a_default(pytester, tmp_path):
    _result, s = _run_annotated(
        pytester,
        tmp_path,
        'lambda room, nights: t\'room {room["number"]} for {nights}\'',
    )
    assert _first_step_text(s) == 'room 101 for 3'


@pytest.mark.parametrize(
    ('decorator', 'receiver', 'text'),
    [
        ('', 'self', 'in TestStay'),
        ('@classmethod', 'cls', 'in type'),
    ],
)
def test_a_lambda_given_annotation_reads_what_a_method_is_bound_to(
    pytester, tmp_path, decorator, receiver, text
):
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        f"""
        from typing import Annotated

        class TestStay:
            {decorator}
            @scenario('A stay')
            def test_it(
                {receiver},
                tmp_path: Annotated[
                    object,
                    given(lambda {receiver}: t'in {{type({receiver}).__name__}}'),
                ],
            ):
                with then('it is over'):
                    pass
        """,
    )
    result.assert_outcomes(passed=1)
    assert _first_step_text(s) == text


def test_a_lambda_given_annotation_cannot_read_what_the_test_body_is_given(pytester):
    """A patch passes its argument after setup, so there is no value to read."""
    pytester.makepyfile(
        """
        import os
        from typing import Annotated
        from unittest import mock
        from pytest_given import given, scenario, then

        @scenario('Patched')
        @mock.patch('os.getcwd')
        def test_it(
            getcwd,
            tmp_path: Annotated[object, given(lambda getcwd: t'{getcwd}')],
        ):
            with then('it is patched'):
                pass
        """
    )
    result = pytester.runpytest()
    result.assert_outcomes(errors=2)
    result.stdout.fnmatch_lines(["*parameter 'tmp_path'*'getcwd'*no value*setup*"])


_BESIDE_ANOTHER_TYPE = """
from typing import TYPE_CHECKING, Annotated
import types

if TYPE_CHECKING:
    from stubs import TypeOnly

stubs = types.ModuleType('stubs')

@scenario('Paying')
def test_it(
    tmp_path: Annotated[object, given(lambda tmp_path: t'{euro(5)}')],
    request: TYPE,
):
    with then('it is paid'):
        pass

def euro(amount):
    return f'{amount} euros'
"""


@pytest.mark.parametrize('written', ['TypeOnly', 'list[TypeOnly]', '"stubs.Missing"'])
def test_a_lambda_given_annotation_sees_its_module_beside_a_type_that_is_missing(
    pytester, tmp_path, written
):
    result, s = _run_one_scenario(
        pytester, tmp_path, _BESIDE_ANOTHER_TYPE.replace('TYPE,', f'{written},')
    )
    result.assert_outcomes(passed=1)
    assert _first_step_text(s) == '5 euros'


@pytest.mark.parametrize('written', ['object', 'TypeOnly'])
@pytest.mark.parametrize(
    'text', ['{euros(5)}', '{"big" if LIMIT else "small"}'], ids=['shown', 'tested']
)
def test_a_lambda_given_annotation_naming_nothing_in_its_module_is_an_error(
    pytester, written, text
):
    """Beside a type that is missing, Python hands the lambda globals in which
    every name exists, and an invented one is truthy."""
    pytester.makepyfile(
        'from pytest_given import given, scenario, then\n'
        + _BESIDE_ANOTHER_TYPE.replace('TYPE,', f'{written},').replace(
            '{euro(5)}', text
        )
    )
    result = pytester.runpytest()
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(["*NameError: name '*' is not defined*"])


@pytest.mark.parametrize(
    'written', ['stubs.Missing', 'list[stubs.Missing]', 'int[str]']
)
def test_a_lambda_given_annotation_beside_a_type_that_raises_is_refused(
    pytester, written
):
    """Python then evaluates every annotation without the module's names, so the
    lambda would not find `euro`."""
    pytester.makepyfile(
        'from pytest_given import given, scenario, then\n'
        + _BESIDE_ANOTHER_TYPE.replace('TYPE,', f'{written},')
    )
    result = pytester.runpytest()
    result.assert_outcomes(errors=2)
    result.stdout.fnmatch_lines(
        ["*lambda on parameter 'tmp_path'*annotation of test_it raises*in quotes*"]
    )


def test_a_lambda_given_annotation_from_a_shared_alias_sees_its_own_module(
    pytester, tmp_path
):
    pytester.makepyfile(
        shared_types="""
        from typing import Annotated
        from pytest_given import given

        def euro(amount):
            return f'{amount} euros'

        Path = Annotated[object, given(lambda tmp_path: t'{euro(5)}')]
        """
    )
    result, s = _run_one_scenario(
        pytester,
        tmp_path,
        """
        from shared_types import Path

        @scenario('Paying')
        def test_it(tmp_path: Path):
            with then('it is paid'):
                pass
        """,
    )
    result.assert_outcomes(passed=1)
    assert _first_step_text(s) == '5 euros'


@pytest.mark.parametrize('second', ['pytest.skip("no")', 'raise ValueError("no")'])
@pytest.mark.parametrize('body', ['pass', 'assert n > 5'])
@pytest.mark.parametrize('stopped', [1, 2])
def test_a_case_whose_setup_stopped_early_does_not_cost_the_report(
    pytester, tmp_path, second, body, stopped
):
    """Its given annotations could not all be read, so its steps are no longer
    in step with the other cases'."""
    _result, grouped = _run_one_scenario(
        pytester,
        tmp_path,
        f"""
        from typing import Annotated

        @pytest.fixture
        @given('an order')
        def order(n):
            if n == {stopped}:
                {second}
            return n * 10

        @scenario('Paying')
        @pytest.mark.parametrize('n', [1, 2])
        def test_it(
            tmp_path: Annotated[object, given(lambda order: t'a till for {{order}}')],
            order: Annotated[int, given(lambda order: t'an order worth {{order}}')],
            n: Annotated[int, given(lambda n: t'{{n}} coins')],
        ):
            with then('it is paid'):
                {body}
        """,
    )
    assert [step['phase'] for step in grouped['steps']] == [*['given'] * 3, 'then']
    assert len(grouped['parameters']['cases']) == 2


@scenario(
    t'A {pg["case"]} whose setup stopped early does not keep the others from being '
    t'reported',
    tags=['parametrization'],
)
def test_a_case_that_stopped_before_a_step_fixture_does_not_cost_the_report(
    pytester, tmp_path
):
    """The given annotation then stands where the other case has the fixture."""
    with given(
        t'a {pg["parametrized scenario"]} whose second {pg["case"]} fails in a '
        t'{pg["plain fixture"]}, before its {pg["step fixture"]} runs'
    ):
        suite = """
            from typing import Annotated

            @pytest.fixture
            def payment(n):
                if n == 2:
                    raise ValueError('no')

            @pytest.fixture
            @given('a till')
            def till(payment):
                pass

            @scenario('Paying')
            @pytest.mark.parametrize('n', [1, 2])
            def test_it(payment, till, n: Annotated[int, given('some coins')]):
                with then('it is paid'):
                    pass
            """
        attach('suite', textwrap.dedent(suite).strip())
    with when('the suite runs with a JSON `--given-report`'):
        _result, grouped = _run_one_scenario(pytester, tmp_path, suite)
    with then(t'the {pg["scenario"]} has every {pg["step"]} of the first {pg["case"]}'):
        texts = [step['narration']['text'] for step in grouped['steps']]
        assert texts == ['a till', 'some coins', 'it is paid']
    with then(t'its {pg["parameter table"]} shows the second {pg["case"]} as an error'):
        statuses = [case['status'] for case in grouped['parameters']['cases']]
        assert statuses == ['passed', 'error']


def test_param_without_annotated_stays_table_only(pytester, tmp_path):
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, when

        @scenario('plain param')
        @pytest.mark.parametrize('n', [1, 2])
        def test_it(n):
            with when('acted'):
                pass
        """
    )
    json_path = tmp_path / 'out.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    (grouped,) = data['scenarios']
    assert [s['phase'] for s in grouped['steps']] == ['when']


def test_mixed_fixture_and_param_annotated_order(pytester, tmp_path):
    """Fixture graft (setup order) precedes the parametrize leaf (signature
    order): given steps read [a machine, the name {text}]."""
    pytester.makepyfile(
        """
        from typing import Annotated
        import pytest
        from pytest_given import scenario, given, when

        @pytest.fixture
        @given('a machine')
        def machine():
            return object()

        @scenario('mixed')
        @pytest.mark.parametrize('text', ['x'])
        def test_it(
            machine,
            text: Annotated[str, given(lambda text: t'the name {text}')],
        ):
            with when('run'):
                pass
        """
    )
    json_path = tmp_path / 'out.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    (grouped,) = data['scenarios']
    given_texts = [
        s['narration']['text'] for s in grouped['steps'] if s['phase'] == 'given'
    ]
    assert given_texts == ['a machine', 'the name {text}']


# --- The sink flags: what each one writes ---


_SUITE = """
    import pytest
    from pytest_given import scenario, given, when, then

    @scenario('Buy coffee')
    def test_buy():
        with given('a machine'):
            pass
        with when('I insert money'):
            pass
        with then('I get coffee'):
            assert True
"""


@scenario(t'A bare run writes no {pg["report"]} at all')
def test_no_output_flags_writes_nothing(pytester: pytest.Pytester) -> None:
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(_SUITE)
        attach('suite', _SUITE)
    with when('the suite runs with no output flag'):
        result = pytester.runpytest()
    with then('the run passes'):
        assert result.ret == 0
    with then('no report file is written, and no narration is printed'):
        assert _report_files(pytester.path) == []
        assert 'pytest-given:md:start' not in result.stdout.str()


def _report_files(directory: Path) -> list[str]:
    """Every file below `directory` with a report's suffix, wherever a run put
    it. pytest's own cache holds a README.md."""
    return sorted(
        path.relative_to(directory).as_posix()
        for path in directory.rglob('*')
        if sink_format(path) is not None and '.pytest_cache' not in path.parts
    )


@scenario(t'`--given-report -` prints the {pg["narration"]} to stdout')
def test_a_dash_prints_a_fenced_block(pytester: pytest.Pytester) -> None:
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(_SUITE)
    with when('the suite runs with `--given-report -`'):
        result = pytester.runpytest('--given-report', '-')
    with then('the narration is printed between the fence markers'):
        out = result.stdout.str()
        start = out.index('<!-- pytest-given:md:start -->')
        end = out.index('<!-- pytest-given:md:end -->')
        assert start < out.index('## ✓ Buy coffee') < end


def test_a_markdown_path_writes_file_no_stdout(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(_SUITE)
    md_path = pytester.path / 'out.md'
    result = pytester.runpytest(f'--given-report={md_path}')
    md = md_path.read_text(encoding='utf-8')
    assert '## ✓ Buy coffee' in md
    assert '.py:4::test_buy`' in md
    assert 'pytest-given:md:start' not in result.stdout.str()


@scenario(
    t'A {pg["report"]} is not written over by a run that runs no tests',
    tags=['validation'],
)
@pytest.mark.parametrize(
    ('mode', 'reason'),
    [
        ('--collect-only', 'a --collect-only run runs no tests'),
        ('--setup-only', 'a --setup-only run stops before the tests'),
        ('--setup-plan', 'a --setup-plan run plans setup but runs no tests'),
    ],
)
def test_a_run_that_runs_no_tests_leaves_the_previous_report_untouched(
    pytester: pytest.Pytester, mode: str, reason: str
) -> None:
    """Such a run looks successful, and the empty report it would write would
    discard the previous one."""
    with given(t'a suite with one {pg["scenario"]} and its written {pg["report"]}'):
        pytester.makepyfile(_SUITE)
        json_path = pytester.path / 'report.json'
        pytester.runpytest(f'--given-report={json_path}')
        written = json_path.read_bytes()
    with when(t'the suite runs again with {mode}'):
        result = pytester.runpytest(f'--given-report={json_path}', mode)
    with then('the run passes'):
        assert result.ret == 0
    with then('the report on disk is still the one the real run wrote'):
        assert json_path.read_bytes() == written
        assert b'test_buy' in written
    with then(t'the summary says no report was written, because {reason}'):
        summary = result.stdout.str()
        assert 'pytest-given: report not written' in summary
        assert reason in summary


def test_a_selection_matching_no_test_leaves_the_previous_report_untouched(
    pytester: pytest.Pytester,
) -> None:
    pytester.makepyfile(_SUITE)
    json_path = pytester.path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}')
    written = json_path.read_bytes()
    result = pytester.runpytest(f'--given-report={json_path}', '-k', 'nomatch')
    assert json_path.read_bytes() == written
    assert 'no test was selected to run' in result.stdout.str()


def test_a_run_without_the_setup_plugins_still_writes_its_report(
    pytester: pytest.Pytester,
) -> None:
    """`-p no:setupplan` and `-p no:setuponly` take their options with them."""
    pytester.makepyfile(_SUITE)
    json_path = pytester.path / 'report.json'
    result = pytester.runpytest(
        '-p', 'no:setupplan', '-p', 'no:setuponly', f'--given-report={json_path}'
    )
    result.assert_outcomes(passed=1)
    assert b'test_buy' in json_path.read_bytes()


@pytest.mark.parametrize('mode', ['--collect-only', '--setup-only', '--setup-plan'])
def test_a_run_that_runs_no_tests_prints_nothing_without_sink_flags(
    pytester: pytest.Pytester, mode: str
) -> None:
    """The note is for a run that asked for a report; a bare one must stay
    silent about pytest-given entirely."""
    pytester.makepyfile(_SUITE)
    result = pytester.runpytest(mode)
    assert result.ret == 0
    assert 'pytest-given' not in result.stdout.str()


@scenario(
    t'The Markdown {pg["report"]} leaves the line out of each '
    t'{pg["scenario"]} anchor under `given_md_lines = false`',
)
def test_given_md_lines_ini_drops_the_anchor_line(pytester: pytest.Pytester) -> None:
    with given(t'a suite with one {pg["scenario"]}, and `given_md_lines = false`'):
        pytester.makepyfile(_SUITE)
        pytester.makeini(
            """
            [pytest]
            given_md_lines = false
            """
        )
        md_path = pytester.path / 'out.md'
    with when('the suite runs with a Markdown `--given-report`'):
        pytester.runpytest(f'--given-report={md_path}')
    with then('the anchor is the node ID, without a line number'):
        md = md_path.read_text(encoding='utf-8')
        assert '`test_given_md_lines_ini_drops_the_anchor_line.py::test_buy`' in md


@pytest.mark.parametrize(
    ('ini', 'flag', 'anchor_end'),
    [
        ('false', '--given-md-lines', '.py:4::test_buy`'),
        ('true', '--no-given-md-lines', '.py::test_buy`'),
    ],
)
def test_given_md_lines_flag_wins_over_the_ini(
    pytester: pytest.Pytester, ini: str, flag: str, anchor_end: str
) -> None:
    pytester.makepyfile(_SUITE)
    md_path = pytester.path / 'out.md'
    pytester.runpytest('-o', f'given_md_lines={ini}', f'--given-report={md_path}', flag)
    assert anchor_end in md_path.read_text(encoding='utf-8')


@scenario(
    t'`--given-md-source` ends each {pg["scenario"]} of the Markdown '
    t'{pg["report"]} with its test function, under its line numbers',
)
def test_given_md_source_shows_the_test_function(pytester: pytest.Pytester) -> None:
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(_SUITE)
        md_path = pytester.path / 'out.md'
    with when(
        'the suite runs with a Markdown `--given-report` and `--given-md-source`'
    ):
        pytester.runpytest(f'--given-report={md_path}', '--given-md-source')
    with then(
        t'the {pg["narration"]} is followed by the test function, decorator '
        t'included, each line numbered as in the file'
    ):
        md = md_path.read_text(encoding='utf-8')
        attach('Rendered Markdown', md)
        assert md.endswith(
            '- **then** I get coffee\n'
            '\n'
            '```python\n'
            " 4  @scenario('Buy coffee')\n"
            ' 5  def test_buy():\n'
            " 6      with given('a machine'):\n"
            ' 7          pass\n'
            " 8      with when('I insert money'):\n"
            ' 9          pass\n'
            "10      with then('I get coffee'):\n"
            '11          assert True\n'
            '```\n'
        )


@scenario(t'Each `--given-report` path writes the format its suffix names')
def test_each_report_path_writes_the_format_of_its_suffix(pytester):
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(_SUITE)
    with when('the suite runs with a `.json`, an `.html` and an `.md` path'):
        result = pytester.runpytest(
            '--given-report=r.json', '--given-report', 'r.html', '--given-report=r.md'
        )
        result.assert_outcomes(passed=1)
    with then(t'the JSON file holds the {pg["report"]} data'):
        data = json.loads((pytester.path / 'r.json').read_text(encoding='utf-8'))
        assert data['scenarios'][0]['narration']['text'] == 'Buy coffee'
    with then('the HTML file holds a page'):
        html = (pytester.path / 'r.html').read_text(encoding='utf-8')
        assert html.startswith('<!DOCTYPE html>')
    with then('the Markdown file holds the narration'):
        md = (pytester.path / 'r.md').read_text(encoding='utf-8')
        assert '## ✓ Buy coffee' in md


def test_the_last_report_path_of_a_format_wins(pytester):
    """So a path on the command line overrides one in `addopts`."""
    pytester.makepyfile(_SUITE)
    pytester.makepyprojecttoml(
        '[tool.pytest]\naddopts = ["--given-report=a.html", "--given-report=a.json"]\n'
    )
    pytester.runpytest('--given-report=b.html').assert_outcomes(passed=1)
    written = sorted(path.name for path in pytester.path.glob('[ab].*'))
    assert written == ['a.json', 'b.html']


def test_markdown_goes_to_a_file_and_to_stdout_at_once(pytester):
    pytester.makepyfile(_SUITE)
    result = pytester.runpytest('--given-report=-', '--given-report=r.md')
    assert '<!-- pytest-given:md:start -->' in result.stdout.str()
    assert (pytester.path / 'r.md').exists()


@pytest.mark.parametrize('path', ['', 'report', 'report.txt', 'out/'])
def test_a_report_path_of_no_known_format_is_refused(pytester, path):
    pytester.makepyfile(_SUITE)
    result = pytester.runpytest(f'--given-report={path}')
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(
        ['*--given-report takes a path ending in .json, .html, .htm, .md or .markdown*']
    )


def test_a_report_flag_without_a_path_is_refused(pytester):
    pytester.makepyfile(_SUITE)
    result = pytester.runpytest('--given-report')
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(['*--given-report: expected one argument*'])


@scenario(t'An HTML path alone writes no JSON {pg["report"]}')
def test_an_html_path_alone_writes_no_json(pytester: pytest.Pytester) -> None:
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(_SUITE)
    with when('the suite runs with an HTML `--given-report` alone'):
        pytester.runpytest('--given-report=r.html')
    with then('the HTML rendering is the only report file written'):
        assert _report_files(pytester.path) == ['r.html']


def test_a_json_path_alone_writes_json(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(_SUITE)
    json_path = pytester.path / 'r.json'
    pytester.runpytest(f'--given-report={json_path}')
    assert json_path.exists()


@scenario(
    t'A `--given-report` path naming a source file is refused before the suite runs',
    tags=['validation'],
)
def test_a_sink_path_that_is_not_a_report_file_is_refused(pytester) -> None:
    with given(t'a suite with one {pg["scenario"]}'):
        source = pytester.makepyfile(_SUITE)
        original = source.read_text(encoding='utf-8')
    with when('the suite runs with `--given-report` naming the test file'):
        result = pytester.runpytest('--given-report', str(source))
    with then('the run is refused, naming the path and the suffixes it takes'):
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        stderr = result.stderr.str()
        assert (
            'takes a path ending in .json, .html, .htm, .md or .markdown, '
            'or - to print the Markdown report'
        ) in stderr
        assert repr(str(source)) in stderr
    with then('no test ran'):
        assert 'passed' not in result.stdout.str()
    with then(t'the source file is left exactly as it was, not overwritten'):
        assert source.read_text(encoding='utf-8') == original


_VIOLATING_SUITE = """
import pytest
from pytest_given import scenario, when

@pytest.mark.parametrize('cup_size', [200, 350])
@scenario('Brew')
def test_brew(cup_size):
    with when(f'the machine brews {cup_size} ml'):
        pass
"""


@scenario(
    t'A rejected authoring form fails the run and writes no {pg["report"]}',
    tags=['parametrization', 'validation'],
)
def test_a_rejected_form_fails_the_run_and_writes_no_sink(pytester):
    with given('a suite whose narration varies across parametrize cases'):
        pytester.makepyfile(test_brew=_VIOLATING_SUITE)
        attach('suite', _VIOLATING_SUITE)
    with when('the suite runs with all three output flags'):
        result = pytester.runpytest(
            '--given-report=out/report.json',
            '--given-report=out/report.html',
            '--given-report=out/report.md',
        )
    with then('the run fails, naming the offending form'):
        assert result.ret != 0
        result.stdout.fnmatch_lines(['*varies across parametrize cases*'])
    with then('not one report file is written, and no traceback escapes'):
        assert not (pytester.path / 'out').exists()
        assert 'Traceback (most recent call last)' not in result.stdout.str()


def test_a_rejected_form_fails_the_run_with_no_sink_flag(pytester):
    pytester.makepyfile(test_brew=_VIOLATING_SUITE)
    result = pytester.runpytest()
    assert result.ret != 0
    result.stdout.fnmatch_lines(['*varies across parametrize cases*'])


# --- Report title ---


@scenario(t'`--given-title` names the {pg["report"]} instead of the rootdir')
def test_given_title_cli_flag_names_the_report(pytester, tmp_path):
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(
            """
            from pytest_given import scenario, when

            @scenario("A")
            def test_a():
                with when("x"):
                    pass
            """
        )
        json_path = tmp_path / 'report.json'
        md_path = tmp_path / 'report.md'
    with when('the suite runs with `--given-title`'):
        result = pytester.runpytest(
            f'--given-report={json_path}',
            f'--given-report={md_path}',
            '--given-title=Coffee Shop Example',
        )
    with then('the test passes'):
        result.assert_outcomes(passed=1)
    with then('the title reaches the JSON metadata'):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        assert data['metadata']['title'] == 'Coffee Shop Example'
    with then('the title also heads the Markdown rendering'):
        assert md_path.read_text(encoding='utf-8').startswith('# Coffee Shop Example')


def test_given_title_absent_leaves_the_title_unset(pytester, tmp_path):
    """Without the flag the title stays None and the rootdir name still names
    the report — the pre-title behavior, unchanged."""
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['metadata']['title'] is None


def test_given_title_ini_value(pytester, tmp_path):
    pytester.makeini(
        """
        [pytest]
        given_title = Hotel Booking Example
        """
    )
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}')
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['metadata']['title'] == 'Hotel Booking Example'


def test_given_title_cli_overrides_ini(pytester, tmp_path):
    pytester.makeini(
        """
        [pytest]
        given_title = From Ini
        """
    )
    pytester.makepyfile(
        """
        from pytest_given import scenario, when

        @scenario("A")
        def test_a():
            with when("x"):
                pass
        """
    )
    json_path = tmp_path / 'report.json'
    pytester.runpytest(
        f'--given-report={json_path}',
        '--given-title=From CLI',
    )
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['metadata']['title'] == 'From CLI'


_REPORT_URL = 'https://example.org/pytest-given/report.html'
_ONE_SCENARIO = """
from pytest_given import scenario, then

@scenario("Recorded")
def test_it():
    with then("it passes"):
        assert True
"""


def test_given_report_url_reaches_the_json_metadata(pytester, tmp_path):
    pytester.makepyfile(_ONE_SCENARIO)
    json_path = tmp_path / 'report.json'
    result = pytester.runpytest(
        f'--given-report-url={_REPORT_URL}', f'--given-report={json_path}'
    )
    result.assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['metadata']['report_url'] == _REPORT_URL


def test_given_report_url_ini_value(pytester, tmp_path):
    pytester.makeini(f'[pytest]\ngiven_report_url = {_REPORT_URL}\n')
    pytester.makepyfile(_ONE_SCENARIO)
    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(passed=1)
    data = json.loads(json_path.read_text(encoding='utf-8'))
    assert data['metadata']['report_url'] == _REPORT_URL


def test_a_relative_given_report_url_is_a_usage_error(pytester):
    pytester.makepyfile('def test_it():\n    pass\n')
    result = pytester.runpytest('--given-report-url=examples/report.html')
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(['*--given-report-url*absolute*'])


# --- The theme the HTML report opens in ---


@scenario(t'`--given-theme` sets the theme the HTML {pg["report"]} opens in')
def test_given_theme_cli_flag_sets_the_report_default(pytester, tmp_path):
    with given(t'a suite with one {pg["scenario"]}'):
        pytester.makepyfile(_SUITE)
        html_path = tmp_path / 'report.html'
    with when('the suite runs with `--given-theme=dark`'):
        result = pytester.runpytest(f'--given-report={html_path}', '--given-theme=dark')
    with then('the test passes'):
        result.assert_outcomes(passed=1)
    with then('the page declares dark as its default theme'):
        assert 'data-theme-default="dark"' in html_path.read_text(encoding='utf-8')


def test_given_theme_ini_sets_the_report_default(pytester, tmp_path):
    pytester.makeini(
        """
        [pytest]
        given_theme = light
        """
    )
    pytester.makepyfile(_SUITE)
    html_path = tmp_path / 'report.html'
    pytester.runpytest(f'--given-report={html_path}').assert_outcomes(passed=1)
    assert 'data-theme-default="light"' in html_path.read_text(encoding='utf-8')


def test_given_theme_flag_wins_over_the_ini(pytester, tmp_path):
    pytester.makeini(
        """
        [pytest]
        given_theme = light
        """
    )
    pytester.makepyfile(_SUITE)
    html_path = tmp_path / 'report.html'
    pytester.runpytest(f'--given-report={html_path}', '--given-theme=dark')
    assert 'data-theme-default="dark"' in html_path.read_text(encoding='utf-8')


def test_given_theme_absent_follows_the_system(pytester, tmp_path):
    pytester.makepyfile(_SUITE)
    html_path = tmp_path / 'report.html'
    pytester.runpytest(f'--given-report={html_path}')
    assert 'data-theme-default="auto"' in html_path.read_text(encoding='utf-8')


@scenario(
    t'A Markdown {pg["report"]} printed to stdout is UTF-8, whatever the '
    t"console's code page"
)
def test_md_on_stdout_is_utf8_on_a_codepage_console(pytester, monkeypatch):
    """Python 3.14 writes a pipe in the locale's code page: cp1252 on Windows,
    where pytest's terminal writer escapes every glyph it cannot encode."""
    with given('a suite that passes'):
        pytester.makepyfile(_SUITE)
    with given('a console whose code page is cp1252, which has no status glyphs'):
        monkeypatch.setenv('PYTHONIOENCODING', 'cp1252')
    with when('the suite runs with `--given-report -`, in its own process'):
        result = pytester.runpytest_subprocess('--given-report=-')
    with then('the scenario heading carries its ✓ glyph, not an escape'):
        assert '## ✓ ' in result.stdout.str()


@scenario(
    'An unknown theme stops the run before it collects',
    tags=['validation'],
)
def test_an_unknown_theme_fails_before_the_suite_runs(pytester):
    """Validated on every run, not only HTML runs: it is a set lookup with no
    side effects, so a typo in pyproject.toml fails the next run outright."""
    with given('a suite that would otherwise pass'):
        pytester.makepyfile(_SUITE)
    with when('the suite runs with a misspelled theme, and no HTML report'):
        result = pytester.runpytest('--given-theme=Dark')
    with then('the run ends as a usage error, naming the flag the user typed'):
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        result.stderr.fnmatch_lines(["*Unknown --given-theme value 'Dark'*"])
    with then('no test ran'):
        assert 'passed' not in result.stdout.str()


def test_an_unknown_theme_ini_names_the_ini(pytester):
    pytester.makeini(
        """
        [pytest]
        given_theme = night
        """
    )
    pytester.makepyfile(_SUITE)
    result = pytester.runpytest()
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*Unknown given_theme value 'night'*"])


# --- Declining the parametrize grouping ---


def test_group_parametrized_false_without_parametrize_raises_at_collection(
    pytester, tmp_path
):
    pytester.makepyfile(
        """
        from pytest_given import scenario, then

        @scenario('Brew coffee', group_parametrized=False)
        def test_brew():
            with then('ok'):
                pass
        """
    )
    result = pytester.runpytest('--collect-only')
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(['*nothing to opt out of*'])
    assert 'INTERNALERROR' not in result.stdout.str()


@scenario(
    t'A {pg["parametrized scenario"]} can decline the '
    t'{pg["Group"]("grouping")} and keep one {pg["scenario"]} per '
    t'{pg["case"]}',
    tags=['parametrization'],
    stories=adopt_pytest_given,
)
def test_group_parametrized_false_emits_one_scenario_per_case(pytester, tmp_path):
    with given(
        t'a {pg["parametrized scenario"]} over two {pg["case"].s} that '
        t'declines the {pg["Group"]("grouping")}'
    ):
        suite = """
            import pytest
            from pytest_given import case, scenario, then

            @scenario(t'Brew {case.cup_size} ml', group_parametrized=False)
            @pytest.mark.parametrize('cup_size', [200, 300])
            def test_brew(cup_size):
                with then('it brews'):
                    assert cup_size
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        json_path = tmp_path / 'report.json'
    with when(
        'the suite runs with a JSON `--given-report`', pins=adopt_pytest_given['group']
    ):
        result = pytester.runpytest(f'--given-report={json_path}')
    with then('both cases pass'):
        result.assert_outcomes(passed=2)
    with then(
        t'each {pg["case"]} is its own {pg["scenario"]}, titled as authored '
        t'and naming its {pg["case ID"]} and {pg["node ID"]}, with no '
        t'{pg["parameter table"]}'
    ):
        data = json.loads(json_path.read_text(encoding='utf-8'))
        assert [s['narration']['text'] for s in data['scenarios']] == [
            'Brew 200 ml',
            'Brew 300 ml',
        ]
        test = 'test_group_parametrized_false_emits_one_scenario_per_case.py::test_brew'
        assert [s['case_identity'] for s in data['scenarios']] == [
            {'id': '200', 'node_id': f'{test}[200]'},
            {'id': '300', 'node_id': f'{test}[300]'},
        ]
        assert all(s['parameters'] is None for s in data['scenarios'])


_SIMPLE_SCENARIO = """
    from pytest_given import scenario, given, when, then

    @scenario("My scenario")
    def test_example():
        with given("a value"):
            x = 1
        with when("I double it"):
            result = x * 2
        with then("it is 2"):
            assert result == 2
    """


# --- A run with no sink configured ---


def test_bare_run_does_no_report_rendering_work(pytester, tmp_path, monkeypatch):
    """A run with no sink configured skips the sink-only work.

    Counted rather than asserted absent, so the same spy shows it still
    happening when a sink is configured.
    """
    calls: list[str] = []

    def spy() -> str | None:
        calls.append('called')
        return None

    monkeypatch.setattr(session, 'detect_commit_sha', spy)
    pytester.makepyfile(_SIMPLE_SCENARIO)

    pytester.runpytest().assert_outcomes(passed=1)
    assert calls == []

    json_path = tmp_path / 'report.json'
    pytester.runpytest(f'--given-report={json_path}').assert_outcomes(passed=1)
    assert len(calls) == 1
    assert json_path.exists()


@scenario(
    t'A run that writes no {pg["report"]} still enforces the '
    t'{pg["Group"]("grouping")} rules',
    tags=['parametrization', 'validation'],
)
def test_bare_run_still_enforces_the_grouping_rules(pytester):
    """The grouping pass runs whether or not a sink is configured."""
    with given('a suite whose f-string narration records no parts'):
        suite = """
            import pytest
            from pytest_given import scenario, then

            @scenario("Brew")
            @pytest.mark.parametrize('cup_size', [200, 300])
            def test_brew(cup_size):
                with then(f'it brews {cup_size} ml'):
                    assert cup_size
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
    with when('the suite runs with no output flag'):
        result = pytester.runpytest()
    with then('the run still fails, naming the offending form'):
        assert result.ret != 0
        result.stdout.fnmatch_lines(['*records no parts*'])


# --- Selecting scenarios with the pytest_given marker ---


_MIXED_SUITE = """
    import pytest
    from pytest_given import scenario, then

    @scenario("Brew")
    def test_brew():
        with then("it brews"):
            assert True

    @scenario("Pour")
    @pytest.mark.parametrize('cup_size', [200, 350])
    def test_pour(cup_size):
        with then(t"it pours {cup_size} ml"):
            assert cup_size

    def test_plain():
        assert True
"""


@scenario(
    t'Every {pg["scenario"]} carries the `pytest_given` marker',
)
def test_the_marker_selects_the_scenarios_alone(pytester: pytest.Pytester) -> None:
    with given(
        t'a suite with a {pg["scenario"]}, a {pg["parametrized scenario"]} '
        t'and a plain test'
    ):
        pytester.makepyfile(_MIXED_SUITE)
        attach('suite', textwrap.dedent(_MIXED_SUITE).strip())
    with when('the suite runs with -m pytest_given'):
        result = pytester.runpytest('-m', 'pytest_given', '-v')
    with then(t'the {pg["scenario"]} and every {pg["case"]} run'):
        assert result.parseoutcomes()['passed'] == 3
        result.stdout.fnmatch_lines(
            [
                '*::test_brew PASSED*',
                '*::test_pour?200? PASSED*',
                '*::test_pour?350? PASSED*',
            ]
        )
    with then('the plain test is deselected'):
        assert result.parseoutcomes()['deselected'] == 1
        assert 'test_plain' not in result.stdout.str()


def test_not_the_marker_selects_the_plain_tests_alone(
    pytester: pytest.Pytester,
) -> None:
    pytester.makepyfile(_MIXED_SUITE)
    result = pytester.runpytest('-m', 'not pytest_given', '-v')
    result.assert_outcomes(passed=1, deselected=3)
    result.stdout.fnmatch_lines(['*::test_plain PASSED*'])


def test_the_marker_is_registered(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(_MIXED_SUITE)
    assert pytester.runpytest('--strict-markers', '--collect-only').ret == 0
    pytester.runpytest('--markers').stdout.fnmatch_lines(
        ['@pytest.mark.pytest_given:*']
    )


def test_a_scenario_only_run_writes_the_same_report(
    pytester: pytest.Pytester, tmp_path: Path
) -> None:
    pytester.makepyfile(
        """
        from pytest_given import Glossary, scenario, sentence, story, when

        g = Glossary()
        guest = g.actor('Guest')
        book = g.activity('book')
        room = g.work_object('Room')
        booking = story('Booking', [sentence(guest, book, room)])

        @scenario('Book a room', stories=booking)
        def test_book():
            with when(t'the {guest} {book.s} a {room}'):
                pass

        def test_plain():
            assert True
        """
    )
    full_path = tmp_path / 'full.json'
    selected_path = tmp_path / 'selected.json'
    pytester.runpytest(f'--given-report={full_path}')
    pytester.runpytest('-m', 'pytest_given', f'--given-report={selected_path}')

    def normalized(path):
        data = json.loads(path.read_text(encoding='utf-8'))
        data['metadata']['timestamp'] = ''
        for recorded in data['scenarios']:
            recorded['duration_ms'] = 0
        return data

    full = normalized(full_path)
    assert _coverage(full)[0]['scenario_ids']
    assert normalized(selected_path) == full


# --- Boolean phrases ---


@scenario(
    t'{pg["Boolean phrase"].s} word a Boolean in the {pg["step"]}, and the '
    t'{pg["parameter table"]} keeps the Boolean',
    tags=['spec/boolean-phrases'],
)
def test_a_boolean_column_reads_as_phrases_in_the_step(pytester, tmp_path):
    with given(t'a {pg["parametrized scenario"]} narrating a Boolean with phrases'):
        suite = """
            import pytest
            from pytest_given import given, scenario

            @scenario('Pinning')
            @pytest.mark.parametrize('pinned', [False, True])
            def test_pin(pinned):
                with given(t'a step that {pinned:pins it|does not pin it}'):
                    assert pinned in (False, True)
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        md_path = tmp_path / 'report.md'
    with when('the suite runs with a Markdown `--given-report`'):
        result = pytester.runpytest(f'--given-report={md_path}')
        written = md_path.read_text(encoding='utf-8')
        attach('report', written)
    with then(t'both {pg["case"].s} pass'):
        result.assert_outcomes(passed=2)
    with then(t'the {pg["step"]} shows both phrases'):
        assert '- **given** a step that {pins it / does not pin it}' in written
    with then(t'the {pg["parameter table"]} shows the Booleans'):
        assert '| pinned |' in written
        assert '| false |' in written
        assert '| true |' in written
        assert '| pins it |' not in written


@scenario(
    t'A t-string {pg["boolean phrase"]} over a value that is not a Boolean fails '
    t'that {pg["case"]}, and no {pg["report"]} is written',
    tags=['spec/boolean-phrases', 'validation'],
)
def test_a_phrase_spec_on_a_non_boolean_value_fails_the_case(pytester, tmp_path):
    with given(t'a t-string {pg["step"]} with phrases, and a {pg["case"]} of `None`'):
        suite = """
            import pytest
            from pytest_given import given, scenario

            @scenario('Pinning')
            @pytest.mark.parametrize('pinned', [True, None])
            def test_pin(pinned):
                with given(t'a step that {pinned:pins it|does not pin it}'):
                    assert pinned in (True, None)
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        md_path = tmp_path / 'report.md'
    with when('the suite runs with a Markdown `--given-report`'):
        result = pytester.runpytest(f'--given-report={md_path}')
    with then(t'that {pg["case"]} fails and the other passes'):
        result.assert_outcomes(passed=1, failed=1, errors=1)
    with then('the failure names the spec and the type of the value'):
        output = result.stdout.str()
        assert "phrase spec 'pins it|does not pin it'" in output
        assert 'NoneType' in output
    with then(t'no {pg["report"]} is written'):
        assert not md_path.exists()


def test_a_non_boolean_row_that_skips_before_narrating_leaves_the_report_written(
    pytester, tmp_path
):
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import given, scenario

        @scenario('Pinning')
        @pytest.mark.parametrize('pinned', [True, None])
        def test_pin(pinned):
            if pinned is None:
                pytest.skip('not applicable')
            with given(t'a step that {pinned:pins it|does not pin it}'):
                assert pinned
        """
    )
    md_path = tmp_path / 'report.md'
    result = pytester.runpytest(f'--given-report={md_path}')
    result.assert_outcomes(passed=1, skipped=1)
    assert '| None |' in md_path.read_text(encoding='utf-8')


@scenario(
    t'A {pg["boolean phrase"]} in a {pg["scenario title"]}, over a value that is '
    t'not a Boolean, fails the run',
    tags=['spec/boolean-phrases', 'validation'],
)
def test_a_title_phrase_spec_on_a_non_boolean_value_fails_the_run(pytester, tmp_path):
    with given(t'a {pg["scenario title"]} with phrases, over a passing `None`'):
        suite = """
            import pytest
            from pytest_given import case, given, scenario

            @scenario(t'A step that {case.pinned:pins it|does not pin it}')
            @pytest.mark.parametrize('pinned', [True, None])
            def test_pin(pinned):
                with given('a step'):
                    assert pinned in (True, None)
            """
        pytester.makepyfile(suite)
        attach('suite', textwrap.dedent(suite).strip())
        md_path = tmp_path / 'report.md'
    with when('the suite runs with a Markdown `--given-report`'):
        result = pytester.runpytest(f'--given-report={md_path}')
    with then('the run names the slot, the test and the type of the value'):
        output = result.stdout.str()
        assert '{case.pinned:pins it|does not pin it}' in output
        assert "::test_pin'" in output
        assert 'binds it to NoneType' in output
    with then(t'no {pg["report"]} is written'):
        assert 'report not written' in output
        assert not md_path.exists()


def test_phrased_columns_keep_their_generated_case_ids(pytester, tmp_path):
    result, scenario_json = _run_one_scenario(
        pytester,
        tmp_path,
        """
        @scenario('Pinning')
        @pytest.mark.parametrize(('pinned', 'tracked'), [(False, True), (True, False)])
        def test_pin(pinned, tracked):
            with given(t'a step that {pinned:pins it|does not pin it}'):
                assert pinned != tracked
            with given(t'it {tracked:stays tracked|is untracked}'):
                assert pinned != tracked
        """,
    )
    result.assert_outcomes(passed=2)
    cases = scenario_json['parameters']['cases']
    assert [case['id'] for case in cases] == ['False-True', 'True-False']


def _coverage(data: JsonObject) -> list[CoverageRecord]:
    """The report's story coverage, as `pytest-given coverage` prints it."""
    return build_coverage_records(report_from_dict(data))


def test_a_hidden_case_id_keeps_the_identity_unique_and_the_title(pytester, tmp_path):
    """A hidden and an empty case ID are both `''`; their node IDs differ."""
    pytester.makepyfile(
        """
        import pytest
        from pytest_given import scenario, given

        @scenario('Brew', group_parametrized=False)
        @pytest.mark.parametrize(
            'size',
            [pytest.param(200, id=pytest.HIDDEN_PARAM), pytest.param(250, id=''), 300],
        )
        def test_brew(size):
            with given('a cup'):
                assert size
        """
    )
    json_path, md_path = tmp_path / 'report.json', tmp_path / 'report.md'
    pytester.runpytest(
        f'--given-report={json_path}', f'--given-report={md_path}'
    ).assert_outcomes(passed=3)
    scenarios = json.loads(json_path.read_text(encoding='utf-8'))['scenarios']
    assert [s['case_identity']['id'] for s in scenarios] == ['', '', '300']
    assert len({s['case_identity']['node_id'] for s in scenarios}) == 3
    assert [s['narration']['text'] for s in scenarios] == ['Brew'] * 3
    assert len({s['slug'] for s in scenarios}) == 3
    headings = [
        line
        for line in md_path.read_text(encoding='utf-8').splitlines()
        if line[:3] == '## '
    ]
    assert headings == ['## ✓ Brew \\[\\]', '## ✓ Brew \\[\\]', '## ✓ Brew \\[300\\]']


@scenario(
    t'Two {pg["case"].s} sharing a {pg["case ID"]} in one '
    t'{pg["parameter table"]} are refused',
    tags=['parametrization', 'validation'],
)
def test_a_hidden_and_an_empty_case_id_in_one_table_are_refused(pytester):
    with given(
        t'a parametrize with a hidden {pg["case"]} and one whose id is empty, '
        t'both {pg["case ID"].s} empty'
    ):
        pytester.makepyfile(
            """
            import pytest
            from pytest_given import scenario, given

            @scenario('Brew')
            @pytest.mark.parametrize(
                'size',
                [pytest.param(200, id=pytest.HIDDEN_PARAM), pytest.param(250, id='')],
            )
            def test_brew(size):
                with given('a cup'):
                    assert size
            """
        )
    with when('the suite runs'):
        result = pytester.runpytest()
    with then(
        t'the {pg["Group"]("grouping")} is refused, naming both '
        t'{pg["node ID"].s} and the fixes'
    ):
        output = result.stdout.str()
        assert 'scenario refused' in output
        assert "::test_brew' and '" in output
        assert "::test_brew[]' share the case ID ''" in output
        assert 'Give one of them an id' in output
        assert 'group_parametrized=False' in output
