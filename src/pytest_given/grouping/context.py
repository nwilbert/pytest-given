"""What one group *is*, before anything is promoted out of it.

Immutable and derived once, so the checks and the templatize walk cannot
disagree about which cases are in play or what each case bound.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from ..model import (
    CapturedPart,
    CapturedScenario,
    CapturedStep,
    NodeId,
    Phase,
    StepPath,
    walk_steps,
)
from .narration import PartIndex
from .raw_params import ParamInfo, RawParamValue, case_key

# A slot's rendering details as the author wrote them: `(conversion,
# format_spec)`.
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
    # The cases whose setup stopped before every given annotation could be
    # read: their steps line up with no other case's.
    lacking_givens: frozenset[NodeId]
    # Each case's raw parametrize arguments by name. A slot in the scenario
    # title records no per-case rendering to compare against, so what it renders
    # has to be recomputed from these; see `templatize._reconciled_slot`.
    case_params: dict[NodeId, dict[str, RawParamValue]]
    # Each case's tree keyed by position, so "the same position in every other
    # case" is a lookup rather than a parallel descent through several trees.
    indexed: dict[NodeId, dict[StepPath, CapturedStep]]

    def parts_at(self, site: PartSite) -> Iterator[tuple[NodeId, CapturedPart]]:
        """Each comparable case's narration part at the baseline's position.

        Indexed, never `.get`: rule 6 has already refused a group whose
        comparable cases differ in shape.
        """
        for case in self.comparable:
            step = self.indexed[case_key(case)][site.path]
            yield case_key(case), step.narration.parts[site.index]


def build_group(cases: list[CapturedScenario], param_info: ParamInfo) -> Group:
    comparable = [case for case in cases if case.status == 'passed']
    lacking_givens = frozenset(
        case_key(case) for case in cases if param_info[case_key(case)].lacks_givens
    )
    return Group(
        cases=cases,
        param_names=list(param_info[case_key(cases[0])].params),
        anchor=cases[0],
        baseline=_baseline(cases, comparable, lacking_givens),
        comparable=comparable,
        lacking_givens=lacking_givens,
        case_params={
            case_key(case): param_info[case_key(case)].params for case in cases
        },
        indexed={case_key(case): dict(walk_steps(case.steps)) for case in cases},
    )


def _baseline(
    cases: list[CapturedScenario],
    comparable: list[CapturedScenario],
    lacking_givens: frozenset[NodeId],
) -> CapturedScenario:
    """The first passed case; failing that, the first case that recorded a
    tree, one with all its given annotations before one without; failing that,
    `cases[0]`.

    Which fallback matters: a skipped case has *no* steps, so preferring it
    over a failed one renders the scenario step-less and hides the failure a
    reader opened it for.
    """
    if comparable:
        return comparable[0]
    recorded = [case for case in cases if case.steps]
    whole = [case for case in recorded if case_key(case) not in lacking_givens]
    return next(iter([*whole, *recorded]), cases[0])
