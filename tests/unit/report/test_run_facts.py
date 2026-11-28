"""The run sheet a report's header and a delta's sides show on hover."""

import dataclasses

from pytest_given.model import Tool
from pytest_given.report.run_facts import RunFact, run_sheet, time_fact, tool_facts
from tests.unit.delta.builders import meta

_RAN = RunFact('Ran', '2026-01-01 00:00 UTC', datetime='2026-01-01T00:00:00+00:00')


def test_a_run_sheet_holds_the_run_the_tools_by_role_and_where_it_is_published() -> (
    None
):
    metadata = dataclasses.replace(
        meta('e4f5a6b7c8d9', title='Shop'), report_url='https://example.org/r.html'
    )
    assert run_sheet(metadata) == (
        (
            RunFact('Project', 'project'),
            RunFact('Commit', 'e4f5a6b7c8d9', code=True),
            _RAN,
        ),
        (
            RunFact('Language', 'Python 3.14.0'),
            RunFact('Runner', 'pytest 9.0.0'),
            RunFact('Recorder', 'pytest-given 0.1.0'),
        ),
        (RunFact('Published', 'https://example.org/r.html'),),
    )


def test_a_run_sheet_leaves_out_what_the_run_does_not_know() -> None:
    # Without a title, the header already shows the project.
    assert run_sheet(meta()) == (
        (_RAN,),
        (
            RunFact('Language', 'Python 3.14.0'),
            RunFact('Runner', 'pytest 9.0.0'),
            RunFact('Recorder', 'pytest-given 0.1.0'),
        ),
    )


def test_tools_are_listed_by_role_with_every_language_on_one_line() -> None:
    tools = (
        Tool(role='language', name='TypeScript', version='5.6'),
        Tool(role='language', name='JavaScript', version=None),
        Tool(role='runtime', name='Node.js', version='22.1.0'),
        Tool(role='runner', name='vitest', version='3.0.0'),
        Tool(role='recorder', name='vitest-given', version='0.1.0'),
        Tool(role='builder', name='pytest-given', version='0.7.0'),
    )
    assert tool_facts(tools) == (
        RunFact('Languages', 'TypeScript 5.6, JavaScript'),
        RunFact('Runtime', 'Node.js 22.1.0'),
        RunFact('Runner', 'vitest 3.0.0'),
        RunFact('Recorder', 'vitest-given 0.1.0'),
        RunFact('Builder', 'pytest-given 0.7.0'),
    )


def test_a_time_keeps_its_recorded_offset_and_its_instant_for_the_viewer_s_zone() -> (
    None
):
    assert time_fact('Built', '2026-03-04T05:06:07+01:00') == RunFact(
        'Built', '2026-03-04 05:06 UTC+01:00', datetime='2026-03-04T05:06:07+01:00'
    )


def test_a_time_python_cannot_read_shows_as_written() -> None:
    assert time_fact('Ran', 'yesterday') == RunFact(
        'Ran', 'yesterday', datetime='yesterday'
    )
