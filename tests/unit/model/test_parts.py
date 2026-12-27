"""What a narration part says in the report, and the raw interpolation the
capture model keeps beside it."""

import json

import pytest

from pytest_given import case as argument
from pytest_given.capture.template import TitleText, title_narration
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
    ReportData,
    TermId,
    report_to_dict,
)
from pytest_given.plugin.capture_document import (
    session_capture_from_dict,
    session_capture_to_dict,
)
from pytest_given.plugin.session_capture import SessionCapture
from tests.unit.builders import meta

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
    ('title', 'literal', 'phrases'),
    [
        (t'{argument.x!r}', True, None),
        (t'{argument.x!a}', True, None),
        (t'{argument.x!s}', False, None),
        (t'{argument.x:>4}', False, None),
        (t'{argument.x:iced|hot}', False, Phrases(true='iced', false='hot')),
    ],
)
def test_a_placeholder_says_whether_it_is_literal_and_its_phrases(
    title: TitleText, literal: bool, phrases: Phrases | None
) -> None:
    [part] = title_narration(title).parts
    assert isinstance(part, CapturedPlaceholder)
    assert (part.literal, part.phrases) == (literal, phrases)
