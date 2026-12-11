"""The delta sinks (`report/delta/sinks.py`) and the delta page's context."""

import dataclasses
import json
from pathlib import Path

import pytest

from pytest_given.delta import DeltaData, delta_from_dict, delta_to_dict
from pytest_given.model import (
    Glossary,
    PytestGivenError,
    ReportData,
    SourceLocation,
    Tool,
    scenario_identity,
)
from pytest_given.report.delta import sinks as delta_sinks
from pytest_given.report.delta.html_renderer import (
    ListedScenario,
    RangeSide,
    delta_render_context,
    range_side,
    render_delta_html,
)
from pytest_given.report.delta.sinks import DeltaSinkConfig, emit_delta_sinks
from pytest_given.report.run_facts import RunFact, time_fact
from tests.unit.delta.builders import (
    built_delta,
    lit,
    meta,
    narr,
    ph,
    ref,
    report,
    scn,
    table,
    term,
)
from tests.unit.report.app_data import embedded_app_data


def _listed(delta: DeltaData) -> list[ListedScenario]:
    listed = delta_render_context(delta)['listed']
    assert isinstance(listed, list)
    return listed


def test_identical_reports_list_no_scenario() -> None:
    same = report(scn('t.py::test_pay', 'Pay by card'))
    assert _listed(built_delta(same, same)) == []


def test_a_listed_scenario_is_shown_from_its_after_side_or_its_before_side_if_removed():
    before = report(scn('t.py::test_pay', 'Pay'), scn('t.py::test_gone', 'Gone'))
    after = report(scn('t.py::test_pay', 'Pay now'), scn('t.py::test_new', 'New'))
    listed = _listed(built_delta(before, after))
    assert sorted((item.change, item.side, item.shown.id) for item in listed) == [
        ('added', 'after', 't.py::test_new'),
        ('changed', 'after', 't.py::test_pay'),
        ('removed', 'before', 't.py::test_gone'),
    ]


@pytest.mark.parametrize(
    ('label', 'sha', 'name'),
    [
        ('v0.6.0', 'e4f5a6b7c8d9', 'v0.6.0'),
        (None, 'e4f5a6b7c8d9', 'e4f5a6b'),
        (None, None, '2026-01-01 00:00'),
    ],
)
def test_a_range_side_is_named_by_its_label_else_its_short_sha_else_its_run_time(
    label: str | None, sha: str | None, name: str
) -> None:
    delta = built_delta(report(sha=sha), report(sha=sha), before_label=label)
    assert range_side(delta, 'before').name == name


@pytest.mark.parametrize(
    ('timestamp', 'name'), [('yesterday', 'yesterday'), ('', 'before')]
)
def test_a_range_side_names_a_run_time_python_cannot_read_as_written_else_its_side(
    timestamp: str, name: str
) -> None:
    before = report(sha=None)
    before = dataclasses.replace(
        before, metadata=dataclasses.replace(before.metadata, timestamp=timestamp)
    )
    assert range_side(built_delta(before, report()), 'before').name == name


def test_a_range_side_s_tooltip_holds_its_run_in_full() -> None:
    before = report(scn('t.py::test_pay', 'Pay'), scn('t.py::test_gone', 'Gone'))
    after = ReportData(
        metadata=meta('e4f5a6b7c8d9', title='Shop'),
        scenarios=[scn('t.py::test_pay', 'Pay')],
    )
    delta = built_delta(before, after, after_label='v2')
    assert range_side(delta, 'after') == RangeSide(
        side='after',
        name='v2',
        sheet=(
            (
                RunFact('Report', 'Shop, 1 scenario'),
                RunFact('Project', 'project'),
                RunFact('Commit', 'e4f5a6b7c8d9', code=True),
                RunFact(
                    'Ran', '2026-01-01 00:00 UTC', datetime='2026-01-01T00:00:00+00:00'
                ),
            ),
            (
                RunFact('Language', 'Python 3.14.0'),
                RunFact('Runner', 'pytest 9.0.0'),
                RunFact('Recorder', 'pytest-given 0.1.0'),
            ),
        ),
    )
    [before_run, _] = range_side(delta, 'before').sheet
    assert before_run[0] == RunFact('Report', 'project, 2 scenarios')


def test_a_range_side_s_tooltip_names_its_report_file_last_in_its_run() -> None:
    delta = built_delta(report(), report())
    side = dataclasses.replace(delta.metadata.after, report_file='after.json')
    delta = dataclasses.replace(
        delta, metadata=dataclasses.replace(delta.metadata, after=side)
    )
    [run, _] = range_side(delta, 'after').sheet
    assert run[-1] == RunFact('File', 'after.json')


def test_the_header_shows_the_range_the_delta_s_version_and_the_after_title() -> None:
    before = report(sha='a1b2c3d4')
    after = ReportData(metadata=meta('e4f5a6b7', title='Shop'), scenarios=[])
    context = delta_render_context(built_delta(before, after, after_label='v2'))
    assert isinstance(context['range'], tuple)
    assert [side.name for side in context['range']] == ['a1b2c3d', 'v2']
    assert context['tools'] == (
        Tool(role='builder', name='pytest-given', version='0.1.0'),
    )
    # The delta's own run, on hover over its version.
    assert context['built'] == (
        time_fact('Built', '2026-01-02T00:00:00+00:00'),
        RunFact('Builder', 'pytest-given 0.1.0'),
    )
    assert context['title'] == 'Shop'


def test_without_a_title_the_header_shows_the_after_project() -> None:
    context = delta_render_context(built_delta(report(), report()))
    assert context['title'] == 'project'


def test_hostile_titles_and_case_ids_survive_the_json_and_are_escaped_in_the_html(
    tmp_path: Path,
) -> None:
    hostile_id = 't.py::test_x[a]::-é]'
    delta = built_delta(report(), report(scn(hostile_id, '<b>"x"</b>')))
    json_path, html_path = tmp_path / 'delta.json', tmp_path / 'delta.html'
    emit_delta_sinks(
        lambda: (delta_to_dict(delta), None),
        DeltaSinkConfig(json_path=json_path, html_path=html_path),
    )
    reread = delta_from_dict(json.loads(json_path.read_text(encoding='utf-8')))
    [listed] = reread.scenarios
    assert listed.after is not None
    assert scenario_identity(listed.after) == hostile_id
    assert listed.after.narration == delta.scenarios[0].after.narration
    html = html_path.read_text(encoding='utf-8')
    # The search text in the page's data blob is script data, not markup.
    markup = html[: html.index('window.__REPORT_DATA__')]
    assert '<b>' not in markup
    assert '&lt;b&gt;' in markup
    assert embedded_app_data(html)['scenarios'][0]['search_text'] == (
        '<b>"x"</b> [a]::-é]'
    )


def test_a_title_renders_its_term_refs_and_placeholders_against_its_own_side() -> None:
    """A removed scenario's term refs resolve in the before glossary, which
    the after one no longer holds."""
    before = report(
        scn('t.py::test_book', narr(lit('Book a '), ref('room', 'room'))),
        glossary=Glossary(terms=[term('room', 'Room')]),
    )
    after = report(
        scn(
            't.py::test_pay[1]',
            narr(lit('Pay '), ph('amount')),
            parameters=table([('amount', 'param')], ('t.py::test_pay[1]', [1])),
        )
    )
    html = render_delta_html(built_delta(before, after), source_link_template=None)
    assert 'data-term-id="room"' in html
    assert 'data-param="amount"' in html


def test_a_source_link_points_at_the_shown_side_s_commit() -> None:
    gone = dataclasses.replace(
        scn('t.py::test_gone', 'Gone'), source=SourceLocation(relpath='t.py', line=3)
    )
    new = dataclasses.replace(
        scn('t.py::test_new', 'New'), source=SourceLocation(relpath='t.py', line=7)
    )
    html = render_delta_html(
        built_delta(report(gone, sha='b' * 40), report(new, sha='a' * 40)),
        source_link_template='https://x/{sha}/{relpath}#{line}',
    )
    assert f'https://x/{"b" * 40}/t.py#3' in html
    assert f'https://x/{"a" * 40}/t.py#7' in html


def test_both_sinks_are_written(tmp_path: Path) -> None:
    json_path, html_path = tmp_path / 'out/delta.json', tmp_path / 'out/delta.html'
    written = emit_delta_sinks(
        lambda: (delta_to_dict(built_delta(report(), report())), None),
        DeltaSinkConfig(json_path=json_path, html_path=html_path),
    )
    assert [rendered.path for rendered in written.files] == [json_path, html_path]
    assert json_path.is_file()
    assert html_path.is_file()


@pytest.mark.parametrize(
    ('field', 'path'),
    [('json_path', Path('delta.html')), ('html_path', Path('test_x.py'))],
)
def test_a_delta_sink_path_that_cannot_be_its_file_is_refused(
    field: str, path: Path
) -> None:
    with pytest.raises(PytestGivenError, match='must end in'):
        DeltaSinkConfig(**{field: path})


def test_a_failed_render_writes_neither_sink_and_discards_the_stale_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    json_path, html_path = tmp_path / 'delta.json', tmp_path / 'delta.html'
    json_path.write_text('stale', encoding='utf-8')
    html_path.write_text('stale', encoding='utf-8')

    def refuse(*_args: object, **_kwargs: object) -> str:
        raise PytestGivenError('cannot render')

    monkeypatch.setattr(delta_sinks, 'render_delta_html', refuse)
    with pytest.raises(PytestGivenError, match='cannot render') as raised:
        emit_delta_sinks(
            lambda: (delta_to_dict(built_delta(report(), report())), None),
            DeltaSinkConfig(json_path=json_path, html_path=html_path),
        )
    assert f'Removed the previous {json_path}' in str(raised.value)
    assert list(tmp_path.iterdir()) == []


def test_an_unexpected_render_failure_still_discards_the_stale_delta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stale = tmp_path / 'delta.html'
    stale.write_text('stale', encoding='utf-8')

    def crash(*_args: object, **_kwargs: object) -> str:
        raise RuntimeError('boom')

    monkeypatch.setattr(delta_sinks, 'render_delta_html', crash)
    with pytest.raises(RuntimeError, match='boom'):
        emit_delta_sinks(
            lambda: (delta_to_dict(built_delta(report(), report())), None),
            DeltaSinkConfig(html_path=stale),
        )
    assert not stale.exists()
