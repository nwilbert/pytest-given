"""The session's two edges.

On the way in, rootdir and the capture globals; on the way out, the grouped
report, the sinks, the lint, and the terminal summary.
"""

import platform
import warnings
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from importlib.metadata import version
from pathlib import Path

import pytest

from ..capture import (
    begin_capture_session,
    capture_snapshot,
    registered_stories,
    restore_capture_state,
    session_glossary,
)
from ..git import detect_commit_sha
from ..grouping import group_parametrized
from ..lint import LintFinding, error_count, run_lint, summary_rows, summary_title
from ..model import (
    CapturedScenario,
    CapturedStep,
    Glossary,
    JsonObject,
    Metadata,
    PytestGivenError,
    PytestGivenWarning,
    ReportData,
    Scenario,
    Story,
    Tool,
    iter_steps,
    report_to_dict,
)
from ..report import emit_sinks, sink_failure, write_console_as_utf8
from .node_ids import with_slugs
from .order import collected_as, in_report_order
from .session_capture import SessionCapture
from .state import (
    capture_bootstrapped,
    given_config,
    init_session_stash,
    mark_capture_bootstrapped,
    session_collector,
    session_outcome,
    session_state,
)
from .workers import (
    interrupted_before_capture,
    is_xdist_controller,
    is_xdist_worker,
    merged_capture,
    ship_capture,
)


def pytest_load_initial_conftests(early_config: pytest.Config) -> None:
    """Publish pytest's rootdir to the capture module so `Story` and
    `GlossaryTerm` constructed at user-code import time can compute
    rootdir-relative source paths.

    Uses `pytest_load_initial_conftests` (not `pytest_configure`) so that
    rootdir is set *before* root conftest.py is imported — users commonly
    declare shared glossaries / stories at conftest module level. The story
    registry is snapshotted and cleared here for the same reason: a nested
    in-process run's conftests import before its sessionstart, so clearing
    there would leave the outer session's registrations visible as spurious
    `already declared` collisions."""
    _prepare_capture(early_config, clear_registry=True)


def pytest_sessionstart(session: pytest.Session) -> None:
    """Give the session its own collector and hook bookkeeping.

    A plugin registered from a conftest (`pytest_plugins` under
    `PYTEST_DISABLE_PLUGIN_AUTOLOAD`) has missed `pytest_load_initial_conftests`,
    so it prepares capture here, keeping the registry the conftest has
    already registered into.
    """
    config = session.config
    if not capture_bootstrapped(config):
        _prepare_capture(config, clear_registry=False)
        # Through pytest, so `filterwarnings` and the warnings summary see it.
        config.issue_config_time_warning(
            PytestGivenWarning(
                'pytest-given loaded too late to prepare capture: a plugin '
                'registered from a conftest misses the hook that runs before '
                'the conftests import, so Story and GlossaryTerm declared '
                'at import time carry no source link. Load it the usual '
                'way — an installed entry point, or -p given — so it can '
                'prepare before the conftests run.'
            ),
            stacklevel=2,
        )
    init_session_stash(config)


def _prepare_capture(config: pytest.Config, *, clear_registry: bool) -> None:
    displaced = capture_snapshot()

    def restore_displaced_state() -> None:
        """Put back the process-global capture state this config displaced, so
        a nested in-process run (pytester, `pytest.main`) leaves the outer
        session's as it found it.

        A config cleanup rather than `pytest_unconfigure`: the cleanup stack
        drains whether or not the run ever configured, while
        `pytest_unconfigure` only fires for one that did. A nested run that
        dies during argument parsing would otherwise strand the outer
        session's capture state at the nested run's.
        """
        restore_capture_state(displaced)

    config.add_cleanup(restore_displaced_state)
    begin_capture_session(Path(config.rootpath), clear_registry=clear_registry)
    mark_capture_bootstrapped(config)


@dataclass(frozen=True, kw_only=True)
class _SessionReport:
    """A finished session's report: what the lint reads, and the serialized
    report the sinks are rendered from.

    `scenarios` keep their steps' sources, which the report leaves out and
    the AST lint rules anchor to. `report_dict` is None on a run with no sink
    configured, which skips serializing entirely.
    """

    scenarios: list[CapturedScenario]
    glossary: Glossary | None
    stories: list[Story]
    report_dict: JsonObject | None


def pytest_sessionfinish(session: pytest.Session) -> None:
    """Build the report and write the configured sinks.

    Building a report fails with a `PytestGivenError` and writing one with an
    `OSError`. An exception leaving this hook is neither a test failure nor an
    INTERNALERROR: pytest lets it out of `console_main` as a bare traceback,
    with no summary line and no exit code at all. So both run under one handler
    that reports through the terminal summary, discards the sinks this run
    would have written, and fails the run.

    `emit_sinks` already discards on its own failure; the handler here also
    covers a report that failed to *build*, where nothing reached the sinks and
    a previous run's report would otherwise survive. Discarding twice is
    harmless — the second pass finds the files already gone.

    The lint runs outside that handler: by then the sinks are written, and the
    lint neither writes them nor owns them, so a failure in it must not delete
    a report that is on disk and correct.

    A pytest-xdist worker only sends its capture; the main process, which runs
    no test, merges the workers' captures and goes on as a serial run does.
    """
    config = session.config
    if is_xdist_worker(config):
        ship_capture(config, partial(_local_capture, session))
        return
    mode = _mode_running_no_test(config) or interrupted_before_capture(session)
    # An empty report would discard the previous run's, so none is written.
    # `testscollected` rather than `session.items`, which under xdist is
    # always empty on the main process.
    withheld = mode or (
        None if session.testscollected else 'no test was selected to run'
    )
    if withheld is not None and given_config(config).sinks.writes_anything():
        session_outcome(config).report_note = withheld
    if mode is not None:
        # Its scenarios never finish, so there is nothing for the lint either.
        return
    try:
        capture = (
            merged_capture(config)
            if is_xdist_controller(config)
            else _local_capture(session)
        )
        built = _build_report(session, capture, write=withheld is None)
        report_dict = built.report_dict
        if report_dict is not None:
            rendered = emit_sinks(lambda: report_dict, given_config(config).sinks)
            if rendered.md_stdout is not None:
                session_outcome(config).md_stdout = rendered.md_stdout
    except (PytestGivenError, OSError) as error:
        session_outcome(config).report_error = sink_failure(
            error, given_config(config).sinks
        )
        _fail_run(session)
        return
    try:
        _run_lint(session, built)
    except (PytestGivenError, OSError) as error:
        session_outcome(config).lint_error = str(error)
        _fail_run(session)


def _mode_running_no_test(config: pytest.Config) -> str | None:
    """Why this run's mode runs no test, if it does. `--setup-plan` also sets
    `--setup-only`'s flag, so it is asked first; both belong to plugins
    `-p no:` can block, so each is read with a default."""
    if config.option.collectonly:
        return 'a --collect-only run runs no tests'
    if config.getoption('setupplan', False):
        return 'a --setup-plan run plans setup but runs no tests'
    if config.getoption('setuponly', False):
        return 'a --setup-only run stops before the tests'
    return None


def _fail_run(session: pytest.Session) -> None:
    """Fail a run pytest was otherwise about to call successful.

    Only escalates from OK: overwriting the status unconditionally would
    report an interrupted or nothing-collected run as a plain test failure.
    Reads `session.exitstatus` rather than the hook's `exitstatus` argument —
    pytest passes the same value, but a plugin ordered before us may already
    have escalated it, which leaves the argument stale and the attribute
    current.
    """
    if session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def _local_capture(session: pytest.Session) -> SessionCapture:
    """Group and resolve what this process recorded — everything that can fail
    before a report is built. Grouping and the glossary passes run on every
    run, since each refuses its own authoring forms."""
    config = session.config
    scenarios = group_parametrized(
        session_collector(config).scenarios, session_state(config).param_info
    )
    order = session_state(config).collection_order
    stories = registered_stories()
    return SessionCapture(
        scenarios=scenarios,
        collection_index={
            collected: order[collected]
            for scenario in scenarios
            if (collected := collected_as(scenario)) in order
        },
        stories=stories,
        glossary=session_glossary(stories, session_state(config).glossaries),
    )


def _build_report(
    session: pytest.Session, capture: SessionCapture, *, write: bool
) -> _SessionReport:
    """Order and serialize. Serializing is sink-only work, so a run writing no
    sink skips it and keeps just what the lint reads."""
    config = session.config
    given = given_config(config)
    scenarios = with_slugs(in_report_order(capture.scenarios, capture.collection_index))
    _warn_of_undeclared_stories(scenarios, capture.stories)
    report_dict = None
    if write and given.sinks.writes_anything():
        report = ReportData(
            metadata=Metadata(
                project=config.rootpath.name,
                timestamp=datetime.now(tz=UTC).isoformat(),
                tools=(
                    Tool(
                        role='language',
                        name='Python',
                        version=platform.python_version(),
                    ),
                    Tool(role='runner', name='pytest', version=pytest.__version__),
                    Tool(
                        role='recorder',
                        name='pytest-given',
                        version=version('pytest-given'),
                    ),
                ),
                commit_sha=detect_commit_sha(),
                title=given.title,
                report_url=given.report_url,
            ),
            scenarios=list[Scenario[CapturedStep]](scenarios),
            stories=capture.stories,
            glossary=capture.glossary,
        )
        report_dict = report_to_dict(report)
    return _SessionReport(
        scenarios=scenarios,
        glossary=capture.glossary,
        stories=capture.stories,
        report_dict=report_dict,
    )


def _warn_of_undeclared_stories(
    scenarios: list[CapturedScenario], stories: list[Story]
) -> None:
    """The report's stories are those whose `story()` call ran this session;
    one that ran before it started — in a module still imported from an
    earlier `pytest.main()` in the same process — is not among them, and
    neither is the coverage the scenarios naming it earn."""
    declared = {story.id for story in stories}
    named = (
        story_id
        for scenario in scenarios
        for story_id in (
            *scenario.story_ids,
            *(pin.story_id for pin in scenario.pins or ()),
            *(
                pin.story_id
                for step in iter_steps(scenario.steps)
                for pin in step.pins or ()
            ),
        )
    )
    undeclared = dict.fromkeys(
        story_id for story_id in named if story_id not in declared
    )
    if undeclared:
        warnings.warn(
            PytestGivenWarning(
                f'scenarios name stories this run never declared: '
                f'{", ".join(map(repr, undeclared))}. The report leaves them and '
                f'their coverage out: their story() calls ran before the session '
                f'started, as a module still imported from an earlier '
                f'pytest.main() in this process does not run them again. Run '
                f'pytest in a fresh process.'
            ),
            stacklevel=1,
        )


def _run_lint(session: pytest.Session, built: _SessionReport) -> None:
    config = session.config
    given = given_config(config)
    if not given.lint_enabled:
        return
    findings = run_lint(
        built.scenarios,
        built.glossary,
        built.stories,
        Path(config.rootpath),
        given.lint,
    )
    session_outcome(config).findings = findings
    if error_count(findings):
        _fail_run(session)


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    outcome = session_outcome(terminalreporter.config)
    # Grouping refuses on every run, sinks or not, so a run that was never
    # going to write must not be told its report was skipped.
    report_title = (
        'pytest-given: report not written'
        if given_config(terminalreporter.config).sinks.writes_anything()
        else 'pytest-given: scenario refused'
    )
    _write_error(terminalreporter, report_title, outcome.report_error)
    _write_error(
        terminalreporter, 'pytest-given: narration lint failed', outcome.lint_error
    )
    _write_note(terminalreporter, outcome.report_note)
    _write_lint_findings(terminalreporter, outcome.findings)
    _write_md(terminalreporter, outcome.md_stdout)


def _write_note(terminalreporter: pytest.TerminalReporter, note: str | None) -> None:
    if note is None:
        return
    terminalreporter.write_sep('=', 'pytest-given: report not written', green=True)
    terminalreporter.line(f'{note} — the previous report, if any, is untouched.')


def _write_error(
    terminalreporter: pytest.TerminalReporter, title: str, message: str | None
) -> None:
    if message is None:
        return
    terminalreporter.write_sep('=', title, red=True)
    terminalreporter.line(message)
    _count_as_error(terminalreporter, title)


def _write_lint_findings(
    terminalreporter: pytest.TerminalReporter, findings: list[LintFinding] | None
) -> None:
    if findings is None:
        return
    errors = error_count(findings)
    title = summary_title(findings)
    if errors:
        _count_as_error(terminalreporter, title)
    terminalreporter.write_sep(
        '=',
        title,
        red=errors > 0,
        yellow=errors == 0 and bool(findings),
        green=not findings,
    )
    for row in summary_rows(findings):
        terminalreporter.line(row)


def _write_md(terminalreporter: pytest.TerminalReporter, md: str | None) -> None:
    if md is None:
        return
    # By the summary, capture has handed back the stream the writer writes to.
    write_console_as_utf8()
    terminalreporter.write_line('<!-- pytest-given:md:start -->')
    for line in md.splitlines():
        terminalreporter.write_line(line)
    terminalreporter.write_line('<!-- pytest-given:md:end -->')


def _count_as_error(terminalreporter: pytest.TerminalReporter, summary: str) -> None:
    """Register a pytest-given failure with the reporter, so the summary line
    counts it and turns red.

    By the time session finish sets the exit code, the terminal reporter has
    already bound the `exitstatus` it was called with — the summary line is
    built from `stats` alone. Without this, a run that writes no report (or
    fails its lint) prints `N passed` in green and exits non-zero.

    A real `CollectReport` rather than a stand-in: `short_test_summary` renders
    whatever lands in `stats` under `-ra`, and a `str` longrepr is the shape it
    reads a message off.
    """
    terminalreporter.stats.setdefault('error', []).append(
        pytest.CollectReport(
            nodeid='pytest-given', outcome='failed', longrepr=summary, result=[]
        )
    )
