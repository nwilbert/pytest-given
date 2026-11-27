"""What a narration part says in the report, and the raw interpolation the
capture model keeps beside it."""

import json

import pytest

from pytest_given import Template
from pytest_given.capture.template import narration_from
from pytest_given.grouping import ParamSpec, group_parametrized
from pytest_given.model import (
    CapturedPlaceholder,
    CapturedScenario,
    CapturedStep,
    CapturedTermRef,
    CapturedValue,
    Narration,
    NarrationLiteral,
    NodeId,
    Phrases,
    PytestGivenError,
    ReportData,
    TermId,
    report_to_dict,
)
from pytest_given.plugin.capture_document import (
    session_capture_from_dict,
    session_capture_to_dict,
)
from pytest_given.plugin.session_capture import SessionCapture
from tests.unit.delta.builders import meta
from tests.unit.grouping.cases import captured

RAW_KEYS = {'expression', 'format_spec', 'conversion'}


def _captured_scenario() -> CapturedScenario:
    narration = Narration(
        text='a guest pays 3 for {size}',
        parts=(
            NarrationLiteral(value='a '),
            CapturedTermRef(term_id=TermId('guest'), display='guest', expression='pg'),
            NarrationLiteral(value=' pays '),
            CapturedValue(
                rendered='3', expression='n', format_spec='d', conversion='r'
            ),
            NarrationLiteral(value=' for '),
            CapturedPlaceholder(
                name='size',
                column_id='size',
                literal=True,
                conversion='r',
                format_spec='>4',
            ),
        ),
    )
    return CapturedScenario(
        id=NodeId('t.py::test_pay'),
        narration=narration,
        suite=['t'],
        slug='t/pay',
        steps=[CapturedStep(phase='given', narration=narration)],
    )


def _dicts(node: object) -> list[dict[str, object]]:
    if isinstance(node, dict):
        return [node, *(d for value in node.values() for d in _dicts(value))]
    if isinstance(node, list):
        return [d for value in node for d in _dicts(value)]
    return []


def test_the_report_json_leaves_out_every_raw_interpolation_field() -> None:
    written = report_to_dict(
        ReportData(metadata=meta(), scenarios=[_captured_scenario()])
    )

    assert not any(RAW_KEYS & set(d) for d in _dicts(written))
    placeholder = written['scenarios'][0]['narration']['parts'][-1]  # type: ignore[index]
    assert placeholder == {
        'name': 'size',
        'column_id': 'size',
        'literal': True,
        'phrases': None,
    }


def test_a_session_capture_keeps_the_raw_interpolation_fields() -> None:
    scenario = _captured_scenario()
    capture = SessionCapture(
        scenarios=[scenario], collection_index={}, stories=[], glossary=None
    )

    [restored] = session_capture_from_dict(
        json.loads(json.dumps(session_capture_to_dict(capture)))
    ).scenarios

    assert restored == scenario
    assert isinstance(restored.steps[0].narration.parts[3], CapturedValue)


@pytest.mark.parametrize(
    ('template', 'literal', 'phrases'),
    [
        ('{x!r}', True, None),
        ('{x!a}', True, None),
        ('{x!s}', False, None),
        ('{x:>4}', False, None),
        ('{x:iced|hot}', False, Phrases(true='iced', false='hot')),
    ],
)
def test_a_placeholder_says_whether_it_is_literal_and_its_phrases(
    template: str, literal: bool, phrases: Phrases | None
) -> None:
    [part] = narration_from(Template(template)).parts
    assert isinstance(part, CapturedPlaceholder)
    assert (part.literal, part.phrases) == (literal, phrases)


def test_a_varying_value_whose_expression_is_unknown_is_refused() -> None:
    """A JavaScript tagged template can lose an interpolation's source text."""

    def case(n: int) -> CapturedScenario:
        return captured(
            id=NodeId(f't.py::test_x[{n}]'),
            narration=Narration(text='x'),
            suite=['t'],
            steps=[
                CapturedStep(
                    phase='given',
                    narration=Narration(
                        text=f'{n} cups',
                        parts=(
                            CapturedValue(rendered=str(n), expression=None),
                            NarrationLiteral(value=' cups'),
                        ),
                    ),
                )
            ],
        )

    cases = [case(1), case(2)]
    param_info = {
        NodeId(f't.py::test_x[{n}]'): ParamSpec(names=['n'], values=[n]) for n in (1, 2)
    }
    with pytest.raises(PytestGivenError, match='expression is unknown'):
        group_parametrized(cases, param_info)
