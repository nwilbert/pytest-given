"""What one group *is*, before anything is promoted out of it.

Immutable and derived once, so the checks and the templatize walk cannot
disagree about which cases are in play or what each case bound. The columns
they build up are `columns.ColumnBuilder`'s, kept apart so a module that only
inspects a group — `checks` — does not also carry the ability to add one.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from ..model import (
    CapturedScenario,
    CapturedStep,
    NarrationPart,
    NodeId,
    Phase,
    StepPath,
    walk_steps,
)
from .narration import PartIndex
from .raw_params import ParamInfo, RawParamValue, case_key

# A slot's rendering details as the author wrote them: `(conversion,
# format_spec)`. `None` for the pair as a whole means "no formatting at all",
# which `columns.param_cell` renders differently from an empty spec.
type Format = tuple[str | None, str]


@dataclass(frozen=True, kw_only=True)
class PartSite:
    """Where the walk is: one narration part's position in the baseline tree.

    `path` indexes a step among its siblings, `index` a part within that step's
    narration. `phase` rides along because a refusal message quotes it.
    """

    path: StepPath
    index: PartIndex
    phase: Phase


@dataclass(frozen=True, kw_only=True)
class Group:
    """One parametrized test's cases, and everything derived from them."""

    cases: list[CapturedScenario]
    param_names: list[str]
    # The case a grouped scenario takes its identity from: the first, so the
    # report keeps the file's declaration order.
    anchor: CapturedScenario
    # The case whose tree defines the shared structure the walk templatizes.
    baseline: CapturedScenario
    # The passed cases — every one of them. Rule 6 has already refused a group
    # whose passed cases narrate different templates, so positional comparison
    # is safe by construction. A non-passed case drops out: a skipped one
    # records no steps and a failed one may abort mid-tree.
    comparable: list[CapturedScenario]
    # Each case's raw parametrize arguments by name. A `Template` slot — in a
    # step or in the scenario title — records no per-case rendering to compare
    # against, so what it renders has to be recomputed from these; see
    # `templatize._reconciled_slot`.
    case_params: dict[NodeId, dict[str, RawParamValue]]
    # Each case's tree keyed by position, so "the same position in every other
    # case" is a lookup rather than a parallel descent through several trees.
    indexed: dict[NodeId, dict[StepPath, CapturedStep]]

    def parts_at(self, site: PartSite) -> Iterator[tuple[NodeId, NarrationPart]]:
        """Each comparable case's narration part at the baseline's position.

        The one way across cases, so no caller spells the double lookup out.
        Indexed, never `.get`: rule 6 has already refused a group whose
        comparable cases differ in shape, so every baseline path exists in
        every one of them and carries a part of the baseline's kind there.
        """
        for case in self.comparable:
            step = self.indexed[case_key(case)][site.path]
            yield case_key(case), step.narration.parts[site.index]


def build_group(cases: list[CapturedScenario], param_info: ParamInfo) -> Group:
    comparable = [case for case in cases if case.status == 'passed']
    return Group(
        cases=cases,
        param_names=list(param_info[case_key(cases[0])].names),
        anchor=cases[0],
        baseline=_baseline(cases, comparable),
        comparable=comparable,
        case_params={
            case_key(case): param_info[case_key(case)].mapping() for case in cases
        },
        indexed={case_key(case): dict(walk_steps(case.steps)) for case in cases},
    )


def _baseline(
    cases: list[CapturedScenario], comparable: list[CapturedScenario]
) -> CapturedScenario:
    """The first passed case; failing that, the first case that recorded a
    tree; failing that, `cases[0]`.

    Which fallback matters: a skipped case has *no* steps, so preferring it
    over a failed one renders the scenario step-less and hides the failure a
    reader opened it for.
    """
    if comparable:
        return comparable[0]
    return next((case for case in cases if case.steps), cases[0])
