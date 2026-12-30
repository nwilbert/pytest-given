"""The parameter table a group accumulates: its typed columns and their cells.

A `param` cell has to read the way the placeholder pointing at it rendered,
since row hover substitutes the one into the other. A phrased placeholder is
the exception: hover picks its phrase from the cell's Boolean.
"""

from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field

from ..capture import try_term_ref
from ..model import (
    Attachment,
    AttachmentRef,
    CapturedNarration,
    CapturedPart,
    CapturedPlaceholder,
    CapturedScenario,
    CapturedStep,
    CapturedValue,
    CellValue,
    ColumnId,
    ColumnKind,
    FileAttachment,
    NodeId,
    ParameterCase,
    ParameterColumn,
    ParameterTable,
    ParamValue,
    boolean_phrases,
    iter_steps,
    param_id,
    render_interpolation,
)
from .context import Format, Group
from .raw_params import RawParamValue, case_key


def _leaves_cell_plain(fmt: Format) -> bool:
    """Whether a slot asks nothing of its cell: it carries no formatting of its
    own, `None` and `''` alike, or a phrase spec, whose phrase hover picks from
    the raw Boolean."""
    conversion, format_spec = fmt
    return (not conversion and not format_spec) or boolean_phrases(
        format_spec
    ) is not None


@dataclass
class ColumnBuilder:
    """The columns and cells a group's walk accumulates, and the group it reads."""

    group: Group
    _columns: list[ParameterColumn] = field(default_factory=list)
    _cells: dict[ColumnId, dict[NodeId, CellValue]] = field(default_factory=dict)
    _counts: dict[ColumnKind, int] = field(default_factory=dict)
    _taken_names: set[str] = field(default_factory=set)
    _shared_derived: dict[str, list[ParameterColumn]] = field(default_factory=dict)

    def table(
        self,
        cases: list[CapturedScenario],
        narrated: list[ColumnId],
        custom: set[NodeId],
    ) -> ParameterTable:
        """The finished table: the columns, and one row per case.

        Columns follow `narrated`, the order a reader meets them in, so a
        `given`'s inputs precede a `then`'s outcomes. A column nothing narrates
        (a parameter no step names, an attachment occurrence past the
        baseline's) stays right behind the column emitted before it.
        """
        rank = {column_id: index for index, column_id in enumerate(narrated)}
        keys: dict[ColumnId, tuple[int, int]] = {}
        behind = -1
        for emitted, column in enumerate(self._columns):
            behind = rank.get(column.id, behind)
            keys[column.id] = (behind, emitted)
        columns = sorted(self._columns, key=lambda column: keys[column.id])
        return ParameterTable(
            columns=columns,
            cases=[self._row(case, columns, custom) for case in cases],
        )

    def _row(
        self,
        case: CapturedScenario,
        columns: list[ParameterColumn],
        custom: AbstractSet[NodeId],
    ) -> ParameterCase:
        assert case.case_identity is not None
        node_id = case.case_identity.node_id
        return ParameterCase(
            id=case.case_identity.id,
            node_id=node_id,
            values=[self.cell(column.id, node_id) for column in columns],
            status=case.status,
            error=case.error,
            custom_id=node_id in custom,
            reason=case.reason,
        )

    def derived(self, name: str, cells: Mapping[NodeId, CellValue]) -> ParameterColumn:
        """A new `derived` column, filled with each case's cell."""
        column = self.new_column('derived', name)
        for node_id, cell in cells.items():
            self.set_cell(column.id, node_id, cell)
        return column

    def shared_derived(
        self, name: str, cells: Mapping[NodeId, CellValue]
    ) -> ParameterColumn:
        """The `derived` column with this name and these cells, made on first
        use, for slots that keep what sets them apart on the slot itself.

        The column may hold more cells: a case that failed between two slots
        has one for the first only.
        """
        columns = self._shared_derived.setdefault(name, [])
        for column in columns:
            held = self._cells[column.id]
            if all(held.get(node_id) == cell for node_id, cell in cells.items()):
                return column
        columns.append(self.derived(name, cells))
        return columns[-1]

    @classmethod
    def for_params(cls, group: Group, formats: dict[str, Format]) -> ColumnBuilder:
        """A builder holding the parametrize columns, filled up front because
        the walk compares each slot against its cell.

        They come first and keep their argname as id: a step's placeholder
        points at them by name (`column_id=expression`).
        """
        builder = cls(group=group)
        for name in group.param_names:
            builder.new_column('param', name)
        for case in group.cases:
            for name, value in group.case_params[case_key(case)].items():
                builder.set_cell(
                    param_id(name), case_key(case), param_cell(value, formats.get(name))
                )
        return builder

    def new_column(self, kind: ColumnKind, name: str) -> ParameterColumn:
        """Add a column and return it.

        A `param` column is identified by its argname; generated ids are
        `derived:0`, `attachment:0`, … numbered per kind in emission order. The
        colon makes collision with an argname impossible — those are
        `callspec.params` keys, hence always Python identifiers.
        """
        if kind == 'param':
            column_id = param_id(name)
        else:
            index = self._counts.get(kind, 0)
            self._counts[kind] = index + 1
            column_id = ColumnId(f'{kind}:{index}')
        column = ParameterColumn(id=column_id, name=self._unique_name(name), kind=kind)
        self._columns.append(column)
        self._cells[column_id] = {}
        return column

    def set_cell(self, column_id: ColumnId, node_id: NodeId, value: CellValue) -> None:
        self._cells[column_id][node_id] = value

    def cell(self, column_id: ColumnId, node_id: NodeId) -> CellValue:
        """That case's cell, or None where it has none.

        Absence is ordinary: a `derived` column is filled from the cases that
        share its step, which a skipped case does not, nor one that failed
        before it.
        """
        return self._cells[column_id].get(node_id)

    def reads_as(
        self, column_id: ColumnId, slot_cells: Mapping[NodeId, CellValue]
    ) -> bool:
        """Whether every case's cell in *column_id* already prints what that
        case's slot needs.

        Indexed, not `.get`: a `param` column is filled for every case in the
        group, so a missing cell is a broken invariant.
        """
        cells = self._cells[column_id]
        return all(
            cell_text(cells[node_id]) == cell_text(cell)
            for node_id, cell in slot_cells.items()
        )

    def _unique_name(self, name: str) -> str:
        """`name`, or `name #2`, `name #3`, … once it is already taken: a
        rendered table shows only the name, so two columns sharing a label need
        distinct ones.

        Checked against the names already taken rather than counted per name,
        because a label can itself read like a suffix — `log`, `log #2`, `log`
        must still come out distinct.
        """
        candidate = name
        suffix = 1
        while candidate in self._taken_names:
            suffix += 1
            candidate = f'{name} #{suffix}'
        self._taken_names.add(candidate)
        return candidate


def narrated_column_order(
    narration: CapturedNarration, steps: list[CapturedStep]
) -> list[ColumnId]:
    """Column ids in the order a reader meets them: the scenario title, then
    each step's narration and attachments, depth-first."""
    order: dict[ColumnId, None] = {}
    for step_narration, attachments in [
        (narration, []),
        *((step.narration, step.attachments) for step in iter_steps(steps)),
    ]:
        for part in step_narration.parts:
            if isinstance(part, CapturedPlaceholder):
                order.setdefault(part.column_id)
        for attachment in attachments:
            if isinstance(attachment, AttachmentRef):
                order.setdefault(attachment.column_id)
    return list(order)


def param_cell_formats(
    narrations: Iterable[CapturedNarration], param_names: list[str]
) -> dict[str, Format]:
    """The formatting each `param` column's cells are rendered with, for the
    columns whose slots agree on one.

    Row hover substitutes a cell into every slot that points at its column, so
    it has to *be* what those slots showed: `t"at {when:%H:%M}"` narrates
    `14:30` while `str(when)` is `2026-08-19 14:30:00`, which no case ever
    narrated. Both slot kinds count — a step's `CapturedValue` and a
    title's `CapturedPlaceholder`.

    Two slots formatting one parameter differently leave no single text a
    shared cell could hold; the column keeps its plain value and each
    disagreeing slot gets a column of its own. A slot that leaves the cell
    plain counts as one of the two.
    """
    seen: dict[str, set[Format]] = {}
    for narration in narrations:
        for part in narration.parts:
            slot = _bound_slot(part, param_names)
            if slot is not None:
                name, fmt = slot
                seen.setdefault(name, set()).add(fmt)
    return {
        name: next(iter(formats)) for name, formats in seen.items() if len(formats) == 1
    }


def param_cell(value: RawParamValue, fmt: Format | None) -> ParamValue:
    """One `param` cell: the value rendered the way its placeholders render it,
    or `_param_value`'s plain coercion when they ask nothing of the cell or the
    value refuses this one.

    The unformatted path stays `_param_value` rather than `format(value, '')`,
    so a glossary term instance still unwraps to its display.
    """
    if fmt is None or _leaves_cell_plain(fmt):
        return _param_value(value)
    return _formatted(value, fmt)


def slot_text(value: RawParamValue, fmt: Format) -> str:
    """What a title slot reads for one value. Not the text of its `param_cell`,
    which holds the Boolean where this reads as its phrase."""
    return cell_text(_formatted(value, fmt))


def _formatted(value: RawParamValue, fmt: Format) -> ParamValue:
    try:
        return render_interpolation(value, *fmt)
    except Exception:  # noqa: BLE001 — a value whose own rendering raises
        # The step cannot have narrated it either, so there is nothing to
        # agree with; the plain coercion is the honest fallback.
        return _param_value(value)


def cell_text(cell: CellValue) -> str:
    """A cell as Python renders it, the terms a step's captured text is in.
    Not `model.print_cell`: its `true` would never match a step's `True`."""
    assert not isinstance(cell, Attachment | FileAttachment), (
        'a param column holds no attachment'
    )
    return str(cell)


def _param_value(value: RawParamValue) -> ParamValue:
    """Coerce a raw parametrize argument into a table cell: its `str()`, as
    every reader prints the cell as written. Only a Boolean stays a value, for
    a phrase to word it.

    A glossary term instance unwraps to its display: `str()` on one would store
    a dataclass repr of the whole `Glossary` in the table and the JSON report.
    """
    term_ref = try_term_ref(value)
    if term_ref is not None:
        return term_ref.display
    if isinstance(value, bool):
        return value
    return str(value)


def _bound_slot(
    part: CapturedPart, param_names: list[str]
) -> tuple[str, Format] | None:
    """The `param` column this part points at and the formatting it renders
    with, or None when the part is not a slot bound to one."""
    if isinstance(part, CapturedValue) and part.expression in param_names:
        return part.expression, (part.conversion, part.format_spec)
    if isinstance(part, CapturedPlaceholder) and part.name in param_names:
        return part.name, (part.conversion, part.format_spec)
    return None
