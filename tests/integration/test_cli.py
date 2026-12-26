import io
import json
import sys
from pathlib import Path

import pytest

from pytest_given import PytestGivenError, given, scenario, then, when
from pytest_given.cli import main
from pytest_given.model import REPORT_SCHEMA_VERSION, report_to_dict
from pytest_given.report import sinks
from tests.image_files import (
    PNG,
    image_hash,
    image_name,
    image_sources,
    stored_files,
    written_image,
)
from tests.symlinks import symlink_or_skip
from tests.ubiquitous_language import pg
from tests.unit.model.builders import report_attaching
from tests.unit.report.app_data import embedded_app_data
from tests.unit.report.term_refs import term_refs


def test_cli_generates_html(tmp_path: Path) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()))
    html_path = tmp_path / 'out.html'
    rc = main(['report', str(json_path), '-o', str(html_path)])
    assert rc == 0
    assert html_path.exists()
    assert 'cli-test' in html_path.read_text(encoding='utf-8')


def test_cli_rerender_keeps_the_report_url(tmp_path: Path) -> None:
    report = _minimal_report()
    report['metadata']['report_url'] = 'https://example.org/report.html'
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(report))
    html_path = tmp_path / 'out.html'
    assert main(['report', str(json_path), '-o', str(html_path)]) == 0
    app_data = embedded_app_data(html_path.read_text(encoding='utf-8'))
    template = app_data['citations']['templates']['citation']
    assert 'https://example.org/report.html' in ''.join(template)


@scenario(
    t'`pytest-given report --report-url` re-renders a saved {pg["Report"].l} '
    t'for another URL',
    tags=['spec/citations'],
)
def test_cli_report_url_replaces_the_saved_one(tmp_path: Path) -> None:
    with given(t'a saved {pg["Report"].l} served from `/dev/`'):
        report = _minimal_report()
        report['metadata']['report_url'] = 'https://example.org/dev/report.html'
        json_path = tmp_path / 'data.json'
        json_path.write_text(json.dumps(report))
    with when('it is re-rendered with `--report-url` set to `/1.0/`'):
        html_path = tmp_path / 'out.html'
        url = 'https://example.org/1.0/report.html'
        rc = main(['report', str(json_path), '-o', str(html_path), '--report-url', url])
    with then('the command succeeds'):
        assert rc == 0
    with then(t"the copy buttons' {pg['Citation'].l.s} link the `/1.0/` URL"):
        citations = embedded_app_data(html_path.read_text(encoding='utf-8'))[
            'citations'
        ]
        copied = [''.join(form) for form in citations['templates'].values()]
        assert len(copied) == 3
        assert all(url in form and '/dev/' not in form for form in copied)


def test_cli_refuses_a_report_url_no_citation_can_link(tmp_path: Path, capsys) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()))
    assert main(['report', str(json_path), '--report-url', 'docs/report.html']) == 2
    assert '--report-url must be an absolute http(s) URL' in capsys.readouterr().err


def test_cli_without_a_json_file_reads_the_default_json_report(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    sinks.DEFAULT_JSON_PATH.parent.mkdir(parents=True)
    sinks.DEFAULT_JSON_PATH.write_text(json.dumps(_minimal_report()))
    assert main(['report']) == 0
    assert 'cli-test' in sinks.DEFAULT_HTML_PATH.read_text(encoding='utf-8')


@scenario(
    'A subcommand that cannot do its job exits 2, never 1',
    tags=['diagnostics'],
)
@pytest.mark.parametrize(
    'command_line',
    [
        'report missing.json',
        'delta missing.json after.json',
        'citations check doc.md --report missing.json',
        'skills install --dest taken.txt',
    ],
)
def test_a_subcommand_that_cannot_do_its_job_exits_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    command_line: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    with given('a directory whose only files are `doc.md` and `taken.txt`'):
        Path('doc.md').write_text('# Doc\n', encoding='utf-8')
        Path('taken.txt').write_text('a file\n', encoding='utf-8')
    with when(t'pytest-given runs {command_line}'):
        rc = main(command_line.split())
    with then('it exits 2'):
        assert rc == 2
    with then('it prints an error to stderr'):
        assert capsys.readouterr().err.startswith('Error: ')


def test_cli_no_command(capsys) -> None:
    """argparse owns the usage error, so a bare invocation exits 2 like any
    other CLI rather than printing help and calling it a failure."""
    with pytest.raises(SystemExit) as excinfo:
        main([])
    assert excinfo.value.code == 2
    assert 'report' in capsys.readouterr().err


def _scenario_with_source(
    relpath: str = 'tests/x.py', line: int = 2, node_id: str = 'i'
) -> dict:
    return {
        'id': node_id,
        'narration': {'text': 'S', 'parts': []},
        'suite': ['m'],
        'slug': node_id,
        'tags': [],
        'status': 'passed',
        'duration_ms': 0,
        'steps': [],
        'parameters': None,
        'error': None,
        'source': {'relpath': relpath, 'line': line},
    }


def test_cli_source_link_preset(tmp_path: Path) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(
        json.dumps(
            {
                'metadata': _metadata('p'),
                'scenarios': [_scenario_with_source()],
            }
        )
    )
    html_path = tmp_path / 'out.html'
    rc = main(
        [
            'report',
            str(json_path),
            '-o',
            str(html_path),
            '--source-link',
            'zed',
        ]
    )
    assert rc == 0
    content = html_path.read_text(encoding='utf-8')
    assert '<a href="zed://file/' in content


def test_cli_source_link_none_renders_plain_span(tmp_path: Path) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(
        json.dumps(
            {
                'metadata': _metadata('p'),
                'scenarios': [_scenario_with_source()],
            }
        )
    )
    html_path = tmp_path / 'out.html'
    rc = main(['report', str(json_path), '-o', str(html_path)])
    assert rc == 0
    content = html_path.read_text(encoding='utf-8')
    assert 'tests/x.py:2' in content
    assert '<a href="zed' not in content


def test_cli_format_md_to_stdout(tmp_path, capsys) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(
        json.dumps(
            {
                'metadata': _metadata('cli'),
                'scenarios': [
                    {
                        'id': 'tests/t.py::test_a',
                        'narration': {'text': 'Alpha', 'parts': []},
                        'suite': ['tests/t.py'],
                        'slug': 'tests/t.py::test_a',
                        'tags': [],
                        'status': 'passed',
                        'steps': [
                            {'phase': 'when', 'narration': {'text': 'act', 'parts': []}}
                        ],
                    }
                ],
            }
        )
    )
    rc = main(['report', str(json_path), '--format', 'md'])
    assert rc == 0
    assert '## ✓ Alpha' in capsys.readouterr().out


def test_cli_md_to_stdout_is_utf8_on_a_codepage_console(tmp_path, monkeypatch) -> None:
    """Python 3.14 writes a pipe in the locale's code page: cp1252 on Windows,
    which has no glyph for a status mark."""
    json_path = tmp_path / 'data.json'
    json_path.write_text(
        json.dumps(
            {
                'metadata': _metadata('cli'),
                'scenarios': [
                    {
                        'id': 'tests/t.py::test_a',
                        'narration': {'text': 'Alpha', 'parts': []},
                        'suite': ['tests/t.py'],
                        'slug': 'tests/t.py::test_a',
                        'tags': [],
                        'status': 'passed',
                        'steps': [],
                    }
                ],
            }
        )
    )
    buffer = io.BytesIO()
    stdout = io.TextIOWrapper(buffer, encoding='cp1252')
    monkeypatch.setattr(sys, 'stdout', stdout)
    rc = main(['report', str(json_path), '--format', 'md'])
    stdout.flush()
    assert rc == 0
    assert '## ✓ Alpha' in buffer.getvalue().decode('utf-8')


@pytest.mark.parametrize('name', ['r.md', 'r.markdown', 'R.MD'])
def test_cli_md_inferred_from_output_extension(tmp_path, name) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(
        json.dumps(
            {
                'metadata': _metadata('cli'),
                'scenarios': [],
            }
        )
    )
    out = tmp_path / name
    rc = main(['report', str(json_path), '-o', str(out)])
    assert rc == 0
    assert out.read_text(encoding='utf-8').startswith('# cli')


def test_cli_md_creates_missing_parent_dirs(tmp_path) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(
        json.dumps(
            {
                'metadata': _metadata('cli'),
                'scenarios': [],
            }
        )
    )
    out = tmp_path / 'nested' / 'dir' / 'r.md'
    rc = main(['report', str(json_path), '--format', 'md', '-o', str(out)])
    assert rc == 0
    assert out.read_text(encoding='utf-8').startswith('# cli')


def test_cli_renders_the_definition_refs_a_saved_report_stores(tmp_path: Path) -> None:
    """It reads the stored parts: `suite` names no term, so resolving the
    text again would link nothing."""
    report = _minimal_report()
    term = {'kind': 'object', 'definition': None}
    report['glossary'] = {
        'terms': [
            {
                **term,
                'id': 'guest',
                'canonical': 'Guest',
                'definition': {
                    'text': 'Books a **suite**.',
                    'parts': [
                        {'value': 'Books a '},
                        {'term_id': 'room', 'display': 'suite'},
                        {'value': '.'},
                    ],
                },
            },
            {**term, 'id': 'room', 'canonical': 'Room'},
        ]
    }
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(report))
    html_path = tmp_path / 'out.html'
    assert main(['report', str(json_path), '-o', str(html_path)]) == 0
    assert ('room', 'suite') in term_refs(html_path.read_text(encoding='utf-8'))


def _minimal_report() -> dict:
    return {'metadata': _metadata('cli-test'), 'scenarios': []}


def _metadata(project: str) -> dict:
    return {
        'project': project,
        'timestamp': '2026-04-09',
        'tools': [
            {'role': 'language', 'name': 'Python', 'version': '3.14.0'},
            {'role': 'runner', 'name': 'pytest', 'version': '9'},
            {'role': 'recorder', 'name': 'pytest-given', 'version': '0.1'},
        ],
        'schema_version': REPORT_SCHEMA_VERSION,
    }


@scenario(
    t'`pytest-given report` refuses a {pg["Report"].l} of another schema version',
    tags=['spec/report-schema-validation'],
)
def test_cli_refuses_a_report_of_another_schema_version(tmp_path: Path, capsys) -> None:
    with given(t'a saved {pg["Report"].l} whose metadata names no schema version'):
        report = _minimal_report()
        del report['metadata']['schema_version']
        json_path = tmp_path / 'old.json'
        json_path.write_text(json.dumps(report), encoding='utf-8')
    with when('`pytest-given report` renders it'):
        rc = main(['report', str(json_path), '-o', str(tmp_path / 'o.html')])
    with then('it exits 2'):
        assert rc == 2
    with then(
        'stderr is one line naming the version it reads and how to regenerate '
        'the report'
    ):
        assert capsys.readouterr().err == (
            f'Error: {json_path.as_posix()} is a report of no schema version; '
            'this pytest-given reads version 1. Regenerate it by running the '
            'suite under this pytest-given.\n'
        )


def test_cli_reports_malformed_json_without_a_traceback(tmp_path: Path, capsys) -> None:
    """A truncated or hand-edited report is a file problem, not a crash."""
    json_path = tmp_path / 'data.json'
    json_path.write_text('{"metadata": ', encoding='utf-8')
    rc = main(['report', str(json_path)])
    assert rc == 2
    err = capsys.readouterr().err
    assert 'Error' in err
    assert 'Traceback' not in err


def test_cli_reports_a_non_utf8_file_without_a_traceback(
    tmp_path: Path, capsys
) -> None:
    """Bytes that are not UTF-8 at all are the same kind of file problem as
    malformed JSON — `UnicodeDecodeError` is a `ValueError`, so it escapes the
    `JSONDecodeError` clause unless this path catches it too."""
    json_path = tmp_path / 'data.json'
    json_path.write_bytes(b'\xff\xfe\x00not utf-8')
    rc = main(['report', str(json_path)])
    assert rc == 2
    err = capsys.readouterr().err
    assert 'Error' in err
    assert 'Traceback' not in err


def test_cli_reports_a_stale_report_without_a_traceback(tmp_path: Path, capsys) -> None:
    """`serde` raises PytestGivenError for a report written by an older
    pytest-given precisely so this path can say so — the message exists to
    avoid a bare KeyError surfacing out of `pytest-given report`."""
    data = _minimal_report()
    data['scenarios'] = [
        {
            'id': 'i',
            'narration': {'text': 'S', 'parts': []},
            'suite': ['m'],
            'slug': 'i',
            'tags': [],
            'status': 'passed',
            'duration_ms': 0,
            'steps': [],
            # A pre-`columns` parameter table: the shape serde rejects.
            'parameters': {'names': ['a'], 'cases': []},
        }
    ]
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(data), encoding='utf-8')
    rc = main(['report', str(json_path)])
    assert rc == 2
    err = capsys.readouterr().err
    assert 'Error' in err
    assert 'Traceback' not in err


@pytest.mark.parametrize(
    'payload',
    [
        pytest.param({'scenarios': []}, id='missing-key'),
        pytest.param([1, 2], id='not-an-object'),
        pytest.param({**_minimal_report(), 'glossary': 7}, id='member-of-wrong-type'),
        pytest.param(
            {**_minimal_report(), 'scenarios': ['nope']}, id='scenario-not-an-object'
        ),
    ],
)
def test_cli_reports_a_report_of_the_wrong_shape_without_a_traceback(
    payload: object, tmp_path: Path, capsys
) -> None:
    """JSON that parses but is not a pytest-given report."""
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(payload), encoding='utf-8')
    rc = main(['report', str(json_path), '-o', str(tmp_path / 'o.html')])
    assert rc == 2
    err = capsys.readouterr().err
    assert 'pytest-given report' in err
    assert 'Traceback' not in err


def test_cli_reports_an_unknown_source_link_preset_without_a_traceback(
    tmp_path: Path, capsys
) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()), encoding='utf-8')
    rc = main(
        [
            'report',
            str(json_path),
            '-o',
            str(tmp_path / 'o.html'),
            '--source-link',
            'no-such-editor',
        ]
    )
    assert rc == 2
    err = capsys.readouterr().err
    assert 'Error' in err
    assert 'Traceback' not in err


def test_cli_write_failure_discards_the_stale_report(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """`pytest-given report` gets the plugin's all-or-nothing guarantee: a
    failed write must not leave the previous run's report reading as current.
    """
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()), encoding='utf-8')
    html_path = tmp_path / 'out.html'
    html_path.write_text('previous run', encoding='utf-8')

    def refuse(self: Path, *args: object, **kwargs: object) -> None:
        raise PermissionError('read-only file system')

    monkeypatch.setattr(Path, 'write_text', refuse)
    rc = main(['report', str(json_path), '-o', str(html_path)])
    assert rc == 2
    err = capsys.readouterr().err
    assert 'read-only file system' in err
    assert 'would read as current' in err


def test_cli_render_failure_also_discards_the_stale_report(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """The all-or-nothing guarantee covers a failed *render*, not just a failed
    write: a re-render that raises must not leave the previous report sitting
    there reading as current."""
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()), encoding='utf-8')
    html_path = tmp_path / 'out.html'
    html_path.write_text('previous run', encoding='utf-8')

    def refuse(*args: object, **kwargs: object) -> str:
        raise PytestGivenError('template exploded')

    monkeypatch.setattr(sinks, 'render_html_string', refuse)
    rc = main(['report', str(json_path), '-o', str(html_path)])
    assert rc == 2
    assert not html_path.exists()
    err = capsys.readouterr().err
    assert 'template exploded' in err
    assert 'would read as current' in err


@scenario(
    t'A `pytest-given report` that cannot read its input removes the earlier '
    t'{pg["Report"].l}',
    tags=['diagnostics'],
)
@pytest.mark.parametrize('flaw', ['missing', 'not JSON'])
def test_cli_input_that_cannot_be_read_also_discards_the_stale_report(
    tmp_path: Path, capsys, flaw: str
) -> None:
    with given(t'a {pg["Report"].l} left by an earlier render'):
        html_path = tmp_path / 'out.html'
        html_path.write_text('previous run', encoding='utf-8')
    with when(t'a JSON file that is {flaw} is rendered to it'):
        json_path = tmp_path / 'data.json'
        if flaw == 'not JSON':
            json_path.write_text('{', encoding='utf-8')
        rc = main(['report', str(json_path), '-o', str(html_path)])
    with then('the command exits 2'):
        assert rc == 2
    with then(t'the earlier {pg["Report"].l} is removed, as it would read as current'):
        assert not html_path.exists()
        assert 'would read as current' in capsys.readouterr().err


def test_cli_refuses_an_output_that_is_its_input_and_keeps_the_input(
    tmp_path: Path, capsys
) -> None:
    """A failed run discards its output, so writing over the input could
    delete it."""
    json_path = tmp_path / 'data.html'
    json_path.write_text('{', encoding='utf-8')
    rc = main(['report', str(json_path), '-o', str(json_path)])
    assert rc == 2
    assert json_path.read_text(encoding='utf-8') == '{'
    assert capsys.readouterr().err == (
        f'Error: the report HTML {json_path.as_posix()} is the input '
        f'{json_path.as_posix()}; write it elsewhere\n'
    )


def test_cli_refuses_an_unknown_source_link_preset_on_a_markdown_run(
    tmp_path: Path, capsys
) -> None:
    """`--source-link` applies to the invocation, so a bogus preset is refused
    whichever format was asked for rather than being silently ignored."""
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()), encoding='utf-8')
    rc = main(
        [
            'report',
            str(json_path),
            '-o',
            str(tmp_path / 'o.md'),
            '--source-link',
            'no-such-editor',
        ]
    )
    assert rc == 2
    err = capsys.readouterr().err
    assert '--source-link' in err
    assert 'Traceback' not in err


def test_report_theme_flag_sets_the_report_default(tmp_path: Path) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()), encoding='utf-8')
    html_path = tmp_path / 'report.html'
    rc = main(['report', str(json_path), '-o', str(html_path), '--theme', 'dark'])
    assert rc == 0
    assert 'data-theme-default="dark"' in html_path.read_text(encoding='utf-8')


def test_report_no_lines_drops_the_markdown_anchor_line(tmp_path: Path, capsys) -> None:
    report = {
        **_minimal_report(),
        'scenarios': [
            _scenario_with_source('tests/t.py', 7, node_id='tests/t.py::test_a')
        ],
    }
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(report), encoding='utf-8')
    rc = main(['report', str(json_path), '--format', 'md', '--no-lines'])
    assert rc == 0
    assert '`tests/t.py::test_a`' in capsys.readouterr().out


def test_cli_refuses_an_unknown_theme_with_the_plugin_wording(
    tmp_path: Path, capsys
) -> None:
    """One resolver for both entry points: the CLI names the flag the user
    typed, in the same words `--given-theme` uses."""
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()), encoding='utf-8')
    rc = main(
        ['report', str(json_path), '-o', str(tmp_path / 'o.html'), '--theme', 'Dark']
    )
    assert rc == 2
    err = capsys.readouterr().err
    assert "Unknown --theme value 'Dark'" in err
    assert 'Traceback' not in err


def _report_with_a_glossary() -> dict:
    report = _minimal_report()
    report['scenarios'] = [_scenario_with_source(node_id='tests/x.py::test_hidden')]
    report['glossary'] = {
        'terms': [{'id': 'guest', 'kind': 'actor', 'canonical': 'Guest'}]
    }
    return report


@scenario(
    t'`pytest-given report --glossary-only` renders only the {pg["Glossary"].l}',
)
def test_cli_glossary_only_renders_just_the_glossary(tmp_path: Path) -> None:
    with given(
        t'a saved {pg["Report"].l} with a {pg["Scenario"].l} and a {pg["Glossary"].l}'
    ):
        json_path = tmp_path / 'data.json'
        json_path.write_text(json.dumps(_report_with_a_glossary()))
        saved = json_path.read_bytes()
    with when('it is re-rendered with `--glossary-only`'):
        html_path = tmp_path / 'out.html'
        rc = main(['report', str(json_path), '-o', str(html_path), '--glossary-only'])
    with then('the command succeeds'):
        assert rc == 0
    with then(t'the page shows only the {pg["Glossary"].l}, and no {pg["Scenario"].l}'):
        content = html_path.read_text(encoding='utf-8')
        app_data = embedded_app_data(content)
        assert app_data['views'] == ['glossary']
        assert app_data['scenarios'] == []
        assert 'test_hidden' not in content
    with then(t'the JSON {pg["Report"].l} is unchanged'):
        assert json_path.read_bytes() == saved


@pytest.mark.parametrize('output', [['--format', 'md'], ['-o', 'out.md']])
def test_cli_glossary_only_refuses_markdown(
    tmp_path: Path, capsys, monkeypatch, output: list[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_report_with_a_glossary()))
    assert main(['report', str(json_path), '--glossary-only', *output]) == 2
    assert '--glossary-only' in capsys.readouterr().err


def test_cli_glossary_only_refuses_a_report_url(tmp_path: Path, capsys) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_report_with_a_glossary()))
    args = ['report', str(json_path), '-o', str(tmp_path / 'out.html')]
    url = ['--report-url', 'https://example.org/r.html']
    assert main([*args, '--glossary-only', *url]) == 2
    err = capsys.readouterr().err
    assert '--glossary-only' in err
    assert '--report-url' in err


def test_cli_glossary_only_refuses_a_report_without_a_glossary(
    tmp_path: Path, capsys
) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()))
    html_path = tmp_path / 'out.html'
    assert (
        main(['report', str(json_path), '-o', str(html_path), '--glossary-only']) == 2
    )
    assert 'glossary' in capsys.readouterr().err
    assert not html_path.exists()


def test_cli_glossary_only_refusal_keeps_the_previous_report(tmp_path: Path) -> None:
    """A refused input is no failed render: the report already there stays."""
    json_path = tmp_path / 'data.json'
    json_path.write_text(json.dumps(_minimal_report()))
    html_path = tmp_path / 'out.html'
    html_path.write_text('previous', encoding='utf-8')
    assert (
        main(['report', str(json_path), '-o', str(html_path), '--glossary-only']) == 2
    )
    assert html_path.read_text(encoding='utf-8') == 'previous'


def test_cli_glossary_only_input_that_cannot_be_read_discards_the_previous_report(
    tmp_path: Path,
) -> None:
    json_path = tmp_path / 'data.json'
    json_path.write_text('{', encoding='utf-8')
    html_path = tmp_path / 'out.html'
    html_path.write_text('previous', encoding='utf-8')
    assert (
        main(['report', str(json_path), '-o', str(html_path), '--glossary-only']) == 2
    )
    assert not html_path.exists()


def _saved_report_with_image(directory: Path) -> Path:
    """A saved report whose recorder laid its image out as `shots/page.png`."""
    report = report_attaching(written_image(directory, PNG, 'shots/page.png'))
    json_path = directory / 'report.json'
    json_path.write_text(json.dumps(report_to_dict(report)), encoding='utf-8')
    return json_path


@scenario(
    t'`pytest-given report` copies the images of a saved {pg["Report"].l} beside '
    t'the document it writes',
    tags=['spec/image-attachments'],
)
def test_cli_report_copies_the_images(tmp_path: Path) -> None:
    with given(t'a saved {pg["Report"].l} that names its image `shots/page.png`'):
        json_path = _saved_report_with_image(tmp_path / 'saved')
    with when('it is rendered as HTML into another directory'):
        html_path = tmp_path / 'site' / 'page.html'
        rc = main(['report', str(json_path), '-o', str(html_path)])
    with then('the command succeeds'):
        assert rc == 0
    with then('the image is in `page.html.attachments/`, named by its hash'):
        assert stored_files(html_path) == [image_name(PNG)]
        folder = tmp_path / 'site' / 'page.html.attachments'
        assert (folder / image_name(PNG)).read_bytes() == PNG
    with then('the HTML shows it from there'):
        html = html_path.read_text(encoding='utf-8')
        assert f'src="page.html.attachments/{image_name(PNG)}"' in html


def test_cli_report_finds_the_images_of_a_symlinked_json(
    tmp_path: Path, capsys
) -> None:
    (tmp_path / 'runs').mkdir()
    json_path = _saved_report_with_image(tmp_path / 'runs')
    link = tmp_path / 'latest.json'
    symlink_or_skip(link, json_path)
    html_path = tmp_path / 'out.html'
    assert main(['report', str(link), '-o', str(html_path)]) == 0
    assert capsys.readouterr().err == ''
    assert stored_files(html_path) == [image_name(PNG)]


@scenario(
    t'`pytest-given report` warns about an image whose file is missing, and shows '
    t'its label instead',
    tags=['spec/image-attachments'],
)
def test_cli_report_warns_about_a_missing_image(tmp_path: Path, capsys) -> None:
    with given(t'a saved {pg["Report"].l} moved without its image'):
        json_path = _saved_report_with_image(tmp_path)
        (tmp_path / 'shots' / 'page.png').unlink()
    with when('it is rendered as HTML'):
        html_path = tmp_path / 'out.html'
        rc = main(['report', str(json_path), '-o', str(html_path)])
    with then('the command succeeds, with a warning that names the file'):
        assert rc == 0
        error = capsys.readouterr().err
        assert error.startswith('Warning: ')
        assert (tmp_path / 'shots' / 'page.png').as_posix() in error
    with then('the HTML has no image, but its label where the image would be'):
        html = html_path.read_text(encoding='utf-8')
        assert image_sources(html) == []
        # The badge that opens the attachment holds the label too.
        assert html.count('Screenshot') == 2


@scenario(
    t'`pytest-given report` refuses an image that does not match its recorded hash',
    tags=['validation', 'spec/image-attachments'],
)
def test_cli_report_refuses_a_changed_image(tmp_path: Path, capsys) -> None:
    with given(t'a saved {pg["Report"].l} whose image was replaced afterwards'):
        json_path = _saved_report_with_image(tmp_path)
        replaced = tmp_path / 'shots' / 'page.png'
        replaced.write_bytes(PNG + b' and more')
    with when('it is rendered as HTML'):
        html_path = tmp_path / 'out.html'
        rc = main(['report', str(json_path), '-o', str(html_path)])
    with then('the command exits 2 and writes nothing'):
        assert rc == 2
        assert not html_path.exists()
    with then('the error names the file, the recorded hash and the one found'):
        error = capsys.readouterr().err
        assert replaced.as_posix() in error
        assert image_hash(PNG) in error
        assert image_hash(PNG + b' and more') in error


def test_cli_report_embeds_the_images(tmp_path: Path) -> None:
    json_path = _saved_report_with_image(tmp_path)
    html_path = tmp_path / 'out.html'
    args = ['report', str(json_path), '-o', str(html_path), '--embed-attachments']
    assert main(args) == 0
    assert 'src="data:image/png;base64,' in html_path.read_text(encoding='utf-8')
    assert not (tmp_path / 'out.html.attachments').exists()
