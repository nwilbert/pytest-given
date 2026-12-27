"""A step's position in a recorded tree, the one depth-first walk that produces
it, and that walk's rewriting counterpart. Never serialized, which is why it is
not in `schema.py`."""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from typing import Annotated

from annotated_types import Ge, MinLen

from .schema import Narration, Scenario, SchemaDoc, Step, StoryId

type StepPath = Annotated[
    tuple[Annotated[int, Ge(0)], ...],
    MinLen(1),
    SchemaDoc(
        "A step's position in its scenario: the child index at each depth, "
        'outermost first.'
    ),
]


def walk_steps[T: Step](steps: Sequence[T]) -> Iterator[tuple[StepPath, T]]:
    def descend(steps: Sequence[T], prefix: StepPath) -> Iterator[tuple[StepPath, T]]:
        for index, step in enumerate(steps):
            path = (*prefix, index)
            yield path, step
            yield from descend(step.children, path)

    return descend(steps, ())


def iter_steps[T: Step](steps: Sequence[T]) -> Iterator[T]:
    return (step for _path, step in walk_steps(steps))


def map_steps[T: Step](steps: Sequence[T], change: Callable[[T], T]) -> list[T]:
    """The tree with `change` applied to every step, which leaves the children
    to this walk."""

    def mapped(step: T) -> T:
        return replace(
            change(step), children=[mapped(child) for child in step.children]
        )

    return [mapped(step) for step in steps]


def iter_narrations[S: Step](scenario: Scenario[S]) -> Iterator[Narration]:
    """A scenario's own narration followed by every step's, depth-first."""
    yield scenario.narration
    yield from (step.narration for step in iter_steps(scenario.steps))


def iter_story_ids[S: Step](scenario: Scenario[S]) -> Iterator[StoryId]:
    """Every story a scenario names, repeats included: in its `stories=`, or
    through a pin of its own or of a step."""
    yield from scenario.story_ids
    yield from (pin.story_id for pin in scenario.pins or ())
    for step in iter_steps(scenario.steps):
        yield from (pin.story_id for pin in step.pins or ())
