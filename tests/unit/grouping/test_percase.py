"""Unit tests for the per-case path: a scenario that declines the merge."""

from dataclasses import replace

import pytest

from pytest_given import Glossary, given, scenario, then, when
from pytest_given import case as argument
from pytest_given.capture.template import TitleText, title_narration
from pytest_given.grouping import ParamInfo, ParamSpec, group_parametrized
from pytest_given.model import (
    CapturedTermRef,
    Narration,
    NarrationLiteral,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    NodeId,
    PytestGivenError,
    Scenario,
    SourceLocation,
    TermId,
    narration_text,
    shown_title,
)
from tests.ubiquitous_language import pg
from tests.unit.grouping.cases import captured


def _opted_out_group(
    name: TitleText | Narration,
    *,
    values: tuple[object, ...] = (200, 300),
    names: tuple[str, ...] = ('cup_size',),
    statuses: tuple[str, ...] = ('passed', 'passed'),
) -> tuple[list[Scenario], ParamInfo]:
    """A group of cases whose scenario declined the merge.

    One entry of `values` per case — a tuple where `names` has more than one
    column, matching the node ID pytest would build from it. `name` goes
    through `title_narration`, so the parts under test are the ones `@scenario`
    actually records rather than a hand-built stand-in.
    """
    cases = [v if isinstance(v, tuple) else (v,) for v in values]
    ids = [NodeId('t::x[{}]'.format('-'.join(str(v) for v in case))) for case in cases]
    scenarios = [
        captured(
            id=node_id,
            narration=title_narration(name),
            suite=['m'],
            status=status,
            steps=[],
        )
        for node_id, status in zip(ids, statuses, strict=True)
    ]
    param_info = {
        node_id: ParamSpec(dict(zip(names, case, strict=True)), group=False)
        for node_id, case in zip(ids, cases, strict=True)
    }
    return scenarios, param_info


def test_a_phrased_title_renders_each_cases_own_phrase() -> None:
    scenarios, param_info = _opted_out_group(
        t'it {argument.pinned:is pinned|is not}',
        values=(True, False),
        names=('pinned',),
    )
    result = group_parametrized(scenarios, param_info)
    assert [shown_title(s).text for s in result] == [
        'it is pinned [True]',
        'it is not [False]',
    ]


def test_a_phrased_title_refuses_a_non_boolean_case_by_location() -> None:
    scenarios, param_info = _opted_out_group(
        t'it {argument.pinned:is pinned|is not}',
        values=(True, None),
        names=('pinned',),
    )
    located = [
        replace(case, source=SourceLocation(relpath='tests/t.py', line=12))
        for case in scenarios
    ]
    with pytest.raises(PytestGivenError) as excinfo:
        group_parametrized(located, param_info)
    message = str(excinfo.value)
    assert '{case.pinned:is pinned|is not}' in message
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


def test_a_title_slot_takes_this_cases_value() -> None:
    scenarios, param_info = _opted_out_group(t'Brew {argument.cup_size} ml')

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


def test_every_title_carries_its_parametrize_id() -> None:
    """A title naming only some columns renders the same text for cases that
    differ only in the rest; the id is what tells them apart, so every case
    carries it rather than only the ones that would collide."""
    scenarios, param_info = _opted_out_group(
        t'Brew {argument.cup_size} ml',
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
            CapturedTermRef(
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
    t'A per-case {pg["scenario title"]} is recorded as authored and shown '
    t'with its {pg["case ID"]}',
    tags=['parametrization', 'spec/language-neutral-schema'],
)
def test_a_per_case_title_is_authored_and_shown_with_its_case_id() -> None:
    """The case ID is a field of its own, so no reader cuts it out of a title.
    It is generated from values, not written as prose, so no span is read in
    it."""
    with given(
        t'a {pg["parametrized scenario"]} titled "Split" that declines the '
        t'{pg["Group"]("grouping")}, with the case ID a*b*c'
    ):
        scenarios, param_info = _opted_out_group(
            'Split', values=('a*b*c',), statuses=('passed',)
        )
    with when(t'its {pg["case"]} becomes a {pg["scenario"]} of its own'):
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
            NarrationValue(rendered='a*b*c'),
            NarrationLiteral(value=']'),
        )


def test_a_slotted_title_ends_with_its_case_id_as_a_value() -> None:
    scenarios, param_info = _opted_out_group(
        t'Brew {argument.cup_size} ml', values=(200,), statuses=('passed',)
    )

    narration = shown_title(group_parametrized(scenarios, param_info)[0])

    assert narration.text == 'Brew 200 ml [200]'
    assert narration.parts[-3:] == (
        NarrationLiteral(value=' ['),
        NarrationValue(rendered='200'),
        NarrationLiteral(value=']'),
    )


def test_substitution_applies_format_spec_and_conversion() -> None:
    """Regression cover: a placeholder renders the way the same interpolation
    would in a t-string."""
    scenarios, param_info = _opted_out_group(
        t'Brew {argument.cup_size:03d} ml', values=(7,), statuses=('passed',)
    )

    result = group_parametrized(scenarios, param_info)

    assert shown_title(result[0]).text == 'Brew 007 ml [7]'


@scenario(
    t'A per-case {pg["scenario title"]} shows a value plainly where its format does '
    t'not fit',
    tags=['parametrization'],
)
def test_a_title_format_a_value_refuses_leaves_it_plain() -> None:
    with given(
        t'a {pg["parametrized scenario"]} titled "costs {{case.price:.2f}}" that '
        t'declines the {pg["Group"]("grouping")}, over 1.5 and "free"'
    ):
        scenarios, param_info = _opted_out_group(
            t'costs {argument.price:.2f}', values=(1.5, 'free'), names=('price',)
        )
    with when(t'each {pg["case"]} becomes a {pg["scenario"]} of its own'):
        result = group_parametrized(scenarios, param_info)
    with then('the first title reads "costs 1.50", the second "costs free"'):
        assert [s.narration.text for s in result] == ['costs 1.50', 'costs free']


def test_a_phrased_title_of_a_case_that_did_not_pass_shows_its_value() -> None:
    """Its fixture may have returned nothing, so the value is the raw param."""
    scenarios, param_info = _opted_out_group(
        t'it {argument.pinned:is pinned|is not}',
        values=(True, 'none'),
        names=('pinned',),
        statuses=('passed', 'skipped'),
    )
    result = group_parametrized(scenarios, param_info)
    assert [s.narration.text for s in result] == ['it is pinned', 'it none']


def test_failed_and_skipped_cases_are_emitted_with_their_own_outcome() -> None:
    """Regression cover: where the grouped view showed a table row, the report
    now shows one scenario per outcome."""
    scenarios, param_info = _opted_out_group(
        'Brew coffee', statuses=('failed', 'skipped')
    )

    result = group_parametrized(scenarios, param_info)

    assert [s.status for s in result] == ['failed', 'skipped']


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
        t'{argument.who} books',
        values=(guest('Alice'),),
        names=('who',),
        statuses=('passed',),
    )

    narration = group_parametrized(scenarios, param_info)[0].narration

    assert narration.text.startswith('Alice books')
    part = narration.parts[0]
    assert isinstance(part, NarrationTermRef)
    assert (part.term_id, part.display) == (TermId('guest'), 'Alice')
