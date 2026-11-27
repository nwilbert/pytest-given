"""Two reports built into a delta: scenarios paired, then compared."""

import dataclasses
from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from ..model import (
    ColumnId,
    NarrationPlaceholder,
    ReportData,
    Scenario,
    ScenarioIdentity,
    Tool,
    scenario_identity,
    shown_title,
)
from .chains import Rewrites, rewrite_case_id, rewrite_identities, undo_case_merges
from .narration import (
    Reading,
    Token,
    TokenBucket,
    narrations_equal,
    placeholder_name,
    same_term_id,
    token_bucket,
    token_lists_equal,
    tokens,
)
from .order import interleaved
from .renames import RenameLog
from .schema import (
    CHANGED_PARTS,
    ChangedPart,
    DeltaData,
    DeltaMetadata,
    DeltaSide,
    IdentityPair,
    ScenarioDelta,
    ScenarioPairing,
    StepDelta,
    walk_step_deltas,
)
from .steps import align_steps, steps_changed
from .suggestions import suggest
from .table import align_table
from .terms import TermAlignment, align_terms

# A scenario as pairing keys it: its `id`, and a per-case scenario's case ID.
type _Key = tuple[str, str | None]


def _key(scenario: Scenario) -> _Key:
    case = scenario.case_identity
    return (scenario.id, None if case is None else case.id)


def _shown_key(key: _Key) -> str:
    scenario_id, case = key
    return f'"{scenario_id}"' + ('' if case is None else f' case "{case}"')


@dataclass(frozen=True, kw_only=True)
class DeltaInputs:
    before: ReportData
    after: ReportData
    renames: RenameLog = field(default_factory=RenameLog)
    skipped_revs: frozenset[str] = frozenset()
    before_label: str | None = None
    after_label: str | None = None
    before_file: str | None = None
    after_file: str | None = None
    title: str | None = None
    tools: tuple[Tool, ...]
    timestamp: str


@dataclass(frozen=True)
class DeltaResult:
    delta: DeltaData
    warnings: tuple[str, ...]


def build_delta(inputs: DeltaInputs) -> DeltaResult:
    before, after = inputs.before, inputs.after
    terms = align_terms(before, after, inputs.renames, inputs.skipped_revs)
    identities = _Identities(before.scenarios, after.scenarios, inputs)
    before_reading = Reading(before.glossary, terms.term_id, placeholder_name)
    after_reading = Reading(after.glossary, same_term_id, placeholder_name)
    pairing = _pair(before, after, before_reading, after_reading, identities)

    listed: list[ScenarioDelta] = []
    unchanged: list[IdentityPair[ScenarioIdentity]] = []
    case_warnings: list[str] = []
    for before_index, after_index in interleaved(
        range(len(before.scenarios)),
        range(len(after.scenarios)),
        {index: partner for index, (partner, _) in pairing.items()},
    ):
        if after_index is None:
            assert before_index is not None
            listed.append(
                ScenarioDelta(change='removed', before=before.scenarios[before_index])
            )
        elif before_index is None:
            listed.append(
                ScenarioDelta(change='added', after=after.scenarios[after_index])
            )
        else:
            case_renames, warnings = identities.case_renames(
                before.scenarios[before_index], after.scenarios[after_index]
            )
            case_warnings += warnings
            compared = _compare(
                before.scenarios[before_index],
                after.scenarios[after_index],
                pairing[before_index][1],
                case_renames,
                terms,
                inputs,
            )
            if compared is None:
                unchanged.append(
                    IdentityPair(
                        before=scenario_identity(before.scenarios[before_index]),
                        after=scenario_identity(after.scenarios[after_index]),
                    )
                )
            else:
                listed.append(compared)

    suggested = suggest(listed, terms.delta, before_reading, after_reading)
    delta = DeltaData(
        metadata=DeltaMetadata(
            timestamp=inputs.timestamp,
            tools=inputs.tools,
            title=inputs.title,
            before=_side(before, inputs.before_label, inputs.before_file),
            after=_side(after, inputs.after_label, inputs.after_file),
        ),
        scenarios=tuple(listed),
        unchanged=tuple(unchanged),
        suggestions=suggested.suggestions,
        glossary=terms.delta,
    )
    return DeltaResult(
        delta=delta,
        warnings=(
            *terms.warnings,
            *identities.warnings,
            *case_warnings,
            *suggested.warnings,
        ),
    )


def _side(report: ReportData, label: str | None, file: str | None) -> DeltaSide:
    return DeltaSide(
        metadata=report.metadata,
        label=label,
        suites=tuple(
            dict.fromkeys(tuple(scenario.suite) for scenario in report.scenarios)
        ),
        report_file=file,
    )


class _Identities:
    """Each before scenario's key once the rename log has rewritten it.

    The log names a scenario `id`: a per-case scenario's case ID is rewritten
    through the `cases` maps against the after per-case scenarios sharing its
    new `id`. A `cases` map merging two cases is undone, as a merge of
    identities is."""

    def __init__(
        self, before: Sequence[Scenario], after: Sequence[Scenario], inputs: DeltaInputs
    ) -> None:
        self.rewrites: Rewrites = rewrite_identities(
            [scenario.id for scenario in before],
            {scenario.id for scenario in after},
            inputs.renames.of('scenario'),
            inputs.skipped_revs,
        )
        per_case_ids: dict[str, set[str]] = {}
        for scenario in after:
            if scenario.case_identity is not None:
                per_case_ids.setdefault(scenario.id, set()).add(
                    scenario.case_identity.id
                )
        moves = [self._rewritten(scenario, per_case_ids) for scenario in before]
        self.rewritten, case_warnings = undo_case_merges(
            [scenario_identity(scenario) for scenario in before],
            [start for start, _ in moves],
            [end for _, end in moves],
            _shown_key,
        )
        self.warnings = (*self.rewrites.warnings, *case_warnings)

    def _rewritten(
        self, scenario: Scenario, per_case_ids: dict[str, set[str]]
    ) -> tuple[_Key, _Key]:
        """The key with its `id` rewritten alone, and with its case ID too."""
        new_id = self.rewrites.targets.get(scenario.id, scenario.id)
        case = scenario.case_identity
        if case is None:
            return (new_id, None), (new_id, None)
        rewritten = rewrite_case_id(
            case.id,
            self.rewrites.case_maps.get(scenario.id, ()),
            per_case_ids.get(new_id, set()),
        )
        return (new_id, case.id), (new_id, rewritten)

    def case_renames(
        self, before: Scenario, after: Scenario
    ) -> tuple[dict[str, str], tuple[str, ...]]:
        """The before case IDs the rename log rewrites, to what, and the
        warnings for the `cases` merges undone."""
        if before.parameters is None or after.parameters is None:
            return {}, ()
        case_maps = self.rewrites.case_maps.get(before.id, ())
        after_ids = {case.id for case in after.parameters.cases}
        before_ids: list[str] = [case.id for case in before.parameters.cases]
        ends, warnings = undo_case_merges(
            [case.node_id for case in before.parameters.cases],
            before_ids,
            [rewrite_case_id(case, case_maps, after_ids) for case in before_ids],
            lambda case: f'"{after.id}" case "{case}"',
        )
        renames = {
            before_id: end
            for before_id, end in zip(before_ids, ends, strict=True)
            if end != before_id
        }
        return renames, tuple(warnings)


type _Pairing = dict[int, tuple[int, ScenarioPairing]]  # before index → after index


def _pair(
    before: ReportData,
    after: ReportData,
    before_reading: Reading,
    after_reading: Reading,
    identities: _Identities,
) -> _Pairing:
    """By rewritten key, then by a title unique on each side among the
    unpaired."""
    pairing: _Pairing = {}
    # A key is not always unique: pytest gives a hidden case ID and an empty
    # one both `''`. Such cases pair in their order.
    unpaired_after: dict[_Key, deque[int]] = defaultdict(deque)
    for index, scenario in enumerate(after.scenarios):
        unpaired_after[_key(scenario)].append(index)
    for index, scenario in enumerate(before.scenarios):
        key = identities.rewritten[index]
        waiting = unpaired_after.get(key)
        if waiting:
            partner = waiting.popleft()
            pairing[index] = (
                partner,
                'rename-log' if key != _key(scenario) else 'identity',
            )

    # Columns pair only once their scenarios have, so a placeholder reads by name.
    # A per-case title keeps its case ID: an argname added, or grouping turned
    # on, reads as removed and added unless the rename log maps it.
    paired_after = {partner for partner, _ in pairing.values()}
    for before_index, after_index in _unique_titles(
        {
            index: tokens(shown_title(scenario), before_reading)
            for index, scenario in enumerate(before.scenarios)
            if index not in pairing
        },
        {
            index: tokens(shown_title(scenario), after_reading)
            for index, scenario in enumerate(after.scenarios)
            if index not in paired_after
        },
    ):
        pairing[before_index] = (after_index, 'title')
    return pairing


def _unique_titles(
    before: dict[int, list[Token]], after: dict[int, list[Token]]
) -> list[tuple[int, int]]:
    """The pairs whose title no other unpaired scenario on either side reads as."""
    before_buckets = _buckets(before)
    after_buckets = _buckets(after)
    pairs: list[tuple[int, int]] = []
    for before_index, read in before.items():
        bucket = token_bucket(read)
        matches = [
            index
            for index in after_buckets.get(bucket, [])
            if token_lists_equal(read, after[index])
        ]
        if len(matches) != 1:
            continue
        rivals = [
            index
            for index in before_buckets[bucket]
            if token_lists_equal(before[index], after[matches[0]])
        ]
        if rivals == [before_index]:
            pairs.append((before_index, matches[0]))
    return pairs


def _buckets(read: dict[int, list[Token]]) -> dict[TokenBucket, list[int]]:
    buckets: dict[TokenBucket, list[int]] = {}
    for index, title in read.items():
        buckets.setdefault(token_bucket(title), []).append(index)
    return buckets


def _compare(
    before: Scenario,
    after: Scenario,
    paired_by: ScenarioPairing,
    case_renames: Mapping[str, str],
    terms: TermAlignment,
    inputs: DeltaInputs,
) -> ScenarioDelta | None:
    """The changed scenario's delta, or `None` when nothing that counts differs."""
    parameters = None
    column_of: dict[ColumnId, ColumnId] = {}
    parameters_changed = (before.parameters is None) != (after.parameters is None)
    table_attachments_changed = False
    if before.parameters is not None and after.parameters is not None:
        parameters = align_table(
            before.parameters,
            after.parameters,
            case_renames,
        )
        column_of = parameters.column_of
        parameters_changed = parameters.parameters_changed
        table_attachments_changed = parameters.attachments_changed

    def before_column(placeholder: NarrationPlaceholder) -> str:
        # An unpaired column's key matches no after column ID, all of which are
        # identifiers or `kind:N`.
        paired = column_of.get(placeholder.column_id)
        return paired if paired is not None else f'unpaired {placeholder.column_id}'

    before_reading = Reading(inputs.before.glossary, terms.term_id, before_column)
    after_reading = Reading(inputs.after.glossary, same_term_id, _column_id)
    title_changed = not narrations_equal(
        before.narration, before_reading, after.narration, after_reading
    )
    steps = align_steps(
        before.steps, before_reading, after.steps, after_reading, column_of
    )
    delta = ScenarioDelta(
        change='changed',
        before=before,
        after=after,
        paired_by=paired_by,
        steps=steps,
        parameters=parameters,
    )
    differing: dict[ChangedPart, bool] = {
        'title': title_changed,
        'steps': steps_changed(steps),
        'tags': bool(delta.tags_added or delta.tags_removed),
        'status': delta.status_changed or delta.reason_changed,
        'parameters': parameters_changed,
        'attachments': table_attachments_changed or _attachments_changed(steps),
    }
    changed_in = tuple(part for part in CHANGED_PARTS if differing[part])
    if not changed_in:
        return None
    return dataclasses.replace(delta, changed_in=changed_in)


def _column_id(placeholder: NarrationPlaceholder) -> str:
    return placeholder.column_id


def _attachments_changed(steps: Sequence[StepDelta]) -> bool:
    return any(
        attachment.change != 'equal'
        for step_delta in walk_step_deltas(steps)
        for attachment in step_delta.attachments
    )
