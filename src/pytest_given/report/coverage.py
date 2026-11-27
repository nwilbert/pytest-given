"""Scenario ↔ story-sentence coverage matching."""

from dataclasses import dataclass

from ..model import (
    NarrationTermRef,
    Pin,
    ReportData,
    Scenario,
    ScenarioIdentity,
    Sentence,
    SentenceId,
    Step,
    Story,
    StoryId,
    TermId,
    iter_steps,
    scenario_identity,
)

# Which sentences a scenario covers, per story it is listed under.
type CoverageMap = dict[ScenarioIdentity, dict[StoryId, set[SentenceId]]]


@dataclass(frozen=True)
class StoryIndex:
    """A story's sentences reduced to what matching needs, built once.

    Depends only on the story, so it is built once and shared across every
    scenario. `refs_by_sentence` is keyed by exactly the eligible sentences.
    """

    story_id: StoryId
    refs_by_sentence: dict[SentenceId, set[TermId]]
    sentences_by_term: dict[TermId, set[SentenceId]]
    ids: set[SentenceId]


def build_coverage_map(report: ReportData) -> CoverageMap:
    """Which sentences each scenario covers, keyed by node ID, then by story:
    every story in its `stories=`, even where nothing matched, and every other
    story it covers a sentence of, which only a pin reaches.

    Each story is indexed once and reused across scenarios.
    """
    indexes = [build_story_index(story) for story in report.stories]
    result: CoverageMap = {}
    for scenario in report.scenarios:
        per_story: dict[StoryId, set[SentenceId]] = {}
        for index in indexes:
            covered = compute_coverage(scenario, index)
            if covered or index.story_id in scenario.story_ids:
                per_story[index.story_id] = covered
        result[scenario_identity(scenario)] = per_story
    return result


def build_story_index(story: Story) -> StoryIndex:
    """Index *story* for matching.

    Under-anchored sentences (fewer than 2 distinct term refs) are excluded
    from *narration* matching: a step matches a sentence when it names every
    term the sentence does, so almost any step would match one term or none. A
    pin says what the narration cannot, so it reaches them too.
    """
    refs_by_sentence = {
        sentence.id: refs
        for sentence in story.sentences
        if _is_anchored(refs := sentence_term_refs(sentence))
    }
    sentences_by_term: dict[TermId, set[SentenceId]] = {}
    for sentence_id, refs in refs_by_sentence.items():
        for term_id in refs:
            sentences_by_term.setdefault(term_id, set()).add(sentence_id)
    return StoryIndex(
        story_id=story.id,
        refs_by_sentence=refs_by_sentence,
        sentences_by_term=sentences_by_term,
        ids={sentence.id for sentence in story.sentences},
    )


def sentence_term_refs(sentence: Sentence) -> set[TermId]:
    """The term ids a step has to name to match a sentence, across all its
    clauses. Words contribute nothing; an instance or inflection counts as
    its term, so `guest('Alice')` and `guest` are the same ref."""
    return {
        part.term_id
        for clause in sentence.clauses
        for part in clause.parts
        if isinstance(part, NarrationTermRef)
    }


def is_coverage_eligible(sentence: Sentence) -> bool:
    """A sentence participates in *narration* matching only if it carries at
    least two distinct glossary term refs. Under-anchored sentences (0 or 1
    distinct term) are excluded from it, and render 'not coverage-tracked'
    unless a pin covers them anyway."""
    return _is_anchored(sentence_term_refs(sentence))


def compute_coverage(scenario: Scenario, index: StoryIndex) -> set[SentenceId]:
    """The sentences this scenario covers in the indexed story.

    Narration matching runs only where nothing pins: not in a scenario with
    `pins=` (an empty one included), not for a step with `pins=`, and only
    against a story in the scenario's `stories=`. Every pin counts, whichever
    story it points into. Pins are intersected with the story's ids: a report
    replayed through `pytest-given report` is deserialized unvalidated, and a
    stale pin must not put a chip on a sentence that does not exist.
    """
    covered = _pinned_ids(scenario.pins or (), index)
    matching = scenario.pins is None and index.story_id in scenario.story_ids
    for step in iter_steps(scenario.steps):
        if step.pins is not None:
            covered |= _pinned_ids(step.pins, index)
        elif matching:
            covered |= _matched_ids(step, index)
    return covered


def step_term_refs(step: Step) -> set[TermId]:
    """The term ids a step's narration term refs contribute, whatever their
    surface form.

    One pass serves a grouped scenario as well as a plain one: rule 4 requires
    a term ref to read identically in every case, so the grouped tree's term
    refs are every case's.
    """
    return {
        part.term_id
        for part in step.narration.parts
        if isinstance(part, NarrationTermRef)
    }


def _is_anchored(refs: set[TermId]) -> bool:
    return len(refs) >= 2


def _pinned_ids(pins: tuple[Pin, ...], index: StoryIndex) -> set[SentenceId]:
    """The indexed story's sentences these pins name."""
    return {
        pin.sentence_id for pin in pins if pin.story_id == index.story_id
    } & index.ids


def _matched_ids(step: Step, index: StoryIndex) -> set[SentenceId]:
    """The indexed story's sentences a step's narration matches: those whose
    every term ref the step names."""
    step_refs = step_term_refs(step)
    candidates: set[SentenceId] = set()
    for term_id in step_refs:
        candidates |= index.sentences_by_term.get(term_id, set())
    return {
        sentence_id
        for sentence_id in candidates
        if index.refs_by_sentence[sentence_id].issubset(step_refs)
    }
