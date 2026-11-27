import dataclasses
import json
import re
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path

import pytest

from pytest_given import Template, attach, given, scenario, then, when
from pytest_given.capture.definition_refs import resolve_definition_refs
from pytest_given.capture.template import narration_from
from pytest_given.grouping import ParamInfo, ParamSpec, group_parametrized
from pytest_given.model import (
    REPORT_SCHEMA_VERSION,
    AttachmentRef,
    CapturedStep,
    CapturedValue,
    CaseId,
    Clause,
    ColumnId,
    Definition,
    Glossary,
    GlossaryTerm,
    Metadata,
    Narration,
    NarrationLiteral,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    NodeId,
    ParameterCase,
    ParameterColumn,
    ParameterTable,
    Phase,
    ReportData,
    Scenario,
    Sentence,
    SentenceId,
    Step,
    Story,
    StoryId,
    TermId,
    Tool,
    narration_of,
    param_id,
    report_from_dict,
    report_to_dict,
    suite_text,
)
from pytest_given.report.app_data import app_data
from pytest_given.report.citation_index import (
    CitationIndex,
    Target,
    citation_templates,
)
from pytest_given.report.html_assets import (
    BLOCK_COMMENT,
    COMMENT_LINE,
    TEMPLATES_DIR,
    neutralize_script_data,
    strip_comments,
)
from pytest_given.report.html_narration import (
    TermRefTarget,
    avoid_html,
    make_clause_part_filter,
    make_definition_filter,
    make_narration_filter,
)
from pytest_given.report.html_renderer import render_html_string
from pytest_given.report.md_renderer import render_md
from pytest_given.report.step_layout import (
    build_param_color_map,
    column_phase_blocks,
    phase_blocks,
    repr_columns,
)
from tests.ubiquitous_language import adopt_pytest_given, pg
from tests.unit.citation_reports import report_, term_
from tests.unit.delta.builders import built_delta
from tests.unit.delta.builders import report as delta_report
from tests.unit.delta.builders import scn as delta_scn
from tests.unit.grouping.cases import captured
from tests.unit.report.app_data import embedded_app_data
from tests.unit.report.term_refs import referenced_ids, term_refs

_DEFAULT_METADATA = {
    'project': 'p',
    'timestamp': 't',
    'tools': [
        {'role': 'language', 'name': 'Python', 'version': '3.14.0'},
        {'role': 'runner', 'name': 'pytest', 'version': '9'},
        {'role': 'recorder', 'name': 'pytest-given', 'version': '0.1'},
    ],
    'schema_version': REPORT_SCHEMA_VERSION,
}


def _report(payload: dict) -> ReportData:
    """A report read from its serialized form: the metadata every test below
    already agrees on, plus whatever this one says. `report_from_dict` takes
    the dict directly, so no test writes one to a file just to read it back;
    `metadata` merges key by key, so a test overrides only what it cares
    about."""
    report = {'scenarios': []} | payload
    report['metadata'] = _DEFAULT_METADATA | payload.get('metadata', {})
    return report_from_dict(report)


def render_html(
    report: ReportData,
    html_path: Path,
    source_link_template: str | None = None,
) -> None:
    """Render a report to a file, for the assertions below that read one back.

    A test fixture rather than production code: `render_sinks` is what actually
    writes the HTML sink, and a render-and-write convenience in `html_renderer`
    existed only to spare these tests two lines.
    """
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(
        render_html_string(report, source_link_template=source_link_template),
        encoding='utf-8',
    )


def _narration(text: str, parts: list | None = None) -> dict:
    return {'text': text, 'parts': parts or []}


_DEFINITION_GLOSSARY = resolve_definition_refs(
    Glossary(
        terms=[
            term_(
                'Step',
                'A unit in one **Phase**. **Steps** nest, may carry **attachments** '
                'and name a **sentence handle**, *phase* or **`.l`**.',
            ),
            term_('Phase'),
            term_('Attachment'),
        ]
    )
)
_STEP = _DEFINITION_GLOSSARY.terms[0]


def test_definition_filter_renders_an_undefined_term_empty() -> None:
    render = make_definition_filter(_DEFINITION_GLOSSARY)
    assert render(term_('Phase')) == ''


@scenario(
    t'The Glossary tab renders each {pg["Definition ref"].l} as a '
    t'{pg["Term ref"].l} to the {pg["Term"].l} it names',
    tags=['spec/definition-refs'],
)
def test_the_glossary_tab_renders_each_definition_ref_as_a_term_ref() -> None:
    with given(
        t'a {pg["Glossary"].l} whose Step definition bolds Phase, attachments, '
        t'Steps itself and a word naming no {pg["Term"].l}'
    ):
        glossary, step = _DEFINITION_GLOSSARY, _STEP
    with when('the Glossary tab renders the Step definition'):
        # A copy of the term, as a report rebuilt from JSON holds, is the term.
        rendered = str(make_definition_filter(glossary)(replace(step)))
        attach('definition', rendered)
    with then(
        t'Phase and attachments are {pg["Term ref"].l.s}, in the words its author '
        t'wrote, and neither Steps nor the other bold word links anywhere'
    ):
        assert term_refs(rendered) == [
            ('phase', 'Phase'),
            ('attachment', 'attachments'),
        ]


def test_definition_filter_renders_a_ref_to_a_term_the_glossary_lacks_as_text() -> None:
    step = replace(
        _STEP,
        definition=Definition(
            'In one **Phase**.',
            (
                NarrationLiteral(value='In one '),
                NarrationTermRef(term_id=TermId('phase'), display='Phase'),
                NarrationLiteral(value='.'),
            ),
        ),
    )
    rendered = str(make_definition_filter(Glossary(terms=[step]))(step))
    assert rendered == 'In one Phase.'


def test_definition_filter_reads_a_literal_s_edge_against_the_ref_beside_it() -> None:
    step = replace(
        _STEP,
        definition=Definition(
            '**Phase****(b)**',
            (
                NarrationTermRef(term_id=TermId('phase'), display='Phase'),
                NarrationLiteral(value='**(b)**'),
            ),
        ),
    )
    rendered = str(make_definition_filter(_DEFINITION_GLOSSARY)(step))
    assert referenced_ids(rendered) == ['phase']
    assert rendered.endswith('**(b)**')


def test_a_tooltip_definition_references_no_term() -> None:
    """The tooltip closes before the pointer reaches it, so a link in it
    could never be followed."""
    data = app_data(report_(terms=tuple(_DEFINITION_GLOSSARY.terms)))
    assert data['glossary'] is not None
    [step, *_] = data['glossary']['terms']
    assert '<strong>Phase</strong>' in step['definition_html']
    assert referenced_ids(step['definition_html']) == []


def test_narration_filter_renders_the_spans_of_a_plain_string() -> None:
    render = make_narration_filter(param_color_map={}, glossary=None)
    narration = Narration(text='Books a **suite**\nfor *two*')
    assert render(narration) == 'Books a <strong>suite</strong>\nfor <em>two</em>'


def test_narration_filter_renders_the_spans_of_a_literal_part() -> None:
    render = make_narration_filter(param_color_map={}, glossary=None)
    narration = Narration(
        text='a `cup` costs 2',
        parts=(
            NarrationLiteral(value='a `cup` costs '),
            NarrationValue(rendered='2'),
        ),
    )
    assert str(render(narration)).startswith('a <code>cup</code> costs ')


def test_narration_filter_reads_no_markdown_in_a_value() -> None:
    render = make_narration_filter(param_color_map={}, glossary=None)
    narration = Narration(text='*x*', parts=(NarrationValue(rendered='*x*'),))
    out = str(render(narration))
    assert '*x*' in out
    assert '<em>' not in out


def test_narration_filter_flanks_a_literal_s_edge_by_the_part_beside_it() -> None:
    render = make_narration_filter(param_color_map={}, glossary=None)
    narration = Narration(
        text='a**(b)**',
        parts=(
            NarrationValue(rendered='a'),
            NarrationLiteral(value='**(b)**'),
        ),
    )
    out = str(render(narration))
    assert out.endswith('**(b)**')
    assert '<strong>' not in out


def test_render_produces_html_file(tmp_path: Path) -> None:
    payload = {
        'metadata': {
            'project': 'test-proj',
            'timestamp': '2026-04-09T00:00:00Z',
            'tools': [
                {'role': 'language', 'name': 'Python', 'version': '3.14.0'},
                {'role': 'runner', 'name': 'pytest', 'version': '9.0'},
                {'role': 'recorder', 'name': 'pytest-given', 'version': '0.1.0'},
            ],
        },
        'scenarios': [],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    assert html_path.exists()
    content = html_path.read_text(encoding='utf-8')
    assert 'test-proj' in content
    assert 'x-data' in content


def test_render_includes_scenario_data(tmp_path: Path) -> None:
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_x',
                'narration': _narration('My Scenario'),
                'suite': ['test_mod'],
                'slug': 'test.py::test_x',
                'tags': ['billing'],
                'status': 'passed',
                'duration_ms': 10,
                'steps': [
                    {
                        'phase': 'given',
                        'narration': _narration('a thing'),
                        'children': [],
                        'attachments': [],
                    }
                ],
                'parameters': None,
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert 'My Scenario' in content
    assert 'billing' in content
    assert 'a thing' in content


def test_render_attachments_and_errors(tmp_path: Path) -> None:
    """Renderer handles steps with attachments and errors."""
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_x',
                'narration': _narration('Err Scenario'),
                'suite': ['test_mod'],
                'slug': 'test.py::test_x',
                'tags': [],
                'status': 'failed',
                'duration_ms': 5,
                'steps': [
                    {
                        'phase': 'then',
                        'narration': _narration('check value'),
                        'children': [
                            {
                                'phase': 'then',
                                'narration': _narration('nested check'),
                                'children': [],
                                'attachments': [],
                            }
                        ],
                        'attachments': [
                            {
                                'label': 'debug log',
                                'content': 'some log output',
                            }
                        ],
                    }
                ],
                'parameters': None,
                'error': {
                    'message': 'assert 1 == 2',
                    'frames': [],
                    'error_tail': '- 1\n+ 2',
                },
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert 'debug log' in content
    assert 'some log output' in content
    assert 'assert 1 == 2' in content
    assert '- 1' in content


@scenario(
    t'{pg["Parameter coloring"]} ties each placeholder to its column header',
    tags=['parametrization'],
    stories=adopt_pytest_given,
)
def test_render_parametrized_step_with_structured_narration(tmp_path: Path) -> None:
    with given(
        t'a {pg["Report"].l} holding a {pg["Parametrized scenario"].l} '
        t'with a {pg["Parameter table"].l} of the columns euros and expect'
    ):
        report = _report(_parametrized_report())
    with when(
        t'the {pg["Renderer"].l} renders the HTML page',
        pins=adopt_pytest_given['render'],
    ):
        html_path = tmp_path / 'report.html'
        render_html(report, html_path)
        content = html_path.read_text(encoding='utf-8')
    with then('the grouped step shows its placeholder, keyed to the euros column'):
        assert re.search(r'<span[^>]*\bdata-param="euros"[^>]*>\{euros\}', content)
    with then('each column header carries its own column key'):
        assert re.search(r'<th[^>]*\bdata-param="euros"', content)
        assert re.search(r'<th[^>]*\bdata-param="expect"', content)


def _parametrized_report() -> dict[str, object]:
    return {
        'scenarios': [
            {
                'id': 'test.py::test_p',
                'narration': _narration('Param scenario'),
                'suite': ['mod'],
                'slug': 'test.py::test_p',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [
                    {
                        'phase': 'when',
                        'narration': _narration(
                            'I insert {euros} into shop',
                            [
                                {'value': 'I insert '},
                                {
                                    'name': 'euros',
                                    'column_id': 'euros',
                                    'literal': False,
                                    'phrases': None,
                                },
                                {'value': ' into shop'},
                            ],
                        ),
                        'children': [],
                        'attachments': [],
                    }
                ],
                'parameters': {
                    'columns': [
                        {'id': 'euros', 'name': 'euros', 'kind': 'param'},
                        {'id': 'expect', 'name': 'expect', 'kind': 'param'},
                    ],
                    'cases': [
                        {
                            'id': '2',
                            'node_id': 't.py::test_x[2]',
                            'values': ['1', False],
                            'custom_id': False,
                            'status': 'passed',
                            'error': None,
                        },
                        {
                            'id': '3',
                            'node_id': 't.py::test_x[3]',
                            'values': ['2', True],
                            'custom_id': False,
                            'status': 'passed',
                            'error': None,
                        },
                    ],
                },
                'error': None,
            }
        ],
    }


def test_render_grouped_placeholder_drops_format_spec_and_conversion(
    tmp_path: Path,
) -> None:
    """Grouped-template view shows a bare {name}: the schematic slot marks which
    column varies, not how a value prints. Conversion and format spec are
    per-value details applied in the concrete per-case rows, so they are
    dropped from the collapsed slot."""
    payload = {
        'scenarios': [
            {
                'id': 'i',
                'narration': _narration('n'),
                'suite': ['m'],
                'slug': 'i',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'error': None,
                'parameters': {
                    'columns': [
                        {'id': 'n', 'name': 'n', 'kind': 'param'},
                        {'id': 'obj', 'name': 'obj', 'kind': 'param'},
                    ],
                    'cases': [
                        {
                            'id': '4',
                            'node_id': 't.py::test_x[4]',
                            'values': ['7', 'hi'],
                            'custom_id': False,
                            'status': 'passed',
                            'error': None,
                        },
                    ],
                },
                'steps': [
                    {
                        'phase': 'when',
                        'narration': _narration(
                            '{n} {obj}',
                            [
                                {
                                    'name': 'n',
                                    'column_id': 'n',
                                    'literal': False,
                                    'phrases': None,
                                },
                                {'value': ' '},
                                {
                                    'name': 'obj',
                                    'column_id': 'obj',
                                    'literal': True,
                                    'phrases': None,
                                },
                            ],
                        ),
                        'children': [],
                        'attachments': [],
                    }
                ],
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert '{n}' in content
    assert '{obj}' in content
    assert '{n:03d}' not in content
    assert '{obj!r}' not in content


def test_render_plain_str_step_with_empty_parts_escapes_braces(
    tmp_path: Path,
) -> None:
    """A plain-string step renders verbatim, with no regex pass over braces."""
    payload = {
        'scenarios': [
            {
                'id': 'i',
                'narration': _narration('n'),
                'suite': ['m'],
                'slug': 'i',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'parameters': None,
                'error': None,
                'steps': [
                    {
                        'phase': 'when',
                        'narration': _narration('config: {key: value}'),
                        'children': [],
                        'attachments': [],
                    }
                ],
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert 'config: {key: value}' in content


def test_render_value_part_uses_value_highlight_class(tmp_path: Path) -> None:
    """A NarrationValue (non-param t-string interpolation) gets .value-highlight."""
    payload = {
        'scenarios': [
            {
                'id': 'i',
                'narration': _narration('n'),
                'suite': ['m'],
                'slug': 'i',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'parameters': None,
                'error': None,
                'steps': [
                    {
                        'phase': 'when',
                        'narration': _narration(
                            'cost: 12.0',
                            [
                                {'value': 'cost: '},
                                {'rendered': '12.0'},
                            ],
                        ),
                        'children': [],
                        'attachments': [],
                    }
                ],
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert 'value-highlight' in content
    assert '12.0' in content


def test_render_escapes_script_close_in_report_data(tmp_path: Path) -> None:
    """Report text containing `</script>` must not break out of its block on
    either path: the attachment payload is escaped as markup, and the narration
    the data blob carries is escaped on the way in — JSON escapes `</` in
    neither."""
    payload = {
        'scenarios': [
            {
                'id': 'i',
                'narration': _narration('</script><script>alert(1)</script>'),
                'suite': ['m'],
                'slug': 'i',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'parameters': None,
                'error': None,
                'steps': [
                    {
                        'phase': 'then',
                        'narration': _narration('check'),
                        'children': [],
                        'attachments': [
                            {
                                'label': 'payload',
                                'content': '</script><script>alert(1)</script>',
                            }
                        ],
                    }
                ],
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    # Neither path lets the payload's own `</script>` through raw: the data
    # blob carries it escaped, the markup as an entity.
    assert '</script><script>' not in content
    assert '<\\/script>' in content
    assert '&lt;/script&gt;' in content


def test_render_escapes_script_close_in_node_id_blobs(tmp_path: Path) -> None:
    """A node ID carrying `</script>` (via a parametrize id) flows into the
    derived `__scenarioSlugs`/`__termScenarios` blobs, not just the report data;
    every inline-script blob must neutralize `</` the same way."""
    payload = {
        'scenarios': [
            {
                'id': 'tests/test_x.py::test_y[</script><img src=x>]',
                'narration': _narration('XSS'),
                'suite': ['m'],
                'slug': 'tests/test_x.py::test_y[</script><img-src-x>]',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'parameters': None,
                'error': None,
                'steps': [],
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    # No blob lets the id's `</script>` through raw.
    assert '</script><img' not in content
    assert '<\\/script><img' in content


def test_render_escapes_comment_open_in_report_data(tmp_path: Path) -> None:
    """`</` is not the only sequence that steers the HTML tokenizer out of the
    inline `<script>`: `<!--` opens script-data-escaped state, and a `<script`
    after it reaches double-escaped state, where the template's own `</script>`
    stops terminating the element — swallowing the Alpine bundle and the rest of
    the document. A narration of `<!--<script>` is enough to trigger it."""
    payload = {
        'scenarios': [
            {
                'id': 'i',
                'narration': _narration('<!--<script>'),
                'suite': ['m'],
                'slug': 'i',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'parameters': None,
                'error': None,
                'steps': [],
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    # No raw `<!--` survives into the data blob; the escaped form carries the
    # same parsed value.
    script_start = content.index('window.__REPORT_DATA__')
    assert '<!--' not in content[script_start:]
    assert '\\u003C!--' in content


def test_neutralized_script_data_stays_valid_json() -> None:
    """The escapes must leave the blob parseable with the value unchanged —
    `\\/` and `\\u003C` are chosen over e.g. `\\!` for exactly that reason."""
    payload = {'a': '</script>', 'b': '<!--<script>'}
    neutralized = neutralize_script_data(json.dumps(payload))
    assert '</' not in neutralized
    assert '<!--' not in neutralized
    assert json.loads(neutralized) == payload


def test_render_self_contained(tmp_path: Path) -> None:
    """The output HTML has no external dependencies."""
    payload = {
        'scenarios': [],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert '<style>' in content
    assert '<script>' in content
    assert 'src="http' not in content
    assert 'href="http' not in content
    assert content.count('data:font/woff2;base64,') == 2


def test_strip_comments_keeps_code_and_line_numbers() -> None:
    """Whole comments go, but every remaining token stays on its original
    line, so a browser stack trace still maps onto the source file."""
    source = (
        '/* banner\n   over two lines */\n'
        'a { color: red; }\n'
        '  // a full-line note\n'
        'b = 1; // a trailing note stays: telling it from a string needs a parser\n'
        "c = 'http://x'; /* inline */ d = 2;\n"
    )
    stripped = strip_comments(source)
    assert stripped.count('\n') == source.count('\n')
    assert stripped.splitlines() == [
        '',
        '',
        'a { color: red; }',
        '',
        'b = 1; // a trailing note stays: telling it from a string needs a parser',
        "c = 'http://x';  d = 2;",
    ]


def test_render_inlines_assets_without_their_comments() -> None:
    """The stylesheet and script comments explain the sources to a maintainer;
    a report carries the code alone. The vendored Alpine bundle is not ours to
    strip and keeps its licence line."""
    report = _report({})
    content = render_html_string(report, source_link_template=None)
    css_comments = BLOCK_COMMENT.findall(
        (TEMPLATES_DIR / 'styles.css').read_text('utf-8')
    )
    js_comments = COMMENT_LINE.findall((TEMPLATES_DIR / 'app.js').read_text('utf-8'))
    assert len(css_comments) > 10
    assert len(js_comments) > 10
    assert not [comment for comment in css_comments if comment in content]
    assert not [comment for comment in js_comments if comment.strip() in content]
    assert 'window.__REPORT_DATA__.story_ids' in content
    assert '// Alpine.js' in content


def test_render_clickable_tag_badges(tmp_path: Path) -> None:
    """A scenario's tags reach the page as data — in `data-tag` attributes and
    in the app data — so a click can filter by them."""
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_x',
                'narration': _narration('Tagged Scenario'),
                'suite': ['test_mod'],
                'slug': 'test.py::test_x',
                'tags': ['billing', 'happy-path'],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    # The tag rides in `data-tag` rather than in the click expression; see
    # test_report_data_never_lands_in_an_alpine_expression for why.
    assert 'data-tag="billing"' in content
    assert 'data-tag="happy-path"' in content
    assert [
        scenario['tags'] for scenario in embedded_app_data(content)['scenarios']
    ] == [['billing', 'happy-path']]


@scenario(
    t'A {pg["Suite"].l} renders as a tree of its own segments, never split',
    tags=['spec/language-neutral-schema'],
)
def test_suite_renders_as_tree_without_splitting() -> None:
    """A JavaScript recorder's file segment holds dots, which a pytest module
    name once split on."""
    with given(
        t'a {pg["Scenario"].l} whose {pg["Suite"].l} names a folder, a file whose '
        t'name holds dots, and a describe block'
    ):
        report = delta_report(
            dataclasses.replace(
                delta_scn('cart.test.ts::adds', 'Adds an item'),
                suite=['cart', 'cart.test.ts', 'Cart'],
            )
        )
    with when('the page data is built'):
        [page_scenario] = app_data(report)['scenarios']
    with then('it carries exactly those three segments, joined by \u203a in its text'):
        assert page_scenario['suite'] == ['cart', 'cart.test.ts', 'Cart']
        shown = suite_text(page_scenario['suite'])
        assert shown == 'cart \u203a cart.test.ts \u203a Cart'


def test_app_data_carries_each_scenarios_status(tmp_path: Path) -> None:
    """The page expands a failed scenario from what the data says."""
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_pass',
                'narration': _narration('Passing'),
                'suite': ['mod'],
                'slug': 'test.py::test_pass',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': None,
            },
            {
                'id': 'test.py::test_fail',
                'narration': _narration('Failing'),
                'suite': ['mod'],
                'slug': 'test.py::test_fail',
                'tags': [],
                'status': 'failed',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': {
                    'message': 'boom',
                    'frames': [],
                    'error_tail': None,
                },
            },
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert [
        scenario['status'] for scenario in embedded_app_data(content)['scenarios']
    ] == [
        'passed',
        'failed',
    ]


def _report_with_glossary(tmp_path: Path, *, terms: list[dict]) -> str:
    """Render a one-scenario report whose glossary carries `terms`."""
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_x',
                'narration': _narration('A scenario'),
                'suite': ['test_mod'],
                'slug': 'test.py::test_x',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': None,
            }
        ],
        'glossary': {'terms': terms},
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    return html_path.read_text(encoding='utf-8')


def test_render_includes_terms_browse_segment(tmp_path: Path) -> None:
    """A report with a glossary offers Terms as a third browse axis."""
    content = _report_with_glossary(
        tmp_path,
        terms=[
            {
                'id': 'guest',
                'kind': 'actor',
                'canonical': 'Guest',
                'definition': {
                    'text': 'A person staying over.',
                    'parts': [{'value': 'A person staying over.'}],
                },
                'source': None,
            }
        ],
    )
    assert '>Terms<' in content
    [term] = embedded_app_data(content)['glossary']['terms']
    assert term['canonical'] == 'Guest'
    assert term['kind'] == 'actor'
    assert term['definition'] == 'A person staying over.'


def test_render_omits_terms_segment_without_a_glossary(tmp_path: Path) -> None:
    """Without a glossary there is nothing to browse, so the segment is gone
    and app.js opens on Tags instead of an empty axis."""
    content = _report_with_glossary(tmp_path, terms=[])
    assert '>Terms<' not in content
    assert '>Tags<' in content
    assert '>Suites<' in content


@scenario(
    t'A {pg["Report"].l} without {pg["Scenario"].l.s} leaves out the '
    t'Scenarios tab and opens on its {pg["Glossary"].l}',
)
def test_a_report_without_scenarios_opens_on_its_glossary() -> None:
    with given(t'a {pg["Report"].l} with {pg["Term"].l.s} and no {pg["Scenario"].l.s}'):
        report = _report(
            {
                'glossary': {
                    'terms': [
                        {'id': 'guest', 'kind': 'actor', 'canonical': 'Guest'},
                    ]
                }
            }
        )
    with when('it is rendered as HTML'):
        content = render_html_string(report, source_link_template=None)
    with then(t'the {pg["Glossary"].l} is its only view'):
        assert embedded_app_data(content)['views'] == ['glossary']


def test_only_terms_with_references_are_expandable() -> None:
    """`app.js` expands these alone, so expanding all, or following a term ref,
    never marks open a card that has no references panel."""
    report = _report(
        {
            'glossary': {
                'terms': [
                    {
                        'id': 'guest',
                        'kind': 'actor',
                        'canonical': 'Guest',
                        'avoid': ['Visitor'],
                    },
                    {'id': 'room', 'kind': 'object', 'canonical': 'Room'},
                ]
            }
        }
    )
    content = render_html_string(report, source_link_template=None)
    assert embedded_app_data(content)['expandable_term_ids'] == ['guest']


def test_render_shows_a_skipped_scenarios_reason(tmp_path: Path) -> None:
    payload = {
        'scenarios': [
            {
                'id': 't::x',
                'narration': _narration('Skipped one'),
                'suite': ['mod'],
                'slug': 't::x',
                'tags': [],
                'status': 'skipped',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': None,
                'reason': 'awaiting fixture',
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert 'awaiting fixture' in content


def test_renderer_emits_source_links_when_template_set(tmp_path: Path) -> None:
    payload = {
        'metadata': {
            'project': 'p',
            'timestamp': 't',
            'tools': [
                {'role': 'language', 'name': 'Python', 'version': '3.14.0'},
                {'role': 'runner', 'name': 'pytest', 'version': '9'},
                {'role': 'recorder', 'name': 'pytest-given', 'version': '0.1'},
            ],
            'commit_sha': None,
        },
        'scenarios': [
            {
                'id': 'i',
                'narration': _narration('S'),
                'suite': ['m'],
                'slug': 'i',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': None,
                'source': {'relpath': 'tests/test_x.py', 'line': 9},
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(
        _report(payload),
        html_path,
        source_link_template='vscode://file/{path}:{line}',
    )
    content = html_path.read_text(encoding='utf-8')
    assert 'tests/test_x.py:9' in content
    assert 'vscode://file/' in content
    assert '<a href="vscode://file/' in content


def test_renderer_without_template_renders_plain_relpath(tmp_path: Path) -> None:
    payload = {
        'scenarios': [
            {
                'id': 'i',
                'narration': _narration('S'),
                'suite': ['m'],
                'slug': 'i',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': None,
                'source': {'relpath': 'tests/test_x.py', 'line': 9},
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert 'tests/test_x.py:9' in content
    assert '<a href="vscode' not in content


def test_render_includes_resolved_source_urls_when_template_set(tmp_path: Path) -> None:
    """When source_link_template is set and a Story/GlossaryTerm has a source,
    the resolved URL is computed by the renderer. We assert at the data-shape
    level by injecting a single scenario whose URL we can confirm — confirming
    the maps were populated. Story/term URL maps are exercised in later tasks
    once the template emits their link blocks."""
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_x',
                'narration': _narration('My Scenario'),
                'suite': ['test_mod'],
                'slug': 'test.py::test_x',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': None,
                'source': {'relpath': 'tests/test_x.py', 'line': 10},
            },
        ],
        'stories': [],
        'glossary': None,
    }
    html_path = tmp_path / 'report.html'
    render_html(
        _report(payload),
        html_path,
        source_link_template='vscode://file/{path}:{line}',
    )
    content = html_path.read_text(encoding='utf-8')
    assert 'vscode://file/' in content
    assert 'tests/test_x.py:10' in content


def test_renderer_skips_link_block_when_scenario_has_no_source(
    tmp_path: Path,
) -> None:
    """Older JSON without `source` simply doesn't render the link row."""
    payload = {
        'scenarios': [
            {
                'id': 'i',
                'narration': _narration('S'),
                'suite': ['m'],
                'slug': 'i',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': None,
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(
        _report(payload),
        html_path,
        source_link_template='vscode://file/{path}:{line}',
    )
    content = html_path.read_text(encoding='utf-8')
    # The CSS class is always emitted in the stylesheet; what we care about
    # is that no scenario-source <div> was rendered for this scenario.
    assert '<div class="scenario-source">' not in content


def test_render_placeholder_gets_data_param_attribute(tmp_path: Path) -> None:
    """Crosshair hover needs every placeholder span tagged with its param name."""
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_p',
                'narration': _narration('Param scenario'),
                'suite': ['mod'],
                'slug': 'test.py::test_p',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [
                    {
                        'phase': 'when',
                        'narration': _narration(
                            'I insert {euros}',
                            [
                                {'value': 'I insert '},
                                {
                                    'name': 'euros',
                                    'column_id': 'euros',
                                    'literal': False,
                                    'phrases': None,
                                },
                            ],
                        ),
                        'children': [],
                        'attachments': [],
                    }
                ],
                'parameters': {
                    'columns': [{'id': 'euros', 'name': 'euros', 'kind': 'param'}],
                    'cases': [
                        {
                            'id': '7',
                            'node_id': 't.py::test_x[7]',
                            'values': ['1'],
                            'custom_id': False,
                            'status': 'passed',
                            'error': None,
                        },
                    ],
                },
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    # The placeholder span is tagged with its column's name; which color it
    # takes is the stylesheet's business.
    assert re.search(r'<span[^>]*\bdata-param="euros"', content)


def test_render_param_table_cells_get_data_param(tmp_path: Path) -> None:
    """Crosshair hover needs every <th>/<td> tagged with the column's param name."""
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_p',
                'narration': _narration('Param scenario'),
                'suite': ['mod'],
                'slug': 'test.py::test_p',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': {
                    'columns': [
                        {'id': 'euros', 'name': 'euros', 'kind': 'param'},
                        {'id': 'expect', 'name': 'expect', 'kind': 'param'},
                    ],
                    'cases': [
                        {
                            'id': '8',
                            'node_id': 't.py::test_x[8]',
                            'values': ['1', False],
                            'custom_id': False,
                            'status': 'passed',
                            'error': None,
                        },
                        {
                            'id': '9',
                            'node_id': 't.py::test_x[9]',
                            'values': ['2', True],
                            'custom_id': False,
                            'status': 'passed',
                            'error': None,
                        },
                    ],
                },
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    # Header carries data-param
    assert 'data-param="euros"' in content
    assert 'data-param="expect"' in content
    # td values are wrapped with data-param matching their column name; tolerate
    # additional attributes (Alpine handlers, etc.) between data-param and content
    assert re.search(r'<td[^>]*\bdata-param="euros"[^>]*>\s*1\s*</td>', content)
    assert re.search(r'<td[^>]*\bdata-param="expect"[^>]*>\s*false\s*</td>', content)
    assert re.search(r'<td[^>]*\bdata-param="euros"[^>]*>\s*2\s*</td>', content)
    assert re.search(r'<td[^>]*\bdata-param="expect"[^>]*>\s*true\s*</td>', content)


def test_render_param_table_null_cell_is_blank(tmp_path: Path) -> None:
    """Null is no value in any column — the recorder writes a `None`
    parametrize value as the string `None` — so the cell substitutes nothing
    into a step's token."""
    payload = {
        'scenarios': [
            {
                'id': 'test.py::test_none',
                'narration': _narration('None param'),
                'suite': ['mod'],
                'slug': 'test.py::test_none',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'steps': [],
                'parameters': {
                    'columns': [
                        {'id': 'label', 'name': 'label', 'kind': 'param'},
                    ],
                    'cases': [
                        {
                            'id': '10',
                            'node_id': 't.py::test_x[10]',
                            'values': [None],
                            'custom_id': False,
                            'status': 'passed',
                            'error': None,
                        },
                    ],
                },
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    cell = re.search(r'<td[^>]*\bdata-param="label"[^>]*>([^<]*)</td>', content)
    assert cell is not None
    assert cell.group(1).strip() == ''
    assert 'data-subst="label"' not in cell.group(0)


def _placeholder_step(phase: Phase, *column_ids: str, children=()) -> Step:
    return Step(
        phase=phase,
        narration=Narration(
            text=' '.join(column_ids),
            parts=tuple(
                NarrationPlaceholder(name=column_id, column_id=ColumnId(column_id))
                for column_id in column_ids
            ),
        ),
        children=list(children),
    )


def _table_scenario(steps: list[Step], column_ids: list[str]) -> Scenario:
    return Scenario(
        id=NodeId('test.py::test_p'),
        narration=Narration(text='Param scenario'),
        suite=['mod'],
        steps=steps,
        parameters=ParameterTable(
            columns=[
                ParameterColumn(id=ColumnId(column_id), name=column_id, kind='param')
                for column_id in column_ids
            ]
        ),
    )


def test_phase_blocks_are_the_runs_of_top_level_steps_sharing_a_phase() -> None:
    steps = [
        _placeholder_step('given'),
        _placeholder_step('given'),
        _placeholder_step('when'),
        _placeholder_step('then'),
        _placeholder_step('when'),
    ]

    assert [[step.phase for step in block] for block in phase_blocks(steps)] == [
        ['given', 'given'],
        ['when'],
        ['then'],
        ['when'],
    ]


def test_a_column_belongs_to_the_phase_block_a_reader_first_meets_it_in() -> None:
    """Met nested, or as an attachment badge, it still belongs to the block of
    its top-level step; a phase that recurs is a block of its own."""
    attachment_step = Step(
        phase='then',
        narration=Narration(text='logged'),
        attachments=[
            AttachmentRef(label='log', content_type='text', column_id=ColumnId('log'))
        ],
    )
    scenario = _table_scenario(
        [
            _placeholder_step('given', 'guest', 'room'),
            _placeholder_step('when', children=[_placeholder_step('when', 'payment')]),
            _placeholder_step('then', 'outcome', 'room'),
            attachment_step,
            _placeholder_step('when', 'refund'),
        ],
        ['guest', 'room', 'payment', 'outcome', 'log', 'refund'],
    )

    assert column_phase_blocks(scenario) == {
        'guest': 0,
        'room': 0,
        'payment': 1,
        'outcome': 2,
        'log': 2,
        'refund': 3,
    }


def test_an_unnarrated_column_joins_the_phase_block_beside_it() -> None:
    scenario = _table_scenario(
        [_placeholder_step('given', 'guest'), _placeholder_step('then', 'outcome')],
        ['unnamed', 'guest', 'also_unnamed', 'outcome'],
    )

    assert column_phase_blocks(scenario) == {
        'unnamed': 0,
        'guest': 0,
        'also_unnamed': 0,
        'outcome': 1,
    }


def _placeholder_narration(column_id: str, conversion: str | None) -> Narration:
    return Narration(
        text=column_id,
        parts=(
            NarrationPlaceholder(
                name=column_id,
                column_id=ColumnId(column_id),
                literal=conversion in ('r', 'a'),
            ),
        ),
    )


@scenario(
    t'The {pg["Renderer"].l} treats a {pg["Parameter table"].l} column '
    t'narrated with !r or !a as a repr column',
    tags=['parametrization'],
)
@pytest.mark.parametrize(
    ('conversion', 'repr_column'),
    [('r', True), ('a', True), ('s', False), (None, False)],
)
def test_a_column_narrated_with_r_or_a_is_a_repr_column(
    conversion, repr_column
) -> None:
    with given(
        t'a step whose placeholder has the conversion {conversion!r}, which the '
        t'recorder writes as literal'
    ):
        table_scenario = _table_scenario(
            [
                Step(
                    phase='given',
                    narration=_placeholder_narration('value', conversion),
                )
            ],
            ['value'],
        )
    with when(t'the {pg["Renderer"].l} picks the repr columns'):
        columns = repr_columns(table_scenario)
    with then(t'the column {repr_column:is one of them|is not one of them}'):
        assert (ColumnId('value') in columns) == repr_column


def test_a_repr_column_is_found_in_a_nested_step_and_in_the_title() -> None:
    nested = Step(
        phase='when',
        narration=Narration(text='outer'),
        children=[Step(phase='when', narration=_placeholder_narration('inner', 'r'))],
    )
    table_scenario = replace(
        _table_scenario([nested], ['inner', 'titled', 'plain']),
        narration=_placeholder_narration('titled', 'r'),
    )

    assert repr_columns(table_scenario) == {ColumnId('inner'), ColumnId('titled')}


def test_a_table_no_step_narrates_has_no_phase_blocks() -> None:
    scenario = _table_scenario([_placeholder_step('given')], ['unnamed'])

    assert column_phase_blocks(scenario) == {}


# ---------------------------------------------------------------------------
# NarrationTermRef rendering
# ---------------------------------------------------------------------------


def _glossary() -> Glossary:
    g = Glossary()
    g.register(GlossaryTerm(id=TermId('guest'), kind='actor', canonical='Guest'))
    g.register(GlossaryTerm(id=TermId('room'), kind='object', canonical='Room'))
    g.register(GlossaryTerm(id=TermId('search'), kind='activity', canonical='search'))
    return g


def test_narration_filter_renders_actor_term_ref_with_actor_class() -> None:
    g = _glossary()
    f = make_narration_filter(param_color_map={}, glossary=g)
    n = Narration(
        text='Guest',
        parts=(NarrationTermRef(term_id=TermId('guest'), display='Guest'),),
    )
    assert 'term-ref-actor' in str(f(n))


def test_narration_filter_renders_object_term_ref_with_object_class() -> None:
    g = _glossary()
    f = make_narration_filter(param_color_map={}, glossary=g)
    n = Narration(
        text='Room',
        parts=(NarrationTermRef(term_id=TermId('room'), display='Room'),),
    )
    assert 'term-ref-object' in str(f(n))


def test_narration_filter_renders_activity_term_ref_with_activity_class() -> None:
    g = _glossary()
    f = make_narration_filter(param_color_map={}, glossary=g)
    n = Narration(
        text='search',
        parts=(NarrationTermRef(term_id=TermId('search'), display='searches'),),
    )
    assert 'term-ref-activity' in str(f(n))


def test_a_term_ref_points_at_its_term_rather_than_repeating_it() -> None:
    """The tooltip's name and definition are shipped once, on the term in the
    app data; a ref carries only the marker and the id app.js looks up. A term
    referenced hundreds of times would otherwise carry hundreds of copies of
    its definition."""
    g = Glossary()
    g.register(
        GlossaryTerm(
            id=TermId('guest'),
            kind='actor',
            canonical='Guest',
            definition=Definition.literal('A person staying at the hotel.'),
        )
    )
    f = make_narration_filter(param_color_map={}, glossary=g)
    n = Narration(
        text='Guest',
        parts=(NarrationTermRef(term_id=TermId('guest'), display='Guest'),),
    )
    out = str(f(n))
    assert 'data-term-id="guest"' in out
    assert 'has-term-tip' in out
    assert 'A person staying at the hotel.' not in out

    report = ReportData(
        metadata=Metadata(
            project='p',
            timestamp='t',
            tools=(
                Tool(role='language', name='Python', version='3.14.0'),
                Tool(role='runner', name='pytest', version='9'),
                Tool(role='recorder', name='pytest-given', version='0.1'),
            ),
        ),
        scenarios=[],
        glossary=g,
    )
    glossary_data = app_data(report)['glossary']
    assert isinstance(glossary_data, dict)
    [term] = glossary_data['terms']
    assert term['canonical'] == 'Guest'
    assert term['definition_html'] == 'A person staying at the hotel.'


def test_a_term_ref_names_its_tooltip_its_card_and_its_change_where_given() -> None:
    n = Narration(
        text='Guest',
        parts=(NarrationTermRef(term_id=TermId('guest'), display='Guest'),),
    )

    def elsewhere(term_id: TermId) -> TermRefTarget:
        return TermRefTarget(
            tip=f'before:{term_id}', entry=f'removed:{term_id}', change='removed'
        )

    pointed = make_narration_filter(
        param_color_map={}, glossary=_glossary(), ref_targets=elsewhere
    )
    plain = make_narration_filter(param_color_map={}, glossary=_glossary())
    assert _term_ref_attributes(pointed(n)) == (
        'before:guest',
        'removed:guest',
        'removed',
    )
    assert _term_ref_attributes(plain(n)) == ('guest', None, None)


def _term_ref_attributes(html: str) -> tuple[str, str | None, str | None]:
    [tag] = re.findall(r'<span [^>]*data-term-id=[^>]*>', html)
    attributes = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
    return (
        attributes['data-term-id'],
        attributes.get('data-term-entry'),
        attributes.get('data-change'),
    )


def test_a_placeholder_takes_no_colour_without_a_colour_map() -> None:
    n = Narration(
        text='pays {amount}',
        parts=(
            NarrationLiteral(value='pays '),
            NarrationPlaceholder(name='amount', column_id=ColumnId('amount')),
        ),
    )
    out = str(make_narration_filter(param_color_map=None, glossary=None)(n))
    assert 'data-subst="amount"' in out
    assert 'param-color' not in out


def test_narration_filter_handles_term_ref_with_no_glossary_match() -> None:
    g = _glossary()
    f = make_narration_filter(param_color_map={}, glossary=g)
    n = Narration(
        text='X',
        parts=(NarrationTermRef(term_id=TermId('missing'), display='X'),),
    )
    out = str(f(n))
    assert 'X' in out
    assert 'term-ref' not in out


def test_narration_filter_with_no_glossary_falls_back_to_plain_text() -> None:
    """When the renderer is invoked with glossary=None (e.g. no glossary
    declared), NarrationTermRef still renders as escaped text."""
    f = make_narration_filter(param_color_map={}, glossary=None)
    n = Narration(
        text='X',
        parts=(NarrationTermRef(term_id=TermId('guest'), display='Guest'),),
    )
    out = str(f(n))
    assert 'Guest' in out
    assert 'term-ref' not in out


# ---------------------------------------------------------------------------
# clause_part filter
# ---------------------------------------------------------------------------


def test_clause_part_filter_actor_term_ref():
    g = Glossary()
    g.register(GlossaryTerm(id=TermId('guest'), kind='actor', canonical='Guest'))
    f = make_clause_part_filter(g)
    out = str(f(NarrationTermRef(term_id=TermId('guest'), display='Alice')))
    assert 'term-ref-actor' in out
    assert 'Alice' in out


def test_clause_part_filter_object_term_ref():
    g = Glossary()
    g.register(GlossaryTerm(id=TermId('room'), kind='object', canonical='Room'))
    f = make_clause_part_filter(g)
    out = str(f(NarrationTermRef(term_id=TermId('room'), display='Room')))
    assert 'term-ref-object' in out


def test_clause_part_filter_unknown_term_ref_falls_back():
    f = make_clause_part_filter(Glossary())  # empty glossary
    out = str(f(NarrationTermRef(term_id=TermId('missing'), display='X')))
    assert 'term-ref-unknown' in out


def test_clause_part_filter_activity_term_ref_renders_activity_class():
    g = Glossary()
    g.register(GlossaryTerm(id=TermId('search'), kind='activity', canonical='search'))
    f = make_clause_part_filter(g)
    out = str(f(NarrationTermRef(term_id=TermId('search'), display='searches')))
    assert 'term-ref-activity' in out
    assert 'searches' in out


def test_clause_part_filter_word_renders_clause_word_class():
    f = make_clause_part_filter(None)
    out = str(f(NarrationLiteral(value='for')))
    assert 'clause-word' in out
    assert 'for' in out


# ---------------------------------------------------------------------------
# stories coverage rollup computed in render_html
# ---------------------------------------------------------------------------


def test_render_with_story_computes_coverage_maps(tmp_path: Path) -> None:
    """render_html executes the stories-coverage rollup (lines 85, 90-107)
    when at least one scenario binds a story and the report has that story."""
    payload = {
        'glossary': {
            'terms': [
                {
                    'id': 'guest',
                    'kind': 'actor',
                    'canonical': 'Guest',
                    'definition': None,
                },
                {
                    'id': 'search',
                    'kind': 'activity',
                    'canonical': 'search',
                    'definition': None,
                },
                {
                    'id': 'room',
                    'kind': 'object',
                    'canonical': 'Room',
                    'definition': None,
                },
            ]
        },
        'stories': [
            {
                'id': 'book-a-room',
                'title': 'Book a Room',
                'sentences': [
                    {
                        'id': 1,
                        'clauses': [
                            {
                                'parts': [
                                    {
                                        'term_id': 'guest',
                                        'display': 'Guest',
                                    },
                                    {
                                        'term_id': 'search',
                                        'display': 'searches',
                                    },
                                    {
                                        'term_id': 'room',
                                        'display': 'Room',
                                    },
                                ]
                            }
                        ],
                    }
                ],
            }
        ],
        'scenarios': [
            {
                'id': 'test.py::test_book',
                'narration': _narration('Book a room'),
                'suite': ['mod'],
                'slug': 'test.py::test_book',
                'tags': [],
                'status': 'passed',
                'duration_ms': 5,
                'steps': [
                    {
                        'phase': 'when',
                        'narration': _narration(
                            'Guest searches Room',
                            [
                                {
                                    'term_id': 'guest',
                                    'display': 'Guest',
                                },
                                {'value': ' '},
                                {
                                    'term_id': 'search',
                                    'display': 'searches',
                                },
                                {'value': ' '},
                                {
                                    'term_id': 'room',
                                    'display': 'Room',
                                },
                            ],
                        ),
                        'children': [],
                        'attachments': [],
                    }
                ],
                'parameters': None,
                'error': None,
                'story_ids': ['book-a-room'],
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert html_path.exists()
    assert 'Book a Room' in content


def test_render_emits_term_scenario_index_global(tmp_path: Path) -> None:
    payload = {
        'glossary': {
            'terms': [
                {
                    'id': 'guest',
                    'kind': 'actor',
                    'canonical': 'Guest',
                    'definition': None,
                    'source': None,
                },
            ],
        },
        'scenarios': [
            {
                'id': 'test.py::test_x',
                'narration': _narration('My Scenario'),
                'suite': ['m'],
                'slug': 'test.py::test_x',
                'tags': [],
                'status': 'passed',
                'duration_ms': 1,
                'steps': [
                    {
                        'phase': 'when',
                        'narration': _narration(
                            'Guest',
                            [
                                {'term_id': 'guest', 'display': 'Guest'},
                            ],
                        ),
                        'children': [],
                        'attachments': [],
                    }
                ],
                'parameters': None,
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert embedded_app_data(content)['term_scenarios'] == {
        'guest': ['test.py::test_x']
    }
    assert 'data-scenario-id="test.py::test_x"' in content


def test_render_round_trips_glossary_through_serde(tmp_path: Path) -> None:
    """The full pipeline — typed ReportData → report_to_dict → JSON → renderer
    — must preserve the Glossary so term refs render as kind-colored words, not as
    silent escape() fallbacks."""
    g = Glossary()
    g.register(GlossaryTerm(id=TermId('guest'), kind='actor', canonical='Guest'))
    g.register(GlossaryTerm(id=TermId('search'), kind='activity', canonical='search'))
    g.register(GlossaryTerm(id=TermId('room'), kind='object', canonical='Room'))
    story = Story(
        id=StoryId('book-a-room'),
        title='Book a Room',
        sentences=(
            Sentence(
                id=SentenceId(1),
                clauses=(
                    Clause(
                        parts=(
                            NarrationTermRef(term_id=TermId('guest'), display='Guest'),
                            NarrationTermRef(
                                term_id=TermId('search'), display='searches'
                            ),
                            NarrationTermRef(term_id=TermId('room'), display='Room'),
                        )
                    ),
                ),
            ),
        ),
    )
    scenario = Scenario(
        id=NodeId('test_book.py::test_x'),
        slug='book/x',
        narration=Narration(text='Book a room'),
        suite=['m'],
        steps=[
            Step(
                phase='when',
                narration=Narration(
                    text='Guest searches',
                    parts=(
                        NarrationTermRef(term_id=TermId('guest'), display='Guest'),
                        NarrationLiteral(value=' '),
                        NarrationTermRef(term_id=TermId('search'), display='searches'),
                    ),
                ),
            )
        ],
        story_ids=(story.id,),
    )
    report = ReportData(
        metadata=Metadata(
            project='p',
            timestamp='t',
            tools=(
                Tool(role='language', name='Python', version='3.14.0'),
                Tool(role='runner', name='pytest', version='9'),
                Tool(role='recorder', name='pytest-given', version='0.1'),
            ),
        ),
        scenarios=[scenario],
        stories=[story],
        glossary=g,
    )

    serialized = report_to_dict(report)
    rt = report_from_dict(serialized)
    assert rt.glossary is not None
    assert {t.id for t in rt.glossary.terms} == {'guest', 'search', 'room'}

    html_path = tmp_path / 'report.html'
    render_html(rt, html_path)
    content = html_path.read_text(encoding='utf-8')
    assert 'term-ref-actor' in content
    assert 'term-ref-activity' in content


def test_render_glossary_all_uncategorized_hides_kind_ui(tmp_path: Path) -> None:
    """When every term is uncategorized, the kind machinery is pure noise:
    no 'Show kinds' sidebar section and no 'Uncategorized' kind header. The
    terms themselves still render as a flat list."""
    payload = {
        'glossary': {
            'terms': [
                {'id': 'widget', 'kind': None, 'canonical': 'Widget'},
                {'id': 'gadget', 'kind': None, 'canonical': 'Gadget'},
            ],
        },
        'scenarios': [],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    # Kind filter section is gone.
    assert 'Show kinds' not in content
    # The 'Uncategorized' kind header is gone.
    assert 'kind-title kind-kindless' not in content
    # But the terms still render.
    assert 'Widget' in content
    assert 'Gadget' in content


def test_render_glossary_with_categorized_terms_keeps_kind_ui(tmp_path: Path) -> None:
    """When at least one term is categorized, the kind machinery stays: the
    'Show kinds' sidebar section and the 'Uncategorized' header for the
    remaining kindless terms both render."""
    payload = {
        'glossary': {
            'terms': [
                {'id': 'guest', 'kind': 'actor', 'canonical': 'Guest'},
                {'id': 'widget', 'kind': None, 'canonical': 'Widget'},
            ],
        },
        'scenarios': [],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert 'Show kinds' in content
    assert 'kind-title kind-kindless' in content
    # The header breakdown still names the kinds.
    assert '1 actor' in content
    assert '1 uncategorized' in content


def test_render_glossary_all_uncategorized_header_omits_kind_breakdown(
    tmp_path: Path,
) -> None:
    """With every term uncategorized, the header context collapses to just the
    term count — the '0 actors · 0 work objects · 0 activities · N uncategorized'
    breakdown is noise and is dropped."""
    payload = {
        'glossary': {
            'terms': [
                {'id': 'widget', 'kind': None, 'canonical': 'Widget'},
                {'id': 'gadget', 'kind': None, 'canonical': 'Gadget'},
            ],
        },
        'scenarios': [],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    assert '2 terms' in content
    # These phrases only ever appear in the header breakdown.
    assert '0 actor' not in content
    assert 'work object' not in content
    assert 'uncategorized' not in content


def test_render_emits_short_scenario_slug_anchor_and_global(tmp_path: Path) -> None:
    payload = {
        'scenarios': [
            {
                'id': 'pkg/test_booking.py::test_make',
                'narration': _narration('Make a booking'),
                'suite': ['test_booking'],
                'slug': 'booking/make',
                'tags': [],
                'status': 'passed',
                'duration_ms': 1,
                'steps': [],
                'parameters': None,
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    # The copy button carries the scenario's slug, not its ID.
    assert 'scenario=booking/make' in content
    assert 'scenario=pkg/test_booking.py::test_make' not in content
    # The app data resolves the slug, and the ID itself, to the scenario.
    names = embedded_app_data(content)['scenario_names']
    assert names['booking/make'] == 'pkg/test_booking.py::test_make'
    assert names['pkg/test_booking.py::test_make'] == 'pkg/test_booking.py::test_make'


# ---------------------------------------------------------------------------
# render_html accepts a ReportData model directly
# ---------------------------------------------------------------------------


def test_render_html_accepts_report_data(tmp_path: Path) -> None:
    report = _report({'metadata': {'project': 'from-model'}})
    html_path = tmp_path / 'report.html'
    render_html(report, html_path)
    assert 'from-model' in html_path.read_text(encoding='utf-8')


# ---------------------------------------------------------------------------
# Alpine expression injection
#
# Alpine compiles a directive's *decoded* attribute text as JavaScript, so
# HTML-escaping a `'` to `&#39;` does not keep it out of the expression -- the
# parser hands the decoded `'` straight to `new Function`. Report data must
# therefore never be interpolated into an Alpine expression; it goes in a
# `data-*` attribute that the expression reads via `$el.dataset.*`.
#
# This asserts the property, not the markup: it names no element, class, or
# attribute, so it survives template restructuring and only fails if a value
# from the report reaches a directive as code.


_BREAKOUT = "'),__pwned(),('"


def _alpine_directive_values(html: str) -> list[tuple[str, str]]:
    """Every (name, decoded value) pair for attributes Alpine evaluates as JS."""
    found: list[tuple[str, str]] = []

    class _Collect(HTMLParser):
        def handle_starttag(
            self, tag: str, attrs: list[tuple[str, str | None]]
        ) -> None:
            for name, value in attrs:
                if value and name.startswith(('@', ':', 'x-')):
                    found.append((name, value))

    _Collect().feed(html)
    return found


def test_report_data_never_lands_in_an_alpine_expression(tmp_path: Path) -> None:
    """Every string the report model carries into a directive-bearing element,
    poisoned with a payload that closes a JS string literal and calls out."""
    report = _report(
        {
            'metadata': {'project': f'proj{_BREAKOUT}'},
            'scenarios': [
                {
                    'id': f'test_a.py::test_b[{_BREAKOUT}]',
                    'narration': _narration('a scenario'),
                    'suite': ['test_a'],
                    'slug': f'test_a.py::test_b[{_BREAKOUT}]',
                    'tags': [f'tag{_BREAKOUT}'],
                    'status': 'passed',
                    'steps': [],
                    'parameters': {
                        'columns': [
                            {
                                'id': f'param{_BREAKOUT}',
                                'name': f'param{_BREAKOUT}',
                                'kind': 'param',
                            },
                            {
                                'id': f'derived{_BREAKOUT}',
                                'name': f'derived{_BREAKOUT}',
                                'kind': 'derived',
                            },
                            {
                                'id': f'attachment{_BREAKOUT}',
                                'name': f'attachment{_BREAKOUT}',
                                'kind': 'attachment',
                            },
                        ],
                        'cases': [
                            {
                                'id': '11',
                                'node_id': 't.py::test_x[11]',
                                'values': [
                                    'v',
                                    'd',
                                    {
                                        'label': f'att{_BREAKOUT}',
                                        'content': 'payload',
                                        'content_type': 'text',
                                    },
                                ],
                                'status': 'passed',
                                'custom_id': False,
                            }
                        ],
                    },
                    'story_ids': [f'story{_BREAKOUT}'],
                    'pins': [
                        {
                            'story_id': f'story{_BREAKOUT}',
                            'sentence_id': 1,
                        }
                    ],
                }
            ],
            'stories': [
                {
                    'id': f'story{_BREAKOUT}',
                    'title': 'a story',
                    'sentences': [
                        {
                            'id': 1,
                            'clauses': [{'parts': [{'value': 'does a thing'}]}],
                        }
                    ],
                }
            ],
            'glossary': {
                'terms': [
                    {
                        'id': f'term{_BREAKOUT}',
                        'kind': 'actor',
                        'canonical': 'A Term',
                        'definition': {
                            'text': 'a definition',
                            'parts': [{'value': 'a definition'}],
                        },
                    }
                ]
            },
        }
    )
    html_path = tmp_path / 'report.html'
    render_html(report, html_path)
    html = html_path.read_text(encoding='utf-8')

    # The payload must survive somewhere -- otherwise the poisoning silently
    # missed and the assertion below would pass for the wrong reason.
    assert '__pwned' in html
    offenders = [
        f'{name}="{value}"'
        for name, value in _alpine_directive_values(html)
        if '__pwned' in value
    ]
    assert not offenders, 'report data reached an Alpine expression: ' + '; '.join(
        offenders
    )


# ---------------------------------------------------------------------------
# typed parameter-table columns
# ---------------------------------------------------------------------------


def test_param_color_map_skips_attachment_columns() -> None:
    """An attachment column needs no value color, so it is excluded from the
    color map even while its sibling param column still gets one."""
    scenario = Scenario(
        id=NodeId('t.py::test_brew'),
        narration=Narration(text='brew'),
        suite=['t'],
        parameters=ParameterTable(
            columns=[
                ParameterColumn(id='cup_size', name='cup_size', kind='param'),
                ParameterColumn(
                    id='attachment:0', name='machine state', kind='attachment'
                ),
            ],
            cases=[],
        ),
    )
    color_map = build_param_color_map([scenario])
    assert color_map == {'cup_size': 0}


def test_a_disambiguated_columns_token_takes_its_own_columns_color(
    tmp_path: Path,
) -> None:
    """The palette is keyed on the column *name*, so a token naming the column
    it points at reads the header's color. A token still carrying the bare
    expression would take the first `price` column's color while sitting under
    the second one's header."""
    report = _report(
        {
            'scenarios': [
                {
                    'id': 't.py::test_brew',
                    'narration': _narration('brew'),
                    'suite': ['t'],
                    'slug': 't.py::test_brew',
                    'status': 'passed',
                    'steps': [
                        {
                            'phase': 'then',
                            'narration': {
                                'text': 'it costs {price #2}',
                                'parts': [
                                    {'value': 'it costs '},
                                    {'name': 'price #2', 'column_id': 'derived:1'},
                                ],
                            },
                        }
                    ],
                    'parameters': {
                        'columns': [
                            {'id': 'cup_size', 'name': 'cup_size', 'kind': 'param'},
                            {'id': 'derived:0', 'name': 'price', 'kind': 'derived'},
                            {'id': 'derived:1', 'name': 'price #2', 'kind': 'derived'},
                        ],
                        'cases': [
                            {
                                'id': '12',
                                'node_id': 't.py::test_x[12]',
                                'values': ['200', '2.0', '9.0'],
                                'custom_id': False,
                                'status': 'passed',
                            }
                        ],
                    },
                }
            ],
        }
    )
    html_path = tmp_path / 'report.html'
    render_html(report, html_path)
    html = html_path.read_text(encoding='utf-8')

    header = re.search(r'<th class="param-color-(\d+)" data-param="derived:1"', html)
    token = re.search(r'<span class="param-color-(\d+)" data-param="derived:1"', html)
    assert header is not None
    assert token is not None
    assert token.group(1) == header.group(1)


def test_render_prefers_the_title_over_the_project(tmp_path: Path) -> None:
    """`metadata.title`, when set, names the report in the browser tab;
    `metadata.project` stays the rootdir name for source-link `{project}`."""
    report = _report(
        {'metadata': {'project': 'pytest-given', 'title': 'Coffee Shop Example'}}
    )
    html_path = tmp_path / 'report.html'
    render_html(report, html_path)
    content = html_path.read_text(encoding='utf-8')
    assert '<title>Coffee Shop Example</title>' in content


def test_render_embeds_sentence_filter_data(tmp_path: Path) -> None:
    """The Scenarios view filters by sentence in the browser, so the page has to
    carry both directions as data: which sentences each scenario covers, and
    what each sentence says. Neither is derivable from the story markup, which
    only paints the sentence's prose as pills inside the Stories view."""
    payload = {
        'glossary': {
            'terms': [
                {'id': 'guest', 'kind': 'actor', 'canonical': 'Guest'},
                {'id': 'search', 'kind': 'activity', 'canonical': 'search'},
                {'id': 'room', 'kind': 'object', 'canonical': 'Room'},
            ],
        },
        'stories': [
            {
                'id': 'book-a-room',
                'title': 'Book a Room',
                'sentences': [
                    {
                        'id': 1,
                        'clauses': [
                            {
                                'parts': [
                                    {'term_id': 'guest', 'display': 'Carol'},
                                    {
                                        'term_id': 'search',
                                        'display': 'searches for',
                                    },
                                    {'term_id': 'room', 'display': 'Room'},
                                ]
                            }
                        ],
                    }
                ],
            }
        ],
        'scenarios': [
            {
                'id': 'test.py::test_x',
                'narration': _narration('Carol searches'),
                'suite': ['m'],
                'slug': 'test.py::test_x',
                'tags': [],
                'status': 'passed',
                'duration_ms': 0,
                'story_ids': ['book-a-room'],
                'steps': [
                    {
                        'phase': 'when',
                        'narration': _narration(
                            'Carol searches for a Room',
                            [
                                {'term_id': 'guest', 'display': 'Carol'},
                                {'value': ' '},
                                {
                                    'term_id': 'search',
                                    'display': 'searches for',
                                },
                                {'value': ' a '},
                                {'term_id': 'room', 'display': 'Room'},
                            ],
                        ),
                        'children': [],
                        'attachments': [],
                    }
                ],
                'parameters': None,
                'error': None,
            }
        ],
    }
    html_path = tmp_path / 'report.html'
    render_html(_report(payload), html_path)
    content = html_path.read_text(encoding='utf-8')
    app_data = embedded_app_data(content)
    assert app_data['scenario_sentences'] == {'test.py::test_x': {'book-a-room': [1]}}
    assert app_data['sentence_labels'] == {
        'book-a-room:1': 'Sentence 1: Carol searches for Room'
    }


def test_render_emits_the_configured_theme_as_the_document_default() -> None:
    """`data-theme-default` is the contract with the head script: it is the
    only place the configured theme reaches the page."""
    report = _report({})
    assert 'data-theme-default="dark"' in render_html_string(
        report, source_link_template=None, theme='dark'
    )
    assert 'data-theme-default="auto"' in render_html_string(
        report, source_link_template=None
    )


def _citable_report(report_url: str | None) -> ReportData:
    return ReportData(
        metadata=Metadata(
            project='p',
            timestamp='t',
            tools=(
                Tool(role='language', name='Python', version='3.14.0'),
                Tool(role='runner', name='pytest', version='9'),
                Tool(role='recorder', name='pytest-given', version='0'),
            ),
            report_url=report_url,
        ),
        scenarios=[
            Scenario(
                id=NodeId('t.py::test_pour'),
                narration=Narration(text='Pour'),
                suite=['m'],
                slug='pour/pour',
                tags=['spec/x'],
                parameters=ParameterTable(
                    columns=[ParameterColumn(id=param_id('x'), name='x', kind='param')],
                    cases=[
                        ParameterCase(
                            id=CaseId('water'),
                            node_id=NodeId('t.py::test_pour[water]'),
                            values=['1'],
                        )
                    ],
                ),
            )
        ],
    )


def test_a_report_url_puts_a_row_for_every_tag_at_each_level_in_the_page_data() -> None:
    url = 'https://example.org/report.html'
    data = embedded_app_data(render_html_string(_citable_report(url), None))
    citations = data['citations']
    assert citations['tag'] == {
        'spec': ['✅', 'tag=spec', 'spec', ' (1 ✅)'],
        'spec/x': ['✅', 'tag=spec/x', 'spec/x', ' (1 ✅)'],
    }
    assert citations['story'] == {}


def test_citation_data_carries_the_scenario_templates_once_and_a_row_per_card() -> None:
    report = _citable_report('https://example.org/report.html')
    data = embedded_app_data(render_html_string(report, None))
    citations = data['citations']
    index = CitationIndex.of(report)
    assert citations['templates'] == citation_templates(
        'https://example.org/report.html'
    )
    assert citations['scenario'] == [
        index.citation(Target('scenario', cited)).template_row()
        for cited in index.scenarios
    ]


def test_a_report_without_a_url_carries_no_citations() -> None:
    data = embedded_app_data(render_html_string(_citable_report(None), None))
    assert data['citations'] is None


def test_citation_data_carries_a_row_per_term() -> None:
    report = replace(
        _citable_report('https://example.org/report.html'),
        glossary=Glossary(
            terms=[GlossaryTerm(id=TermId('guest'), kind='actor', canonical='Guest')]
        ),
    )
    citations = embedded_app_data(render_html_string(report, None))['citations']
    assert citations['term'] == {
        'guest': ['🟠', 'view=glossary&term=guest', 'Guest', ' (no scenarios)']
    }


def test_a_grouped_scenarios_case_node_id_opens_it() -> None:
    data = embedded_app_data(render_html_string(_citable_report(None), None))
    assert data['scenario_names']['t.py::test_pour[water]'] == 't.py::test_pour'


def test_an_identity_opens_its_own_scenario_over_a_slug_spelled_the_same() -> None:
    # As `citations check` resolves it, so the page and the check agree.
    report = _citable_report(None)
    [pour] = report.scenarios
    other = replace(pour, id=NodeId('t.py::test_other'), slug='t.py::test_pour')
    data = embedded_app_data(
        render_html_string(replace(report, scenarios=[pour, other]), None)
    )
    assert data['scenario_names']['t.py::test_pour'] == 't.py::test_pour'


class _PhrasesParser(HTMLParser):
    """Each substitutable slot's two hover phrases, as a browser reads them."""

    def __init__(self) -> None:
        super().__init__()
        self.slots: list[tuple[str | None, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == 'span' and 'data-subst' in attributes:
            self.slots.append(
                (
                    attributes.get('data-true-phrase'),
                    attributes.get('data-false-phrase'),
                )
            )


def _slot_phrases(report: ReportData) -> list[tuple[str | None, str | None]]:
    parser = _PhrasesParser()
    parser.feed(render_html_string(report, source_link_template=None))
    return parser.slots


def _phrased_report(format_spec: str, true_text: str, false_text: str) -> ReportData:
    def step(rendered: str) -> CapturedStep:
        return CapturedStep(
            phase='given',
            narration=narration_of(
                (
                    NarrationLiteral(value='a step that '),
                    CapturedValue(
                        rendered=rendered, expression='pinned', format_spec=format_spec
                    ),
                )
            ),
        )

    ids = [NodeId('t.py::test_x[True]'), NodeId('t.py::test_x[False]')]
    cases = [
        captured(
            id=node_id,
            narration=Narration(text='x'),
            suite=['m'],
            status='passed',
            steps=[step(rendered)],
        )
        for node_id, rendered in zip(ids, [true_text, false_text], strict=True)
    ]
    param_info: ParamInfo = {
        node_id: ParamSpec(names=['pinned'], values=[value])
        for node_id, value in zip(ids, [True, False], strict=True)
    }
    return report_(*group_parametrized(cases, param_info), report_url=None)


def test_a_phrased_slot_carries_both_phrases_for_row_hover() -> None:
    report = _phrased_report('pins it|does not pin it', 'pins it', 'does not pin it')
    assert ('pins it', 'does not pin it') in _slot_phrases(report)


def test_a_plain_slot_carries_no_phrases() -> None:
    report = _phrased_report('', 'True', 'False')
    assert set(_slot_phrases(report)) == {(None, None)}


def test_a_phrase_survives_its_attribute_escaping() -> None:
    report = _phrased_report('"a" <b>|c & d', '"a" <b>', 'c & d')
    assert ('"a" <b>', 'c & d') in _slot_phrases(report)


def test_a_report_rebuilt_from_json_keeps_its_phrases() -> None:
    report = _phrased_report('pins it|does not pin it', 'pins it', 'does not pin it')
    rebuilt = report_from_dict(json.loads(json.dumps(report_to_dict(report))))
    assert _slot_phrases(rebuilt) == _slot_phrases(report)
    step = rebuilt.scenarios[0].steps[0]
    assert step.narration.text == 'a step that {pins it / does not pin it}'
    table = rebuilt.scenarios[0].parameters
    assert table is not None
    assert [case.values for case in table.cases] == [[True], [False]]


def test_the_search_box_finds_either_phrase_in_a_title() -> None:
    title = narration_from(Template('it {pinned:pins it|does not pin it}'))
    report = report_(
        Scenario(id=NodeId('t.py::test_x'), narration=title, suite=['m']),
        report_url=None,
    )
    scenarios = app_data(report)['scenarios']
    assert isinstance(scenarios, list)
    assert scenarios[0]['search_text'] == 'it {pins it / does not pin it}'


def test_the_search_box_matches_a_title_as_it_shows() -> None:
    narration = Narration(
        text='a **paid** `pay` for Guest in {room}',
        parts=(
            NarrationLiteral(value='a **paid** `pay` for '),
            NarrationTermRef(term_id=TermId('guest'), display='Guest'),
            NarrationLiteral(value=' in '),
            NarrationPlaceholder(name='room', column_id=param_id('room')),
        ),
    )
    report = ReportData(
        metadata=Metadata(
            project='p',
            timestamp='t',
            tools=(
                Tool(role='language', name='Python', version='3.14.0'),
                Tool(role='runner', name='pytest', version='9'),
                Tool(role='recorder', name='pytest-given', version='0'),
            ),
        ),
        scenarios=[
            Scenario(id=NodeId('t.py::test_x'), narration=narration, suite=['m'])
        ],
    )
    scenarios = app_data(report)['scenarios']
    assert isinstance(scenarios, list)
    assert scenarios[0]['search_text'] == 'a paid pay for Guest in {room}'


def test_app_data_carries_each_terms_section_key_and_plain_avoided_words() -> None:
    sectioned = (
        replace(term_('Guest'), section='People', avoid=('Customer (too broad)',)),
        replace(term_('Room'), section='other', avoid=('**Unit**', 'Flat')),
        replace(term_('Bill')),
    )
    data = app_data(report_(terms=sectioned))
    assert data['glossary'] is not None
    terms = {term['id']: term for term in data['glossary']['terms']}
    assert terms['guest']['section_key'] == 'People'
    assert terms['guest']['avoid'] == ['Customer']
    assert terms['room']['section_key'] == 'Other'
    assert terms['room']['avoid'] == ['Unit', 'Flat']
    assert terms['bill']['section_key'] == 'Other'
    assert terms['bill']['avoid'] == []


def test_app_data_has_no_section_key_in_an_unsectioned_glossary() -> None:
    data = app_data(report_(terms=(replace(term_('Guest'), section='Terms'),)))
    assert data['glossary'] is not None
    assert [term['section_key'] for term in data['glossary']['terms']] == [None]


def test_the_avoid_filter_renders_each_entry_as_written_joined_by_commas() -> None:
    term = replace(term_('Guest'), avoid=('**Customer** (too broad)', 'a <b>'))
    assert str(avoid_html(term)) == (
        '<strong>Customer</strong> (too broad), a &lt;b&gt;'
    )


def test_per_case_siblings_stay_distinct_in_every_reader() -> None:
    """Two per-case scenarios of one test share an `id`, so a reader keying on
    it would merge them: each reader keys on the scenario identity."""
    before = delta_report(
        delta_scn('t.py::test_y[hot]', 'Brew'), delta_scn('t.py::test_y[iced]', 'Brew')
    )
    after = delta_report(
        delta_scn('t.py::test_y[hot]', 'Brew'), delta_scn('t.py::test_y[iced]', 'Brew')
    )
    identities = ['t.py::test_y[hot]', 't.py::test_y[iced]']

    page = app_data(after)['scenarios']
    assert isinstance(page, list)
    assert [entry['id'] for entry in page] == identities
    assert list(CitationIndex.of(after).scenarios) == identities
    markdown = render_md(after)
    assert '## ✓ Brew \\[hot\\]' in markdown
    assert '## ✓ Brew \\[iced\\]' in markdown
    delta = built_delta(before, after)
    assert [(pair.before, pair.after) for pair in delta.unchanged] == [
        (identity, identity) for identity in identities
    ]
