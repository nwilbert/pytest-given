from collections.abc import Callable
from pathlib import Path
from string import templatelib
from typing import Annotated, Any, cast

import pytest

from pytest_given import Glossary, given, scenario, then, when, when_then
from pytest_given.capture.file_glossary import TableGlossary
from pytest_given.capture.template import (
    Template,
    narration_from,
    parse_tstring,
    resolve_template_parts,
)
from pytest_given.markdown import CodeSpan, PlainSpan
from pytest_given.model import (
    CapturedTermRef,
    CapturedValue,
    Narration,
    NarrationLiteral,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    PytestGivenError,
    TermId,
    captured_placeholder,
    narration_text,
    read_narration,
)
from tests.ubiquitous_language import pg


def test_narration_from_passes_through_narration() -> None:
    """A pre-rendered Narration (an eager glossary-t-string scenario title)
    flows through unchanged, without a second parse."""
    narration = Narration(text='hi', parts=(NarrationLiteral(value='hi'),))
    assert narration_from(narration) is narration


def test_template_parses_literal_only() -> None:
    t = Template('hello world')
    assert t.template == 'hello world'
    assert t.parts == (NarrationLiteral(value='hello world'),)


@scenario(
    'A `Template` parses a bare placeholder',
    tags=['parametrization'],
)
def test_template_parses_single_placeholder() -> None:
    with given('a deferred `Template` with one placeholder'):
        source = 'Brew {cup_size} ml'
    with when('the template is parsed'):
        t = Template(source)
    with then(t'it splits into literal and placeholder {pg["narration"]} parts'):
        assert t.parts == (
            NarrationLiteral(value='Brew '),
            captured_placeholder(
                name='cup_size', column_id='cup_size', format_spec='', conversion=None
            ),
            NarrationLiteral(value=' ml'),
        )


def test_template_parses_format_spec_and_conversion() -> None:
    t = Template('n={n:03d} r={obj!r}')
    assert t.parts == (
        NarrationLiteral(value='n='),
        captured_placeholder(
            name='n', column_id='n', format_spec='03d', conversion=None
        ),
        NarrationLiteral(value=' r='),
        captured_placeholder(
            name='obj', column_id='obj', format_spec='', conversion='r'
        ),
    )


def _rendered(template: Template, mapping: dict[str, object]) -> str:
    """A Template rendered the way production renders one: its placeholders
    resolved against a mapping, then the text read off the resulting parts."""
    return narration_text(resolve_template_parts(template.parts, mapping))


def test_template_get_identifiers() -> None:
    t = Template('a {x} b {y} c {x}')
    assert t.get_identifiers() == ['x', 'y', 'x']


@scenario(
    'A `Template` substitutes parametrize values',
    tags=['parametrization'],
)
def test_template_substitute_basic() -> None:
    with given('a `Template` referencing a parametrize column'):
        template = Template('Brew {cup_size} ml')
    with when('a parametrize value is substituted in'):
        rendered = _rendered(template, {'cup_size': 200})
    with then('the placeholder is filled with that value'):
        assert rendered == 'Brew 200 ml'


def test_template_substitute_with_format_spec() -> None:
    assert _rendered(Template('n={n:03d}'), {'n': 7}) == 'n=007'


def test_template_substitute_with_conversion() -> None:
    assert _rendered(Template('r={obj!r}'), {'obj': 'hi'}) == "r='hi'"


def test_template_substitute_missing_key_raises() -> None:
    with pytest.raises(KeyError, match='cup_size'):
        _rendered(Template('Brew {cup_size} ml'), {})


def test_template_escape_braces_round_trip() -> None:
    assert _rendered(Template('escaped {{name}} literal'), {}) == (
        'escaped {name} literal'
    )


def test_template_reads_a_span_across_escaped_braces() -> None:
    narration = narration_from(Template('use `{{name}}` here'))
    assert read_narration(narration) == [
        PlainSpan('use '),
        CodeSpan('{name}'),
        PlainSpan(' here'),
    ]


def test_template_unclosed_brace_refuses_with_a_given_error() -> None:
    """A brace left open is an authoring mistake like any other `Template`
    refuses at construction time, and those refusals are `PytestGivenError` —
    not a stdlib ValueError escaping the format parser."""
    with pytest.raises(PytestGivenError, match='cannot read'):
        Template('a {cup_size')


@scenario(
    t'Identical {pg["boolean phrase"].s} are refused, since the {pg["step"]} would '
    t'read the same in every row',
    tags=['spec/boolean-phrases', 'validation'],
)
def test_template_refuses_identical_phrases_with_no_value_bound() -> None:
    with given('a text with the same phrase on both sides of its format spec'):
        text = 'it {flag:a|a}'
    with (
        when_then(
            'a `Template` is created from it, with no value bound',
            'a `PytestGivenError` quotes the spec',
        ),
        pytest.raises(PytestGivenError, match=r'a\|a'),
    ):
        Template(text)


def test_template_keeps_a_phrase_spec_on_its_placeholder() -> None:
    part = Template('it {flag:a|b}').parts[1]
    assert isinstance(part, NarrationPlaceholder)
    assert (part.name, part.format_spec) == ('flag', 'a|b')


@scenario(
    'A `Template` accepts bare identifiers only',
    tags=['parametrization', 'validation'],
)
@pytest.mark.parametrize(
    'text',
    ['count={obj.attr}', '{d[key]}', '{x + 1}'],
    ids=['attribute', 'indexing', 'expression'],
)
def test_a_template_accepts_bare_identifiers_only(
    text: Annotated[str, given(Template('the placeholder {text}'))],
) -> None:
    with (
        when_then(
            'a `Template` is built from it',
            'a PytestGivenError says bare identifiers only',
        ),
        pytest.raises(PytestGivenError, match='only supports bare identifiers'),
    ):
        Template(text)


def test_parse_tstring_literal_only() -> None:
    cup_size = 200  # noqa: F841
    parts = parse_tstring(t'just a label')
    rendered = narration_text(parts)
    assert rendered == 'just a label'
    assert parts == (NarrationLiteral(value='just a label'),)


@scenario(
    'A t-string interpolation records its rendered value and its expression',
)
def test_parse_tstring_single_interpolation() -> None:
    with given('a t-string step with one interpolated value'):
        cup_size = 200
    with when('the t-string is parsed at runtime'):
        parts = parse_tstring(t'a {cup_size} ml cup')
        rendered = narration_text(parts)
    with then(t'the interpolation becomes a {pg["narration"]} value part'):
        assert rendered == 'a 200 ml cup'
        assert parts == (
            NarrationLiteral(value='a '),
            CapturedValue(
                rendered='200', expression='cup_size', format_spec='', conversion=None
            ),
            NarrationLiteral(value=' ml cup'),
        )


def test_parse_tstring_format_spec() -> None:
    n = 7
    parts = parse_tstring(t'n={n:03d}')
    rendered = narration_text(parts)
    assert rendered == 'n=007'
    assert parts == (
        NarrationLiteral(value='n='),
        CapturedValue(
            rendered='007', expression='n', format_spec='03d', conversion=None
        ),
    )


def test_parse_tstring_conversion() -> None:
    obj = 'hi'
    parts = parse_tstring(t'r={obj!r}')
    rendered = narration_text(parts)
    assert rendered == "r='hi'"
    assert parts == (
        NarrationLiteral(value='r='),
        CapturedValue(
            rendered="'hi'", expression='obj', format_spec='', conversion='r'
        ),
    )


def test_parse_tstring_consecutive_interpolations() -> None:
    a = 1
    b = 2
    parts = parse_tstring(t'{a}{b}')
    rendered = narration_text(parts)
    assert rendered == '12'
    assert parts == (
        CapturedValue(rendered='1', expression='a', format_spec='', conversion=None),
        CapturedValue(rendered='2', expression='b', format_spec='', conversion=None),
    )


@scenario(
    'A t-string can interpolate an arbitrary expression',
)
def test_parse_tstring_expression() -> None:
    with given('a t-string step interpolating a computed expression'):
        price = 10
    with when('the t-string is parsed'):
        parts = parse_tstring(t'cost: {price * 1.2}')
        rendered = narration_text(parts)
    with then('it renders the result, its value part recording the full expression'):
        assert rendered == 'cost: 12.0'
        assert parts[1] == CapturedValue(
            rendered='12.0', expression='price * 1.2', format_spec='', conversion=None
        )


def test_parse_tstring_accepts_templatelib_template() -> None:
    """Sanity check: the input type is string.templatelib.Template."""
    cup_size = 200
    tpl = t'{cup_size}'
    assert isinstance(tpl, templatelib.Template)
    rendered = narration_text(parse_tstring(tpl))
    assert rendered == '200'


# --- Task 5.1: glossary handles emit NarrationTermRef ---


@pytest.fixture
def glossary() -> Glossary:
    g = Glossary()
    g.actor('Guest', definition='')
    g.work_object('Room', definition='')
    g.activity('search', definition='')
    return g


@scenario(
    t'A {pg["handle"]} in a t-string becomes a {pg["term ref"]} showing what '
    t'it was called with',
)
@pytest.mark.parametrize(
    ('name', 'called_with', 'term_id', 'display'),
    [
        ('Guest', None, 'guest', 'Guest'),
        ('Guest', 'Alice', 'guest', 'Alice'),
        ('Room', None, 'room', 'Room'),
        ('Room', 'Deluxe Suite', 'room', 'Deluxe Suite'),
        ('search', None, 'search', 'search'),
        ('search', 'searches for', 'search', 'searches for'),
    ],
)
def test_a_tstring_term_ref_shows_what_its_handle_was_called_with(
    glossary: Glossary,
    name: str,
    called_with: str | None,
    term_id: str,
    display: str,
) -> None:
    with given(t'the {name} handle from the glossary, called with {called_with}'):
        term = glossary[name]
        handle = term(called_with) if called_with else term
    with when('the handle is interpolated into a t-string step'):
        parts = parse_tstring(t'they meet {handle}')
    with then(t'the step carries one {pg["term ref"]}, to {term_id}'):
        [term_ref] = [part for part in parts if isinstance(part, NarrationTermRef)]
        assert term_ref.term_id == term_id
    with then(t'it shows {display}'):
        assert term_ref.display == display


def test_tstring_with_plain_value_still_emits_narration_value(
    glossary: Glossary,
) -> None:
    name = 'Alice'
    parts = parse_tstring(t'hi {name}')
    assert any(isinstance(p, NarrationValue) for p in parts)


def test_tstring_rendered_text_uses_display_for_term_refs(glossary: Glossary) -> None:
    guest = glossary.actor('Guest')
    text = narration_text(parse_tstring(t'the {guest("Alice")} arrives'))
    assert text == 'the Alice arrives'


# --- Task 5.3: expression field populated ---


def test_tstring_with_term_ref_populates_expression(glossary: Glossary) -> None:
    guest = glossary.actor('Guest')
    parts = parse_tstring(t'a {guest} arrives')
    ref = next(p for p in parts if isinstance(p, NarrationTermRef))
    assert ref.expression == 'guest'


@scenario(
    t'A {pg["term ref"]} may not carry a format spec',
    tags=['validation'],
)
def test_tstring_term_ref_with_format_spec_raises(glossary: Glossary) -> None:
    with given(t'an {pg["actor"]} handle interpolated with a format spec'):
        guest = glossary.actor('Guest')
    with (
        when_then(
            'the t-string is parsed',
            t'a PytestGivenError says a {pg["term ref"]} takes no format spec',
        ),
        pytest.raises(PytestGivenError, match='format spec or conversion'),
    ):
        parse_tstring(t'hi {guest:>10}')


def test_tstring_term_ref_with_conversion_raises(glossary: Glossary) -> None:
    guest = glossary.actor('Guest')
    with pytest.raises(PytestGivenError, match='format spec or conversion'):
        parse_tstring(t'hi {guest!r}')


def test_tstring_term_ref_instance_with_format_spec_raises(glossary: Glossary) -> None:
    guest = glossary.actor('Guest')
    with pytest.raises(PytestGivenError, match='format spec or conversion'):
        parse_tstring(t'hi {guest("Alice"):>10}')


# --- Deferred-kind terms in t-strings ---

_FILE_GLOSSARY_MD = (
    '| Term | Meaning |\n|---|---|\n| Guest | A person. |\n| Room | A room. |\n'
)


@pytest.fixture
def file_glossary(tmp_path: Path) -> TableGlossary:
    path = tmp_path / 'G.md'
    path.write_text(_FILE_GLOSSARY_MD, encoding='utf-8')
    return TableGlossary(path)


@scenario(
    t'A {pg["markdown glossary"]} handle works in a t-string {pg["step"]}',
)
def test_tstring_with_file_term_handle_emits_term_ref(
    file_glossary: TableGlossary,
) -> None:
    with given(t'a {pg["term"]} from a {pg["markdown glossary"]}'):
        guest = file_glossary['Guest']
    with when('it is interpolated into a t-string step'):
        parts = parse_tstring(t'a {guest} arrives')
    with then(t'the step carries a single {pg["term ref"]}'):
        term_refs = [p for p in parts if isinstance(p, NarrationTermRef)]
        assert len(term_refs) == 1
        assert term_refs[0].term_id == 'guest'
        assert term_refs[0].display == 'Guest'


def test_tstring_with_file_term_instance_emits_term_ref_with_override_display(
    file_glossary: TableGlossary,
) -> None:
    guest = file_glossary['Guest']
    parts = parse_tstring(t'{guest("Alice")} books a room')
    term_refs = [p for p in parts if isinstance(p, NarrationTermRef)]
    assert len(term_refs) == 1
    assert term_refs[0].term_id == 'guest'
    assert term_refs[0].display == 'Alice'


def test_resolve_template_parts_rejects_a_part_template_cannot_produce() -> None:
    # Template parses only literals and placeholders; anything else reaching
    # here is a bug, and the asserts say so rather than dropping the part.
    ref = CapturedTermRef(term_id=TermId('guest'), display='Guest', expression='g')
    with pytest.raises(AssertionError):
        resolve_template_parts([ref], {})
    with pytest.raises(AssertionError):
        resolve_template_parts([cast(Any, object())], {})


@scenario(
    t'A span holding a value, a placeholder or a {pg["term ref"]} is refused',
    tags=['validation'],
)
def test_a_span_holding_a_value_is_refused(glossary: Glossary) -> None:
    with given(
        t'a code span around a t-string value, bold around a {pg["term ref"]} '
        t'and italics around a `Template` placeholder'
    ):
        command = 'check'
        guest = glossary.actor('Guest')
        code_span = t'`pytest-given citations {command}` runs'
        bold = t'**{guest}** books'
        italics = 'a *{size}* cup'
    with when('the narration of each is built'):
        refusals = [
            _refusal(narration_from, code_span),
            _refusal(narration_from, bold),
            _refusal(Template, italics),
        ]
    with then('each is refused, naming the part its span holds'):
        assert '{command} in a code span' in refusals[0]
        assert '{guest} in bold' in refusals[1]
        assert '{size} in italics' in refusals[2]
    with then('each says the span would not render'):
        assert all('span would not render' in refusal for refusal in refusals)


def _refusal[T](build: Callable[[T], object], text: T) -> str:
    with pytest.raises(PytestGivenError) as refusal:
        build(text)
    return str(refusal.value)


def test_a_tstring_title_refuses_a_span_around_a_value() -> None:
    nights = 3
    with pytest.raises(PytestGivenError, match=r'\{nights\} in a code span'):
        scenario(t'Stays `{nights}` nights')


def test_a_refusal_names_the_part_as_written() -> None:
    width = 'wide'
    with pytest.raises(PytestGivenError, match=r'\{width!r:>8\} in bold'):
        narration_from(t'**{width!r:>8}** cup')
    with pytest.raises(PytestGivenError, match=r'\{size:>5\} in italics'):
        Template('a *{size:>5}* cup')


@pytest.mark.parametrize('text', [3, None, lambda: 'a cup'])
def test_a_text_that_is_no_text_is_refused(text):
    """The schema would refuse the finished report without naming the step."""
    with pytest.raises(PytestGivenError, match='a string, a t-string or a Template'):
        narration_from(text)
