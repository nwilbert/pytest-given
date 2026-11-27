"""The eight authoring forms that would make a grouped tree lie about its cases,
and how two cases' trees are compared to find them.

Each raises `PytestGivenError` rather than reporting a finding the way lint
does: a grouped tree built on any of these is false, so the run fails and no
sink is written. Some are checked up front against the whole group; the rest
fire from the baseline walk, which is where the offending part is in hand.

The comparison the rules run on lives at the bottom: a step tree reduced to
what a grouped tree must share, a narration part reduced to its template, and
the phrasing that names the first difference between two of them.
"""

from collections.abc import Iterable, Iterator
from collections.abc import Set as AbstractSet
from typing import NamedTuple

from ..model import (
    AttachmentLabel,
    CapturedNarration,
    CapturedPart,
    CapturedPlaceholder,
    CapturedScenario,
    CapturedStep,
    CapturedTermRef,
    CapturedValue,
    NarrationLiteral,
    Phase,
    Pin,
    PytestGivenError,
    StepPath,
    boolean_phrases,
    iter_narrations,
    location_suffix,
    phrase_value_mismatch,
    render_interpolation,
)
from .context import Format, Group, PartSite
from .raw_params import RawParamValue, case_key


def check_distinct_case_ids(group: Group) -> None:
    """Rule 8: two cases sharing a case ID, which names a table row.

    pytest keeps them apart in one case only: a `HIDDEN_PARAM` case and an
    `id=''` one both have the case ID `''`.
    """
    seen: dict[str, CapturedScenario] = {}
    for case in group.cases:
        assert case.case_identity is not None
        first = seen.setdefault(case.case_identity.id, case)
        if first is case:
            continue
        assert first.case_identity is not None
        raise _grouping_error(
            group,
            f'cases {first.case_identity.node_id!r} and '
            f'{case.case_identity.node_id!r} share the case ID '
            f'{case.case_identity.id!r}, which names a row of the parameter '
            f'table. Give one of them an id, or use @scenario(..., '
            f'group_parametrized=False) to emit one scenario per case.',
        )


def check_same_template(group: Group) -> None:
    """Rules 6 and 1: every comparable case must narrate the baseline's
    template, and a part-less narration must render the same text in each.

    A column carries what varies *within* a sentence. A case that narrates a
    different sentence, or a different tree of them, has nothing a column can
    hold: the grouped view would show one case's words for all of them. Five
    shapes reach that state (a different step structure, a differently shaped
    narration under a matching one, different wording, a different interpolated
    expression, and a plain `str` that renders differently per case). The first
    four have the same answer and share a message; the fifth has a better one
    of its own, but the same walk finds it.

    Runs first, against the very tree `templatize_steps` goes on to walk: the
    other rules index a case by the baseline's path without a `.get` and read
    the part there as the baseline's kind, both of which hold only because this
    ran. A non-passed case is held only to the steps it shares with the
    baseline; see `_check_shared_steps`.
    """
    baseline = group.baseline
    # `build_group` already walked and keyed every case. A `walk_steps` mapping
    # is keyed by DFS pre-order path, which makes the path/shape list below
    # equivalent to a recursive structure signature.
    baseline_steps = list(group.indexed[case_key(baseline)].items())
    signature = step_shape(baseline_steps)
    baseline_keys = [
        [part_key(part) for part in step.narration.parts]
        for _path, step in baseline_steps
    ]
    for case in group.comparable:
        if case is baseline:
            continue
        case_steps = group.indexed[case_key(case)]
        case_signature = step_shape(case_steps.items())
        if step_structure(case_signature) != step_structure(signature):
            raise _divergence_error(case, 'a different step structure', group)
        if case_signature != signature:
            # Only the sentences differ, which `a different step structure`
            # would misdescribe — and the fix is to pick one sentence, not to
            # give up on grouping.
            raise _varying_pins_error(case, group)
        for (path, step), keys in zip(baseline_steps, baseline_keys, strict=True):
            # A comparable case has the baseline's exact structure, so every
            # baseline path exists in it — index, never `.get`.
            _check_narration(case, step, keys, case_steps[path].narration, group)
    for case in group.cases:
        if case.status != 'passed' and case is not baseline:
            _check_shared_steps(case, baseline_steps, baseline_keys, group)


def _check_shared_steps(
    case: CapturedScenario,
    baseline_steps: list[tuple[StepPath, CapturedStep]],
    baseline_keys: list[list[PartKey]],
    group: Group,
) -> None:
    """Rules 6 and 1 for a non-passed case, up to where its tree parts from
    the baseline's: from there on it aborted, or failed down another path,
    and its own error says so."""
    case_steps = group.indexed[case_key(case)].items()
    for (path, step), keys, (case_path, case_step) in zip(
        baseline_steps, baseline_keys, case_steps, strict=False
    ):
        if (case_path, case_step.phase) != (path, step.phase):
            return
        if case_step.pins != step.pins:
            raise _varying_pins_error(case, group)
        _check_narration(case, step, keys, case_step.narration, group)


def _check_narration(
    case: CapturedScenario,
    step: CapturedStep,
    keys: list[PartKey],
    other: CapturedNarration,
    group: Group,
) -> None:
    if not keys and not other.parts:
        # Rule 1: nothing to compare as a template, so compare the text and
        # answer with the fix that names this step's own phase.
        if other.text != step.narration.text:
            raise _varying_str_error(step, group)
        return
    difference = narration_difference(keys, other)
    if difference is not None:
        raise _divergence_error(case, f'{difference} in its {step.phase} step', group)


def _varying_str_error(step: CapturedStep, group: Group) -> PytestGivenError:
    """Rule 1: a `str` narration whose rendered text varies across cases.

    A `str` records `parts == []` however it was built, so there is nothing to
    promote and the whole narration would be the baseline's. An f-string is the
    usual cause, but a helper call or a lookup looks identical from here.
    """
    return _grouping_error(
        group,
        f'step narration in {_test_name(group.anchor)!r} varies across '
        f'parametrize cases but records no parts — a plain str bakes case '
        f"{_case(group.baseline)}'s values (an f-string is the usual "
        f'cause). Use a t-string: {step.phase}(t"…"), or '
        f'@scenario(..., group_parametrized=False) to emit one scenario per '
        f'case.',
    )


def _varying_pins_error(case: CapturedScenario, group: Group) -> PytestGivenError:
    return _grouping_error(
        group,
        f'case {_case(case)} of {_test_name(group.anchor)!r} gives a '
        f'step different pins= than case {_case(group.baseline)} (a '
        f'different sentence, or pins=[], which turns narration matching off, '
        f'against no pins=) — the grouped tree keeps one step, and story '
        f'coverage is credited from its pins. Pass the step the same pins= in '
        f'every case, or use @scenario(..., group_parametrized=False) to emit '
        f'one scenario per case.',
    )


def _divergence_error(
    case: CapturedScenario, difference: str, group: Group
) -> PytestGivenError:
    return _grouping_error(
        group,
        f'case {_case(case)} of {_test_name(group.anchor)!r} narrates '
        f'{difference} than case {_case(group.baseline)} — a grouped '
        f'scenario renders one tree for every row, so the cases cannot be '
        f'merged honestly. Use @scenario(..., group_parametrized=False) to '
        f'emit one scenario per case.',
    )


def check_promotable_expression(
    part: CapturedValue, phase: Phase, group: Group
) -> None:
    """Rule 2: a varying interpolation whose expression is not a bare name.

    Checked where the promotion happens rather than up front: a compound
    expression that renders the same in every case has nothing to promote and
    stays inline untouched. Only a value about to become a column has to be one
    the author can point a reader at — a column headed `cup_size * 0.01` names
    no local the test body binds, and its `{name}` token would read as one.
    """
    if part.expression is not None and part.expression.isidentifier():
        return
    fix = 'bind it to a local and narrate that'
    if phase == 'then':
        fix = f'parametrize an expected outcome as its own column; otherwise {fix}'
    slot_format = _written_format(part.conversion, part.format_spec)
    if part.expression is None:
        raise _grouping_error(
            group,
            f'the value {part.rendered!r} in {_test_name(group.anchor)!r} varies '
            f'across parametrize cases, and its expression is unknown, so it '
            f'names no column — {fix}.',
        )
    raise _grouping_error(
        group,
        f'{part.expression!r} in {_test_name(group.anchor)!r} varies across '
        f'parametrize cases — {fix}: '
        f'value = {part.expression}; {phase}(t"… {{value{slot_format}}} …").',
    )


def check_rebound_params(group: Group) -> None:
    """Rule 3: an expression that matches a parametrize name but not its value.

    A param match discards `rendered` and renders from the cell instead, so a
    step narrating anything else silently makes the report wrong for *every*
    case. Per case, re-apply the interpolation's own conversion and format spec
    to that case's **raw** parameter object and compare with what was recorded
    — exactly what the t-string did at capture time, so a faithful
    interpolation agrees for every type. Being per-case rather than a
    comparison, this fires where no other rule can: a single-value parametrize
    still catches it.

    A mismatch proves that the cell and the step disagree, not *why*: a local
    rebinding the name is one cause, a body mutating the value in place before
    narrating it the other. The message offers both remedies.
    """
    for scenario in group.comparable:
        _check_case_params(scenario, group)


def _check_case_params(scenario: CapturedScenario, group: Group) -> None:
    params = group.case_params[case_key(scenario)]
    for step in group.indexed[case_key(scenario)].values():
        for part in step.narration.parts:
            if not isinstance(part, CapturedValue) or part.expression not in params:
                continue
            try:
                reformatted = _reformat(params[part.expression], part)
            except Exception:  # noqa: BLE001 — see _reformat's contract
                # A value whose own `__format__`/`__str__` raises something
                # other than the errors `_reformat` handles is broken, not
                # evidence of a rebinding. Skipping is the only safe reading:
                # raising here would abort every sink in the session.
                continue
            if reformatted == part.rendered:
                continue
            raise _grouping_error(
                group,
                f'{part.expression!r} in {_test_name(group.anchor)!r} matches a '
                f'parametrize column but narrates a value that column does not '
                f'hold (case {_case(scenario)} narrates '
                f'{part.rendered!r}) — the cell and the step would disagree, '
                f'and row hover substitutes the cell into the slot the step '
                f'rendered. Either a local rebinds the parametrize name, in '
                f'which case rename the local; or the body mutates the value '
                f'in place before narrating it, in which case bind the result '
                f'to its own name and narrate that.',
            )


def _reformat(value: RawParamValue, part: CapturedValue) -> str | None:
    """The interpolation re-applied to the raw parameter, or None when the raw
    value cannot produce that rendering at all (itself evidence of a
    rebinding). Any *other* exception belongs to the value itself and is left
    to the caller, which skips the check rather than reading it as evidence."""
    try:
        return render_interpolation(value, part.conversion, part.format_spec)
    except ValueError, TypeError, PytestGivenError:
        return None


def check_phrase_values(group: Group) -> None:
    """Rule 7: a `Template` slot with a phrase spec over anything but a bare
    `bool`.

    A `Template` in a title or an `Annotated` label renders nothing while the
    test runs, so its value and its spec first meet here. Passed cases only: a
    row that did not pass keeps its plain value and costs nobody the report.

    Rule 6 has pinned the comparable cases to the baseline's template, so the
    baseline's slots are every case's.
    """
    slots = _phrase_slots(group.baseline)
    for case in group.comparable:
        for slot in slots:
            _check_phrase_value(slot, case, group.case_params[case_key(case)])


def check_case_phrase_values(
    case: CapturedScenario, params: dict[str, RawParamValue]
) -> None:
    """Rule 7 for one case. The per-case path holds every case to it, since each
    one's title and labels have to render."""
    for slot in _phrase_slots(case):
        _check_phrase_value(slot, case, params)


def _phrase_slots(case: CapturedScenario) -> list[CapturedPlaceholder]:
    return [
        part
        for narration in iter_narrations(case)
        for part in narration.parts
        if isinstance(part, CapturedPlaceholder)
        and boolean_phrases(part.format_spec) is not None
    ]


def _check_phrase_value(
    part: CapturedPlaceholder, case: CapturedScenario, params: dict[str, RawParamValue]
) -> None:
    if part.name not in params:
        return
    got = phrase_value_mismatch(params[part.name], part.conversion)
    if got is None:
        return
    raise PytestGivenError(
        f'{{{part.name}{_written_format(part.conversion, part.format_spec)}}} in '
        f'{_test_name(case)!r} is a phrase spec, which words a Boolean, so '
        f'it takes a bool and no conversion, but case {_case(case)} binds '
        f'it to {got}. Parametrize a Boolean, or drop the phrase spec and let the '
        f'column hold the value.{location_suffix(case.source)}'
    )


def check_attachment_labels(
    baseline: AbstractSet[AttachmentLabel],
    others: Iterable[tuple[CapturedScenario, AbstractSet[AttachmentLabel]]],
    group: Group,
) -> None:
    """Rule 5: a step whose set of attachment labels differs across cases.

    A label names its payload; the payload is what varies, and the row already
    says which case it belongs to. Content and content type are exempt by
    design — varying those is what the `attachment` column is for. The
    comparison is over the *distinct* labels, so a label attached a different
    number of times does not raise.

    Takes label *sets*, each with its case so the message can name it.
    """
    for case, other in others:
        differing = sorted(baseline ^ other)
        if not differing:
            continue
        raise _grouping_error(
            group,
            f'attachment label {differing[0]!r} in {_test_name(group.anchor)!r} is '
            f'attached in case {_case(case)} but not case '
            f'{_case(group.baseline)} (or the other way round) — a label '
            f'names the payload and must read the same in every case. Use a '
            f'constant label and let the content vary: attach("<constant>", …).',
        )


def check_constant_term_ref(
    part: CapturedTermRef, site: PartSite, group: Group
) -> None:
    """Rule 4: a term ref must name the same term and read the same in every case.

    No exemption for one a parametrize column binds. Rejected rather than
    promoted, because promotion would strip the term ref out of the grouped
    tree, and story coverage matches on term-ref identities. The grouped tree
    keeps a single `term_id` and a single display either way, so a varying ref
    would file every case's value under the first case's.
    """
    identity = (part.term_id, part.display)
    for case_part in _case_term_refs(site, group):
        if (case_part.term_id, case_part.display) == identity:
            continue
        raise _grouping_error(
            group,
            f'glossary term ref {{{part.expression or part.display}}} in '
            f'{_test_name(group.anchor)!r} varies across parametrize '
            f'cases — a term ref must name the same term and read the '
            f'same in every case. Split the term ref from the value: '
            f'{site.phase}(t"{{pg[\'Term\']}} {{value}} …"), or use @scenario(..., '
            f'group_parametrized=False) to emit one scenario per case.',
        )


def _case_term_refs(site: PartSite, group: Group) -> Iterator[CapturedTermRef]:
    """The term ref at the baseline's position in each comparable case.

    Rule 6 pins every comparable case to the baseline's template, so a term ref
    here is a term ref there; what may still differ is which term it names and
    how it reads.
    """
    for _node_id, case_part in group.parts_at(site):
        assert isinstance(case_part, CapturedTermRef), (
            'rule 6 admits only cases shaped like the baseline'
        )
        yield case_part


def _grouping_error(group: Group, body: str) -> PytestGivenError:
    """A rejected-form error, located the way a lint finding is.

    A step-level anchor is not available: a step's source is captured only
    when lint is enabled, and these rules must hold with lint off.
    """
    return PytestGivenError(f'{body}{location_suffix(group.anchor.source)}')


def _test_name(scenario: CapturedScenario) -> str:
    return scenario.id


def _case(scenario: CapturedScenario) -> str:
    assert scenario.case_identity is not None
    return f'[{scenario.case_identity.id}]'


class StepSignature(NamedTuple):
    """What a grouped tree requires every case's step to share: where it sits,
    its phase, and the sentences it claims."""

    path: StepPath
    phase: Phase
    pins: tuple[Pin, ...] | None


class PartKey(NamedTuple):
    """What a part contributes to its narration's template: its kind, the text
    a divergence message names it by, and the rendering details that must match
    without being worth naming."""

    kind: str
    label: str
    detail: Format | None = None


def step_shape(indexed: Iterable[tuple[StepPath, CapturedStep]]) -> list[StepSignature]:
    """A case's tree reduced to what a grouped tree must share: where each step
    sits, its phase, and the sentences it claims.

    Paths carry the nesting, so this needs no recursion — a `walk_steps`
    mapping is already DFS pre-order.

    `pins` is in here because `pins=` is a per-call argument, so
    `given(t'…', pins=a if flag else b)` gives two cases genuinely
    different pins at one path. The grouped tree keeps a single set, and
    `report.coverage` reads exactly that field to credit story coverage — the
    same lie rule 4 refuses a varying term ref to prevent.
    """
    return [StepSignature(path, step.phase, step.pins) for path, step in indexed]


def step_structure(signature: list[StepSignature]) -> list[tuple[StepPath, Phase]]:
    """The signature without its sentences — where the steps sit and what
    phase each is."""
    return [(step.path, step.phase) for step in signature]


def part_key(part: CapturedPart) -> PartKey:
    """A part reduced to its template.

    Never `rendered`, which is exactly what grouping promotes into a column,
    and never a term ref's `display` — rule 4 governs that, and names it as the
    authoring error it is where a template divergence would only report that
    two cases disagree.
    """
    match part:
        case NarrationLiteral(value=value):
            return PartKey('literal', value)
        case CapturedValue(
            expression=expression, conversion=conversion, format_spec=format_spec
        ):
            return PartKey('value', expression or '', (conversion, format_spec))
        case CapturedPlaceholder(
            name=name, conversion=conversion, format_spec=format_spec
        ):
            return PartKey('placeholder', name, (conversion, format_spec))
        case CapturedTermRef(expression=expression):
            return PartKey('term', expression or '')


def narration_difference(
    baseline_keys: list[PartKey], case: CapturedNarration
) -> str | None:
    """How the case's narration differs from the baseline's keys as a template,
    or None when they agree."""
    case_keys = [part_key(part) for part in case.parts]
    if [key.kind for key in baseline_keys] != [key.kind for key in case_keys]:
        return 'a differently shaped narration'
    for baseline_key, other_key in zip(baseline_keys, case_keys, strict=True):
        if baseline_key == other_key:
            continue
        if baseline_key.label == other_key.label:
            # Same kind, same label: what differs is the `detail` — the
            # conversion and format spec — so naming the labels would quote
            # the same string twice.
            return (
                f'a different formatting of {baseline_key.label!r} '
                f'({detail_text(baseline_key)} vs {detail_text(other_key)})'
            )
        if baseline_key.kind == 'literal':
            return f'different wording ({baseline_key.label!r} vs {other_key.label!r})'
        return f'a different expression ({baseline_key.label!r} vs {other_key.label!r})'
    return None


def detail_text(key: PartKey) -> str:
    """A part's conversion and format spec as an author wrote them."""
    if key.detail is None:
        return 'no formatting'
    conversion, format_spec = key.detail
    return _written_format(conversion, format_spec) or 'no formatting'


def _written_format(conversion: str | None, format_spec: str) -> str:
    return (
        f'{"!" + conversion if conversion else ""}'
        f'{":" + format_spec if format_spec else ""}'
    )
