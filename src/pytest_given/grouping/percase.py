"""The per-case path: each case of a scenario that declines the merge with
`@scenario(group_parametrized=False)` becomes a scenario of its own.

What the grouped path renders as a token pointing at a column, this path
renders as the case's own value.
"""

from dataclasses import replace

from ..capture import try_term_ref
from ..model import (
    CapturedPart,
    CapturedPlaceholder,
    CapturedScenario,
    CapturedValue,
)
from .checks import check_case_phrase_values
from .columns import slot_text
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
    if scenario.status == 'passed':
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
    assert part.name in params, f'collection let {part.name!r} through'
    value = params[part.name]
    # A term ref can hold no format, so only an unformatted slot becomes one.
    if not part.conversion and not part.format_spec:
        term_ref = try_term_ref(value, part.name)
        if term_ref is not None:
            return term_ref
    return CapturedValue(
        rendered=slot_text(value, (part.conversion, part.format_spec)),
        expression=part.name,
        format_spec=part.format_spec,
        conversion=part.conversion,
    )
