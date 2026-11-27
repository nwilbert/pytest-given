from contextlib import ExitStack
from types import SimpleNamespace

import pytest

from pytest_given import Template, given, scenario, then, when, when_then
from pytest_given.capture import FixtureRecording
from pytest_given.capture import collector as collector_mod
from pytest_given.capture.collector import Collector
from pytest_given.capture.steps import StepDescriptor
from pytest_given.model import (
    CapturedValue,
    ErrorInfo,
    Narration,
    NarrationLiteral,
    NarrationPart,
    NodeId,
    Pin,
    PytestGivenError,
    SentenceId,
    SourceLocation,
    Step,
    StoryId,
)
from tests.ubiquitous_language import adopt_pytest_given, pg


def _error(message: str) -> ErrorInfo:
    return ErrorInfo(message=message, frames=[], error_tail=None)


def _n(text: str) -> Narration:
    return Narration(text=text)


def _descriptor(text: str = 'a shop') -> StepDescriptor:
    """The descriptor a fixture graft pins; only its identity matters here."""
    return StepDescriptor('given', text)


@scenario(
    t'A {pg["Scenario"].l} records under its {pg["Node ID"].l}',
)
def test_start_and_finish_scenario() -> None:
    with given(t'a fresh {pg["Collector"].l}'):
        collector = Collector()
    with when(t'a {pg["Scenario"].l} starts under its {pg["Node ID"].l} and finishes'):
        collector.start_scenario('test.py::test_x', 'Test X', ['test_module'], ['tag1'])
        recorded = collector.finish_scenario(status='passed')
    with then(
        t'it carries its {pg["Node ID"].l}, {pg["Scenario title"].l}, status and '
        t'{pg["Tag"].l}'
    ):
        assert recorded.id == 'test.py::test_x'
        assert recorded.narration.text == 'Test X'
        assert recorded.status == 'passed'
        assert recorded.tags == ['tag1']


def test_duration_runs_from_begin_timing(monkeypatch: pytest.MonkeyPatch) -> None:
    readings = iter([100.3, 100.5])
    collector = Collector()
    collector.start_scenario(NodeId('t::x'), title='x', suite=['m'], tags=[])
    monkeypatch.setattr(
        collector_mod, 'time', SimpleNamespace(monotonic=lambda: next(readings))
    )
    collector.begin_timing()
    recorded = collector.finish_scenario(status='passed')
    # Undone here rather than at teardown: this session's own Collector
    # finishes *this* scenario before teardown runs, and would otherwise
    # drain the fake clock and abort the run.
    monkeypatch.undo()
    assert recorded.duration_ms == 200


@scenario(
    t'The {pg["Collector"].l} records each {pg["Step"].l} with its {pg["Phase"].l}',
    stories=adopt_pytest_given,
)
def test_collect_steps() -> None:
    collector = Collector()
    with given(t'an {pg["Active scenario"].l} in a fresh {pg["Collector"].l}'):
        collector.start_scenario('id', 'name', ['mod'], [])
    with when(
        t'a given and a when {pg["Step"].l} are pushed',
        pins=adopt_pytest_given['record'],
    ):
        collector.push_step('given', _n('a machine'))
        collector.pop_step()
        collector.push_step('when', _n('I press start'))
        collector.pop_step()
        recorded = collector.finish_scenario(status='passed')
    with then(t'each {pg["Step"].l} carries its {pg["Phase"].l}'):
        assert len(recorded.steps) == 2
        assert recorded.steps[0].phase == 'given'
        assert recorded.steps[0].narration.text == 'a machine'
        assert recorded.steps[1].phase == 'when'


def test_nested_steps() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    collector.push_step('when', _n('outer'))
    collector.push_step('when', _n('inner'))
    collector.pop_step()
    collector.pop_step()
    scenario = collector.finish_scenario(status='passed')
    assert len(scenario.steps) == 1
    outer = scenario.steps[0]
    assert outer.narration.text == 'outer'
    assert len(outer.children) == 1
    assert outer.children[0].narration.text == 'inner'


def test_attach_to_current_step() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    collector.push_step('then', _n('check result'))
    collector.attach('Log output', 'line1\nline2')
    collector.pop_step()
    scenario = collector.finish_scenario(status='passed')
    step = scenario.steps[0]
    assert len(step.attachments) == 1
    assert step.attachments[0].label == 'Log output'
    assert step.attachments[0].content == 'line1\nline2'


def test_no_active_scenario_returns_none() -> None:
    collector = Collector()
    assert collector.active_scenario_id is None


def test_pop_step_empty_stack() -> None:
    collector = Collector()
    assert collector.pop_step() is None


def test_active_scenario_id_set() -> None:
    collector = Collector()
    collector.start_scenario('test.py::test_x', 'X', ['mod'], [])
    assert collector.active_scenario_id == 'test.py::test_x'
    collector.finish_scenario(status='passed')
    assert collector.active_scenario_id is None


def test_cross_phase_nesting_raises() -> None:
    """Nesting a different phase inside another raises PytestGivenError, like
    every other lifecycle violation in this file — so callers catching the
    documented public sentinel see this case too."""
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    collector.push_step('then', _n('result is correct'))
    with pytest.raises(
        PytestGivenError,
        match="Cannot nest 'given' inside 'then'",
    ):
        collector.push_step('given', _n('some precondition'))


def test_same_phase_nesting_allowed() -> None:
    """Nesting the same phase inside itself is allowed."""
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    collector.push_step('when', _n('outer step'))
    collector.push_step('when', _n('inner step'))
    collector.pop_step()
    collector.pop_step()
    scenario = collector.finish_scenario(status='passed')
    assert len(scenario.steps) == 1
    assert len(scenario.steps[0].children) == 1


def test_sequential_different_phases_allowed() -> None:
    """Different phases at the top level (not nested) is fine."""
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    collector.push_step('given', _n('setup'))
    collector.pop_step()
    collector.push_step('when', _n('action'))
    collector.pop_step()
    collector.push_step('then', _n('check'))
    collector.pop_step()
    scenario = collector.finish_scenario(status='passed')
    assert len(scenario.steps) == 3


def test_collector_state_transitions_idle_test_idle() -> None:
    collector = Collector()
    assert collector.state == 'idle'
    collector.start_scenario('id', 'name', ['mod'], [])
    assert collector.state == 'test'
    collector.finish_scenario(status='passed')
    assert collector.state == 'idle'


def test_enter_fixture_setup_transitions_state() -> None:
    collector = Collector()
    recording = FixtureRecording(root=Step(phase='given', narration=_n('a shop')))
    with collector.fixture_setup(recording, _descriptor()):
        assert collector.state == 'fixture_setup'
    assert collector.state == 'idle'


def test_enter_fixture_setup_nests_inside_test() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    recording = FixtureRecording(root=Step(phase='given', narration=_n('a shop')))
    with collector.fixture_setup(recording, _descriptor()):
        assert collector.state == 'fixture_setup'
    assert collector.state == 'test'  # restored


def test_enter_fixture_teardown_transitions_state() -> None:
    collector = Collector()
    with collector.fixture_teardown():
        assert collector.state == 'fixture_teardown'
    assert collector.state == 'idle'


@scenario(
    t'{pg["Step"].s} pushed during fixture setup record into the '
    t'{pg["Fixture recording"].l}',
    stories=adopt_pytest_given,
)
def test_push_step_during_fixture_setup_records_into_recording() -> None:
    collector = Collector()
    with given(t'a {pg["Fixture recording"].l} under setup'):
        root = Step(phase='given', narration=_n('a shop'))
        recording = FixtureRecording(root=root)
        setup = ExitStack()
        setup.enter_context(collector.fixture_setup(recording, _descriptor()))
    with when(
        t'a {pg["Step"].l} is pushed inside the fixture body',
        pins=adopt_pytest_given['record'],
    ):
        collector.push_step('given', _n('with 3 items'))
        collector.pop_step()
        setup.close()
    with then('it is recorded as a child of the recording root'):
        assert len(root.children) == 1
        assert root.children[0].narration.text == 'with 3 items'


@scenario(
    t'An {pg["Attachment"].l} lands on the {pg["Step"].l} being recorded',
    stories=adopt_pytest_given,
)
def test_attach_during_fixture_setup_records_into_recording() -> None:
    collector = Collector()
    with given(t'a {pg["Fixture recording"].l} under setup'):
        root = Step(phase='given', narration=_n('a shop'))
        recording = FixtureRecording(root=root)
        setup = ExitStack()
        setup.enter_context(collector.fixture_setup(recording, _descriptor()))
    with when(
        t'an {pg["Attachment"].l} is attached inside the fixture body',
        pins=adopt_pytest_given['attach'],
    ):
        collector.attach('snapshot', 'data')
        setup.close()
    with then(t'the {pg["Attachment"].l} lands on the recording root'):
        assert len(root.attachments) == 1
        assert root.attachments[0].label == 'snapshot'


@scenario(
    t'Fixture-body {pg["Step"].l.s} do not leak into the {pg["Active scenario"].l}',
    stories=adopt_pytest_given,
)
def test_push_step_routing_isolates_recording_from_scenario() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    with given(t'an {pg["Active scenario"].l} with a {pg["Fixture recording"].l}'):
        root = Step(phase='given', narration=_n('a shop'))
        recording = FixtureRecording(root=root)
        setup = ExitStack()
        setup.enter_context(collector.fixture_setup(recording, _descriptor()))
    with when(
        t'a {pg["Step"].l} is pushed inside the fixture body',
        pins=adopt_pytest_given['record'],
    ):
        collector.push_step('given', _n('fixture-internal'))
        collector.pop_step()
        setup.close()
        recorded = collector.finish_scenario(status='passed')
    with then('the step lives only in the recording, not the scenario'):
        assert recorded.steps == []
        assert root.children[0].narration.text == 'fixture-internal'


def test_push_step_during_idle_raises() -> None:
    collector = Collector()
    with pytest.raises(PytestGivenError, match='no active scenario or fixture'):
        collector.push_step('given', _n('orphan'))


def test_push_step_during_teardown_raises() -> None:
    collector = Collector()
    with (
        collector.fixture_teardown(),
        pytest.raises(PytestGivenError, match='fixture teardown'),
    ):
        collector.push_step('given', _n('teardown step'))


def test_attach_during_teardown_raises() -> None:
    collector = Collector()
    with (
        collector.fixture_teardown(),
        pytest.raises(PytestGivenError, match='fixture teardown'),
    ):
        collector.attach('label', 'content')


def test_attach_during_idle_raises() -> None:
    collector = Collector()
    with pytest.raises(PytestGivenError, match='no active scenario or fixture'):
        collector.attach('label', 'content')


@scenario(
    t'An {pg["Attachment"].l} outside every {pg["Step"].l} is refused',
    tags=['validation'],
)
def test_attach_outside_any_step_raises() -> None:
    with given(t'an {pg["Active scenario"].l} with no {pg["Step"].l} open'):
        collector = Collector()
        collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
    with (
        when_then(
            t'an {pg["Attachment"].l} is made from the test body',
            t'it is refused rather than dropped',
        ),
        pytest.raises(PytestGivenError, match='no step is open'),
    ):
        collector.attach('config', 'content')


@scenario(
    t'Each {pg["Graft"].l} gets its own copy of the {pg["Fixture recording"].l}',
    stories=adopt_pytest_given,
)
def test_graft_recording_deep_copies_into_scenario() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    with given(t'a {pg["Fixture recording"].l} with a nested child {pg["Step"].l}'):
        root = Step(phase='given', narration=_n('a shop'))
        root.children.append(Step(phase='given', narration=_n('with 3 items')))
        recording = FixtureRecording(root=root)
    with when(
        t'a {pg["Graft"].l} copies it into the {pg["Active scenario"].l}',
        pins=adopt_pytest_given['graft'],
    ):
        collector.graft_recording(recording.root)
        recorded = collector.finish_scenario(status='passed')
    with then('the scenario gains a deep copy of the recorded steps'):
        assert recorded.steps[0].narration.text == 'a shop'
        assert recorded.steps[0].children[0].narration.text == 'with 3 items'
        # Mutating the recording must not affect the grafted copy.
        root.children[0].narration = _n('mutated')
        assert recorded.steps[0].children[0].narration.text == 'with 3 items'


def test_graft_recording_without_scenario_is_refused() -> None:
    # Grafting only ever runs with a scenario open; the guard is an invariant,
    # not a tolerated case — a silent return would drop the fixture's subtree.
    collector = Collector()
    recording = FixtureRecording(root=Step(phase='given', narration=_n('x')))
    with pytest.raises(AssertionError):
        collector.graft_recording(recording.root)


def test_pop_step_protects_recording_root() -> None:
    """In fixture_setup state, popping the root step is a no-op so it remains
    as the labeled parent for grafting."""
    collector = Collector()
    recording = FixtureRecording(root=Step(phase='given', narration=_n('label')))
    with collector.fixture_setup(recording, _descriptor()):
        # Stack has just the root; pop should refuse to remove it.
        assert collector.pop_step() is None
        assert len(recording.stack) == 1
        # A pushed child can still be popped.
        collector.push_step('given', _n('child'))
        popped = collector.pop_step()
        assert popped is not None
        assert popped.narration.text == 'child'


def test_pop_step_with_empty_stack_returns_none() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    assert collector.pop_step() is None


def test_push_step_with_structured_narration() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    parts: list[NarrationPart] = [
        NarrationLiteral(value='a '),
        CapturedValue(rendered='200', expression='cup_size'),
        NarrationLiteral(value=' ml cup'),
    ]
    narration = Narration(text='a 200 ml cup', parts=parts)
    collector.push_step('given', narration)
    collector.pop_step()
    scenario = collector.finish_scenario(status='passed')
    assert scenario.steps[0].narration.text == 'a 200 ml cup'
    assert scenario.steps[0].narration.parts == parts


def test_push_step_with_plain_narration_has_empty_parts() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    collector.push_step('given', _n('plain'))
    collector.pop_step()
    scenario = collector.finish_scenario(status='passed')
    assert scenario.steps[0].narration.parts == ()


def test_start_scenario_with_template_stores_structured_narration() -> None:
    collector = Collector()
    tmpl = Template('Brew {cup_size} ml')
    collector.start_scenario('id', tmpl, 'mod', [])
    collector.push_step('given', _n('a step'))
    collector.pop_step()
    scenario = collector.finish_scenario(status='passed')
    assert scenario.narration.text == 'Brew {cup_size} ml'  # raw template string
    assert scenario.narration.parts == tmpl.parts


def test_start_scenario_with_plain_str_has_empty_parts() -> None:
    collector = Collector()
    collector.start_scenario('id', 'plain name', ['mod'], [])
    collector.push_step('given', _n('a step'))
    collector.pop_step()
    scenario = collector.finish_scenario(status='passed')
    assert scenario.narration.text == 'plain name'
    assert scenario.narration.parts == ()


def test_finish_scenario_records_skip_reason() -> None:
    c = Collector()
    c.start_scenario(NodeId('t::x'), title='x', suite=['m'], tags=[])
    s = c.finish_scenario(status='skipped', reason='because')
    assert s.skip_reason == 'because'


def test_finish_scenario_skip_reason_defaults_to_none() -> None:
    c = Collector()
    c.start_scenario(NodeId('t::x'), title='x', suite=['m'], tags=[])
    s = c.finish_scenario(status='passed')
    assert s.skip_reason is None


def test_rerun_records_last_attempt() -> None:
    """A retried test documents its behavior once: the attempt that ended the
    run, with its status, error and steps."""
    c = Collector()
    c.start_scenario(NodeId('t::x'), title='x', suite=['m'], tags=[])
    c.push_step('given', _n('first try'))
    c.pop_step()
    c.fail(NodeId('t::x'), _error('flaky'))
    c.finish_scenario(status='failed')
    c.start_scenario(NodeId('t::x'), title='x', suite=['m'], tags=[])
    c.push_step('given', _n('second try'))
    c.pop_step()
    c.finish_scenario(status='passed')

    [scenario] = c.scenarios
    assert scenario.status == 'passed'
    assert scenario.error is None
    assert [step.narration.text for step in scenario.steps] == ['second try']


def test_an_error_outside_the_body_survives_finishing() -> None:
    c = Collector()
    c.start_scenario(NodeId('t::x'), title='x', suite=['m'], tags=[])
    c.fail(NodeId('t::x'), _error('fixture boom'), status='error')
    s = c.finish_scenario(status='failed')
    assert s.status == 'error'
    assert s.error == _error('fixture boom')


def test_a_failed_scenario_stays_failed_under_a_later_error() -> None:
    c = Collector()
    c.start_scenario(NodeId('t::x'), title='x', suite=['m'], tags=[])
    c.fail(NodeId('t::x'), _error('assert'))
    c.finish_scenario(status='failed')
    c.fail(NodeId('t::x'), _error('teardown'), status='error')
    [s] = c.scenarios
    assert s.status == 'failed'
    assert s.error == _error('assert')


def test_start_scenario_stores_source() -> None:
    collector = Collector()
    src = SourceLocation(relpath='tests/test_x.py', line=5)
    collector.start_scenario(
        scenario_id=NodeId('tests/test_x.py::test_y'),
        title='S',
        suite=['m'],
        tags=[],
        source=src,
    )
    scenario = collector.finish_scenario(status='passed')
    assert scenario.source == src


def test_start_scenario_source_defaults_to_none() -> None:
    collector = Collector()
    collector.start_scenario(
        scenario_id=NodeId('t::y'),
        title='S',
        suite=['m'],
        tags=[],
    )
    scenario = collector.finish_scenario(status='passed')
    assert scenario.source is None


def test_fail_marks_a_finished_scenario_failed() -> None:
    collector = Collector()
    collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
    recorded = collector.finish_scenario(status='passed')
    collector.fail(NodeId('test.py::test_x'), _error('teardown boom'))
    assert recorded.status == 'failed'
    assert recorded.error is not None
    assert recorded.error.message == 'teardown boom'


@scenario(
    t'A teardown failure keeps the error the {pg["Scenario"].l} already carries',
)
def test_fail_keeps_an_existing_error() -> None:
    with given(t'a {pg["Scenario"].l} that already failed in its body'):
        collector = Collector()
        collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
        collector.fail(NodeId('test.py::test_x'), _error('body boom'))
        recorded = collector.finish_scenario(status='failed')
    with when('its fixture then also fails in teardown'):
        collector.fail(NodeId('test.py::test_x'), _error('teardown boom'))
    with then('the body failure is what the report shows'):
        assert recorded.error is not None
        assert recorded.error.message == 'body boom'


def test_fail_drops_the_xfail_reason_of_a_scenario_it_turns_failed() -> None:
    collector = Collector()
    collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
    recorded = collector.finish_scenario(status='xfailed', reason='planned')
    collector.fail(NodeId('test.py::test_x'), _error('teardown boom'))
    assert recorded.status == 'failed'
    assert recorded.reason is None


def test_fail_drops_the_skip_reason_of_a_scenario_it_turns_failed() -> None:
    collector = Collector()
    collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
    recorded = collector.finish_scenario(status='skipped', reason='no network')
    collector.fail(NodeId('test.py::test_x'), _error('teardown boom'))
    assert recorded.status == 'failed'
    assert recorded.reason is None


def test_fail_as_expected_turns_a_finished_passed_scenario_xfailed() -> None:
    collector = Collector()
    collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
    recorded = collector.finish_scenario(status='passed')
    collector.fail_as_expected(
        NodeId('test.py::test_x'), _error('teardown boom'), 'planned'
    )
    assert recorded.status == 'xfailed'
    assert recorded.error is not None
    assert recorded.error.message == 'teardown boom'
    assert recorded.xfail_reason == 'planned'


def test_fail_as_expected_keeps_the_first_error_and_reason() -> None:
    collector = Collector()
    collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
    collector.fail(NodeId('test.py::test_x'), _error('body boom'))
    recorded = collector.finish_scenario(status='xfailed', reason='planned')
    collector.fail_as_expected(
        NodeId('test.py::test_x'), _error('teardown boom'), 'other'
    )
    assert recorded.status == 'xfailed'
    assert recorded.error is not None
    assert recorded.error.message == 'body boom'
    assert recorded.xfail_reason == 'planned'


def test_fail_as_expected_never_downgrades_a_failed_scenario() -> None:
    """A strict xpass fails the call; pytest rewrites the teardown error after
    it to an expected failure, but the run still fails on the call."""
    collector = Collector()
    collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
    recorded = collector.finish_scenario(status='failed')
    collector.fail_as_expected(
        NodeId('test.py::test_x'), _error('teardown boom'), 'planned'
    )
    assert recorded.status == 'failed'
    assert recorded.xfail_reason is None


def test_fail_as_expected_drops_the_skip_reason_of_a_skipped_scenario() -> None:
    """A body that skips under an xfail mark, then a teardown that errors:
    pytest counts it xfailed, so the skip's reason no longer applies."""
    collector = Collector()
    collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
    recorded = collector.finish_scenario(status='skipped', reason='no network')
    collector.fail_as_expected(
        NodeId('test.py::test_x'), _error('teardown boom'), 'planned'
    )
    assert recorded.status == 'xfailed'
    assert recorded.skip_reason is None
    assert recorded.xfail_reason == 'planned'


@scenario(
    t'A {pg["Collector"].l} reports which {pg["Node ID"].l.s} it recorded',
)
def test_records_reports_only_recorded_node_ids() -> None:
    """The teardown hook asks this before doing any traceback work, so an item
    the plugin recorded nothing for never pays for a report it would discard."""
    with given(t'a {pg["Collector"].l} that recorded one {pg["Scenario"].l}'):
        collector = Collector()
        collector.start_scenario(NodeId('test.py::test_x'), 'Test X', ['mod'], [])
        collector.finish_scenario(status='passed')
    with when('the recorded and an unrecorded node ID are both asked about'):
        recorded = collector.records(NodeId('test.py::test_x'))
        unrecorded = collector.records(NodeId('test.py::test_other'))
    with then('only the recorded node ID is claimed'):
        assert recorded
        assert not unrecorded


@scenario(
    t'A {pg["Given annotation"].l} with no recording behind it is '
    t'{pg["Graft"]("grafted")} as a childless given {pg["Step"].l}',
    stories=adopt_pytest_given,
)
def test_graft_given_annotation_appends_childless_given_step() -> None:
    collector = Collector()
    with given(t'an {pg["Active scenario"].l} is being recorded'):
        collector.start_scenario('id', 'name', ['mod'], [])
    with when(
        t'a {pg["Given annotation"].l} is {pg["Graft"]("grafted")} on its own',
        pins=adopt_pytest_given['graft'],
    ):
        collector.graft_given_annotation(_n('the name {text}'))
        recorded = collector.finish_scenario(status='passed')
    with then('the step is a given with no children'):
        leaf = recorded.steps[0]
        assert leaf.phase == 'given'
        assert leaf.narration.text == 'the name {text}'
        assert leaf.children == []


@scenario(
    t'{pg["Graft"]("Grafting")} with a {pg["Given annotation"].l} replaces the '
    t'root label but keeps children',
    stories=adopt_pytest_given,
)
def test_graft_recording_override_replaces_root_narration_keeps_children() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    with given(t'a {pg["Fixture recording"].l} whose root has a label and a child'):
        root = Step(
            phase='given', narration=_n('original label'), fixture_name='machine'
        )
        root.children.append(Step(phase='given', narration=_n('a recorded child')))
        recording = FixtureRecording(root=root)
    with when(
        t'the {pg["Graft"].l} carries a {pg["Given annotation"].l}',
        pins=adopt_pytest_given['graft'],
    ):
        collector.graft_recording(
            recording.root, annotation=StepDescriptor('given', 'a fancy machine')
        )
        recorded = collector.finish_scenario(status='passed')
    with then("the grafted root shows the annotation's text and keeps its children"):
        grafted = recorded.steps[0]
        assert grafted.narration.text == 'a fancy machine'
        assert [c.narration.text for c in grafted.children] == ['a recorded child']
        # The stored recording's root is untouched (deep copy on graft).
        assert recording.root.narration.text == 'original label'


@scenario(
    t'{pg["Graft"]("Grafting")} with no {pg["Active scenario"].l} is refused',
    tags=['validation'],
)
def test_graft_given_annotation_without_scenario_is_refused() -> None:
    with given(t'a collector with no {pg["Active scenario"].l}'):
        collector = Collector()
    with (
        when_then(
            t'a leaf {pg["Graft"].l} runs',
            'the invariant is asserted rather than silently dropping the step',
        ),
        pytest.raises(AssertionError),
    ):
        collector.graft_given_annotation(_n('orphan'))


def test_graft_recording_without_override_is_unchanged() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    recording = FixtureRecording(root=Step(phase='given', narration=_n('kept label')))
    collector.graft_recording(recording.root)
    scenario = collector.finish_scenario(status='passed')
    assert scenario.steps[0].narration.text == 'kept label'


def test_capture_step_source_defaults_off() -> None:
    assert Collector().capture_step_source is False


def test_push_step_stores_source_when_given() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    loc = SourceLocation(relpath='tests/t.py', line=3)
    step = collector.push_step('given', _n('a thing'), source=loc)
    assert step.source == loc


def test_push_step_source_defaults_to_none() -> None:
    collector = Collector()
    collector.start_scenario('id', 'name', ['mod'], [])
    step = collector.push_step('given', _n('a thing'))
    assert step.source is None


def _pin(story_id: str) -> Pin:
    return Pin(story_id=StoryId(story_id), sentence_id=SentenceId(1))


def test_push_step_keeps_not_pinned_apart_from_pinned_to_nothing():
    collector = Collector()
    collector.start_scenario('id', 'a', ['mod'], [])
    collector.push_step('given', Narration(text='unpinned'))
    collector.pop_step()
    collector.push_step('given', Narration(text='opted out'), pins=())
    collector.pop_step()
    recorded = collector.finish_scenario(status='passed')
    assert [step.pins for step in recorded.steps] == [None, ()]


def test_a_pin_recorded_outside_any_scenario_is_kept():
    """A wider-scoped fixture an unannotated test set up first records its
    pins; they count in each scenario the recording is grafted into."""
    collector = Collector()
    recording = FixtureRecording(
        root=Step(phase='given', narration=Narration(text='wide'))
    )
    with collector.fixture_setup(recording, given('wide')):
        collector.push_step('given', Narration(text='x'), pins=(_pin('a'),))
        collector.pop_step()
    assert recording.root.children[0].pins == (_pin('a'),)


@pytest.mark.parametrize(
    ('override', 'expected'),
    [
        (None, (_pin('root'),)),
        ((), ()),
        ((_pin('label'),), (_pin('label'),)),
    ],
    ids=['none-keeps', 'empty-clears', 'list-replaces'],
)
def test_graft_override_pins_retell_only_the_root(override, expected):
    root = Step(
        phase='given',
        narration=Narration(text='a room'),
        pins=(_pin('root'),),
        children=[
            Step(phase='given', narration=Narration(text='inner'), pins=(_pin('a'),))
        ],
    )
    collector = Collector()
    collector.start_scenario('id', 'a', ['mod'], [])
    collector.graft_recording(
        root, annotation=StepDescriptor('given', 'a room', pins=override)
    )
    grafted = collector.finish_scenario(status='passed').steps[0]
    assert grafted.pins == expected
    assert grafted.children[0].pins == (_pin('a'),)


def test_graft_given_annotation_records_its_pins():
    collector = Collector()
    collector.start_scenario('id', 'a', ['mod'], [])
    collector.graft_given_annotation(Narration(text='a room'), pins=(_pin('a'),))
    assert collector.finish_scenario(status='passed').steps[0].pins == (_pin('a'),)
