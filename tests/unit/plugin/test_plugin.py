"""Unit tests for plugin internals reached only via pytester subprocesses
in integration tests; tested here directly so coverage hits 100%."""

import inspect
import textwrap
import tomllib
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, cast

import pytest

import pytest_given
from pytest_given import given, then, when
from pytest_given import given as arrange
from pytest_given.capture import FixtureRecording
from pytest_given.capture.annotations import (
    annotated_given_descriptors,
)
from pytest_given.capture.collector import (
    Collector,
    get_active_collector,
    set_active_collector,
)
from pytest_given.capture.source import file_source
from pytest_given.capture.steps import StepDescriptor
from pytest_given.capture.story import (
    story as story_fn,
)
from pytest_given.grouping import ParamSnapshots, snapshot_param_value
from pytest_given.lint import LintConfig
from pytest_given.model import Narration, NodeId, PytestGivenError, Step
from pytest_given.plugin import case_ids, collection, fixtures, runtest, session, state
from pytest_given.report import SinkConfig

LABELS = {'name': 'the name'}
# A library with a `given` of its own, as Hypothesis has.
foreign = SimpleNamespace(given=lambda *args: args)


@pytest.fixture
def fake_config() -> Any:
    """A config double carrying a real Stash with a session collector and its
    hook bookkeeping, as `pytest_sessionstart` leaves it."""
    config = SimpleNamespace(stash=pytest.Stash())
    state.store_given_config(config, _given_config())
    state.init_session_stash(config)
    return config


def _given_config() -> state.GivenConfig:
    """The resolved options a default run leaves in the stash."""
    return state.GivenConfig(
        lint=LintConfig(severities={}, ignores=[]),
        lint_enabled=False,
        sinks=SinkConfig(),
        title=None,
        report_url=None,
        all_frames=False,
    )


@pytest.fixture
def fresh_collector(fake_config: Any) -> Collector:
    """The collector owned by `fake_config`'s session."""
    return state.session_collector(fake_config)


@pytest.fixture
def fresh_state(fake_config: Any) -> state.SessionState:
    """The hook bookkeeping owned by `fake_config`'s session."""
    return state.session_state(fake_config)


def _drive_fixture_setup(fixturedef: Any, request: Any) -> None:
    """Step the pytest_fixture_setup hookwrapper generator as pluggy would."""
    gen = fixtures.pytest_fixture_setup(fixturedef, request)
    next(gen)
    with pytest.raises(StopIteration):
        next(gen)


def _fake_func(desc: StepDescriptor | None = None) -> Any:
    def f() -> None:
        pass

    if desc is not None:
        f._step_descriptor = desc  # type: ignore[attr-defined]
    return f


class _FakeFixtureDef(SimpleNamespace):
    """Hashed by identity, as pytest's `FixtureDef` is — the recording store
    keys on it."""

    __eq__ = object.__eq__
    __hash__ = object.__hash__


def _fake_item(fixturedefs: dict[str, Any], config: Any) -> pytest.Item:
    fm = SimpleNamespace(getfixturedefs=lambda name, _item: fixturedefs.get(name))
    session = SimpleNamespace(_fixturemanager=fm)
    return cast(
        pytest.Item,
        SimpleNamespace(
            fixturenames=list(fixturedefs.keys()), session=session, config=config
        ),
    )


def test_pytest_fixture_setup_skips_plain_fixture(
    fresh_state: state.SessionState,
) -> None:
    fixturedef = SimpleNamespace(func=lambda: None)
    _drive_fixture_setup(fixturedef, SimpleNamespace())
    assert fresh_state.fixture_recordings == {}


def test_pytest_fixture_setup_skips_when_collector_idle(
    fake_config: Any,
    fresh_collector: Collector,
    fresh_state: state.SessionState,
) -> None:
    fixturedef = SimpleNamespace(
        func=_fake_func(StepDescriptor('given', 'a thing')), scope='function'
    )
    assert fresh_collector.state == 'idle'
    _drive_fixture_setup(fixturedef, SimpleNamespace(config=fake_config))
    assert fresh_state.fixture_recordings == {}


def test_pytest_fixture_setup_records_a_cached_scope_while_idle(
    fake_config: Any,
    fresh_collector: Collector,
    fresh_state: state.SessionState,
) -> None:
    """A wider-than-function scope is set up once for the whole session.

    If an unannotated test pulls it in first, skipping the recording is
    permanent: pytest serves the cached value to every later scenario without
    firing this hook again, so the step would vanish from all of them.
    """
    fixturedef = _FakeFixtureDef(
        func=_fake_func(StepDescriptor('given', 'a shared thing')),
        scope='session',
        argname='shared',
    )
    assert fresh_collector.state == 'idle'
    _drive_fixture_setup(fixturedef, SimpleNamespace(config=fake_config))
    [recording] = fresh_state.fixture_recordings.values()
    assert recording.root.narration.text == 'a shared thing'


def test_ensure_teardown_wrapped_is_idempotent() -> None:
    desc = StepDescriptor('given', 'a thing')

    def gen_fixture() -> Any:
        yield 'value'

    gen_fixture._step_descriptor = desc  # type: ignore[attr-defined]
    fixturedef = SimpleNamespace(func=gen_fixture)
    fixtures._ensure_teardown_wrapped(fixturedef, Collector())
    first_wrap = fixturedef.func
    assert first_wrap is not gen_fixture
    fixtures._ensure_teardown_wrapped(fixturedef, Collector())
    assert fixturedef.func is first_wrap


def test_ensure_teardown_wrapped_skips_non_generator() -> None:
    plain = _fake_func(StepDescriptor('given', 'a thing'))
    fixturedef = SimpleNamespace(func=plain)
    fixtures._ensure_teardown_wrapped(fixturedef, Collector())
    assert fixturedef.func is plain


def test_wrapped_generator_handles_no_yield() -> None:
    desc = StepDescriptor('given', 'empty')

    def degenerate() -> Any:
        if False:
            yield None
        return

    degenerate._step_descriptor = desc  # type: ignore[attr-defined]
    fixturedef = SimpleNamespace(func=degenerate)
    fixtures._ensure_teardown_wrapped(fixturedef, Collector())
    wrapped = fixturedef.func
    assert inspect.isgeneratorfunction(wrapped)
    assert list(wrapped()) == []


def test_graft_fixture_recordings_skips_plain_fixtures(
    fake_config: Any,
    fresh_collector: Collector,
) -> None:
    fixturedef = SimpleNamespace(func=lambda: None, cached_result=('v', None, None))
    item = _fake_item({'plain': [fixturedef]}, fake_config)
    fresh_collector.start_scenario(NodeId('t::x'), 'x', ['mod'], [])
    fixtures.graft_fixture_recordings(item, fresh_collector)
    assert fresh_collector._current_scenario is not None
    assert fresh_collector._current_scenario.steps == []


def test_graft_fixture_recordings_skips_uncached_fixtures(
    fake_config: Any,
    fresh_collector: Collector,
) -> None:
    deco = _fake_func(StepDescriptor('given', 'a thing'))
    fixturedef = SimpleNamespace(func=deco, cached_result=None)
    item = _fake_item({'deco': [fixturedef]}, fake_config)
    fresh_collector.start_scenario(NodeId('t::x'), 'x', ['mod'], [])
    fixtures.graft_fixture_recordings(item, fresh_collector)
    assert fresh_collector._current_scenario is not None
    assert fresh_collector._current_scenario.steps == []


def test_graft_fixture_recordings_skips_unknown_fixturename(
    fake_config: Any,
    fresh_collector: Collector,
) -> None:
    item = _fake_item({'missing': None}, fake_config)
    fresh_collector.start_scenario(NodeId('t::x'), 'x', ['mod'], [])
    fixtures.graft_fixture_recordings(item, fresh_collector)
    assert fresh_collector._current_scenario is not None
    assert fresh_collector._current_scenario.steps == []


def test_pytest_runtest_teardown_ignores_mismatched_item(
    fake_config: Any,
    fresh_collector: Collector,
    fresh_state: state.SessionState,
) -> None:
    fresh_state.published_for = NodeId('t::a')
    set_active_collector(fresh_collector)
    item = cast(pytest.Item, SimpleNamespace(nodeid='t::b', config=fake_config))
    runtest.pytest_runtest_teardown(item)
    assert get_active_collector() is fresh_collector
    set_active_collector(None)


def test_pytest_runtest_teardown_clears_collector_when_matched(
    fake_config: Any,
    fresh_collector: Collector,
    fresh_state: state.SessionState,
) -> None:
    fresh_state.published_for = NodeId('t::a')
    set_active_collector(fresh_collector)
    item = cast(pytest.Item, SimpleNamespace(nodeid='t::a', config=fake_config))
    runtest.pytest_runtest_teardown(item)
    assert get_active_collector() is None


def test_pytest_runtest_teardown_clears_a_finished_scenario(
    fake_config: Any,
    fresh_collector: Collector,
    fresh_state: state.SessionState,
) -> None:
    """The call report runs `finish_scenario` before teardown, so
    `active_scenario_id` is already None here. Teardown keys on
    `published_for` instead, which still names the item."""
    fresh_state.published_for = NodeId('t::a')
    fresh_collector.start_scenario(NodeId('t::a'), 'a', ['mod'], [])
    fresh_collector.finish_scenario(status='passed')
    set_active_collector(fresh_collector)
    assert fresh_collector.active_scenario_id is None
    item = cast(pytest.Item, SimpleNamespace(nodeid='t::a', config=fake_config))
    runtest.pytest_runtest_teardown(item)
    assert get_active_collector() is None


def test_pytest_runtest_teardown_returns_the_collector_to_idle(
    fake_config: Any,
    fresh_collector: Collector,
    fresh_state: state.SessionState,
) -> None:
    fresh_collector.enter_unannotated_test()
    fresh_state.published_for = NodeId('t::x')
    set_active_collector(fresh_collector)
    item = cast(pytest.Item, SimpleNamespace(nodeid='t::x', config=fake_config))
    runtest.pytest_runtest_teardown(item)
    assert fresh_collector.state == 'idle'
    assert get_active_collector() is None


def test_reported_plugin_version_matches_pyproject() -> None:
    """The version in every report's metadata comes from the installed
    distribution, so it cannot drift from `pyproject.toml`, the one file
    `docs/releasing.md` bumps."""
    pyproject = Path(__file__).resolve().parents[3] / 'pyproject.toml'
    declared = tomllib.loads(pyproject.read_text(encoding='utf-8'))['project']
    assert version('pytest-given') == declared['version']


def test_makereport_ignores_a_failure_outside_the_active_scenario(
    fake_config: Any,
    fresh_collector: Collector,
) -> None:
    """An unannotated test failing beside a tracked scenario must not fail it.

    Only the teardown phase reaches the collector without an active scenario
    (the call report finished it already); every other phase still has to match
    the node ID it is reporting on.
    """
    fresh_collector.start_scenario(NodeId('t::a'), 'a', ['mod'], [])
    call = SimpleNamespace(
        when='call', excinfo=SimpleNamespace(errisinstance=lambda _: False)
    )
    item = cast(pytest.Item, SimpleNamespace(nodeid='t::b', config=fake_config))
    hook = runtest.pytest_runtest_makereport(item, cast(Any, call))
    next(hook)
    report = SimpleNamespace(skipped=False, failed=True, longrepr='boom')
    with pytest.raises(StopIteration):
        hook.send(cast(pytest.TestReport, report))
    recorded = fresh_collector.finish_scenario(status='passed')
    assert recorded.status == 'passed'
    assert recorded.error is None


def test_makereport_takes_only_pytests_strict_xpass_message_as_an_error(
    fake_config: Any,
    fresh_collector: Collector,
) -> None:
    """A failed call that raised nothing is a strict xpass only when pytest
    says so; another plugin's failure text is not ours to record."""
    fresh_collector.start_scenario(NodeId('t::a'), 'a', ['mod'], [])
    call = SimpleNamespace(when='call', excinfo=None)
    item = cast(pytest.Item, SimpleNamespace(nodeid='t::a', config=fake_config))
    hook = runtest.pytest_runtest_makereport(item, cast(Any, call))
    next(hook)
    report = SimpleNamespace(
        when='call',
        outcome='failed',
        passed=False,
        skipped=False,
        failed=True,
        longrepr='Timeout >1.0s',
    )
    with pytest.raises(StopIteration):
        hook.send(cast(pytest.TestReport, report))
    [recorded] = fresh_collector.scenarios
    assert recorded.status == 'failed'
    assert recorded.error is None


def _fake_session() -> Any:
    """A session double with just enough config for `pytest_sessionstart`: what
    `pytest_configure` and the initial-conftests hook, which run before it,
    leave in the stash."""
    config = SimpleNamespace(stash=pytest.Stash())
    state.store_given_config(config, _given_config())
    state.mark_capture_bootstrapped(config)
    return SimpleNamespace(config=config)


def test_sessionstart_gives_each_session_its_own_collector() -> None:
    """The collector lives in `config.stash`, not a module global: starting a
    second in-process session (pytester, nested pytest.main) must hand out a
    fresh collector without disturbing the outer session's."""
    outer = _fake_session()
    inner = _fake_session()
    session.pytest_sessionstart(cast(pytest.Session, outer))
    outer_collector = state.session_collector(outer.config)
    outer_collector.start_scenario(NodeId('t::x'), 'x', ['mod'], [])
    session.pytest_sessionstart(cast(pytest.Session, inner))
    assert state.session_collector(outer.config) is outer_collector
    assert state.session_collector(inner.config) is not outer_collector
    assert outer_collector.active_scenario_id == NodeId('t::x')


def _lifecycle_config(rootpath: Path) -> Any:
    """A config double carrying what the config lifecycle touches: a stash, a
    rootpath, and the cleanup stack pytest drains on shutdown."""
    cleanups: list[Any] = []
    return SimpleNamespace(
        stash=pytest.Stash(),
        rootpath=rootpath,
        add_cleanup=cleanups.append,
        cleanups=cleanups,
    )


def _drain_cleanups(config: Any) -> None:
    """What `Config._ensure_unconfigure` does with the cleanup stack — run
    whether or not the config ever reached `pytest_configure`."""
    while config.cleanups:
        config.cleanups.pop()()


@pytest.mark.usefixtures('isolated_story_registry')
def test_nested_session_restores_the_outer_story_registry(tmp_path: Any) -> None:
    """The story registry is displaced at `load_initial_conftests` time (before
    conftests import), so each session starts clean, but a nested in-process
    session must put the outer session's registrations back when its config is
    cleaned up — otherwise the outer session silently loses
    duplicate-declaration detection."""
    outer = _lifecycle_config(tmp_path / 'outer')
    inner = _lifecycle_config(tmp_path / 'inner')
    session.pytest_load_initial_conftests(cast(pytest.Config, outer))
    try:
        story_fn('Shared Title')
        session.pytest_load_initial_conftests(cast(pytest.Config, inner))
        story_fn('Shared Title')  # fresh registry per session: no duplicate error
        _drain_cleanups(inner)
        with pytest.raises(PytestGivenError, match='already declared'):
            story_fn('Shared Title')  # the outer registration is back
    finally:
        # Puts back whatever rootdir the real surrounding session had.
        _drain_cleanups(outer)


def test_nested_config_lifecycle_restores_the_outer_rootdir(tmp_path: Any) -> None:
    """`pytest_load_initial_conftests` re-points the capture rootdir for a
    nested in-process run; the cleanup it registers must point it back so the
    outer session's path resolution keeps working after the nested run."""
    outer_config = _lifecycle_config(tmp_path / 'outer')
    nested_config = _lifecycle_config(tmp_path / 'nested')
    target = tmp_path / 'outer' / 'f.py'
    session.pytest_load_initial_conftests(cast(pytest.Config, outer_config))
    try:
        assert file_source(target, 1) is not None
        session.pytest_load_initial_conftests(cast(pytest.Config, nested_config))
        assert file_source(target, 1) is None  # re-pointed at the nested root
        _drain_cleanups(nested_config)
        assert file_source(target, 1) is not None  # outer resolution restored
    finally:
        # Puts back whatever rootdir the real surrounding session had.
        _drain_cleanups(outer_config)


def test_get_scenario_marker_returns_none_for_item_without_function() -> None:
    """DoctestItem and other non-Function items lack `.function`; the marker
    lookup must tolerate that rather than asserting."""
    item = cast(pytest.Item, SimpleNamespace(nodeid='t::doctest'))
    assert collection.scenario_marker(item) is None


def test_extract_skip_reason_strips_prefix_when_present() -> None:
    assert runtest._extract_skip_reason(('t.py', 12, 'Skipped: mid-test')) == 'mid-test'


def test_extract_skip_reason_handles_no_prefix() -> None:
    assert runtest._extract_skip_reason(('t.py', 12, 'mid-test')) == 'mid-test'


def test_extract_skip_reason_returns_none_for_placeholder() -> None:
    assert (
        runtest._extract_skip_reason(('t.py', 12, 'Skipped: <Skipped instance>'))
        is None
    )
    # pytest 9+: @pytest.mark.skip with no reason emits 'unconditional skip'
    assert (
        runtest._extract_skip_reason(('t.py', 12, 'Skipped: unconditional skip'))
        is None
    )


def test_extract_skip_reason_returns_none_for_empty_message() -> None:
    assert runtest._extract_skip_reason(('t.py', 12, 'Skipped: ')) is None
    assert runtest._extract_skip_reason(('t.py', 12, '')) is None


def test_extract_skip_reason_returns_none_for_unrecognized_shapes() -> None:
    assert runtest._extract_skip_reason(None) is None
    assert runtest._extract_skip_reason('just a string') is None
    assert runtest._extract_skip_reason(('only', 'two')) is None
    assert runtest._extract_skip_reason(('t.py', 12, 42)) is None


# --- Task 7.2 / 7.4 unit coverage ---


def test_extract_given_descriptor_from_parametrize_param() -> None:
    def f(text: Annotated[str, given(lambda text: t'the name {text}')]) -> None: ...

    descs = annotated_given_descriptors(f)
    assert set(descs) == {'text'}
    assert descs['text'].phase == 'given'


def test_extract_ignores_unannotated_and_plain_annotated_params() -> None:
    def f(a: int, b: Annotated[str, 'just a string'], c: str) -> None: ...

    assert annotated_given_descriptors(f) == {}


def test_extract_skips_self() -> None:
    class T:
        def m(self, text: Annotated[str, given('a name')]) -> None: ...

    descs = annotated_given_descriptors(T.m)
    assert set(descs) == {'text'}


def test_extract_rejects_when_in_annotated() -> None:
    def f(x: Annotated[int, when('an action')]) -> None: ...

    with pytest.raises(PytestGivenError, match='only given'):
        annotated_given_descriptors(f)


def test_extract_rejects_then_in_annotated() -> None:
    def f(x: Annotated[int, then('an outcome')]) -> None: ...

    with pytest.raises(PytestGivenError, match='only given'):
        annotated_given_descriptors(f)


def test_extract_rejects_tstring_label() -> None:
    name = 'frozen'

    def f(x: Annotated[int, given(t'a {name} label')]) -> None: ...

    with pytest.raises(PytestGivenError, match='t-string'):
        annotated_given_descriptors(f)


def test_extract_rejects_multiple_descriptors_on_one_param() -> None:
    def f(x: Annotated[int, given('one'), given('two')]) -> None: ...

    with pytest.raises(PytestGivenError, match='multiple'):
        annotated_given_descriptors(f)


def test_extract_reraises_a_refusal_raised_inside_an_annotation() -> None:
    # Annotations evaluate lazily, so a wrong label is refused only when the
    # descriptors are read, not when the test is defined.
    def f(x: Annotated[int, given(3)]) -> None: ...  # type: ignore[arg-type]

    with pytest.raises(
        PytestGivenError, match='a string or a t-string, or for a step a lambda'
    ):
        annotated_given_descriptors(f)


def test_extract_reads_the_annotations_beside_an_unresolvable_one() -> None:
    def f(
        x: 'DefinitelyNotAType',  # noqa: UP037, F821
        y: Annotated[str, given('a name')],
    ) -> None: ...

    assert set(annotated_given_descriptors(f)) == {'y'}


def test_extract_refuses_a_given_it_cannot_evaluate() -> None:
    """Dropping it would lose the step without a word."""

    def f(x: Annotated[int, given(MISSING_LABEL.upper())]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    with pytest.raises(PytestGivenError, match=r"parameter 'x'.*MISSING_LABEL"):
        annotated_given_descriptors(f)


def test_extract_refuses_a_step_it_cannot_evaluate_under_any_name() -> None:
    """`from pytest_given import given as arrange` spells the call as it likes."""

    def tstring(x: Annotated[int, arrange(t'the {x}')]) -> None: ...  # noqa: F821

    def through_the_module(x: Annotated[int, pytest_given.given(t'the {x}')]): ...  # noqa: F821

    def missing_label(x: Annotated[int, arrange(LABELS['typo'])]) -> None: ...

    for func in (tstring, through_the_module):
        with pytest.raises(PytestGivenError, match=r"parameter 'x'.*lambda x: t"):
            annotated_given_descriptors(func)
    with pytest.raises(PytestGivenError, match=r"parameter 'x'.*'typo'"):
        annotated_given_descriptors(missing_label)


def test_extract_refuses_a_given_that_only_type_checkers_import() -> None:
    """The type beside it resolves, so only the call is left unevaluated, inside
    the metadata."""

    def f(x: Annotated[int, hidden.given('a name')]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    with pytest.raises(PytestGivenError, match=r"parameter 'x'.*'hidden' is not"):
        annotated_given_descriptors(f)


def test_extract_ignores_foreign_metadata_that_only_type_checkers_import() -> None:
    def f(x: Annotated[int, Missing('a'), given('a name')]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    assert set(annotated_given_descriptors(f)) == {'x'}


def test_extract_ignores_another_librarys_given_it_cannot_evaluate() -> None:
    def f(x: Annotated[int, foreign.given(len(MISSING))]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    assert annotated_given_descriptors(f) == {}


def test_extract_ignores_a_foreign_annotation_it_cannot_evaluate() -> None:
    def f(x: Annotated[int, len(MISSING)]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    assert annotated_given_descriptors(f) == {}


def test_extract_returns_empty_when_an_annotation_raises() -> None:
    def f(x: 1 / 0, y: Annotated[str, given('a name')]) -> None: ...  # type: ignore[valid-type]

    assert annotated_given_descriptors(f) == {}


def test_graft_skips_recording_not_belonging_to_item(
    fake_config: Any,
    fresh_collector: Collector,
    fresh_state: state.SessionState,
) -> None:
    """A recording left by another item (its fixturedef isn't among this
    item's step fixtures) is skipped, not grafted."""
    fresh_collector.start_scenario(NodeId('t::x'), 'x', ['mod'], [])
    stale = FixtureRecording(
        root=Step(phase='given', narration=Narration(text='stale'), fixture_name='o')
    )
    fresh_state.fixture_recordings[_FakeFixtureDef()] = stale
    item = _fake_item({}, fake_config)
    fixtures.graft_fixture_recordings(item, fresh_collector)
    assert fresh_collector._current_scenario is not None
    assert fresh_collector._current_scenario.steps == []


def test_graft_phase2_skips_decorated_fixture_without_recording(
    fake_config: Any,
    fresh_collector: Collector,
) -> None:
    """An Annotated given() on a decorated fixture that recorded nothing (no
    cached_result) is phase-1 territory — phase 2 must not synthesize a leaf
    for it and drop the body."""

    def testfn(machine: Annotated[object, given('override')]) -> None: ...

    deco = _fake_func(StepDescriptor('given', 'a machine'))
    fixturedef = SimpleNamespace(func=deco, cached_result=None, scope='function')
    fm = SimpleNamespace(
        getfixturedefs=lambda name, _i: {'machine': [fixturedef]}.get(name)
    )
    session = SimpleNamespace(_fixturemanager=fm)
    item = cast(
        pytest.Item,
        SimpleNamespace(
            fixturenames=['machine'],
            session=session,
            function=testfn,
            config=fake_config,
        ),
    )
    fresh_collector.start_scenario(NodeId('t::x'), 'x', ['mod'], [])
    fixtures.graft_fixture_recordings(item, fresh_collector)
    assert fresh_collector._current_scenario is not None
    assert fresh_collector._current_scenario.steps == []


class _Uncopyable:
    """A parametrize value whose type refuses `copy.copy` — a lock, a live
    connection, anything holding a resource."""

    def __copy__(self) -> _Uncopyable:
        raise TypeError('cannot copy this')


def test_an_uncopyable_parametrize_value_is_kept_as_it_is() -> None:
    """Snapshotting is best effort: a value that cannot be copied is one whose
    mutation could not have been guarded against anyway, and refusing to copy
    it must not take the run down with it."""
    value = _Uncopyable()
    assert snapshot_param_value(value) is value


def test_a_copyable_parametrize_value_is_snapshotted() -> None:
    """The copy is what keeps a later in-place mutation out of the table."""
    value = ['latte']
    snapshot = snapshot_param_value(value)
    value.append('cup')
    assert snapshot == ['latte']


def test_a_parametrize_value_is_snapshotted_with_its_nested_contents() -> None:
    value = {'items': ['latte']}
    snapshot = snapshot_param_value(value)
    value['items'].append('cup')
    assert snapshot == {'items': ['latte']}


def test_a_value_with_an_uncopyable_member_is_still_copied_itself() -> None:
    value = [_Uncopyable()]
    snapshot = snapshot_param_value(value)
    value.append(_Uncopyable())
    assert isinstance(snapshot, list)
    assert len(snapshot) == 1


@dataclass
class _Order:
    items: list[str]


def test_a_dataclass_is_snapshotted_with_the_plain_data_it_holds() -> None:
    value = (_Order(['latte']), {'mocha'})
    snapshot = snapshot_param_value(value)
    value[0].items.append('cup')
    value[1].add('cup')
    assert snapshot == (_Order(['latte']), {'mocha'})


def test_a_live_object_in_plain_data_is_shared_with_its_snapshot() -> None:
    """Only the data around it is copied: a copy of a live object may act on
    what it shares with the original."""
    value: dict[str, Any] = {'connection': _Uncopyable(), 'names': ['a']}
    snapshot = snapshot_param_value(value)
    value['names'] += ['b']
    assert snapshot == {'connection': value['connection'], 'names': ['a']}


@dataclass
class _Session:
    name: str

    def __del__(self) -> None: ...


def test_a_dataclass_owning_a_resource_is_shared_with_its_snapshot() -> None:
    """Its `__del__` may release what a copy would share with it."""
    value = [_Session('shop')]
    snapshot = snapshot_param_value(value)
    assert isinstance(snapshot, list)
    assert snapshot is not value
    assert snapshot[0] is value[0]


class _IdentityRepr:
    """A parametrize value inheriting `object.__repr__`, which renders the
    object's own address — the shape a `MagicMock` shares."""


def test_a_value_rendering_by_identity_is_kept_as_it_is() -> None:
    """A copy renders as a different address than the object the test narrated,
    which would put a value in the cell that no case ever narrated and read to
    the rebound-parameter rule as a rebinding that never happened. Mutation
    cannot change such a rendering, so the copy protects nothing."""
    value = _IdentityRepr()
    assert snapshot_param_value(value) is value


class _StrByValueReprByIdentity:
    """`__str__` defined by value, `__repr__` inherited — so a copy renders
    alike under `{x}` but not under `{x!r}`."""

    def __str__(self) -> str:
        return 'a mug'


def test_a_value_rendering_by_identity_under_repr_only_is_kept_as_it_is() -> None:
    """Both renderings are checked: an interpolation may ask for either."""
    value = _StrByValueReprByIdentity()
    assert snapshot_param_value(value) is value


def test_cases_sharing_one_value_share_its_snapshot() -> None:
    """A session-scoped fixture hands every test the same object, and a copy
    of a large one per case costs time and memory."""
    snapshots = ParamSnapshots()
    value = {'items': ['latte']}
    first = snapshots.take('order', value)
    assert first is not value
    assert snapshots.take('order', value) is first


def test_a_shared_value_a_test_changed_gets_a_new_snapshot() -> None:
    snapshots = ParamSnapshots()
    value = {'items': ['latte']}
    first = snapshots.take('order', value)
    value['items'].append('cup')
    assert snapshots.take('order', value) == {'items': ['latte', 'cup']}
    assert first == {'items': ['latte']}


def test_an_equal_value_that_is_another_object_gets_its_own_snapshot() -> None:
    snapshots = ParamSnapshots()
    first = snapshots.take('order', ['latte'])
    assert snapshots.take('order', ['latte']) is not first


class _Tab:
    """Shows its total only through a format spec."""

    total = 0

    def __repr__(self) -> str:
        return 'a tab'

    def __format__(self, spec: str) -> str:
        return str(self.total)


def test_a_shared_value_changed_where_it_does_not_render_gets_a_new_snapshot() -> None:
    snapshots = ParamSnapshots()
    tab = _Tab()
    first = snapshots.take('tab', tab)
    tab.total = 5
    assert f'{snapshots.take("tab", tab)}' == '5'
    assert f'{first}' == '0'


class _Unrenderable:
    def __repr__(self) -> str:
        raise RuntimeError('not ready')


def test_a_shared_value_that_cannot_be_rendered_stands_for_itself() -> None:
    snapshots = ParamSnapshots()
    value = _Unrenderable()
    assert snapshots.take('client', value) is value
    assert snapshots.take('client', value) is value


# --- Whether a case's id is custom ---
# Every generated form here pins one of pytest's id rules, which `case_ids`
# copies; `nox -s compat` runs them against the oldest and newest pytest.


def _custom_ids(pytester: pytest.Pytester, source: str) -> dict[str, bool]:
    """Each collected case's id, mapped to whether it reads as custom."""
    items = pytester.getitems(
        'import enum, re\nimport pytest\nfrom pytest import HIDDEN_PARAM\n'
        + textwrap.dedent(source)
    )
    return {
        (callspec := cast(pytest.Function, item).callspec).id: case_ids.is_custom_id(
            item.config, callspec.id, callspec.params
        )
        for item in items
    }


def test_an_id_generated_from_any_kind_of_value_is_not_custom(
    pytester: pytest.Pytester,
) -> None:
    ids = _custom_ids(
        pytester,
        """
        class Size(enum.Enum):
            SMALL = 1

        def brew(): pass

        @pytest.mark.parametrize('v', [
            'plain', 'naïve' + chr(10), bytes([9, 1, 0xc3]), '', 1, 2.5, True, None, 1j,
            re.compile('a+'), Size.SMALL, Size, brew, object(), [1],
        ])
        def test_x(v): pass
        """,
    )
    assert 'v13' in ids
    assert not any(ids.values())


def test_a_disambiguated_duplicate_id_is_not_custom(
    pytester: pytest.Pytester,
) -> None:
    assert _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('v', [1, 1, 'a', 'a'])
        def test_x(v): pass
        """,
    ) == {'1_0': False, '1_1': False, 'a0': False, 'a1': False}


def test_digits_after_a_token_ending_in_one_are_custom(
    pytester: pytest.Pytester,
) -> None:
    """pytest separates a counter from a trailing digit with `_`."""
    assert _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('a, b', [pytest.param(1, 2, id='10-2')])
        def test_x(a, b): pass
        """,
    ) == {'10-2': True}


def test_stacked_generated_ids_are_not_custom(pytester: pytest.Pytester) -> None:
    ids = _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('a', [1, 2])
        class TestX:
            @pytest.mark.parametrize('b, c', [('x-y', None), ('z', 2.5)])
            def test_x(self, a, b, c): pass
        """,
    )
    assert ids == dict.fromkeys(
        ['x-y-None-1', 'x-y-None-2', 'z-2.5-1', 'z-2.5-2'], False
    )


def test_a_param_id_is_written_for_its_case_only(pytester: pytest.Pytester) -> None:
    assert _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('a', [1, pytest.param(2, id='two')])
        def test_x(a): pass
        """,
    ) == {'1': False, 'two': True}


@pytest.mark.parametrize(
    ('ids', 'written'),
    [
        pytest.param("['one', None]", {'one': True, '2': False}, id='list'),
        pytest.param(
            "lambda v: f'cup-{v}'", {'cup-1': True, 'cup-2': True}, id='callable'
        ),
        pytest.param("['1', '2']", {'1': False, '2': False}, id='repeating-values'),
    ],
)
def test_an_ids_entry_is_written_unless_it_repeats_the_values(
    pytester: pytest.Pytester, ids: str, written: dict[str, bool]
) -> None:
    assert (
        _custom_ids(
            pytester,
            f"""
            @pytest.mark.parametrize('a', [1, 2], ids={ids})
            def test_x(a): pass
            """,
        )
        == written
    )


def test_a_hidden_part_leaves_the_rest_generated(pytester: pytest.Pytester) -> None:
    assert _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('a', [pytest.param(1, id=HIDDEN_PARAM)])
        @pytest.mark.parametrize('b', [3])
        def test_x(a, b): pass

        @pytest.mark.parametrize('c', [pytest.param(1, id=HIDDEN_PARAM)])
        def test_y(c): pass
        """,
    ) == {'3': False, '': False}


def test_a_fixtures_ids_are_custom(pytester: pytest.Pytester) -> None:
    assert _custom_ids(
        pytester,
        """
        @pytest.fixture(params=['sqlite', 'postgres'], ids=['lite', None])
        def db(request): return request.param

        def test_x(db): pass
        """,
    ) == {'lite': True, 'postgres': False}


def test_ids_given_to_metafunc_parametrize_are_custom(
    pytester: pytest.Pytester,
) -> None:
    assert _custom_ids(
        pytester,
        """
        def pytest_generate_tests(metafunc):
            metafunc.parametrize('a', [1, 2], ids=['one', None])

        def test_x(a): pass
        """,
    ) == {'one': True, '2': False}


def test_an_id_from_the_make_parametrize_id_hook_is_not_custom(
    pytester: pytest.Pytester,
) -> None:
    """The hook names a value wherever it appears, not one case."""
    pytester.makeconftest(
        """
        def pytest_make_parametrize_id(config, val, argname):
            return f'cup-{val}'
        """
    )
    assert _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('a', [1])
        def test_x(a): pass
        """,
    ) == {'cup-1': False}


def test_a_make_parametrize_id_hook_failing_on_a_custom_ids_value_is_no_answer(
    pytester: pytest.Pytester,
) -> None:
    """pytest asks the hook only for a generated part, so it need not handle a
    value whose id is custom."""
    pytester.makeconftest(
        """
        def pytest_make_parametrize_id(config, val, argname):
            return val['slug'] if argname == 'user' else None
        """
    )
    assert _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('user', [pytest.param({}, id='admin')])
        def test_x(user): pass
        """,
    ) == {'admin': True}


def test_an_unescaped_id_is_not_custom_where_escaping_is_off(
    pytester: pytest.Pytester,
) -> None:
    pytester.makeini(
        """
        [pytest]
        disable_test_id_escaping_and_forfeit_all_rights_to_community_support = true
        """
    )
    assert _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('a', ['naïve'])
        def test_x(a): pass
        """,
    ) == {'naïve': False}


_LONG_STR_STRATEGY_IN_PYTEST = pytest.mark.skipif(
    pytest.version_tuple < (9, 2),
    reason='parametrize_long_str_id_strategy is new in pytest 9.2',
)


@pytest.mark.parametrize(
    'strategy',
    [
        None,
        *(
            pytest.param(strategy, marks=_LONG_STR_STRATEGY_IN_PYTEST)
            for strategy in ['short', 'legacy', 'sha256']
        ),
    ],
)
def test_an_id_generated_from_a_long_value_is_not_custom(
    pytester: pytest.Pytester, strategy: str | None
) -> None:
    """A value over 100 characters is named by its argname and position, by
    the value itself or by its sha256 digest, as the strategy says."""
    if strategy is not None:
        pytester.makeini(f'[pytest]\nparametrize_long_str_id_strategy = {strategy}\n')
    ids = _custom_ids(
        pytester,
        """
        @pytest.mark.parametrize('v', ['x' * 101, 'x' * 101, b'y' * 101])
        def test_x(v): pass
        """,
    )
    assert len(ids) == 3
    assert not any(ids.values())
