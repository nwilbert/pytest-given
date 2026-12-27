"""The per-case path: each case of a scenario that declines the merge with
`@scenario(group_parametrized=False)` becomes a scenario of its own.

What the grouped path renders as a token pointing at a column, this path
renders as the case's own value.
"""

from dataclasses import replace

from ..capture import resolved_placeholder_part
from ..model import (
    CapturedPart,
    CapturedPlaceholder,
    CapturedScenario,
    placeholder_mismatch,
)
from .checks import check_case_phrase_values
from .narration import rebuilt
from .raw_params import ParamInfo, RawParamValue, case_key


def per_case_scenarios(
    cases: list[CapturedScenario], param_info: ParamInfo
) -> list[CapturedScenario]:
    """Each case of an opted-out group as its own scenario, its placeholders
    filled from its own parameters. Its title stays as authored, and its case
    ID comes from its `case_identity` wherever the title shows."""
    return [_substituted(case, param_info[case_key(case)].params) for case in cases]


def _substituted(
    scenario: CapturedScenario, params: dict[str, RawParamValue]
) -> CapturedScenario:
    """The case with its title's placeholders filled from its own parameters."""
    check_case_phrase_values(scenario, params)
    return replace(
        scenario,
        narration=rebuilt(
            scenario.narration, lambda _index, part: _substituted_part(part, params)
        ),
    )


def _substituted_part(
    part: CapturedPart, params: dict[str, RawParamValue]
) -> CapturedPart:
    if not isinstance(part, CapturedPlaceholder):
        return part
    if part.name not in params:
        raise placeholder_mismatch(part.name, list(params))
    return resolved_placeholder_part(part, params[part.name])
