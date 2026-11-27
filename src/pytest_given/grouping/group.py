"""The grouping pass: the N scenario records of a parametrized test collapsed
into one logical scenario carrying a parameter table.

Cases group on `(id, narration.text)` — one test, one name.
Everything else in the run passes through untouched. A group's own assembly —
baseline, comparable cases, cells, cases — happens here; the promoting is
`templatize`'s.
"""

from collections.abc import Iterable
from dataclasses import replace

from ..model import CapturedScenario, iter_steps, rolled_up_status
from .checks import check_phrase_values, check_rebound_params, check_same_template
from .columns import ColumnBuilder, narrated_column_order, param_cell_formats
from .context import build_group
from .percase import per_case_scenarios
from .raw_params import ParamInfo, case_key
from .templatize import templatize_scenario_title, templatize_steps

# What cases group on: one test function, one name.
type GroupKey = tuple[str, str]


def group_parametrized(
    scenarios: list[CapturedScenario], param_info: ParamInfo
) -> list[CapturedScenario]:
    """Group parametrized scenarios into single scenarios with parameter tables.
    The result is in no particular order: the report sorts it."""
    result: list[CapturedScenario] = []
    groups: dict[GroupKey, list[CapturedScenario]] = {}
    for scenario in scenarios:
        if scenario.case_identity is not None and case_key(scenario) in param_info:
            key = (scenario.id, scenario.narration.text)
            groups.setdefault(key, []).append(scenario)
        else:
            result.append(scenario)
    for cases in groups.values():
        if param_info[case_key(cases[0])].group:
            result.append(_grouped_scenario(cases, param_info))
        else:
            result.extend(per_case_scenarios(cases, param_info))
    return result


def _grouped_scenario(
    cases: list[CapturedScenario], param_info: ParamInfo
) -> CapturedScenario:
    group = build_group(cases, param_info)
    check_same_template(group)
    check_rebound_params(group)
    check_phrase_values(group)
    anchor, baseline = group.anchor, group.baseline
    # The scenario title is scanned alongside the steps — a `Template` title's
    # spec is a slot's spec, and often the only one in play.
    formats = param_cell_formats(
        [anchor.narration, *(s.narration for s in iter_steps(baseline.steps))],
        group.param_names,
    )
    builder = ColumnBuilder.for_params(group, formats)
    template_steps = templatize_steps(baseline.steps, (), builder)
    grouped_narration = templatize_scenario_title(anchor.narration, builder)

    table = builder.table(
        group.cases,
        narrated_column_order(grouped_narration, template_steps),
        {case_key(case) for case in cases if param_info[case_key(case)].custom_id},
    )
    # `replace` rather than a field-by-field rebuild: the fields a group
    # derives rather than inherits are then the only ones spelled out, and a
    # field added to `Scenario` later cannot go missing here by omission.
    # A grouped scenario names no case of its own: its `id` is the one its
    # cases share, and each case's identity sits in its row.
    # `error` is dropped because a grouped scenario carries none of its own —
    # each case's sits in the table. A reason goes only with its status, and
    # only when every case with that status shares it: the one xfailed or
    # skipped row of a table is seldom the anchor, and a group that skips or
    # xfails for more than one reason cannot carry one of them.
    status = rolled_up_status(case.status for case in table.cases)
    return replace(
        anchor,
        narration=grouped_narration,
        case_identity=None,
        status=status,
        duration_ms=sum(case.duration_ms for case in group.cases),
        steps=template_steps,
        parameters=table,
        error=None,
        reason=_shared_reason(
            case.reason for case in group.cases if status == case.status
        ),
    )


def _shared_reason(reasons: Iterable[str | None]) -> str | None:
    """The one reason these cases share, or None when they differ — a group
    cannot speak one case's reason for another."""
    distinct = set(reasons)
    return distinct.pop() if len(distinct) == 1 else None
