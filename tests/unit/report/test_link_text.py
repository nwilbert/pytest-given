"""A citation's link text, written so it renders as the title it stands for,
and read back as the title it renders."""

import pytest

from pytest_given.markdown import fold_whitespace, plain_link_text
from pytest_given.markdown.blocks import table_cell_spans
from pytest_given.model import (
    Narration,
    NarrationLiteral,
    NarrationPart,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    Phrases,
    TermId,
    narration_of,
    param_id,
)
from pytest_given.report.link_text import html_link_text, link_text


def test_a_phrased_title_stays_one_cell_in_a_table_row() -> None:
    title = narration_of(
        (
            NarrationLiteral(value='it '),
            NarrationPlaceholder(
                name='pinned',
                column_id=param_id('pinned'),
                phrases=Phrases(true='pins it', false='does not pin it'),
            ),
        )
    )
    written = link_text(title, in_table_row=True)
    assert written == 'it {pins it / does not pin it}'
    assert len(table_cell_spans(f'| [{written}](u) |')) == 1


def test_a_line_break_in_a_phrase_stays_out_of_a_summary() -> None:
    title = narration_of(
        (
            NarrationPlaceholder(
                name='pinned',
                column_id=param_id('pinned'),
                phrases=Phrases(true='pins\nit', false='does not'),
            ),
        )
    )
    assert html_link_text(title) == '{pins it / does not}'


def test_a_tag_or_story_title_is_link_text_written_literally() -> None:
    assert link_text('spec/**x**') == 'spec/\\*\\*x\\*\\*'


def test_a_scenario_title_is_link_text_with_its_spans() -> None:
    assert link_text(Narration(text='Books a **suite**')) == 'Books a **suite**'


_TITLES = [
    'One xfailed case makes its parametrized scenario an expected failure',
    'a [b] *c* ~d~ <e> &f; |g| $h$ _i_ j_k \\ ` `code|x` ``',
    'Rendering {price} for a guest',
    'multi\nline\r\ntitle',
    '**`.l`** and __init__ and ***a***',
]

_NARRATIONS: list[tuple[NarrationPart, ...]] = [
    (
        NarrationLiteral(value='**'),
        NarrationTermRef(term_id=TermId('guest'), display='Guest'),
        NarrationLiteral(value=' books**'),
    ),
    (
        NarrationLiteral(value='Split *a* '),
        NarrationValue(rendered='[a*b`|c]'),
    ),
]


@pytest.mark.parametrize(
    'title',
    [
        *_TITLES,
        *(Narration(text=title) for title in _TITLES),
        *(narration_of(parts) for parts in _NARRATIONS),
    ],
)
@pytest.mark.parametrize('in_table_row', [False, True])
def test_written_text_reads_back_as_the_title(
    title: Narration | str, in_table_row: bool
) -> None:
    written = link_text(title, in_table_row=in_table_row)
    text = title if isinstance(title, str) else title.text
    assert plain_link_text(written, in_table_row=in_table_row) == fold_whitespace(text)


def test_html_link_text_renders_spans_and_escapes_the_rest() -> None:
    assert (
        html_link_text(Narration(text='Pay `x` & **more** <now>'))
        == 'Pay <code>x</code> &amp; <strong>more</strong> &lt;now&gt;'
    )


def test_html_link_text_shows_pieces_plainly_and_folds_line_breaks() -> None:
    title = narration_of(
        [
            NarrationLiteral(value='A\nb '),
            NarrationTermRef(term_id=TermId('guest'), display='<guest>'),
            NarrationValue(rendered='[x]'),
            NarrationPlaceholder(name='liquid', column_id=param_id('liquid')),
        ]
    )
    assert html_link_text(title) == 'A b &lt;guest&gt;[x]{liquid}'
