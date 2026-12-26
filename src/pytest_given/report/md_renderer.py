"""Rendering the Markdown report: the deterministic, diffable view of a run."""

import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from ..markdown import (
    LINE_BREAK,
    code_span_markdown,
    definition_markdown,
    literal_markdown,
    one_line,
)
from ..model import (
    Attachment,
    AttachmentRef,
    CellValue,
    ErrorInfo,
    FileAttachment,
    GlossaryTerm,
    Narration,
    NodeId,
    ParameterCase,
    ParameterColumn,
    ParameterTable,
    ReportData,
    Scenario,
    Step,
    StepAttachment,
    plural,
    print_cell,
    shown_title,
)
from .function_source import FunctionSource, SourceExcerpt
from .glyphs import STATUS_GLYPH, STATUS_LABEL
from .images import ImageTarget, without_images
from .md_narration import narration_markdown


def render_md(
    report: ReportData,
    *,
    with_lines: bool = True,
    sources: Mapping[NodeId, SourceExcerpt] | None = None,
    image_target: ImageTarget | None = None,
) -> str:
    """Render the report model to an agent-facing Markdown string.

    `sources`, when given, holds every scenario's test function, which then
    ends its section. With no `image_target`, as for stdout, an image is named
    instead of linked.
    """
    name = report.metadata.title or report.metadata.project
    blocks = [_heading(1, _text(name))]
    blocks.extend(
        _scenario_md(scenario, with_lines, sources, image_target)
        for scenario in report.scenarios
    )
    return '\n\n'.join(blocks) + '\n'


def citation_body_md(cited: Scenario | GlossaryTerm) -> str:
    """What a `<details>` citation of a scenario or term holds between its
    summary and closing tag, blank lines framing it so its Markdown renders:
    empty when there is nothing to show."""
    text = (
        narration_body_md(cited)
        if isinstance(cited, Scenario)
        else definition_body_md(cited)
    )
    return f'\n{text}\n' if text else ''


def narration_body_md(scenario: Scenario) -> str:
    """The steps and, for a grouped scenario, the parameter table: the
    narration without heading, subtitle, images or any error block."""
    return '\n'.join(_body_lines(without_images(scenario), None, with_errors=False))


def definition_body_md(term: GlossaryTerm) -> str:
    """The one line a defining citation's body holds, empty for an undefined
    term: nothing in a definition can open a block or close the citation's."""
    return _block_marker_escaped(
        definition_markdown((term.definition_text or '').strip())
    )


def _scenario_md(
    scenario: Scenario,
    with_lines: bool,
    sources: Mapping[NodeId, SourceExcerpt] | None,
    image_target: ImageTarget | None,
) -> str:
    glyph = STATUS_GLYPH[scenario.status]
    suffix = ''
    # A grouped scenario counts its cases instead: an all-skipped group has
    # nothing else to say, but one xfailed row is what its status column shows.
    if scenario.status == 'skipped' or (
        scenario.status in ('error', 'xfailed') and scenario.parameters is None
    ):
        suffix = f' · {STATUS_LABEL[scenario.status]}'
    elif scenario.parameters is not None:
        suffix = f' · {plural(len(scenario.parameters.cases), "case")}'
    lines = [_heading(2, f'{glyph} {_narration_md(shown_title(scenario))}{suffix}')]
    subtitle = f'`{_source_md(scenario, with_lines)}`'
    if scenario.tags:
        subtitle += ' · ' + ', '.join(_text(tag) for tag in scenario.tags)
    if scenario.skip_reason:
        subtitle += f' — reason: {_text(scenario.skip_reason)}'
    if scenario.xfail_reason:
        subtitle += f' — expected to fail: {_text(scenario.xfail_reason)}'
    lines.append(subtitle)
    lines.append('')
    lines.extend(_body_lines(scenario, image_target, with_errors=True))
    # After the steps and the table, where the HTML renderer puts it. A
    # grouped scenario never carries one — its cases do, and `_param_table_md`
    # renders those below the table instead.
    if scenario.error is not None:
        lines.append('')
        lines.extend(_error_lines(scenario.error))
    if sources is not None:
        lines.append('')
        lines.extend(_source_lines(sources[scenario.id]))
    return '\n'.join(lines)


def _source_lines(excerpt: SourceExcerpt) -> list[str]:
    """The test function, each line under its number in the file — even with
    `with_lines` off, since a reviewer cites `file:line` from them."""
    if not isinstance(excerpt, FunctionSource):
        return [f'*Test source not shown: {_text(excerpt.reason)}.*']
    last = excerpt.first_line + len(excerpt.lines) - 1
    width = len(str(last))
    numbered = [
        f'{number:>{width}}  {line}'.rstrip()
        for number, line in enumerate(excerpt.lines, start=excerpt.first_line)
    ]
    # Not `_fenced`: its `splitlines` would also break at a form feed or a
    # U+2028 that `ast` reads as part of the line.
    fence = _fence('\n'.join(numbered))
    return [f'{fence}python', *numbered, fence]


def _body_lines(
    scenario: Scenario, image_target: ImageTarget | None, *, with_errors: bool
) -> list[str]:
    lines = [_step_md(step, 0, image_target) for step in scenario.steps]
    if scenario.parameters is not None:
        lines.append('')
        lines.append(
            _param_table_md(scenario.parameters, image_target, with_errors=with_errors)
        )
    return lines


def _source_md(scenario: Scenario, with_lines: bool) -> str:
    """The subtitle source pointer: the scenario's `id`, or with a line, the
    `id` with its leading file path followed by `:line`, as
    `relpath:line::test_name` reads for pytest. An `id` that does not start
    with the source's path follows the location after a space."""
    if scenario.source is None or not with_lines:
        return scenario.id
    relpath = scenario.source.relpath
    located = f'{relpath}:{scenario.source.line}'
    if scenario.id.startswith(relpath):
        return located + scenario.id.removeprefix(relpath)
    return f'{located} {scenario.id}'


def _param_table_md(
    table: ParameterTable, image_target: ImageTarget | None, *, with_errors: bool
) -> str:
    """The parameter table, plus a fenced block per attachment cell too big to inline.

    Long cells follow the split `_attachment_lines` uses: short single-line
    content sits inline in backticks; multiline or backtick-bearing content
    shows the label in the cell and renders fenced below the table, keyed by
    the row (see `_case_key`).

    The leading case ID column only appears when some case ID is custom,
    and the trailing status column only as `has_status_column` says.
    """
    show_status = table.has_status_column
    names = [_cell(column.name) for column in table.columns]
    if table.has_custom_ids:
        names.insert(0, 'case ID')
    header = '| ' + ' | '.join(names) + ' |' + ' |' * show_status
    separator = '|' + '---|' * (len(names) + show_status)
    rows: list[str] = []
    keys: list[str] = []
    for row, case in enumerate(table.cases, start=1):
        # A generated id too long to inline only repeats a value the row shows.
        pytest_id: str = case.id
        if case.custom_id or len(pytest_id) <= _MAX_INLINE:
            pytest_id = _cell(pytest_id)
        else:
            pytest_id = ''
        cells = [pytest_id] if table.has_custom_ids else []
        cells.extend(
            _case_cell(column, value, image_target)
            for column, value in table.cells(case)
        )
        if show_status:
            cells.append(_case_status_cell(case))
        rows.append('| ' + ' | '.join(cells) + ' |')
        # The id the row leads with names it best, when it has one.
        keys.append((table.has_custom_ids and pytest_id) or _case_key(table, case, row))
    # A key two notes share points at neither row, so each adds its own.
    counts = Counter(keys)
    blocks: list[str] = []
    for row, (case, key) in enumerate(zip(table.cases, keys, strict=True), start=1):
        if counts[key] > 1:
            key = f'{key} (row {row})'
        if with_errors:
            blocks.extend(_case_error_block(key, case))
        blocks.extend(_case_attachment_blocks(table, case, key))
    return '\n'.join([header, separator, *rows, *blocks])


def _case_status_cell(case: ParameterCase) -> str:
    if case.reason is None:
        return STATUS_GLYPH[case.status]
    return (
        f'{STATUS_GLYPH[case.status]} {STATUS_LABEL[case.status]}: {_cell(case.reason)}'
    )


def _case_error_block(key: str, case: ParameterCase) -> list[str]:
    """A failing or xfailed case's error, keyed by its row.

    Below the table rather than in the row: Markdown cannot nest a block inside
    a table cell. A grouped scenario carries no error of its own, so without
    this a failed case shows a ✗ and no reason anywhere.
    """
    if case.error is None:
        return []
    return [
        '',
        f'- **{key}** — {STATUS_LABEL[case.status]}:',
        *_error_lines(case.error, _INDENT),
    ]


def _case_cell(
    column: ParameterColumn, value: CellValue, image_target: ImageTarget | None
) -> str:
    """One table cell, blank for a case that recorded no value.

    An image and a short single-line attachment sit inline; a longer one names
    its column here and is fenced below the table.
    """
    if isinstance(value, FileAttachment):
        return _image_md(value, image_target)
    if not isinstance(value, Attachment):
        return _text(print_cell(value))
    if _fits_inline(value.content):
        return code_span_markdown(value.content, in_table_row=True)
    return _cell(column.name)


def _case_attachment_blocks(
    table: ParameterTable, case: ParameterCase, key: str
) -> list[str]:
    """Fenced blocks for this case's attachment cells that did not fit inline,
    keyed by the case's row and headed by the column name.

    The column name, not the attachment label: two columns can share a label,
    which would head both blocks identically.
    """
    lines: list[str] = []
    for column, value in table.cells(case):
        if not isinstance(value, Attachment) or _fits_inline(value.content):
            continue
        lines.append('')
        lines.append(f'- **{key}** — {_text(column.name)}:')
        lines.extend(_indented(_fenced(value.content), _INDENT))
    return lines


def _case_key(table: ParameterTable, case: ParameterCase, row: int) -> str:
    """A case's parametrize values as the table prints them, joined — how a
    note below the table names the row it belongs to when no id does.

    A blank value, or one too long to inline, is left out: the key points into
    the table, and a document in it would repeat the table instead. With none
    left, the row number names the row.
    """
    printed = [
        print_cell(value)
        for column, value in table.cells(case)
        if column.kind == 'param' and not isinstance(value, Attachment | FileAttachment)
    ]
    key = ', '.join(_text(text) for text in printed if text and _fits_inline(text))
    return key or f'row {row}'


_MAX_INLINE = 72

# Four spaces, so a nested block is a child under any list marker width.
_INDENT = '    '


def _fits_inline(content: str) -> bool:
    """Whether `content` can sit inside a table cell or an attachment bullet. A
    newline or a backtick would break the surrounding structure, and a
    300-character cell pushes every other column of the table off the terminal."""
    return (
        not any(nl in content for nl in ('\r\n', '\n', '\r'))
        and '`' not in content
        and len(content) <= _MAX_INLINE
    )


def _fenced(content: str) -> list[str]:
    fence = _fence(content)
    return [fence, *content.splitlines(), fence]


def _fence(content: str) -> str:
    """A code fence long enough to survive `content`'s own backticks."""
    longest_run = max((len(run) for run in re.findall(r'`+', content)), default=0)
    return '`' * max(3, longest_run + 1)


def _indented(lines: list[str], indent: str) -> list[str]:
    """An empty line stays empty: an editor strips trailing whitespace, which
    would leave a narrated citation of the scenario stale."""
    return [f'{indent}{line}' if line else '' for line in lines]


def _text(text: str) -> str:
    """*text* shown literally, on a single Markdown line: newlines fold to
    ``<br>`` after the escaping, which would otherwise show it as text.

    A raw newline in a bullet, table cell or attachment label would break out
    of the block (the tail dedents into a stray paragraph); ``<br>`` renders
    the break in place without corrupting the surrounding structure.
    """
    return LINE_BREAK.sub('<br>', literal_markdown(text))


def _cell(value: object) -> str:
    return _text(str(value))


def _step_md(step: Step, depth: int, image_target: ImageTarget | None) -> str:
    indent = _INDENT * depth
    lines = [f'{indent}- **{step.phase}** {_narration_md(step.narration)}']
    for attachment in step.attachments:
        lines.extend(_attachment_lines(attachment, indent, image_target))
    lines.extend(_step_md(child, depth + 1, image_target) for child in step.children)
    return '\n'.join(lines)


def _image_md(image: FileAttachment, image_target: ImageTarget | None) -> str:
    # A space, not `<br>`: an image's description is plain text.
    label = literal_markdown(one_line(image.label))
    if image_target is None:
        return f'[image: {label}, {image.content_type}]'
    target = image_target(image)
    return label if target is None else f'![{label}]({target})'


def _attachment_lines(
    attachment: StepAttachment, indent: str, image_target: ImageTarget | None
) -> list[str]:
    label = _text(attachment.label)
    item_indent = indent + _INDENT
    if isinstance(attachment, FileAttachment):
        return [f'{item_indent}- 📎 {_image_md(attachment, image_target)}']
    if isinstance(attachment, AttachmentRef):
        # A promoted attachment carries no content — the payload is in the
        # column its badge points at.
        return [f'{item_indent}- 📎 {label} — *see parameter table*']
    if _fits_inline(attachment.content):
        return [f'{item_indent}- 📎 {label} — {code_span_markdown(attachment.content)}']
    body_indent = item_indent + _INDENT
    return [
        f'{item_indent}- 📎 {label}:',
        *_indented(_fenced(attachment.content), body_indent),
    ]


def _error_lines(error: ErrorInfo, prefix: str = '') -> list[str]:
    """A failure as blockquote lines: its first message line, then the
    innermost non-internal frame, then each further error the same way. `prefix`
    is the full leading indent, so a case's block can sit under a table bullet
    and a scenario's at the margin.
    """
    lines = _one_error_lines(error, prefix)
    for further in error.further:
        lines.append(f'{prefix}>')
        lines.extend(_one_error_lines(further, prefix))
    return lines


def _one_error_lines(error: ErrorInfo, prefix: str) -> list[str]:
    lines = []
    first = error.message.splitlines()[0] if error.message else ''
    if first:
        lines.append(f'{prefix}> {_quoted(first)}')
    for frame in reversed(error.frames):
        if not frame.is_internal:
            where = f'{Path(frame.path).name}:{frame.line} in {frame.func}'
            lines.append(f'{prefix}> {_quoted(where)}')
            break
    return lines


# What opens a block at the start of a line: a heading, a list item — the
# group holding an ordered one's delimiter — a `-` thematic break or a nested
# quote. `literal_markdown` already escapes a `*` or `_` one.
_BLOCK_MARKER = re.compile(
    r'(?:#{1,6}|[-+])(?=\s|$)|-(?=[ \t-]*$)|>|[0-9]{1,9}(?=([.)])(?:\s|$))'
)


def _quoted(text: str) -> str:
    """A line of a quote, shown literally: a block marker at its start is
    escaped too, and its indent, which would open a code block, dropped."""
    return _block_marker_escaped(literal_markdown(text.lstrip()))


def _block_marker_escaped(line: str) -> str:
    marker = _BLOCK_MARKER.match(line)
    if marker is None:
        return line
    if marker.group(1) is not None:
        return f'{line[: marker.end()]}\\{line[marker.end() :]}'
    return f'\\{line}'


def _narration_md(narration: Narration) -> str:
    return narration_markdown(narration, term_ref=lambda display: f'«{display}»')


# A heading's trailing run of `#`, after a space or as its whole text, which
# would close it unseen.
_CLOSING_SEQUENCE = re.compile(r'(?:^|(?<=[ \t]))#+[ \t]*$')


def _heading(level: int, text: str) -> str:
    return f'{"#" * level} {_CLOSING_SEQUENCE.sub(r"\\\g<0>", text)}'
