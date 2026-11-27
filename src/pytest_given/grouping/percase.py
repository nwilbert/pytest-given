"""The per-case path: a scenario that declines the merge.

`@scenario(group_parametrized=False)` says the cases have nothing honest to
share, so each one leaves here as a scenario of its own — no parameter table,
no shared tree. What the grouped path renders as a token pointing at a column,
this path renders as the case's own value.
"""

from dataclasses import replace

from ..capture import resolved_placeholder_part
from ..model import (
    CapturedNarration,
    CapturedPart,
    CapturedPlaceholder,
    CapturedScenario,
    CapturedStep,
    placeholder_mismatch,
)
from .checks import check_case_phrase_values
from .narration import rebuilt
from .raw_params import ParamInfo, ParamSpec, RawParamValue, case_key


def per_case_scenarios(
    cases: list[CapturedScenario], param_info: ParamInfo
) -> list[CapturedScenario]:
    """Each case of an opted-out group as its own scenario, its placeholders
    filled from its own parameters. Its title stays as authored, and its case
    ID comes from its `case_identity` wherever the title shows."""
    return [_substituted(case, param_info[case_key(case)]) for case in cases]


def _substituted(scenario: CapturedScenario, spec: ParamSpec) -> CapturedScenario:
    """The case with every placeholder — in its name and in its steps — filled
    from its own parameters."""
    params = spec.mapping()
    check_case_phrase_values(scenario, params)
    return replace(
        scenario,
        narration=_substituted_narration(scenario.narration, params),
        steps=_substituted_steps(scenario.steps, params),
    )


def _substituted_steps(
    steps: list[CapturedStep], params: dict[str, RawParamValue]
) -> list[CapturedStep]:
    return [
        replace(
            step,
            narration=_substituted_narration(step.narration, params),
            children=_substituted_steps(step.children, params),
        )
        for step in steps
    ]


def _substituted_narration(
    narration: CapturedNarration, params: dict[str, RawParamValue]
) -> CapturedNarration:
    """Every placeholder replaced by what this case's parameters render."""
    return rebuilt(narration, lambda _index, part: _substituted_part(part, params))


def _substituted_part(
    part: CapturedPart, params: dict[str, RawParamValue]
) -> CapturedPart:
    if not isinstance(part, CapturedPlaceholder):
        return part
    if part.name not in params:
        raise placeholder_mismatch(part.name, list(params))
    return resolved_placeholder_part(part, params[part.name])
