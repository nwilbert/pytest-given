"""Two narrations compared as they read, and diffed by word.

A narration is read into tokens: words, the spaces between them, and the
pieces a diff keeps whole — inline Markdown spans, links, placeholders and term
refs. Two tokens compare by what a reader sees, not by how the part was
authored.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import groupby
from operator import itemgetter
from typing import Literal

from ..markdown import CodeSpan, EmphasisSpan, PlainSpan, located_spans
from ..model import (
    Glossary,
    GlossaryTerm,
    Narration,
    NarrationLiteral,
    NarrationPart,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    TermId,
    is_own_name,
    l_form,
    merged_literals,
    name_key,
    parts_in_context,
    s_form,
)
from .lcs import lcs_pairs, marked_items
from .schema import DiffSegment, Mark

# The `similarity` from which a reworded step or line reads as modified, not
# as removed and added.
MODIFIED_SIMILARITY = 0.5


@dataclass(frozen=True)
class Reading:
    """How one side's narration is read for comparison."""

    glossary: Glossary | None
    term_id: Callable[[TermId], TermId]  # the before side's goes through renames
    column: Callable[[NarrationPlaceholder], str]  # the key a placeholder compares by


def same_term_id(term_id: TermId) -> TermId:
    """The after side's `Reading.term_id`: its refs need no rename."""
    return term_id


def placeholder_name(placeholder: NarrationPlaceholder) -> str:
    return placeholder.name


type TokenKind = Literal[
    'word', 'space', 'code', 'emphasis', 'link', 'placeholder', 'term'
]
type WordKey = tuple[TokenKind, str]
type TokenBucket = tuple[tuple[TokenKind, str], ...]


@dataclass(frozen=True)
class Token:
    kind: TokenKind
    key: str  # word / span source / column key / rewritten term id
    forms: frozenset[str] = frozenset()  # a term ref's: one shared reads alike
    display: str = ''  # a term ref's, or a placeholder's Boolean phrases
    parts: tuple[NarrationPart, ...] = field(default=(), compare=False)
    # The index of the part a value's word came from, which tells the words
    # of one value from two values written back to back.
    source: int | None = field(default=None, compare=False)


def tokens(narration: Narration, reading: Reading) -> list[Token]:
    """Each literal is read with its neighbouring parts' text as context, as
    `model.read_narration` reads it, so a span never crosses into a value."""
    read: list[Token] = []
    for index, (part, before, after) in enumerate(parts_in_context(narration)):
        if isinstance(part, NarrationLiteral):
            read.extend(_literal_tokens(part.value, before, after))
        elif isinstance(part, NarrationValue):
            read.extend(_value_tokens(part, index))
        else:
            read.append(_interpolated_token(part, reading))
    return read


def tokens_equal(a: Token, b: Token) -> bool:
    if a.kind != b.kind:
        return False
    if a.kind == 'space':
        return True
    if a.key != b.key:
        return False
    return a.display == b.display or not a.forms.isdisjoint(b.forms)


def narrations_equal(
    before: Narration, before_reading: Reading, after: Narration, after_reading: Reading
) -> bool:
    return token_lists_equal(
        tokens(before, before_reading), tokens(after, after_reading)
    )


def token_lists_equal(tokens_a: Sequence[Token], tokens_b: Sequence[Token]) -> bool:
    return len(tokens_a) == len(tokens_b) and all(
        map(tokens_equal, tokens_a, tokens_b, strict=True)
    )


def token_bucket(read: Sequence[Token]) -> TokenBucket:
    """A hashable key that two equal token lists always share; equal keys can
    still differ in a space's width or a term ref's form."""
    return tuple(
        (token.kind, '' if token.kind == 'space' else token.key) for token in read
    )


def similarity[T](
    words_a: Sequence[T],
    words_b: Sequence[T],
    equal: Callable[[T, T], bool],
) -> float:
    """The share of words the two have in common, in order: 1.0 for the same
    words, 0.0 for none shared."""
    if not words_a and not words_b:
        return 1.0
    shared = len(lcs_pairs(words_a, words_b, equal))
    return 2 * shared / (len(words_a) + len(words_b))


def bag_similarity[K](counts_a: Counter[K], counts_b: Counter[K]) -> float:
    """The share of words the two have in common, in any order, which bounds
    `similarity` from above without an LCS."""
    total = counts_a.total() + counts_b.total()
    return 1.0 if not total else 2 * (counts_a & counts_b).total() / total


def reading_words(narration: Narration, reading: Reading) -> list[Token]:
    return words_of(tokens(narration, reading))


def words_of(read: Iterable[Token]) -> list[Token]:
    return [token for token in read if token.kind != 'space']


def word_counts(words: Iterable[Token]) -> Counter[WordKey]:
    """Two words can be equal only with the same kind and key."""
    return Counter((word.kind, word.key) for word in words)


def word_diff(
    before: Narration, before_reading: Reading, after: Narration, after_reading: Reading
) -> tuple[DiffSegment, ...]:
    """Runs of equal, removed and added tokens; a replaced stretch reads
    removed, then added. Each run holds each side's own tokens, so either
    side reads back whole."""
    return token_diff(tokens(before, before_reading), tokens(after, after_reading))


def token_diff(
    tokens_a: Sequence[Token], tokens_b: Sequence[Token]
) -> tuple[DiffSegment, ...]:
    marked = marked_items(tokens_a, tokens_b, tokens_equal)
    return tuple(
        _segment(mark, list(items))
        for mark, items in groupby(marked, key=itemgetter(0))
    )


def term_forms(display: str, term: GlossaryTerm | None) -> frozenset[str]:
    """The forms of `term` that read as `display`, by which a ref to a renamed
    term compares. A lookup's spelling that is no usual form, `parameter-table`
    say, is `respelled`. None for an instance, an inflection, or a term the
    glossary lacks."""
    if term is None:
        return frozenset()
    canonical = term.canonical
    lowered = l_form(canonical)
    spelled = {
        'bare': canonical,
        'l': lowered,
        'capitalized': lowered[:1].upper() + lowered[1:],
    }
    spelled |= {f'{form}.s': s_form(text) for form, text in spelled.items()}
    forms = frozenset(form for form, text in spelled.items() if text == display)
    if forms or not is_own_name(display, term):
        return forms
    singular = name_key(display) == name_key(canonical)
    return frozenset({'respelled' if singular else 'respelled.s'})


# A Markdown link, read whole inside plain text.
_LINK = re.compile(r'\[[^\[\]]+\]\([^()\s]+\)')
_SPACES = re.compile(r'(\s+)')


def _value_tokens(value: NarrationValue, source: int) -> Iterator[Token]:
    """Read by word, as a literal reading the same is: each word keeps the
    value it is a piece of."""
    for kind, piece in pieces(value.rendered):
        yield Token(kind, piece, parts=(replace(value, rendered=piece),), source=source)


def _interpolated_token(
    part: NarrationPlaceholder | NarrationTermRef, reading: Reading
) -> Token:
    match part:
        case NarrationPlaceholder(phrases=phrases):
            return Token(
                'placeholder',
                reading.column(part),
                # Unlike anything else about how a value prints, these show
                # in the step.
                display='' if phrases is None else phrases.both,
                parts=(part,),
            )
        case NarrationTermRef(term_id=term_id, display=display):
            glossary = reading.glossary
            term = glossary.get(term_id) if glossary is not None else None
            return Token(
                'term',
                reading.term_id(term_id),
                forms=term_forms(display, term),
                display=display,
                parts=(part,),
            )


@lru_cache(maxsize=8192)
def _literal_tokens(text: str, before: str, after: str) -> tuple[Token, ...]:
    """Cached: an unchanged literal is read on both sides, and many recur across
    a suite's scenarios."""
    read: list[Token] = []
    for span, chars in located_spans(text, before=before, after=after):
        source = text[chars.start : chars.stop]
        match span:
            case CodeSpan():
                read.append(_literal('code', source))
            case EmphasisSpan():
                read.append(_literal('emphasis', source))
            case PlainSpan():
                read.extend(_plain_tokens(source))
    return tuple(read)


def _plain_tokens(text: str) -> Iterator[Token]:
    end = 0
    for link in _LINK.finditer(text):
        yield from _word_tokens(text[end : link.start()])
        yield _literal('link', link.group())
        end = link.end()
    yield from _word_tokens(text[end:])


def _word_tokens(text: str) -> Iterator[Token]:
    for kind, piece in pieces(text):
        yield _literal(kind, piece)


def pieces(text: str) -> Iterator[tuple[TokenKind, str]]:
    """`text` split into its runs of spaces and the words between them."""
    for piece in _SPACES.split(text):
        if piece:
            yield ('space' if piece.isspace() else 'word'), piece


def _literal(kind: TokenKind, source: str) -> Token:
    return Token(kind, source, parts=(NarrationLiteral(value=source),))


def _segment(
    mark: Mark, items: list[tuple[Mark, Token | None, Token | None]]
) -> DiffSegment:
    return DiffSegment(
        mark=mark,
        before=_parts([before for _, before, _ in items if before]),
        after=_parts([after for _, _, after in items if after]),
    )


def _parts(shown: list[Token]) -> tuple[NarrationPart, ...]:
    """A value's adjacent words joined back into one value."""
    joined: list[NarrationPart] = []
    joined_from: int | None = None
    for token in shown:
        for part in token.parts:
            last = joined[-1] if joined else None
            if (
                isinstance(part, NarrationValue)
                and isinstance(last, NarrationValue)
                and token.source is not None
                and token.source == joined_from
            ):
                joined[-1] = replace(last, rendered=last.rendered + part.rendered)
            else:
                joined.append(part)
        joined_from = token.source
    return merged_literals(joined)
