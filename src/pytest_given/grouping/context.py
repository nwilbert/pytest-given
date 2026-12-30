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
    # Every passed case. Rule 6 has already refused a group whose passed cases
    # narrate different templates, so positional comparison is safe by
    # construction. Only these can refuse the group over a value: a case that
    # did not pass costs nobody the report.
    passed: dict[NodeId, CapturedScenario]
    # Each case's raw parametrize arguments by name. A slot in the scenario
    # title records no per-case rendering to compare against, so what it renders
    # has to be recomputed from these; see `templatize._title_part`.
    case_params: dict[NodeId, dict[str, RawParamValue]]
    # Each case's tree keyed by position, so "the same position in every other
    # case" is a lookup rather than a parallel descent through several trees.
    indexed: dict[NodeId, dict[StepPath, CapturedStep]]
    # The steps each case shares with the baseline: all of them for a passed
    # case, once rule 6 has run, and those up to where it stopped or took
    # another path for any other. Rule 6 holds both to the baseline's template.
    shared: dict[NodeId, dict[StepPath, CapturedStep]]

    def steps_at(self, path: StepPath) -> dict[NodeId, CapturedStep]:
        """The step at the baseline's position, of each case that shares it."""
        return {
            node_id: steps[path]
            for node_id, steps in self.shared.items()
            if path in steps
        }

    def parts_at(self, site: PartSite) -> Iterator[tuple[NodeId, CapturedPart]]:
        """The narration part at the baseline's position, of each case that
        shares the step."""
        for node_id, step in self.steps_at(site.path).items():
            yield node_id, step.narration.parts[site.index]


def build_group(cases: list[CapturedScenario], param_info: ParamInfo) -> Group:
    passed = {case_key(case): case for case in cases if case.status == 'passed'}
    stopped_in_setup = frozenset(
        case_key(case) for case in cases if not param_info[case_key(case)].setup_passed
    )
    baseline = _baseline(cases, list(passed.values()), stopped_in_setup)
    indexed = {case_key(case): dict(walk_steps(case.steps)) for case in cases}
    shared = {
        # One that stopped in setup can lack a step in the middle, so that its
        # later ones stand where the baseline has another.
        node_id: {}
        if node_id in stopped_in_setup
        else _shared_steps(indexed[case_key(baseline)], steps)
        for node_id, steps in indexed.items()
    }
    return Group(
        cases=cases,
        param_names=list(param_info[case_key(cases[0])].params),
        anchor=cases[0],
        baseline=baseline,
        passed=passed,
        case_params={
            case_key(case): param_info[case_key(case)].params for case in cases
        },
        indexed=indexed,
        shared=shared,
    )


def _shared_steps(
    baseline: dict[StepPath, CapturedStep], steps: dict[StepPath, CapturedStep]
) -> dict[StepPath, CapturedStep]:
    """The case's steps up to where its tree parts from the baseline's: from
    there on it aborted, or failed down another path, and its own error says so."""
    shared: dict[StepPath, CapturedStep] = {}
    for (path, step), (case_path, case_step) in zip(
        baseline.items(), steps.items(), strict=False
    ):
        if (case_path, case_step.phase) != (path, step.phase):
            break
        shared[path] = case_step
    return shared


def _baseline(
    cases: list[CapturedScenario],
    passed: list[CapturedScenario],
    stopped_in_setup: frozenset[NodeId],
) -> CapturedScenario:
    """The first passed case; failing that, the first case that recorded a
    tree, one that got through its setup before one that did not; failing that,
    `cases[0]`.

    Which fallback matters: a skipped case has *no* steps, so preferring it
    over a failed one renders the scenario step-less and hides the failure a
    reader opened it for.
    """
    recorded = [case for case in cases if case.steps]
    set_up = [case for case in recorded if case_key(case) not in stopped_in_setup]
    return (passed or set_up or recorded or cases)[0]
