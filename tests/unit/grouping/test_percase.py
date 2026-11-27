"""Unit tests for the per-case path: a scenario that declines the merge."""

from dataclasses import replace

import pytest

from pytest_given import Glossary, Template, given, scenario, then, when
from pytest_given.capture.template import narration_from
from pytest_given.grouping import ParamInfo, ParamSpec, group_parametrized
from pytest_given.model import (
    Narration,
    NarrationLiteral,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    NodeId,
    PytestGivenError,
    Scenario,
    SourceLocation,
    Step,
    TermId,
    narration_text,
    shown_title,
)
from tests.ubiquitous_language import pg
from tests.unit.grouping.cases import captured


def _opted_out_group(
    name: str | Template | Narration,
    *,
    values: tuple[object, ...] = (200, 300),
    names: tuple[str, ...] = ('cup_size',),
    steps: list[Step] | None = None,
    statuses: tuple[str, ...] = ('passed', 'passed'),
) -> tuple[list[Scenario], ParamInfo]:
    """A group of cases whose scenario declined the merge.

    One entry of `values` per case — a tuple where `names` has more than one
    column, matching the node ID pytest would build from it. `name` goes
    through `narration_from`, so the parts under test are the ones `@scenario`
    actually records rather than a hand-built stand-in.
    """
    cases = [v if isinstance(v, tuple) else (v,) for v in values]
    ids = [NodeId('t::x[{}]'.format('-'.join(str(v) for v in case))) for case in cases]
    scenarios = [
        captured(
            id=node_id,
            narration=narration_from(name),
            module='m',
            status=status,
            steps=steps or [],
        )
        for node_id, status in zip(ids, statuses, strict=True)
    ]
    param_info = {
        node_id: ParamSpec(names=list(names), values=list(case), group=False)
        for node_id, case in zip(ids, cases, strict=True)
    }
    return scenarios, param_info


def test_a_phrased_title_renders_each_cases_own_phrase() -> None:
    scenarios, param_info = _opted_out_group(
        Template('it {pinned:is pinned|is not}'),
        values=(True, False),
        names=('pinned',),
    )
    result = group_parametrized(scenarios, param_info)
    assert [shown_title(s).text for s in result] == [
        'it is pinned [True]',
        'it is not [False]',
    ]


@pytest.mark.parametrize('position', ['title', 'label'])
def test_a_phrased_template_refuses_a_non_boolean_case_by_location(
    position: str,
) -> None:
    template = Template('it {pinned:is pinned|is not}')
    label = Step(phase='given', narration=narration_from(template))
    scenarios, param_info = _opted_out_group(
        template if position == 'title' else 'Pinning',
        values=(True, None),
        names=('pinned',),
        steps=[label] if position == 'label' else [],
    )
    located = [
        replace(case, source=SourceLocation(relpath='tests/t.py', line=12))
        for case in scenarios
    ]
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(located, param_info)
    message = str(excinfo.value)
    assert '{pinned:is pinned|is not}' in message
    assert "'t::x'" in message
    assert 'case [None] binds it to NoneType' in message
    assert 't.py:12' in message
    assert 'bind it to a local' not in message


def test_opted_out_group_emits_one_scenario_per_case() -> None:
    scenarios, param_info = _opted_out_group('Brew coffee')
    result = group_parametrized(scenarios, param_info)
    assert [s.id for s in result] == [s.id for s in scenarios]
    assert all(s.parameters is None for s in result)


def test_str_name_takes_the_parametrize_id() -> None:
    scenarios, param_info = _opted_out_group('Brew coffee')

    result = group_parametrized(scenarios, param_info)

    assert [shown_title(s).text for s in result] == [
        'Brew coffee [200]',
        'Brew coffee [300]',
    ]


def test_template_name_substitutes_this_case_values() -> None:
    scenarios, param_info = _opted_out_group(Template('Brew {cup_size} ml'))

    result = group_parametrized(scenarios, param_info)

    assert [shown_title(s).text for s in result] == [
        'Brew 200 ml [200]',
        'Brew 300 ml [300]',
    ]
    assert not any(
        isinstance(part, NarrationPlaceholder)
        for s in result
        for part in s.narration.parts
    )


def test_step_placeholders_substitute_this_case_values() -> None:
    """An `Annotated[..., given(Template(...))]` label reaches grouping
    unresolved; with no parameter table to fill it, this path renders it."""
    label = narration_from(Template('a {cup_size} ml cup'))
    scenarios, param_info = _opted_out_group(
        'Brew coffee',
        steps=[
            Step(
                phase='given',
                narration=label,
                children=[Step(phase='when', narration=label)],
            )
        ],
    )

    result = group_parametrized(scenarios, param_info)

    assert result[0].steps[0].narration.text == 'a 200 ml cup'
    assert result[0].steps[0].children[0].narration.text == 'a 200 ml cup'
    assert result[1].steps[0].narration.text == 'a 300 ml cup'


def test_every_title_carries_its_parametrize_id() -> None:
    """A Template naming only some columns renders the same text for cases that
    differ only in the rest; the id is what tells them apart, so every case
    carries it rather than only the ones that would collide."""
    scenarios, param_info = _opted_out_group(
        Template('Brew {cup_size} ml'),
        names=('cup_size', 'milk'),
        values=((200, 'oat'), (200, 'soy')),
    )

    result = group_parametrized(scenarios, param_info)

    assert [shown_title(s).text for s in result] == [
        'Brew 200 ml [200-oat]',
        'Brew 200 ml [200-soy]',
    ]


def test_suffixed_glossary_name_keeps_its_term_ref_and_carries_the_suffix() -> None:
    """The suffix lands in the parts too, so the term ref survives and the
    text still reads as what the parts render."""
    name = Narration(
        text='Barista brews',
        parts=(
            NarrationTermRef(
                term_id=TermId('barista'), display='Barista', expression='pg["Barista"]'
            ),
            NarrationLiteral(value=' brews'),
        ),
    )
    scenarios, param_info = _opted_out_group(name, values=(200,), statuses=('passed',))

    narration = shown_title(group_parametrized(scenarios, param_info)[0])

    assert narration.text == 'Barista brews [200]'
    assert isinstance(narration.parts[0], NarrationTermRef)
    assert narration_text(narration.parts) == narration.text


@scenario(
    t'A per-case {pg["Scenario title"].l} is recorded as authored, and its '
    t'{pg["Case ID"].l} is appended wherever the title shows',
    tags=['parametrization', 'spec/language-neutral-schema'],
)
def test_a_per_case_title_is_authored_and_shown_with_its_case_id() -> None:
    """The case ID is a field of its own, so no reader cuts it out of a title.
    It is generated from values, not written as prose, so no span is read in
    it."""
    with given(
        t'a {pg["Parametrized scenario"].l} titled "Split" that declines the '
        t'{pg["Group"]("grouping")}, with the case ID a*b*c'
    ):
        scenarios, param_info = _opted_out_group(
            'Split', values=('a*b*c',), statuses=('passed',)
        )
    with when(t'its {pg["Case"].l} becomes a {pg["Scenario"].l} of its own'):
        [per_case] = group_parametrized(scenarios, param_info)
    with then('its title is recorded as "Split", and its case ID as a*b*c'):
        assert per_case.narration.text == 'Split'
        assert per_case.case_identity is not None
        assert per_case.case_identity.id == 'a*b*c'
    with then(
        'the title shows as "Split [a*b*c]", the case ID a value part whose '
        'asterisks are not read as emphasis'
    ):
        assert shown_title(per_case).parts == (
            NarrationLiteral(value='Split'),
            NarrationLiteral(value=' ['),
            NarrationValue(rendered='a*b*c', expression=''),
            NarrationLiteral(value=']'),
        )


def test_a_template_title_ends_with_its_case_id_as_a_value() -> None:
    scenarios, param_info = _opted_out_group(
        Template('Brew {cup_size} ml'), values=(200,), statuses=('passed',)
    )

    narration = shown_title(group_parametrized(scenarios, param_info)[0])

    assert narration.text == 'Brew 200 ml [200]'
    assert narration.parts[-3:] == (
        NarrationLiteral(value=' ['),
        NarrationValue(rendered='200', expression=''),
        NarrationLiteral(value=']'),
    )


def test_substitution_applies_format_spec_and_conversion() -> None:
    """Regression cover: a placeholder renders the way the same interpolation
    would in a t-string."""
    scenarios, param_info = _opted_out_group(
        Template('Brew {cup_size:03d} ml'), values=(7,), statuses=('passed',)
    )

    result = group_parametrized(scenarios, param_info)

    assert shown_title(result[0]).text == 'Brew 007 ml [7]'


def test_failed_and_skipped_cases_are_emitted_with_their_own_outcome() -> None:
    """Regression cover: where the grouped view showed a table row, the report
    now shows one scenario per outcome."""
    scenarios, param_info = _opted_out_group(
        'Brew coffee', statuses=('failed', 'skipped')
    )

    result = group_parametrized(scenarios, param_info)

    assert [s.status for s in result] == ['failed', 'skipped']


@pytest.mark.parametrize('slot', ['{cup_zize}', '{cup_zize:small|large}'])
def test_a_placeholder_naming_no_parameter_raises(slot: str) -> None:
    """The safety net the grouped path has too: a placeholder that matches no
    parametrize column is a typo, not a value."""
    scenarios, param_info = _opted_out_group(
        Template(f'Brew {slot} ml'), values=(200,), statuses=('passed',)
    )

    with pytest.raises(PytestGivenError, match='cup_zize'):
        group_parametrized(scenarios, param_info)


def test_a_declined_scenario_title_slot_resolves_a_term_instance_to_a_term_ref() -> (
    None
):
    """`group_parametrized=False` is what rule 4 tells an author to reach for
    when a term ref has to vary per case, so the slot it substitutes has to
    resolve a term instance the way the grouped path's cell does — to the
    instance's display, not to the whole `Glossary` dataclass repr.
    """
    glossary = Glossary()
    guest = glossary.actor('Guest')
    scenarios, param_info = _opted_out_group(
        Template('{who} books'),
        values=(guest('Alice'),),
        names=('who',),
        statuses=('passed',),
    )

    narration = group_parametrized(scenarios, param_info)[0].narration

    assert narration.text.startswith('Alice books')
    part = narration.parts[0]
    assert isinstance(part, NarrationTermRef)
    assert (part.term_id, part.display) == (TermId('guest'), 'Alice')
