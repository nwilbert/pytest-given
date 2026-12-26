"""The pytest-xdist half of a session: what a worker sends, and what the main
process gathers from it.

pytest-given never imports xdist. Its xdist hooks are optional, so the plugin
registers whether xdist is installed or not.
"""

# Only a pytest-xdist run reads or writes a capture, and only that needs Pydantic.
__lazy_modules__ = ['pytest_given.plugin.capture_document']

import json
from collections.abc import Callable
from typing import Protocol

import pytest

from ..model import PytestGivenError
from .capture_document import session_capture_from_dict, session_capture_to_dict
from .runtest import raise_test_refusals
from .session_capture import SessionCapture, merge_captures
from .staging import STAGING_DIR_KEY
from .state import WorkerOutput, given_config, session_collector, session_state

_OUTPUT_KEY = 'pytest_given'


class _WorkerNode(Protocol):
    """The parts of xdist's `WorkerController` the hook reads. `workeroutput`
    is missing on a worker that died before finishing, so it is read with
    `getattr`."""

    config: pytest.Config
    workerinput: dict[str, object]


def is_xdist_worker(config: pytest.Config) -> bool:
    return hasattr(config, 'workerinput')


def is_xdist_controller(config: pytest.Config) -> bool:
    return config.pluginmanager.has_plugin('dsession')


def ship_capture(config: pytest.Config, capture: Callable[[], SessionCapture]) -> None:
    """Leave the capture, the message the capture was refused with, or the
    tests' refusals, in `workeroutput`, which xdist sends the main process
    after session finish.

    A run with no sink or lint needs no capture, and leaves `--dist` alone, so
    a worker may hold only some of a scenario's cases: it sends only its tests'
    refusals, without grouping.
    """
    if test_refusals := session_state(config).refusals:
        output = WorkerOutput(
            capture=None, refusal=None, test_refusals=list(test_refusals)
        )
    elif not given_config(config).writes_or_lints:
        return
    else:
        try:
            output = WorkerOutput(
                capture=json.dumps(session_capture_to_dict(capture())),
                refusal=None,
                test_refusals=[],
            )
        except PytestGivenError as error:
            output = WorkerOutput(capture=None, refusal=str(error), test_refusals=[])
    workeroutput = getattr(config, 'workeroutput', None)
    assert isinstance(workeroutput, dict)
    workeroutput[_OUTPUT_KEY] = output


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: _WorkerNode) -> None:
    """xdist sets its workers up in a `trylast` sessionstart, after ours has
    made the staging folder."""
    staging_dir = session_collector(node.config).staging.directory
    if staging_dir is not None:
        node.workerinput[STAGING_DIR_KEY] = str(staging_dir)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodeready(node: _WorkerNode) -> None:
    config = node.config
    if given_config(config).writes_or_lints:
        session_state(config).workers[_worker_id(node)] = None


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: _WorkerNode, error: object | None) -> None:
    """A worker that finished goes down with its output. One that crashed goes
    down with an `error` and keeps the None it came up with: xdist may restart
    it under a new id, but what it had run is gone. A worker hit by Ctrl-C goes
    down twice, with its output and then with an error, and keeps the output.
    On a run with no sink or lint, a worker sends output only to refuse."""
    output = getattr(node, 'workeroutput', {}).get(_OUTPUT_KEY)
    if error is None and output is not None:
        session_state(node.config).workers[_worker_id(node)] = output


def interrupted_before_capture(session: pytest.Session) -> str | None:
    """Why the main process holds no full capture, when the run was interrupted
    before it had them all: on Ctrl-C it stops reading the workers' events, so a
    worker still up never sends its capture."""
    config = session.config
    if (
        is_xdist_controller(config)
        and None in session_state(config).workers.values()
        and session.exitstatus == pytest.ExitCode.INTERRUPTED
    ):
        return (
            'the run was interrupted before every pytest-xdist worker sent its '
            'scenarios'
        )
    return None


def merged_capture(config: pytest.Config) -> SessionCapture:
    workers = session_state(config).workers
    outputs = [output for output in workers.values() if output is not None]
    raise_test_refusals(
        [refused for output in outputs for refused in output['test_refusals']]
    )
    if refusals := [output['refusal'] for output in outputs if output['refusal']]:
        raise PytestGivenError('\n'.join(refusals))
    if lost := [worker for worker, output in workers.items() if output is None]:
        noun, its = ('worker', 'its') if len(lost) == 1 else ('workers', 'their')
        raise PytestGivenError(
            f'pytest-xdist {noun} {", ".join(lost)} went down before sending '
            f'{its} scenarios, so the report would miss them.'
        )
    captures = []
    for output in workers.values():
        assert output is not None
        assert output['capture'] is not None
        captures.append(session_capture_from_dict(json.loads(output['capture'])))
    return merge_captures(captures)


def _worker_id(node: _WorkerNode) -> str:
    return str(node.workerinput['workerid'])
