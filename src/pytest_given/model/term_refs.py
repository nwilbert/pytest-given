"""Glossary term cross-references: where scenario narration and story prose name
each term, and in which other form. The Glossary view, the delta and the
`dead-term` lint rule read this index.
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field

from .schema import (
    Glossary,
    GlossaryTerm,
    NarrationPart,
    NarrationTermRef,
    Scenario,
    ScenarioIdentity,
    Step,
    Story,
    StoryId,
    TermId,
    TermKind,
    scenario_identity,
)
from .step_tree import iter_narrations
from .text import name_key, name_keys

_INSTANCE_KINDS: frozenset[TermKind] = frozenset({'actor', 'object'})


@dataclass
class GlossaryAggregation:
    """Aggregated cross-reference data for a single glossary term.

    `other_forms` holds an actor's or work object's instances (`Alice` for
    `Guest`) or an activity's inflections as story prose spells them (`searches
    for` for `search`), never a reading `is_own_name` accepts. A term has one
    kind, so one list serves both.
    """

    other_forms: list[str] = field(default_factory=list)
    stories: list[StoryId] = field(default_factory=list)


@dataclass(frozen=True)
class TermCrossRefs:
    """Per-term aggregations, and which scenarios reference each term.

    Built from one walk, so its readers agree on what counts as a reference.
    """

    aggregations: dict[TermId, GlossaryAggregation]
    term_scenarios: dict[TermId, list[ScenarioIdentity]]


def build_term_crossrefs[S: Step](
    scenarios: Sequence[Scenario[S]],
    glossary: Glossary | None,
    stories: Sequence[Story] = (),
) -> TermCrossRefs:
    """Per-term aggregations and the term-to-scenarios index.

    Scenario narrations contribute actor and work-object instances; story sentence prose
    contributes story refs, more instances, and activity surface forms. Scenario
    render order is preserved and each scenario appears at most once per term.
    """
    if glossary is None:
        return TermCrossRefs(aggregations={}, term_scenarios={})
    index = _FormIndex()
    term_scenarios: dict[TermId, list[ScenarioIdentity]] = {}
    for scenario in scenarios:
        seen: set[TermId] = set()
        for narration in iter_narrations(scenario):
            for term, display in _named_terms(narration.parts, glossary):
                # An activity's forms come from story prose alone.
                if term.kind in _INSTANCE_KINDS:
                    index.record_form(term, display)
                if term.id not in seen:
                    seen.add(term.id)
                    term_scenarios.setdefault(term.id, []).append(
                        scenario_identity(scenario)
                    )
    for story in stories:
        for sentence in story.sentences:
            for clause in sentence.clauses:
                for term, display in _named_terms(clause.parts, glossary):
                    index.record_story_ref(term, story.id)
                    if term.kind is not None:
                        index.record_form(term, display)
    return TermCrossRefs(aggregations=index.aggregations, term_scenarios=term_scenarios)


def is_own_name(display: str, term: GlossaryTerm) -> bool:
    """Whether a reference reads as the term's canonical name or its S-form, in
    any case — `Guest`, `guest.l` and `guest.l.s` alike — and so names the
    concept itself rather than an instance or an inflection of it."""
    return name_key(display) in name_keys(term.canonical)


def _named_terms(
    parts: Iterable[NarrationPart], glossary: Glossary
) -> Iterator[tuple[GlossaryTerm, str]]:
    """The term each term ref names, and how the ref reads. One naming a term
    outside the glossary renders as plain text, so it is no reference."""
    for part in parts:
        if isinstance(part, NarrationTermRef):
            term = glossary.get(part.term_id)
            if term is not None:
                yield term, part.display


class _FormIndex:
    """The aggregations, keyed by term id in first-observation order. Every
    `record_*` is idempotent."""

    def __init__(self) -> None:
        self.aggregations: dict[TermId, GlossaryAggregation] = {}
        self._read: set[tuple[TermId, str]] = set()

    def record_form(self, term: GlossaryTerm, display: str) -> None:
        if (term.id, display) in self._read:
            return
        self._read.add((term.id, display))
        if not is_own_name(display, term):
            self._aggregation(term).other_forms.append(display)

    def record_story_ref(self, term: GlossaryTerm, story_id: StoryId) -> None:
        stories = self._aggregation(term).stories
        if story_id not in stories:
            stories.append(story_id)

    def _aggregation(self, term: GlossaryTerm) -> GlossaryAggregation:
        return self.aggregations.setdefault(term.id, GlossaryAggregation())
