"""Deltas more than one test reads."""

from pytest_given.delta import (
    AttachmentDelta,
    CasePair,
    DeltaData,
    DeltaSide,
    DiffSegment,
    LineDelta,
    ParameterDelta,
    ScenarioDelta,
    StepDelta,
    TermDelta,
    TermFacts,
    TextSegment,
)
from pytest_given.delta.build import DeltaInputs, build_delta
from pytest_given.delta.schema import (
    CellDelta,
    ColumnPair,
    DeltaMetadata,
    GlossaryDelta,
    IdentityPair,
    Suggestion,
)
from pytest_given.model import (
    Attachment,
    AttachmentLabel,
    ColumnId,
    Glossary,
    NarrationValue,
    NodeId,
    ReportData,
    Tool,
)
from tests.unit.builders import (
    image,
    lit,
    meta,
    narr,
    ph,
    ref,
    scn,
    step,
    table,
    term,
)


def built_delta(
    before: ReportData,
    after: ReportData,
    *,
    before_label: str | None = None,
    after_label: str | None = None,
) -> DeltaData:
    return build_delta(
        DeltaInputs(
            before=before,
            after=after,
            before_label=before_label,
            after_label=after_label,
            tools=(Tool(role='builder', name='pytest-given', version='0.1.0'),),
            timestamp='2026-01-02T00:00:00+00:00',
        )
    ).delta


def full_delta() -> DeltaData:
    value = NarrationValue(rendered='3')
    words = (
        DiffSegment(
            mark='equal',
            before=(lit('a  '), ref('coffee', 'coffee')),
            after=(lit('a '), ref('coffee', 'Coffee')),
        ),
        DiffSegment(mark='removed', before=(lit('old'), value)),
        DiffSegment(mark='added', after=(ph('size', 'size'), lit('new'))),
    )
    before_scenario = scn(
        'tests/test_a.py::test_a[1]',
        'A brew',
        step(
            'given', narr(lit('a '), ref('coffee', 'coffee')), step('when', 'it pours')
        ),
        step('when', 'it cools'),
        step('then', 'it is gone'),
        parameters=table(
            [('size', 'param'), ('log', 'attachment')],
            ('1', [1, None]),
            ('gone', [2, image()]),
            custom=True,
        ),
    )
    after_scenario = scn(
        'tests/test_a.py::test_a[2]',
        'A brew',
        step('given', 'a cup', step('when', 'it fills'), step('when', 'it brews')),
        step('then', 'it is served'),
        tags=['fast'],
        status='failed',
        parameters=table(
            [('size', 'param'), ('shown', 'derived'), ('log', 'attachment')],
            ('2', [1, 'x', Attachment(AttachmentLabel('log'), 'a')], 'failed'),
        ),
    )
    changed = ScenarioDelta(
        change='changed',
        before=before_scenario,
        after=after_scenario,
        paired_by='rename-log',
        changed_in=('title', 'steps', 'attachments'),
        steps=(
            StepDelta(
                change='modified',
                before=(0,),
                after=(0, 1),
                words=words,
                children=(StepDelta(change='equal', before=(0, 0), after=(0, 0)),),
                attachments=(
                    AttachmentDelta(
                        change='modified',
                        before=0,
                        after=0,
                        lines=(
                            LineDelta(change='equal', before=0, after=0, count=2),
                            LineDelta(
                                change='modified',
                                before=2,
                                after=2,
                                words=(
                                    TextSegment(mark='equal', text='a '),
                                    TextSegment(mark='removed', text='b'),
                                    TextSegment(mark='added', text='c'),
                                ),
                            ),
                            LineDelta(change='removed', before=3),
                            LineDelta(change='added', after=3),
                        ),
                    ),
                    AttachmentDelta(change='equal', before=1, after=1),
                    AttachmentDelta(change='added', after=2),
                    AttachmentDelta(change='removed', before=2),
                ),
            ),
            StepDelta(change='added', after=(1,)),
            StepDelta(change='removed', before=(2,)),
        ),
        parameters=ParameterDelta(
            columns=(
                ColumnPair(
                    kind='param',
                    before=ColumnId('size'),
                    after=ColumnId('size'),
                    paired_by='name',
                ),
                ColumnPair(kind='derived', after=ColumnId('derived:0')),
                ColumnPair(
                    kind='attachment',
                    before=ColumnId('attachment:0'),
                    after=ColumnId('attachment:0'),
                    paired_by='name',
                ),
            ),
            cases=(
                CasePair(
                    before=NodeId('1'),
                    after=NodeId('2'),
                    paired_by='values',
                    changed_cells=(ColumnId('size'),),
                    changed_attachments=(
                        CellDelta(
                            column=ColumnId('attachment:0'),
                            lines=(LineDelta(change='added', after=0),),
                        ),
                    ),
                    id_changed=True,
                    status_changed=True,
                ),
                CasePair(before=NodeId('gone')),
            ),
        ),
    )
    return DeltaData(
        metadata=DeltaMetadata(
            before=DeltaSide(metadata=meta('aaa'), label='v1', suites=(('m', 'a'),)),
            after=DeltaSide(metadata=meta('bbb'), suites=(('m', 'a'), ('m', 'b'))),
            tools=(Tool(role='builder', name='pytest-given', version='0.2.0'),),
            timestamp='2026-02-02T00:00:00+00:00',
            title='Coffee changes for v2',
        ),
        scenarios=(
            changed,
            ScenarioDelta(change='added', after=after_scenario),
            ScenarioDelta(change='removed', before=before_scenario),
        ),
        unchanged=(IdentityPair(before='t::a', after='t::a'),),
        suggestions=(
            Suggestion(table='scenario', old='t::old', new='t::new'),
            Suggestion(table='scenario', old='t::a', cases={'1': '2'}),
            Suggestion(table='term', old='latte', new='flat-white'),
        ),
        glossary=GlossaryDelta(
            before=Glossary(terms=[term('coffee', 'coffee', definition='A drink.')]),
            after=Glossary(terms=[term('coffee', 'coffee', definition='A hot drink.')]),
            terms=(
                TermDelta(
                    change='changed',
                    before=term('coffee', 'coffee', definition='A drink.'),
                    after=term('coffee', 'coffee', definition='A hot drink.'),
                    paired_by='term-id',
                    before_facts=TermFacts(other_forms=('coffees',), scenario_count=2),
                    after_facts=TermFacts(scenario_count=3),
                    definition=(DiffSegment(mark='added', after=(lit('hot'),)),),
                ),
                TermDelta(change='added', after=term('tea', 'tea')),
            ),
            unchanged=(IdentityPair(before='tea', after='tea'),),
        ),
    )
