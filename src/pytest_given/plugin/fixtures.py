"""The fixture side: recording a decorated fixture's body, and grafting what it
recorded onto the test that requested it.

The plugin's coupling to pytest internals concentrates here: `fixturedef.func`,
`fixturedef.cached_result`, `item.session._fixturemanager.getfixturedefs` and
`item._fixtureinfo` are unavoidable, and none is public API.
"""

import functools
import inspect
from collections.abc import Callable, Generator, Mapping
from typing import cast

import pytest

from ..capture import (
    Collector,
    FixtureRecording,
    StepDescriptor,
    annotated_given_descriptors,
    signature_of,
    step_descriptor,
)
from ..model import (
    CapturedStep,
    PytestGivenError,
)
from .state import session_collector, session_state


@pytest.hookimpl(hookwrapper=True)
def pytest_fixture_setup(
    fixturedef: pytest.FixtureDef[object],
    request: pytest.FixtureRequest,
) -> Generator[None]:
    desc = step_descriptor(fixturedef.func)
    if desc is None:
        yield
        return
    if desc.phase != 'given':
        raise PytestGivenError(
            f"Fixture '{fixturedef.argname}' is decorated with @{desc.phase}, "
            'but only @given is allowed on fixtures (fixtures are setup). '
            'Use @given(...) on the fixture, or move the step into the test body.'
        )
    if desc.deferred is not None:
        raise PytestGivenError(
            f'@given(lambda ...) on fixture {fixturedef.argname!r} is not '
            'supported; use a plain string label, or move the step into a '
            'helper function.'
        )
    collector = session_collector(request.config)
    if not collector.recording and fixturedef.scope == 'function':
        # Set up outside any tracked scenario — an unannotated test pulling in
        # a step fixture. A function-scoped one is set up again for the next
        # test that wants it, so skipping costs nothing. A wider scope is set
        # up *once* and served from cache to every later scenario, so it is
        # recorded regardless.
        yield
        return
    _ensure_teardown_wrapped(fixturedef, collector)
    recording = FixtureRecording(
        root=CapturedStep(
            phase=desc.phase,
            narration=desc.narration,
            pins=desc.pins,
            fixture_name=fixturedef.argname,
        )
    )
    try:
        with collector.fixture_setup(recording, desc):
            yield
    finally:
        recordings = session_state(request.config).fixture_recordings
        # Popped first, so a re-setup moves to the end: the graft reads the
        # store in setup order.
        recordings.pop(fixturedef, None)
        recordings[fixturedef] = recording


def _ensure_teardown_wrapped(
    fixturedef: pytest.FixtureDef[object], collector: Collector
) -> None:
    """Wrap a generator fixture's body once so post-yield code runs in
    fixture_teardown state. Idempotent.

    The closure captures the collector directly: fixturedefs live for exactly
    one session, and teardown can fire where no config is reachable (e.g. a
    session-scoped fixture finalized after the last item)."""
    func = fixturedef.func
    if getattr(func, '_pytest_given_teardown_wrapped', False):
        return
    if not inspect.isgeneratorfunction(func):
        return
    original_typed = cast('Callable[..., Generator[object]]', func)

    @functools.wraps(func)
    def wrapped(*args: object, **kwargs: object) -> Generator[object]:
        gen = original_typed(*args, **kwargs)
        try:
            value = next(gen)
        except StopIteration:
            return
        yield value
        # Past the yield → teardown. Use the captured collector (not the
        # ContextVar): session-scoped fixtures tear down at session end, after
        # the per-test active collector is cleared.
        with collector.fixture_teardown():
            try:
                extra = next(gen)
            except StopIteration:
                return
        # A second yield is pytest's to refuse; handing it on keeps its error.
        yield extra

    # `functools.wraps` copies `__dict__`, so the wrapper already carries the
    # original's `_step_descriptor`; only the idempotence flag is new.
    wrapped._pytest_given_teardown_wrapped = True  # type: ignore[attr-defined]
    fixturedef.func = wrapped  # type: ignore[misc]


def graft_fixture_recordings(
    item: pytest.Item, collector: Collector, *, setup_passed: bool = True
) -> None:
    func = getattr(item, 'function', None)
    with collector.reading_annotations():
        written = (
            annotated_given_descriptors(func, leave_out_unreadable=not setup_passed)
            if func is not None
            else {}
        )
        descriptors = _bound_annotations(item, written, setup_passed=setup_passed)
    grafted = _graft_recorded_fixtures(item, collector, descriptors)
    _graft_given_annotations(item, collector, descriptors, grafted)


def _bound_annotations(
    item: pytest.Item, written: dict[str, StepDescriptor], *, setup_passed: bool
) -> dict[str, StepDescriptor]:
    """The given annotations with each lambda read over the test's arguments.

    A setup that failed or skipped may have left an argument out, or an
    indirect parameter without its fixture's value, so a lambda that cannot be
    read then leaves its annotation out: the setup's own outcome is what the
    reader needs.
    """
    if not any(descriptor.deferred for descriptor in written.values()):
        return written
    values = _argument_values(item)
    out: dict[str, StepDescriptor] = {}
    for parameter, descriptor in written.items():
        try:
            _check_values_exist(parameter, descriptor, values)
            out[parameter] = descriptor.bound(values)
        except Exception:
            if setup_passed:
                raise
    return out


def _argument_values(item: pytest.Item) -> dict[str, object]:
    """The test's arguments by name, as far as its setup got: what a method is
    bound to, the defaults, the fixture values and the parametrize values. A
    fixture that shares its name with a defaulted parameter is not passed to it.

    A fixture that returned nothing has no value here, although the parameter
    table then shows the param it was called with."""
    assert isinstance(item, pytest.Function)
    callspec = getattr(item, 'callspec', None)
    params = {
        name: value
        for name, value in (callspec.params if callspec else {}).items()
        if name not in item.funcargs and not _comes_from_fixture(item, name)
    }
    parameters = signature_of(item.function).parameters
    values: dict[str, object] = {}
    if inspect.ismethod(item.obj):
        values[next(iter(parameters))] = item.obj.__self__
    for name, parameter in parameters.items():
        if parameter.default is not parameter.empty:
            values[name] = parameter.default
    available = {**item.funcargs, **params}
    passed = item._fixtureinfo.argnames
    return values | {name: available[name] for name in passed if name in available}


def _comes_from_fixture(item: pytest.Function, name: str) -> bool:
    """Whether the parametrized `name` is a fixture's param, rather than the
    test's own argument. For the latter pytest puts a fixturedef of its own in
    the item's table, which its fixture manager does not know, even where a
    fixture of that name exists."""
    used = item._fixtureinfo.name2fixturedefs[name][-1]
    known = item.session._fixturemanager.getfixturedefs(name, item)
    return used in (known or ())


def _check_values_exist(
    parameter: str, descriptor: StepDescriptor, values: Mapping[str, object]
) -> None:
    """Refuse a lambda over an argument that only the call of the test fills
    in, as `mock.patch` does."""
    names = descriptor.deferred.names if descriptor.deferred is not None else ()
    for name in names:
        if name not in values:
            raise PytestGivenError(
                f'the given annotation on parameter {parameter!r} takes '
                f'{name!r}, which has no value once setup is done. Take a '
                f'fixture or a parametrize value, or narrate it in the test body.'
            )


def _graft_recorded_fixtures(
    item: pytest.Item,
    collector: Collector,
    descriptors: dict[str, StepDescriptor],
) -> set[str | None]:
    """Graft what this item's step fixtures recorded, in setup order, each with
    the given annotation its parameter carries, if any. Returns the
    fixture names grafted — what `_graft_given_annotations` must leave alone.
    """
    recordings = session_state(item.config).fixture_recordings
    cached = _cached_step_fixturedefs(item)
    grafted: set[str | None] = set()
    for fixturedef, recording in list(recordings.items()):
        if fixturedef not in cached:
            continue
        name = recording.root.fixture_name
        annotation = descriptors.get(name) if name is not None else None
        collector.graft_recording(recording.root, annotation=annotation)
        collector.note_unopened_steps(recording)
        grafted.add(name)
        if fixturedef.scope == 'function':
            # Never re-consumed; dropped so the store doesn't grow
            # unboundedly across the session.
            del recordings[fixturedef]
    return grafted


def _cached_step_fixturedefs(item: pytest.Item) -> set[pytest.FixtureDef[object]]:
    """Every step fixture this item holds an instance of."""
    assert hasattr(item, 'fixturenames'), f'expected fixturenames on {item!r}'
    return {
        fixturedef
        for name in item.fixturenames
        if (fixturedef := _step_fixturedef(item, name)) is not None
        and fixturedef.cached_result is not None
    }


def _graft_given_annotations(
    item: pytest.Item,
    collector: Collector,
    descriptors: dict[str, StepDescriptor],
    grafted: set[str | None],
) -> None:
    """Graft the given annotations with no recording behind them — parametrize
    values and built-in or undecorated fixtures — in test-signature order.

    A step fixture is grafted from its recording, even an empty one, and never
    as a bodyless leaf.
    """
    for name, descriptor in descriptors.items():
        if name in grafted or _step_fixturedef(item, name) is not None:
            continue
        collector.graft_given_annotation(descriptor.narration, pins=descriptor.pins)


def _step_fixturedef(item: pytest.Item, name: str) -> pytest.FixtureDef[object] | None:
    """The fixturedef `name` resolves to for this item, when it carries a step
    descriptor — else None. Both phases ask this, from opposite sides."""
    defs = item.session._fixturemanager.getfixturedefs(name, item)
    if not defs:
        return None
    fixturedef = defs[-1]
    if step_descriptor(fixturedef.func) is None:
        return None
    return fixturedef
