from collections.abc import Callable
from pathlib import Path
from string import templatelib

import pytest

from pytest_given import Glossary, case, given, scenario, then, when, when_then
from pytest_given.capture.file_glossary import TableGlossary
from pytest_given.capture.template import (
    DeferredText,
    deferred_text,
    narration_from,
    parse_tstring,
    title_narration,
)
from pytest_given.model import (
    CapturedValue,
    Narration,
    NarrationLiteral,
    NarrationTermRef,
    NarrationValue,
    PytestGivenError,
    captured_placeholder,
    narration_text,
)
from tests.ubiquitous_language import pg


def test_narration_from_passes_through_narration() -> None:
    """A pre-rendered Narration (an eager glossary-t-string scenario title)
    flows through unchanged, without a second parse."""
    narration = Narration(text='hi', parts=(NarrationLiteral(value='hi'),))
    assert narration_from(narration) is narration


def _deferred(function: Callable[..., templatelib.Template]) -> DeferredText:
    deferred = deferred_text(function)
    assert deferred is not None
    return deferred


@scenario(
    t'A {pg["scenario title"]} can hold a parametrize argument and a {pg["term ref"]}',
    tags=['parametrization', 'spec/lambda-text'],
)
def test_a_title_holds_a_parametrize_argument_and_a_term_ref(
    glossary: Glossary,
) -> None:
    with given(t'the {pg["term"]} Guest of a {pg["glossary"]}'):
        guest = glossary['Guest']
    with when(
        t'a {pg["scenario"]} is titled with a t-string over `case.nights` that also '
        t'names the {pg["term"]}'
    ):
        parts = scenario(t'{guest} stays {case.nights:02d} nights').title.parts
    with then(t'the title starts with the {pg["term ref"]}'):
        assert isinstance(parts[0], NarrationTermRef)
        assert parts[0].display == 'Guest'
    with then('it keeps a slot for `nights`, to be filled from the parametrize column'):
        assert parts[2] == captured_placeholder(
            name='nights', column_id='nights', format_spec='02d'
        )


@scenario(
    t'A {pg["scenario title"]} takes a parametrize argument on its own, not in an '
    t'expression',
    tags=['parametrization', 'spec/lambda-text', 'validation'],
)
@pytest.mark.parametrize(
    'written',
    [
        '{case.room.name}',
        '{case.rooms[0]}',
        '{case.nights + 1}',
        '{2 * case.nights}',
        '{case.nights > 1}',
        '{str(case.nights)}',
        '{LIMIT}',
        '{case.nights or "no"}',
        '{case.nights:{case.room}}',
    ],
    ids=[
        'attribute',
        'index',
        'arithmetic',
        'reflected',
        'comparison',
        'call',
        'constant',
        'condition',
        'nested-spec',
    ],
)
def test_a_title_takes_bare_parametrize_arguments_only(written: str) -> None:
    with given(t'the {pg["scenario title"]} "up to {written}", as a t-string'):
        names = {'case': case, 'scenario': scenario, 'LIMIT': 3}
        titled = f"scenario(t'up to {written}')"
    with (
        when_then(
            t'a {pg["scenario"]} is titled with it',
            'a PytestGivenError says to parametrize the value as its own argument',
        ),
        pytest.raises(PytestGivenError, match='as an argument of its own'),
    ):
        eval(titled, names)


def test_a_lambda_binds_the_values_its_parameters_name() -> None:
    narration = _deferred(lambda x, *, y: t'{x.upper()} and {y!r}').bound(
        {'x': 'a', 'y': 'b', 'z': 'unused'}
    )
    assert narration.text == "A and 'b'"


def test_a_lambda_returning_no_tstring_is_refused() -> None:
    """An f-string would have lost which parts are values."""
    with pytest.raises(
        PytestGivenError, match=r"returned 'a 3 ml cup'.*lambda size: t"
    ):
        _deferred(lambda size: f'a {size} ml cup').bound({'size': 3})  # type: ignore[arg-type,return-value]


@pytest.mark.parametrize(
    'function',
    [lambda *sizes: t'{sizes}', lambda **sizes: t'{sizes}', lambda x, /: t'{x}'],
)
def test_a_lambda_takes_plain_parameters_only(
    function: Callable[..., templatelib.Template],
) -> None:
    with pytest.raises(PytestGivenError, match='names no single value'):
        deferred_text(function)


def test_a_title_cannot_choose_by_a_parametrize_argument() -> None:
    """Evaluated once, it would give every case the text one of them has."""
    terms = {0: pg['step'], 1: pg['scenario']}
    with pytest.raises(PytestGivenError, match=r'case\.n has no value'):
        scenario(t'{terms[0 if case.n else 1]}')
    with pytest.raises(PytestGivenError, match=r'case\.n has no value'):
        scenario(t'{terms[0 if case.n == 1 else 1]}')
    with pytest.raises(PytestGivenError, match=r'case\.n has no value'):
        scenario(t'{terms.get(case.n, terms[0])}')  # type: ignore[call-overload]
    with pytest.raises(PytestGivenError, match=r'case\.n has no value'):
        scenario(t'{terms[0](f"{case.n}")}')


def test_a_lambda_title_is_refused_naming_case() -> None:
    with pytest.raises(PytestGivenError, match=r't"… \{case\.size\} …".*import case'):
        scenario(lambda size: t'Brew {size} ml')  # type: ignore[arg-type]


@pytest.mark.parametrize('phase', [given, when, then])
def test_case_is_refused_as_the_text_of_a_step(
    phase: Callable[..., object],
) -> None:
    with pytest.raises(
        PytestGivenError, match=r'case\.size.*only.*title.*lambda size: t'
    ):
        phase(t'a {case.size} ml cup')
    with pytest.raises(PytestGivenError, match=r'case\.size.*only.*title'):
        _deferred(lambda: t'a {case.size} ml cup').bound({})


def test_case_answers_no_question_about_itself() -> None:
    """Python and pytest ask any module-level object for dunder names."""
    assert not hasattr(case, '__wrapped__')
    assert not hasattr(case.size, '__wrapped__')
    assert repr(case.size) == 'case.size'


def test_a_lambda_can_call_a_function_that_writes_the_text() -> None:
    def cup(size: int) -> templatelib.Template:
        return t'a {size} ml cup'

    assert _deferred(lambda size: cup(size)).bound({'size': 3}).text == 'a 3 ml cup'


def test_a_title_cannot_word_a_term_by_a_parametrize_argument(
    glossary: Glossary,
) -> None:
    with pytest.raises(PytestGivenError, match=r'string, not case\.name'):
        scenario(t'{glossary["Guest"](case.name)} books')  # type: ignore[arg-type]


@scenario(
    'A decorator without its call is refused, instead of taking the function below '
    'it as its text',
    tags=['spec/lambda-text', 'validation'],
)
def test_a_decorator_without_its_call_is_refused_and_calls_nothing() -> None:
    calls: list[str] = []
    with given('a test function'):

        def test_x() -> None:
            calls.append('test_x')

    with when('a bare `@scenario` and a bare `@given` are put on it'):
        refusals = [_refusal(scenario, test_x), _refusal(given, test_x)]
    with then('each is refused, saying that a decorator needs its text'):
        assert all('A decorator needs its text' in refusal for refusal in refusals)
    with then('`@scenario` says to name a parametrize argument with `case`'):
        assert '{case.size}' in refusals[0]
        assert 'lambda' not in refusals[0]
    with then('`@given` says to call a function that writes the text in a lambda'):
        assert 'lambda size: cup(size)' in refusals[1]
    with then('the function was not called'):
        assert calls == []


@scenario(
    t'Identical {pg["boolean phrase"].s} in a {pg["scenario title"]} are refused, '
    t'since it would read the same in every row',
    tags=['spec/boolean-phrases', 'validation'],
)
def test_a_title_refuses_identical_phrases_with_no_value_bound() -> None:
    with given(
        t'a {pg["scenario title"]} with the same phrase on both sides of its format '
        t'spec'
    ):
        title = t'it {case.flag:a|a}'
    with (
        when_then(
            t'a {pg["scenario"]} is titled with it',
            'a `PytestGivenError` quotes the spec',
        ),
        pytest.raises(PytestGivenError, match=r'a\|a'),
    ):
        scenario(title)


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


@scenario(
    t'A span holding a value, a placeholder or a {pg["term ref"]} is refused',
    tags=['validation'],
)
def test_a_span_holding_a_value_is_refused(glossary: Glossary) -> None:
    with given(
        t'a code span around a t-string value, bold around a {pg["term ref"]} '
        t'and italics around a parametrize argument in a {pg["scenario title"]}'
    ):
        command = 'check'
        guest = glossary.actor('Guest')
        code_span = t'`pytest-given citations {command}` runs'
        bold = t'**{guest}** books'
        italics = t'a *{case.size}* cup'
    with when('the narration of each is built'):
        refusals = [
            _refusal(narration_from, code_span),
            _refusal(narration_from, bold),
            _refusal(title_narration, italics),
        ]
    with then('each is refused, naming the part its span holds'):
        assert '{command} in a code span' in refusals[0]
        assert '{guest} in bold' in refusals[1]
        assert '{case.size} in italics' in refusals[2]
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
    with pytest.raises(PytestGivenError, match=r'\{case\.size:>5\} in italics'):
        title_narration(t'a *{case.size:>5}* cup')


@scenario(
    t'A {pg["step"]} text or {pg["scenario title"]} of the wrong type is refused '
    t'where it is written',
    tags=['validation'],
)
@pytest.mark.parametrize('text', [3, None])
def test_a_text_that_is_no_text_is_refused(text: object) -> None:
    """The schema would refuse the finished report without naming the step."""
    with given(t'a {pg["scenario title"]} and a {pg["step"]} of each phase'):
        writers = (scenario, given, when, then)
    with when(t'{text!r} is passed as the text of each'):
        refusals = [_refusal(writer, text) for writer in writers]
    with then('each is refused, saying which types a text can have'):
        assert all(
            'a string or a t-string, or for a step a lambda' in refusal
            for refusal in refusals
        )
