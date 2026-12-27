"""Comparing two narrations as they read, and diffing them by word."""

from collections.abc import Mapping

import pytest

from pytest_given import given, scenario, then, when
from pytest_given.delta import DiffSegment, Mark
from pytest_given.delta.narration import (
    Reading,
    narrations_equal,
    reading_words,
    similarity,
    tokens,
    tokens_equal,
    word_diff,
)
from pytest_given.model import (
    ColumnId,
    Glossary,
    GlossaryTerm,
    Narration,
    NarrationLiteral,
    NarrationPart,
    NarrationPlaceholder,
    NarrationValue,
    Phrases,
    TermId,
    narration_text,
)
from tests.ubiquitous_language import pg
from tests.unit.builders import lit, narr, ph, ref, term


def _reading(
    *terms: GlossaryTerm,
    renames: Mapping[str, str] | None = None,
    columns: Mapping[str, str] | None = None,
) -> Reading:
    term_ids = renames or {}
    column_keys = columns or {}
    return Reading(
        glossary=Glossary(terms=list(terms)) if terms else None,
        term_id=lambda term_id: TermId(term_ids.get(term_id, term_id)),
        column=lambda part: column_keys.get(part.column_id, part.column_id),
    )


def _plain(text: str) -> Narration:
    return Narration(text=text)


def _equal(before: Narration, after: Narration, reading: Reading | None = None) -> bool:
    plain = reading or _reading()
    return narrations_equal(before, plain, after, plain)


def _segment(mark: Mark, *parts: NarrationPart) -> DiffSegment:
    """A run whose side or sides read `parts` alike."""
    return DiffSegment(
        mark=mark,
        before=parts if mark != 'added' else (),
        after=parts if mark != 'removed' else (),
    )


@scenario(
    t'A value compares by what it renders, not its source expression',
    tags=['delta', 'spec/delta-report'],
)
def test_a_value_compares_by_what_it_renders() -> None:
    with given(
        t'a {pg["narration"]} that interpolates 200 ml from the expression volume'
    ):
        valued = narr(lit('Brew '), NarrationValue(rendered='200 ml'))
    with given('a plain narration that reads the same'):
        plain = _plain('Brew 200 ml')
    with when('the two are compared'):
        same = _equal(valued, plain)
    with then('they are equal'):
        assert same


def test_a_value_s_changed_word_is_marked_alone_and_keeps_it_a_value() -> None:
    def price(rendered: str) -> Narration:
        return narr(lit('pays '), NarrationValue(rendered=rendered))

    def value(rendered: str) -> NarrationValue:
        return NarrationValue(rendered=rendered)

    assert word_diff(price('5 EUR'), _reading(), price('6 EUR'), _reading()) == (
        _segment('equal', lit('pays ')),
        _segment('removed', value('5')),
        _segment('added', value('6')),
        _segment('equal', value(' EUR')),
    )


@scenario(
    t'A placeholder compares by the column it points at',
    tags=['delta', 'spec/delta-report'],
)
def test_a_placeholder_compares_by_its_column() -> None:
    with given(
        'a before placeholder whose column pairs with the after column `derived:1`'
    ):
        before = narr(lit('pour '), ph('size', 'derived:0'))
        before_reading = _reading(columns={'derived:0': 'derived:1'})
    with given('an after placeholder of another name and format spec in that column'):
        after = narr(
            lit('pour '),
            NarrationPlaceholder(name='size2', column_id=ColumnId('derived:1')),
        )
    with when('the two are compared'):
        same = narrations_equal(before, before_reading, after, _reading())
    with then('they are equal'):
        assert same
    with when('the before placeholder is read without the column pairing'):
        unpaired = narrations_equal(before, _reading(), after, _reading())
    with then('they differ'):
        assert not unpaired


def _phrased(format_spec: str) -> NarrationPlaceholder:
    true, false = (phrase.strip() for phrase in format_spec.split('|'))
    return NarrationPlaceholder(
        name='pinned',
        column_id=ColumnId('pinned'),
        phrases=Phrases(true=true, false=false),
    )


@scenario(
    t'A placeholder with {pg["boolean phrase"].s} also compares by its phrases, '
    t'which show in the step',
    tags=['delta', 'spec/delta-report'],
)
def test_a_placeholder_with_boolean_phrases_compares_by_its_phrases() -> None:
    with given(t'a placeholder with two {pg["boolean phrase"].s}'):
        before = narr(lit('a step that '), _phrased('pins it|does not pin it'))
    with when('the true phrase is reworded on the same column'):
        reworded_after = narr(lit('a step that '), _phrased('holds it|does not pin it'))
        reworded = narrations_equal(before, _reading(), reworded_after, _reading())
    with then('they differ'):
        assert not reworded
    with when('only the spaces around the phrases change'):
        spaced_after = narr(lit('a step that '), _phrased('pins it | does not pin it'))
        spaced = narrations_equal(before, _reading(), spaced_after, _reading())
    with then('they are equal, since the step shows the same phrases'):
        assert spaced
    with when('the phrases are diffed by word'):
        diff = word_diff(before, _reading(), reworded_after, _reading())
    with then('the placeholder reads removed and added whole'):
        assert diff == (
            _segment('equal', lit('a step that ')),
            _segment('removed', _phrased('pins it|does not pin it')),
            _segment('added', _phrased('holds it|does not pin it')),
        )


def test_phrases_added_to_a_plain_placeholder_change_how_it_reads() -> None:
    plain = narr(ph('pinned'))
    phrased = narr(_phrased('pins it|does not pin it'))
    assert not narrations_equal(plain, _reading(), phrased, _reading())


@scenario(
    t'A {pg["term ref"]} compares equal across a rename of its {pg["term"]}, in any '
    t'spelling of the name',
    tags=['delta', 'spec/delta-report'],
)
def test_a_term_ref_compares_equal_across_a_rename_of_its_term() -> None:
    with given(
        t'a before {pg["term ref"]} reading "room", and a {pg["rename log"]} '
        t'renaming room to suite'
    ):
        before = narr(lit('book a '), ref('room', 'room'))
        before_reading = _reading(term('room', 'Room'), renames={'room': 'suite'})
        after_reading = _reading(term('suite', 'Suite'))
    with when(t'it is compared with "Suite" and with "suites", the {pg["S-form"]}'):
        respelled = narrations_equal(
            before,
            before_reading,
            narr(lit('book a '), ref('suite', 'Suite')),
            after_reading,
        )
        plural = narrations_equal(
            before,
            before_reading,
            narr(lit('book a '), ref('suite', 'suites')),
            after_reading,
        )
    with then(t'"Suite" is equal and the {pg["S-form"]} differs'):
        assert respelled
        assert not plural
    with when('"room" is compared with "Room", without a rename'):
        rooms = _reading(term('room', 'Room'))
        unrenamed = narrations_equal(
            before, rooms, narr(lit('book a '), ref('room', 'Room')), rooms
        )
    with then('they differ'):
        assert not unrenamed
    with when(t'two {pg["instance"].s} of guest, Alice and Bob, are compared'):
        guests = _reading(term('guest', 'Guest', kind='actor'))
        instances = narrations_equal(
            narr(ref('guest', 'Alice')), guests, narr(ref('guest', 'Bob')), guests
        )
    with then('they differ'):
        assert not instances


@scenario(
    t'A word diff keeps {pg["term ref"].s}, placeholders and inline spans whole',
    tags=['delta', 'spec/delta-report'],
)
def test_a_word_diff_keeps_term_refs_placeholders_and_spans_whole() -> None:
    with given('the before narration `the **later** booking is cancelled`'):
        before = _plain('the **later** booking is cancelled')
    with given(
        t'the after narration `the **late** {{Booking}} is cancelled and refunded`, '
        t'with a {pg["term ref"]} to booking'
    ):
        after = narr(
            lit('the **late** '),
            ref('booking', 'Booking'),
            lit(' is cancelled and refunded'),
        )
        reading = _reading(term('booking', 'Booking'))
    with when('the two are diffed by word'):
        segments = word_diff(before, _reading(), after, reading)
    with then(
        t'the bold span and the {pg["term ref"]} that replaced booking are each '
        t'marked whole, and the added words follow the unchanged ones'
    ):
        assert segments == (
            _segment('equal', lit('the ')),
            _segment('removed', lit('**later**')),
            _segment('added', lit('**late**')),
            _segment('equal', lit(' ')),
            _segment('removed', lit('booking')),
            _segment('added', ref('booking', 'Booking')),
            _segment('equal', lit(' is cancelled')),
            _segment('added', lit(' and refunded')),
        )
    with when('the placeholder points at another column in the after narration'):
        moved = word_diff(
            narr(lit('pour '), ph('size', 'derived:0')),
            _reading(),
            narr(lit('pour '), ph('size', 'derived:1')),
            _reading(),
        )
    with then('the placeholder reads removed and added whole'):
        assert moved == (
            _segment('equal', lit('pour ')),
            _segment('removed', ph('size', 'derived:0')),
            _segment('added', ph('size', 'derived:1')),
        )


def _equal_across_rename(
    canonical: str, display: str, renamed: str, renamed_display: str
) -> bool:
    return narrations_equal(
        narr(ref('old', display)),
        _reading(term('old', canonical), renames={'old': 'new'}),
        narr(ref('new', renamed_display)),
        _reading(term('new', renamed)),
    )


@pytest.mark.parametrize(
    ('canonical', 'display', 'renamed', 'renamed_display'),
    [
        ('search', 'Searches', 'find', 'Finds'),
        ('Work Object', 'Work object', 'Listing', 'Listing'),
        ('Parameter table', 'parameter-table', 'Matrix', 'matrix'),
        ('API Key', 'api key', 'Access Token', 'access token'),
        ('API', 'apis', 'Interface', 'interfaces'),
        ('guest', 'Guest', 'Guest', 'guest'),
    ],
)
def test_a_renamed_term_compares_equal_in_any_spelling_of_its_name(
    canonical: str, display: str, renamed: str, renamed_display: str
) -> None:
    assert _equal_across_rename(canonical, display, renamed, renamed_display)


@pytest.mark.parametrize(
    ('display', 'renamed_display'),
    [('rooms', 'suite'), ('Deluxe', 'suite'), ('Deluxe', 'Penthouse')],
)
def test_a_renamed_term_compares_unequal_in_another_number_or_an_instance(
    display: str, renamed_display: str
) -> None:
    assert not _equal_across_rename('Room', display, 'Suite', renamed_display)


@pytest.mark.parametrize(
    ('canonical', 'before', 'after'),
    [
        ('Work Object', 'Work object', 'Work objects'),
        ('Parameter table', 'parameter-table', 'Parameter-table'),
        ('LLM', 'llm', 'Llm'),
    ],
)
def test_another_spelling_of_an_unrenamed_term_compares_unequal(
    canonical: str, before: str, after: str
) -> None:
    reading = _reading(term('it', canonical))
    assert not _equal(narr(ref('it', before)), narr(ref('it', after)), reading)


def test_a_display_kept_while_the_canonical_was_recapitalized_compares_equal() -> None:
    assert _equal_across_rename('guest', 'guest', 'Guest', 'guest')


def test_an_unknown_term_compares_by_display() -> None:
    assert _equal(narr(ref('ghost', 'Ghost')), narr(ref('ghost', 'Ghost')))
    assert not _equal(narr(ref('ghost', 'Ghost')), narr(ref('ghost', 'Ghosts')))
    assert not _equal(narr(ref('ghost', 'Ghost')), narr(ref('other', 'Ghost')))


def test_a_term_only_one_glossary_holds_compares_by_display() -> None:
    before = narr(ref('guest', 'guest'))
    assert narrations_equal(
        before,
        _reading(term('guest', 'Guest')),
        narr(ref('guest', 'guest')),
        _reading(),
    )
    assert not narrations_equal(
        before,
        _reading(term('guest', 'Guest')),
        narr(ref('guest', 'guests')),
        _reading(),
    )


def test_a_term_ref_never_equals_a_word() -> None:
    reading = _reading(term('guest', 'Guest'))
    assert not narrations_equal(
        narr(ref('guest', 'Guest')), reading, _plain('Guest'), reading
    )


def test_literals_split_into_words_spaces_and_whole_spans() -> None:
    read = tokens(
        _plain('see `a b` and *very much* [the docs](https://x.y/z) now'), _reading()
    )
    assert [(token.kind, token.key) for token in read] == [
        ('word', 'see'),
        ('space', ' '),
        ('code', '`a b`'),
        ('space', ' '),
        ('word', 'and'),
        ('space', ' '),
        ('emphasis', '*very much*'),
        ('space', ' '),
        ('link', '[the docs](https://x.y/z)'),
        ('space', ' '),
        ('word', 'now'),
    ]
    assert read[2].parts == (NarrationLiteral(value='`a b`'),)


def test_a_span_reads_with_its_neighbouring_parts() -> None:
    # Followed by a letter, the closing `*` after punctuation cannot close.
    read = tokens(narr(lit('*x.*'), NarrationValue(rendered='y')), _reading())
    assert [(token.kind, token.key) for token in read] == [
        ('word', '*x.*'),
        ('word', 'y'),
    ]


def test_a_changed_link_is_marked_whole() -> None:
    before = _plain('read [the docs](https://a.b/old) first')
    after = _plain('read [the docs](https://a.b/new) first')
    assert word_diff(before, _reading(), after, _reading()) == (
        _segment('equal', lit('read ')),
        _segment('removed', lit('[the docs](https://a.b/old)')),
        _segment('added', lit('[the docs](https://a.b/new)')),
        _segment('equal', lit(' first')),
    )


def test_spaces_compare_equal_whatever_they_hold() -> None:
    assert _equal(_plain('a  b'), _plain('a b'))
    assert not _equal(_plain('a b'), _plain('a b c'))


def test_an_equal_term_ref_keeps_each_side_s_display() -> None:
    """Renamed, so it compares equal, yet each side reads its own name."""
    before = narr(lit('a '), ref('room', 'room'))
    after = narr(lit('a '), ref('suite', 'suite'))
    assert word_diff(
        before,
        _reading(term('room', 'Room'), renames={'room': 'suite'}),
        after,
        _reading(term('suite', 'Suite')),
    ) == (
        DiffSegment(
            mark='equal',
            before=(lit('a '), ref('room', 'room')),
            after=(lit('a '), ref('suite', 'suite')),
        ),
    )


def test_each_side_keeps_its_own_spaces() -> None:
    """The space after `Dana` pairs with one of the after side's: it stays on
    each side, so neither side's words run together."""
    before = narr(ref('desk', 'Dana'), lit(' has one free room'))
    after = _plain('the front desk has one free room')
    segments = word_diff(before, _reading(), after, _reading())
    assert [
        ''.join(narration_text(segment.before) for segment in segments),
        ''.join(narration_text(segment.after) for segment in segments),
    ] == ['Dana has one free room', 'the front desk has one free room']
    assert segments == (
        _segment('removed', ref('desk', 'Dana')),
        _segment('added', lit('the')),
        _segment('equal', lit(' ')),
        _segment('added', lit('front desk ')),
        _segment('equal', lit('has one free room')),
    )


def test_spaces_of_another_width_stay_each_side_s_own() -> None:
    assert word_diff(_plain('X\tY a'), _reading(), _plain(' a'), _reading()) == (
        _segment('removed', lit('X')),
        DiffSegment(mark='equal', before=(lit('\t'),), after=(lit(' '),)),
        _segment('removed', lit('Y ')),
        _segment('equal', lit('a')),
    )


def test_two_empty_narrations_diff_to_nothing() -> None:
    assert word_diff(_plain(''), _reading(), _plain(''), _reading()) == ()


def test_similarity_counts_shared_tokens_without_spaces() -> None:
    def similar(before: str, after: str) -> float:
        return similarity(
            reading_words(_plain(before), _reading()),
            reading_words(_plain(after), _reading()),
            tokens_equal,
        )

    assert similar('a b c', 'a b c') == 1.0
    assert similar('a b', 'c d') == 0.0
    assert similar('a b', 'a  c d') == 0.4
    assert similar('', '') == 1.0


def test_two_values_written_back_to_back_stay_two_values() -> None:
    """Each value's words join back into it, and only into it: a value holds
    nothing but its rendering, so only where the words came from tells two
    values apart."""
    narration = narr(NarrationValue(rendered='3 '), NarrationValue(rendered='cups'))

    diff = word_diff(narration, _reading(), narration, _reading())

    assert diff == (
        _segment(
            'equal', NarrationValue(rendered='3 '), NarrationValue(rendered='cups')
        ),
    )


def test_one_values_words_join_back_into_it() -> None:
    narration = narr(lit('a '), NarrationValue(rendered='flat white'))

    diff = word_diff(narration, _reading(), narration, _reading())

    assert diff == (
        _segment('equal', lit('a '), NarrationValue(rendered='flat white')),
    )
