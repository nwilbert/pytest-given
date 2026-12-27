"""The report more than one model test reads."""

from pytest_given.model import (
    Attachment,
    AttachmentRef,
    CaseId,
    Clause,
    Definition,
    ErrorCause,
    ErrorInfo,
    Glossary,
    GlossaryTerm,
    Metadata,
    Narration,
    NarrationLiteral,
    NarrationPlaceholder,
    NarrationTermRef,
    NarrationValue,
    NodeId,
    ParameterCase,
    ParameterColumn,
    ParameterTable,
    Pin,
    ReportData,
    Scenario,
    Sentence,
    SentenceId,
    SourceLocation,
    Step,
    Story,
    StoryId,
    TermId,
    Tool,
    TracebackFrame,
)
from tests.unit.builders import image


def every_field_populated() -> ReportData:
    """A report exercising every optional field and every union variant."""
    term = GlossaryTerm(
        id=TermId('guest'),
        kind='actor',
        canonical='Guest',
        definition=Definition.literal('someone who books'),
        source=SourceLocation(relpath='g.py', line=3),
    )
    story = Story(
        id=StoryId('booking'),
        title='Booking',
        source=SourceLocation(relpath='s.py', line=1),
        sentences=(
            Sentence(
                id=SentenceId(1),
                clauses=(
                    Clause(
                        parts=(
                            NarrationTermRef(term_id=TermId('guest'), display='Guest'),
                            NarrationLiteral(value='books'),
                            NarrationTermRef(term_id=TermId('room'), display='Room'),
                        )
                    ),
                ),
            ),
        ),
    )
    step = Step(
        phase='given',
        narration=Narration(
            text='a Guest with 2 rooms',
            parts=(
                NarrationLiteral(value='a '),
                NarrationTermRef(term_id=TermId('guest'), display='Guest'),
                NarrationValue(rendered='2'),
                NarrationPlaceholder(name='rooms', column_id='rooms'),
            ),
        ),
        attachments=[
            Attachment(label='payload', content='{"a": 1}', content_type='json'),
            AttachmentRef(
                label='varies', content_type='text', column_id='attachment:0'
            ),
            image(),
        ],
        fixture_name='shop',
        pins=(Pin(story_id=StoryId('booking'), sentence_id=SentenceId(1)),),
        children=[Step(phase='then', narration=Narration(text='it holds'))],
    )
    scenario = Scenario(
        id=NodeId('t.py::test_a'),
        narration=Narration(
            text='A booking', parts=(NarrationLiteral(value='A booking'),)
        ),
        suite=['t'],
        slug='t.py::test_a',
        tags=['smoke'],
        status='failed',
        duration_ms=12,
        steps=[step],
        parameters=ParameterTable(
            columns=[
                ParameterColumn(id='rooms', name='rooms', kind='param'),
                ParameterColumn(id='derived:0', name='total', kind='derived'),
                ParameterColumn(id='attachment:0', name='varies', kind='attachment'),
            ],
            cases=[
                ParameterCase(
                    id=CaseId('5'),
                    node_id=NodeId('t.py::test_x[5]'),
                    values=[
                        '2',
                        'four',
                        Attachment(label='varies', content='x', content_type='text'),
                    ],
                    status='failed',
                    error=ErrorInfo(
                        message='boom',
                        frames=[
                            TracebackFrame(
                                path='t.py',
                                line=9,
                                func='test_a',
                                code='assert x',
                                is_internal=False,
                            )
                        ],
                        error_tail='E   AssertionError',
                        causes=[
                            ErrorCause(
                                frames=[
                                    TracebackFrame(
                                        path='t.py',
                                        line=3,
                                        func='load',
                                        code='raise E',
                                        is_internal=False,
                                    )
                                ],
                                error_tail='E   ValueError',
                                connector='During handling of the above '
                                'exception, another exception occurred:',
                            )
                        ],
                    ),
                )
            ],
        ),
        error=ErrorInfo(
            message='boom',
            frames=[],
            error_tail=None,
            further=[ErrorInfo(message='and another')],
        ),
        reason=None,
        source=SourceLocation(relpath='t.py', line=5),
        story_ids=(StoryId('booking'),),
        pins=(Pin(story_id=StoryId('booking'), sentence_id=SentenceId(1)),),
    )
    return ReportData(
        metadata=Metadata(
            project='p',
            timestamp='2026-09-02',
            tools=(
                Tool(role='language', name='Python', version='3.14.0'),
                Tool(role='runner', name='pytest', version='9'),
                Tool(role='recorder', name='pytest-given', version='0.1'),
            ),
            commit_sha='abc123',
            title='A title',
        ),
        scenarios=[scenario],
        stories=[story],
        glossary=Glossary(terms=[term]),
    )
