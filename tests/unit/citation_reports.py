"""Reports to cite, built from the model for the citation tests."""

from pytest_given.model import (
    CaseId,
    CaseIdentity,
    Definition,
    Glossary,
    GlossaryTerm,
    Metadata,
    Narration,
    NarrationTermRef,
    NodeId,
    ParameterCase,
    ParameterColumn,
    ParameterTable,
    ReportData,
    Scenario,
    Sentence,
    SentenceId,
    Status,
    Step,
    Story,
    StoryId,
    TermId,
    Tool,
    narration_of,
    param_id,
)
from pytest_given.plugin.node_ids import with_slugs
from pytest_given.report.citation_index import CitationTemplate
from tests.unit.delta.builders import split_node_id, test_slug

URL = 'https://example.org/report.html'


def scenario_(
    node_id: str,
    title: str = 'A title',
    *,
    status: Status = 'passed',
    tags: tuple[str, ...] = (),
    grouped: bool = False,
    other_cases: tuple[str, ...] = (),
    stories: tuple[str, ...] = (),
) -> Scenario:
    base, case = split_node_id(node_id)
    table = (
        ParameterTable(
            columns=[ParameterColumn(id=param_id('x'), name='x', kind='param')],
            cases=[
                ParameterCase(
                    id=CaseId(split_node_id(cited)[1] or cited),
                    node_id=NodeId(cited),
                    values=['1'],
                    status=status,
                )
                for cited in (node_id, *other_cases)
            ],
        )
        if grouped
        else None
    )
    case_identity = (
        CaseIdentity(id=CaseId(case), node_id=NodeId(node_id))
        if case is not None and not grouped
        else None
    )
    return Scenario(
        id=NodeId(base),
        narration=Narration(text=title),
        suite=['m'],
        case_identity=case_identity,
        slug=test_slug(node_id if case_identity else base),
        status=status,
        tags=list(tags),
        parameters=table,
        story_ids=tuple(StoryId(story) for story in stories),
    )


def story_(story_id: str, title: str | None = None) -> Story:
    return Story(
        id=StoryId(story_id),
        title=story_id if title is None else title,
        sentences=(Sentence(id=SentenceId(1), clauses=()),),
    )


def term_(name: str, definition: str | None = None) -> GlossaryTerm:
    return GlossaryTerm(
        id=TermId(name.lower()),
        kind='actor',
        canonical=name,
        definition=None if definition is None else Definition.literal(definition),
    )


def using_(term_id: str, used_by: Scenario) -> Scenario:
    """`used_by` with a further step holding a term ref to `term_id`."""
    used_by.steps = [
        *used_by.steps,
        Step(
            phase='given',
            narration=narration_of(
                [NarrationTermRef(term_id=TermId(term_id), display=term_id)]
            ),
        ),
    ]
    return used_by


def filled(template: CitationTemplate, row: list[str]) -> str:
    """As `app.js` fills a template: literal text and slot names alternate."""
    glyph, fragment, title, summary, html_title = [*row, '', ''][:5]
    values = {
        'glyph': glyph,
        'fragment': fragment,
        'title': title,
        'html_title': html_title or title,
        'summary': summary,
    }
    return ''.join(
        part if position % 2 == 0 else values[part]
        for position, part in enumerate(template)
    )


def report_(
    *scenarios: Scenario,
    stories: tuple[Story, ...] = (),
    terms: tuple[GlossaryTerm, ...] = (),
    report_url: str | None = URL,
) -> ReportData:
    return ReportData(
        metadata=Metadata(
            project='p',
            timestamp='t',
            tools=(
                Tool(role='language', name='Python', version='3.14.0'),
                Tool(role='runner', name='pytest', version='9'),
                Tool(role='recorder', name='pytest-given', version='0'),
            ),
            report_url=report_url,
        ),
        scenarios=with_slugs(list(scenarios)),
        stories=list(stories),
        glossary=Glossary(terms=list(terms)) if terms else None,
    )
