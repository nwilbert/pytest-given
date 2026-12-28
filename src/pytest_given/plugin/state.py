"""What a session keeps in `config.stash`, and the accessors that read it.

The stash rather than module globals, so a nested in-process run (pytester,
`pytest.main`) gets its own set instead of clobbering the outer session's.
"""

from dataclasses import dataclass, field
from typing import TypedDict

import pytest

from ..capture import (
    Collector,
    FixtureRecording,
    ImageStaging,
    ScenarioDecorator,
)
from ..capture import (
    scenario_marker as capture_scenario_marker,
)
from ..grouping import ParamInfo, ParamSnapshots
from ..lint import LintConfig, LintFinding
from ..model import Glossary, NodeId, ReportUrl, SourceLocation
from ..report import SinkConfig
from .staging import make_staging_dir


@dataclass(frozen=True, kw_only=True)
class GivenConfig:
    lint: LintConfig
    lint_enabled: bool
    sinks: SinkConfig
    title: str | None
    report_url: ReportUrl | None
    all_frames: bool

    @property
    def writes_or_lints(self) -> bool:
        return self.sinks.writes_anything() or self.lint_enabled


@dataclass(kw_only=True)
class SessionOutcome:
    """What session finish leaves for the terminal summary to print."""

    report_error: str | None = None
    lint_error: str | None = None
    md_stdout: str | None = None
    # Why a run that configured sinks wrote none (`--collect-only` and kin).
    report_note: str | None = None
    # None when the lint did not run, so a clean run can still say it ran.
    findings: list[LintFinding] | None = None


class WorkerOutput(TypedDict):
    """What a pytest-xdist worker leaves in its `workeroutput`: its session
    capture as JSON text, the message its grouping refused with, or its
    `SessionState.refusals`, which the main process lists with every other
    worker's. Text, since execnet refuses a `str` or `int` subclass, such as an
    enum parameter, that a dict would carry through."""

    capture: str | None
    refusal: str | None
    test_refusals: list[str]


@dataclass(kw_only=True)
class SessionState:
    """The per-item bookkeeping the hooks pass between each other.

    `published_for` is the item whose setup published the collector to the
    ContextVar, so teardown clears only what it published. `fixture_recordings`
    holds the latest recording per fixturedef — pytest caches one instance per
    def, so that is the one its cached value came from — and is
    insertion-ordered by setup time, which is what lets the graft take them in
    dependency order: `item.fixturenames` can list a dependent before its
    dependency. `collection_order` is each item's position as collected, before
    a reordering plugin rearranges `session.items`. `glossaries` are the ones
    registered by the end of collection: one a test constructs while it runs is
    not the suite's.
    """

    param_info: ParamInfo = field(default_factory=dict)
    param_snapshots: ParamSnapshots = field(default_factory=ParamSnapshots)
    published_for: NodeId | None = None
    fixture_recordings: dict[pytest.FixtureDef[object], FixtureRecording] = field(
        default_factory=dict
    )
    collection_order: dict[NodeId, int] = field(default_factory=dict)
    glossaries: dict[Glossary, SourceLocation | None] = field(default_factory=dict)
    # Each test phase that raised a PytestGivenError, as `<node ID>: <message>`,
    # kept whatever pytest made of the phase: an xfail or a rerun that passes
    # hides it from pytest's count.
    refusals: list[str] = field(default_factory=list)
    # The main process of a pytest-xdist run: each worker that came up, by id,
    # with its output, or None until it sends one.
    workers: dict[str, WorkerOutput | None] = field(default_factory=dict)


# Private, so "one writer each" is a property of this module rather than a
# convention its readers are asked to keep: the two seeders below are the only
# way anything gets into the stash.
_collector_key: pytest.StashKey[Collector] = pytest.StashKey()
_given_config_key: pytest.StashKey[GivenConfig] = pytest.StashKey()
_session_outcome_key: pytest.StashKey[SessionOutcome] = pytest.StashKey()
_session_state_key: pytest.StashKey[SessionState] = pytest.StashKey()
_capture_bootstrapped_key: pytest.StashKey[bool] = pytest.StashKey()


def mark_capture_bootstrapped(config: pytest.Config) -> None:
    config.stash[_capture_bootstrapped_key] = True


def capture_bootstrapped(config: pytest.Config) -> bool:
    return config.stash.get(_capture_bootstrapped_key, False)


def store_given_config(config: pytest.Config, given: GivenConfig) -> None:
    config.stash[_given_config_key] = given


def init_session_stash(config: pytest.Config) -> None:
    """Seed the three values a session owns, after `store_given_config`: the
    collector is built from `GivenConfig`."""
    given = given_config(config)
    staging_dir = make_staging_dir(config, writes_files=bool(given.sinks.file_paths()))
    config.stash[_collector_key] = Collector(
        capture_step_source=given.lint_enabled, staging=ImageStaging(staging_dir)
    )
    config.stash[_session_state_key] = SessionState()
    config.stash[_session_outcome_key] = SessionOutcome()


def scenario_marker(item: pytest.Item) -> ScenarioDecorator | None:
    """The `@scenario` marker on an item's test function, or None — also for
    items without a `.function` (e.g. DoctestItem), which cannot carry one."""
    return capture_scenario_marker(getattr(item, 'function', None))


def session_collector(config: pytest.Config) -> Collector:
    return config.stash[_collector_key]


def given_config(config: pytest.Config) -> GivenConfig:
    return config.stash[_given_config_key]


def session_outcome(config: pytest.Config) -> SessionOutcome:
    return config.stash[_session_outcome_key]


def session_state(config: pytest.Config) -> SessionState:
    return config.stash[_session_state_key]
