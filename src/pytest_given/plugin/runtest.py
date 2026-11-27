"""The per-item hooks — what happens around one test.

Setup publishes the collector and opens the scenario, teardown unpublishes it,
and the two report hooks put a failure behind the right phase and close the
scenario out.
"""

from collections.abc import Generator
from typing import TYPE_CHECKING

import pytest
from _pytest._code.code import ExceptionChainRepr

from ..capture import (
    Collector,
    get_active_collector,
    is_internal_path,
    item_source,
    parse_short_repr,
    set_active_collector,
)
from ..grouping import ParamSpec, snapshot_param_value
from ..model import ErrorCause, ErrorInfo, NodeId, Status
from .case_ids import is_custom_id
from .fixtures import graft_fixture_recordings
from .node_ids import base_id, case_identity_of
from .state import given_config, scenario_marker, session_collector, session_state

if TYPE_CHECKING:
    from _pytest._code.code import TracebackEntry


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> Generator[None]:
    collector = session_collector(item.config)
    marker = scenario_marker(item)
    if marker is None:
        # Unannotated test: `with given(...)` inside it warns instead of
        # raising. Teardown returns the collector to idle and unpublishes it.
        collector.enter_unannotated_test()
        session_state(item.config).published_for = NodeId(item.nodeid)
        set_active_collector(collector)
        yield
        return

    # A @scenario marker was read off `item.function`, so the item is a
    # Function collected from a Module and `.module` is always there.
    assert isinstance(item, pytest.Function)
    suite = item.module.__name__.split('.')
    node_id = NodeId(item.nodeid)
    relpath_raw, lineno0, _ = item.location
    source = item_source(relpath_raw, (lineno0 or 0) + 1)
    collector.start_scenario(
        scenario_id=base_id(item),
        case_identity=case_identity_of(item),
        title=marker.title,
        suite=suite,
        tags=marker.tags,
        source=source,
        story_ids=marker.story_ids,
        pins=marker.pins,
    )
    session_state(item.config).published_for = node_id
    set_active_collector(collector)
    # Pre-fixture-setup work done; let pytest run fixture setup here.
    #
    # `finally`, because this matters most when setup *failed*: the scenario
    # still needs the `given` steps its fixtures recorded before the failure.
    # An old-style `hookwrapper` resumes after a raising inner hook anyway; a
    # `wrapper=True` one would not without it.
    try:
        yield
    finally:
        _finish_setup(item, node_id, collector, group=marker.group_parametrized)


def _finish_setup(
    item: pytest.Item, node_id: NodeId, collector: Collector, *, group: bool
) -> None:
    _capture_param_spec(item, node_id, group=group)
    graft_fixture_recordings(item, collector)
    # The clock starts past fixture setup, so a scenario's duration is its own.
    collector.begin_timing()


def _capture_param_spec(item: pytest.Item, node_id: NodeId, *, group: bool) -> None:
    """Snapshot the parametrize arguments as the test is about to see them.

    Read from `item.funcargs` rather than `callspec.params`: under
    `indirect=True` the argument is bound to whatever the fixture returned, and
    that — not the parametrize input — is what the test narrates and what the
    case cell has to show, since row hover substitutes a cell into the slot the
    step rendered. `params` still supplies the names, and the value when a
    fixture never got as far as binding one.

    Snapshotted rather than kept live: these values are read again at session
    finish, so a body that mutates one in place would otherwise put the
    post-test state in the table and make the rebound-parameter rule compare
    the narration against a value it never rendered.
    """
    callspec = getattr(item, 'callspec', None)
    if callspec is None:
        return
    funcargs = getattr(item, 'funcargs', {})
    names = list(callspec.params.keys())
    session_state(item.config).param_info[node_id] = ParamSpec(
        names=names,
        values=[
            snapshot_param_value(funcargs.get(name, callspec.params[name]))
            for name in names
        ],
        group=group,
        # Read only by a group's table, so only worked out for one.
        custom_id=group and is_custom_id(item.config, callspec.id, callspec.params),
    )


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item: pytest.Item) -> None:
    """Undo what `pytest_runtest_setup` published for this item.

    Keyed on `published_for`, not on `active_scenario_id`: the call-phase
    logreport has already run `finish_scenario`, so an annotated scenario's id
    is None here and a guard reading it would never match — leaving the whole
    finished session reachable from the process-global ContextVar. `trylast`
    puts this after the finalizers, which still need the collector.
    """
    state = session_state(item.config)
    if state.published_for != NodeId(item.nodeid):
        return
    session_collector(item.config).exit_unannotated_test()
    state.published_for = None
    set_active_collector(None)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Put the error behind a failing phase on the scenario.

    A wrapper, `tryfirst` so it wraps `_pytest/skipping.py`'s: the error is
    captured before pytest renders its own longrepr, so the frame filter speeds
    that too, and its meaning is read after skipping has rewritten the report —
    only then is an error under an xfail mark an expected failure.

    Setup (a fixture exception) and call (a test-body failure) fail the
    *active* scenario. Teardown is the odd one out: the call report has already
    run `finish_scenario`, so there is no active scenario left and the one with
    that node ID is amended instead — otherwise a fixture raising past its
    `yield` leaves a green scenario behind a run pytest counted as an error.
    `pytest_runtest_logreport` cannot do it, as `pytest_runtest_teardown` has
    unpublished the collector by then.
    """
    collector = session_collector(item.config)
    node_id = NodeId(item.nodeid)
    # Before any traceback work: `getrepr` is the expensive per-frame scan, and
    # an item this plugin recorded nothing for — an undecorated test in a suite
    # that merely installs pytest-given — would otherwise pay it on every error
    # only to discard the result.
    if not collector.records(node_id):
        return (yield)
    error = _capture_error(item, call)
    report = yield
    wasxfail = _wasxfail(report)
    if report.skipped and wasxfail is not None:
        collector.fail_as_expected(node_id, error, _xfail_reason(wasxfail))
    elif error is not None:
        outside_the_body = call.when in ('setup', 'teardown')
        collector.fail(node_id, error, status='error' if outside_the_body else 'failed')
    elif (
        call.when == 'call'
        and report.failed
        and isinstance(report.longrepr, str)
        and report.longrepr.startswith('[XPASS(strict)]')
    ):
        # A strict xpass: pytest fails a test that raised nothing, with a message.
        collector.fail(node_id, ErrorInfo(message=report.longrepr))
    return report


def _capture_error(item: pytest.Item, call: pytest.CallInfo[None]) -> ErrorInfo | None:
    if call.excinfo is None or call.when not in ('setup', 'call', 'teardown'):
        return None
    # A skip's or an imperative xfail's traceback is pure outcome machinery —
    # the scenario carries a structured reason instead. Short-circuited before
    # getrepr, whose per-frame AST scan would otherwise run for every such
    # scenario. Not gated on --given-all-frames: neither ever wants a traceback.
    if call.excinfo.errisinstance((pytest.skip.Exception, pytest.xfail.Exception)):
        return None
    all_frames = given_config(item.config).all_frames
    if not all_frames:
        _filter_internal_frames(call.excinfo)
    error_repr = call.excinfo.getrepr(style='short')
    # Always a chain in this style: root cause first, each link carrying the
    # sentence that leads on to the next, the error itself last.
    assert isinstance(error_repr, ExceptionChainRepr)
    *cause_links, (own_traceback, _crash, _connector) = error_repr.chain
    frames, error_tail = parse_short_repr(str(own_traceback))
    causes = [
        _cause(str(traceback), connector, all_frames=all_frames)
        for traceback, _crash, connector in cause_links
    ]
    return ErrorInfo(
        message=str(call.excinfo.value),
        frames=frames,
        error_tail=error_tail,
        causes=causes,
    )


def _cause(traceback: str, connector: str | None, *, all_frames: bool) -> ErrorCause:
    """A cause's traceback never passed the pre-filter, so its internal frames
    go here — by the same rule, keeping them all when every one is internal."""
    assert connector is not None
    frames, error_tail = parse_short_repr(traceback)
    if not all_frames:
        frames = [frame for frame in frames if not frame.is_internal] or frames
    return ErrorCause(frames=frames, error_tail=error_tail, connector=connector)


@pytest.hookimpl(trylast=True)
def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    # This hook's spec carries no config or item, so the session's stash is
    # unreachable here; the active collector stands in. It is set for a tracked
    # scenario's whole runtest protocol, and every terminal report handled
    # below arrives before pytest_runtest_teardown clears it.
    node_id = NodeId(report.nodeid)
    collector = get_active_collector()
    if collector is None or collector.active_scenario_id != node_id:
        return
    # Three terminal cases: a setup-time skip (@pytest.mark.skip), a failed
    # setup report with no call report at all (a fixture exception), and the
    # call report. All three must reach finish_scenario, or _current_scenario is
    # orphaned — silently dropped from the report, and still not 'idle', so a
    # later unannotated test's `with given(...)` would push into it.
    setup_skip = report.when == 'setup' and report.skipped
    setup_fail = report.when == 'setup' and report.failed
    if report.when != 'call' and not setup_skip and not setup_fail:
        return
    wasxfail = _wasxfail(report)
    if report.skipped and wasxfail is not None:
        collector.finish_scenario(status='xfailed', reason=_xfail_reason(wasxfail))
        return
    # pytest reports a setup exception as a failed setup phase: an error.
    status: Status = (
        'error'
        if setup_fail
        else 'passed'
        if report.passed
        else 'failed'
        if report.failed
        else 'skipped'
    )
    skip_reason = _extract_skip_reason(report.longrepr) if status == 'skipped' else None
    collector.finish_scenario(status=status, reason=skip_reason)


def _filter_internal_frames(excinfo: pytest.ExceptionInfo[BaseException]) -> None:
    """Drop internal frames from ``excinfo.traceback`` before ``getrepr`` runs.

    ``getrepr(style='short')`` runs pytest's per-frame AST statement-range scan
    once per surviving entry, so pruning the pluggy/``_pytest``/decorator frames
    here — rather than after parsing — is what removes the O(N²) traceback cost
    on large failing suites. Only pytest's view of the traceback is rewritten;
    the exception's native ``__traceback__`` is left intact.

    Lives here rather than beside the parser because rewriting a pytest object
    would otherwise make ``capture/`` import pytest and the private ``_pytest``
    traceback type. It applies ``capture``'s own ``is_internal_path``, so the
    pre-filter and the post-parse classification stay one rule. If every entry
    classifies as internal, the original traceback is kept so ``getrepr`` still
    has a crash frame to format.
    """
    filtered = excinfo.traceback.filter(lambda entry: not _is_internal_entry(entry))
    if len(filtered) > 0:
        excinfo.traceback = filtered


def _is_internal_entry(entry: TracebackEntry) -> bool:
    return is_internal_path(str(entry.path))


def _extract_skip_reason(longrepr: object) -> str | None:
    """Return a human-readable reason from pytest's TestReport.longrepr, or None.

    Pytest emits skipped longrepr as (path, lineno, message), where message is
    typically "Skipped: <reason>" (mark-based) or "<reason>" (call-time).
    Returns None for empty messages, the reasonless `<Skipped instance>`
    placeholder, pytest's default "unconditional skip" (emitted when
    @pytest.mark.skip is used with no reason), or any shape we don't recognize.
    """
    if not isinstance(longrepr, tuple) or len(longrepr) != 3:
        return None
    message = longrepr[2]
    if not isinstance(message, str):
        return None
    message = message.removeprefix('Skipped: ').strip()
    if not message or message in ('<Skipped instance>', 'unconditional skip'):
        return None
    return message


def _wasxfail(report: pytest.TestReport) -> str | None:
    """pytest's expected-failure reason, set by `_pytest/skipping.py` on a
    report it counted xfailed (skipped) or xpassed (passed)."""
    wasxfail = getattr(report, 'wasxfail', None)
    return wasxfail if isinstance(wasxfail, str) else None


def _xfail_reason(wasxfail: str) -> str | None:
    return wasxfail.removeprefix('[NOTRUN] ').strip() or None
