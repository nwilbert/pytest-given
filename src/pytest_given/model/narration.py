"""The pure rules over `Narration` parts, shared by capture, grouping and report.

`capture/` records narration parts and `grouping/` rewrites them; both have to
derive the text the same way and resolve a placeholder the same way, or they
disagree about what one narration says. So a rule lives once here in the leaf
rather than twice in the layers above.

Only rules that need nothing but the parts. `try_term_ref` stays in
`capture/template.py`, where the glossary handle types it matches on live.
"""

from collections.abc import Iterable, Iterator, Sequence
from string import Formatter
from typing import Final, Literal, assert_never

from ..markdown import (
    CodeSpan,
    EmphasisSpan,
    InlineSpan,
    PlainSpan,
    located_spans,
    read_spans,
)
from .errors import PytestGivenError
from .schema import (
    CapturedPlaceholder,
    ColumnId,
    Definition,
    Narration,
    NarrationLiteral,
    NarrationPart,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    ParamValue,
    Phrases,
    Scenario,
    Step,
    definition_part_text,
)

type InterpolatedPart = NarrationValue | NarrationPlaceholder | NarrationTermRef
type NarrationPiece = InlineSpan | InterpolatedPart

_FORMATTER = Formatter()


def captured_placeholder(
    name: str, column_id: ColumnId, format_spec: str = '', conversion: str | None = None
) -> CapturedPlaceholder:
    """A placeholder as the author wrote it, saying for the report whether it
    shows its value literally (`!r`, `!a`) and which phrases word it."""
    phrases = boolean_phrases(format_spec)
    return CapturedPlaceholder(
        name=name,
        column_id=column_id,
        literal=conversion in _LITERAL_CONVERSIONS,
        phrases=None if phrases is None else Phrases(true=phrases[0], false=phrases[1]),
        format_spec=format_spec,
        conversion=conversion,
    )


# The conversions that show a value as Python spells it, quotes and escapes
# included.
_LITERAL_CONVERSIONS: Final = frozenset({'r', 'a'})


def placeholder_token(part: NarrationPlaceholder) -> str:
    """A grouped-template slot as its token: `{name}`, or both of its
    phrases.

    The grouped view is schematic: it marks *which* column varies, not how any
    one value prints, so a conversion and any other format spec are dropped —
    they are already applied in the concrete per-case rows. A phrased slot
    shows both phrases, since one would state a single row's branch as fact.
    Both renderers print the slot this way, and `narration_text` derives `text`
    from it.

    ` / ` rather than the spec's `|`, which Markdown would write as `\\|`.
    """
    phrases = part.phrases
    return (
        '{'
        + (part.name if phrases is None else f'{phrases.true} / {phrases.false}')
        + '}'
    )


def print_cell(cell: ParamValue) -> str:
    """A table cell as every reader prints it, whatever the recorder's
    language. The hover preview substitutes this text into an unphrased slot."""
    if isinstance(cell, bool):
        return 'true' if cell else 'false'
    return '' if cell is None else cell


def boolean_phrases(format_spec: str) -> tuple[str, str] | None:
    """The true and false phrase of a phrase spec, or None for any other spec.

    Decided from the spec's text alone, because a token has no value in reach.
    """
    phrases = [phrase.strip() for phrase in format_spec.split('|')]
    if len(phrases) != 2 or not all(phrases):
        return None
    true_phrase, false_phrase = phrases
    if true_phrase == false_phrase:
        raise PytestGivenError(
            f'phrase spec {format_spec!r} words True and False the same, so the '
            f'step would say the same thing in every row. Word them differently, '
            f'or narrate the sentence without the value.'
        )
    return true_phrase, false_phrase


def narration_text(parts: Sequence[NarrationPart]) -> str:
    """The text those parts render.

    A placeholder stands for a value not yet known, so it renders as its own
    token — which is what makes this both the grouped template's text
    (placeholders left standing, pointing at columns) and a substituted case's
    (no placeholders left to stand).

    The `case _` guard is load-bearing: the match appends in a loop, so a new
    part kind would otherwise vanish silently.
    """
    out: list[str] = []
    for part in parts:
        match part:
            case NarrationLiteral(value=value):
                out.append(value)
            case NarrationValue(rendered=rendered):
                out.append(rendered)
            case NarrationPlaceholder():
                out.append(placeholder_token(part))
            case NarrationTermRef(display=display):
                out.append(display)
            case _:
                assert_never(part)
    return ''.join(out)


def read_narration(
    narration: Narration, *, before: str = '', after: str = ''
) -> list[NarrationPiece]:
    """A title or step as every output shows it: each literal read for spans on
    its own, so a span never crosses a term ref or a value. `before` and
    `after` flank a stretch of a longer line, as a word diff renders one."""
    pieces: list[NarrationPiece] = []
    for part, before_char, after_char in parts_in_context(
        narration, before=before, after=after
    ):
        if isinstance(part, NarrationLiteral):
            pieces.extend(read_spans(part.value, before=before_char, after=after_char))
        else:
            pieces.append(part)
    return pieces


def read_definition(definition: Definition) -> list[InlineSpan | NarrationTermRef]:
    """A definition as the Glossary tab shows it, read as `read_narration` reads
    a step: a bold span left in a literal is one no term resolved."""
    pieces: list[InlineSpan | NarrationTermRef] = []
    texts = [definition_part_text(part) for part in definition.parts]
    for part, (before, after) in zip(
        definition.parts, texts_in_context(texts), strict=True
    ):
        if isinstance(part, NarrationLiteral):
            pieces.extend(read_spans(part.value, before=before, after=after))
        else:
            pieces.append(part)
    return pieces


def parts_in_context(
    narration: Narration, *, before: str = '', after: str = ''
) -> Iterator[tuple[NarrationPart, str, str]]:
    """Each part with the characters just before and after it, which decide how
    a literal's Markdown markers read."""
    parts = narration.parts or (NarrationLiteral(value=narration.text),)
    texts = [narration_text((part,)) for part in parts]
    for part, (before_char, after_char) in zip(
        parts, texts_in_context(texts, before=before, after=after), strict=True
    ):
        yield part, before_char, after_char


def texts_in_context(
    texts: Sequence[str], *, before: str = '', after: str = ''
) -> Iterator[tuple[str, str]]:
    """The characters just before and after each of `texts`, read as one line
    between `before` and `after`."""
    whole = before + ''.join(texts) + after
    end = len(before)
    for text in texts:
        start, end = end, end + len(text)
        yield whole[max(start - 1, 0) : start], whole[end : end + 1]


type SpanKind = Literal['a code span', 'bold', 'italics']

# What every value, placeholder and term ref reads as, so whether a span holds
# one never depends on a value only a run knows.
_STAND_IN = 'x'


def spanned_part(
    parts: Sequence[NarrationPart],
) -> tuple[SpanKind, InterpolatedPart] | None:
    """The first span that reading the text whole would open around a value, a
    placeholder or a term ref, and the part it holds — the span `read_narration`
    leaves as written, its markers having no partner within one literal."""
    whole = ''
    held: dict[int, InterpolatedPart] = {}
    for part in parts:
        if isinstance(part, NarrationLiteral):
            whole += part.value
        else:
            held[len(whole)] = part
            whole += _STAND_IN
    for span, chars in located_spans(whole):
        if isinstance(span, PlainSpan):
            continue
        inside = next((part for at, part in held.items() if at in chars), None)
        if inside is not None:
            return _span_kind(span), inside
    return None


def _span_kind(span: CodeSpan | EmphasisSpan) -> SpanKind:
    if isinstance(span, CodeSpan):
        return 'a code span'
    return 'bold' if span.strong else 'italics'


def narration_of[P: NarrationPart](parts: Iterable[P]) -> Narration[P]:
    """A narration carrying those parts, with `text` derived from them.

    `text` must equal `narration_text(parts)` — grouping partitions cases on
    it and the report's search box reads it — and the dataclass does not
    enforce that.
    """
    parts = tuple(parts)
    return Narration(text=narration_text(parts), parts=parts)


def shown_title[S: Step](scenario: Scenario[S]) -> Narration:
    """A scenario's title as every reader shows and matches it: a per-case
    scenario's with its case ID appended as a value, so it is never read for
    Markdown."""
    narration = scenario.narration
    if scenario.case_identity is None:
        return narration
    parts = narration.parts or (NarrationLiteral(value=narration.text),)
    return narration_of(
        (
            *parts,
            NarrationLiteral(value=' ['),
            NarrationValue(rendered=scenario.case_identity.id),
            NarrationLiteral(value=']'),
        )
    )


def merged_literals[P: NarrationPart](
    parts: Iterable[P],
) -> tuple[P | NarrationLiteral, ...]:
    """The parts with each run of adjacent literals joined into one."""
    merged: list[P | NarrationLiteral] = []
    for part in parts:
        last = merged[-1] if merged else None
        if isinstance(part, NarrationLiteral) and isinstance(last, NarrationLiteral):
            merged[-1] = NarrationLiteral(value=last.value + part.value)
        else:
            merged.append(part)
    return tuple(merged)


def render_interpolation(
    value: object, conversion: str | None, format_spec: str
) -> str:
    """One interpolation rendered the way an f-string renders it: `!conv`
    first, then `:spec`. A phrase spec is the exception, which only a bare
    `bool` satisfies.

    The single definition of that rule; grouping re-applies it to a raw
    parametrize value to decide whether a narration that names a column really
    narrates it (rule 3).
    """
    phrases = boolean_phrases(format_spec)
    if phrases is None:
        return format(_FORMATTER.convert_field(value, conversion), format_spec)
    got = phrase_value_mismatch(value, conversion)
    if got is not None:
        raise PytestGivenError(
            f'phrase spec {format_spec!r} words a Boolean, so it takes a bool and '
            f'no conversion, but got {got}. For text that holds a "|", bind it to '
            f'a local and narrate that.'
        )
    return phrases[0] if value else phrases[1]


def phrase_value_mismatch(value: object, conversion: str | None) -> str | None:
    """What a phrase spec was given instead of a bare `bool`, as its refusal
    names it, or None when it was given one."""
    if isinstance(value, bool) and not conversion:
        return None
    return type(value).__name__ + (f' with !{conversion}' if conversion else '')
