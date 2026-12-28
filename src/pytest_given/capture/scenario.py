"""The scenario marker: `@scenario`."""

from collections.abc import Callable, Sequence

from ..model import (
    CapturedNarration,
    Pin,
    PytestGivenError,
    Story,
    StoryId,
)
from .source import argument_text
from .story import Pins, one_or_sequence, pins_of
from .template import TitleText, title_narration


class ScenarioDecorator:
    """Decorator that marks a test for inclusion in the report."""

    def __init__(
        self,
        title: CapturedNarration,
        tags: list[str],
        *,
        story_ids: tuple[StoryId, ...] = (),
        pins: tuple[Pin, ...] | None = None,
        group_parametrized: bool = True,
    ) -> None:
        self.title = title
        self.tags = tags
        self.story_ids = story_ids
        self.pins = pins
        self.group_parametrized = group_parametrized

    def __call__(self, func: Callable[..., object]) -> Callable[..., object]:
        """Mark `func` and hand back the same object: a `*args, **kwargs`
        wrapper would hide its signature, and so its fixture requests."""
        func._scenario = self  # type: ignore[attr-defined]
        return func


def scenario_marker(func: object) -> ScenarioDecorator | None:
    """The marker `@scenario` hung on `func`, or None for anything else."""
    marker = getattr(func, '_scenario', None)
    return marker if isinstance(marker, ScenarioDecorator) else None


def scenario(
    title: TitleText,
    *,
    tags: str | Sequence[str] | None = None,
    stories: Story | Sequence[Story] | None = None,
    pins: Pins | None = None,
    group_parametrized: bool = True,
) -> ScenarioDecorator:
    """Mark a test for inclusion in the report."""
    return ScenarioDecorator(
        title_narration(title),
        _tags(tags),
        story_ids=_story_ids(stories),
        pins=pins_of(pins),
        group_parametrized=group_parametrized,
    )


def _tags(tags: str | Sequence[str] | None) -> list[str]:
    if tags is None:
        return []
    items = one_or_sequence(tags, str)
    if items is not None:
        return list(items)
    raise PytestGivenError(
        f'@scenario(tags=...) takes a string or a sequence of them; '
        f'got {argument_text(tags)}'
    )


def _story_ids(stories: Story | Sequence[Story] | None) -> tuple[StoryId, ...]:
    """The stories `stories=` narration-matches against, each once, in order."""
    if stories is None:
        return ()
    items = one_or_sequence(stories, Story)
    if items is not None:
        return tuple(dict.fromkeys(story.id for story in items))
    raise PytestGivenError(
        f'@scenario(stories=...) takes a Story or a sequence of them; '
        f'got {argument_text(stories)}'
    )
