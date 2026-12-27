"""The scenario marker: `@scenario`, and the given annotations it reads."""

import ast
import inspect
from annotationlib import Format, ForwardRef
from collections.abc import Callable, Sequence
from string import templatelib
from typing import cast, get_type_hints

from ..model import (
    Pin,
    PytestGivenError,
    Story,
    StoryId,
)
from .steps import StepDescriptor, given, then, when
from .story import Pins, argument_text, one_or_sequence, pins_of
from .template import (
    ResolvedTitle,
    StepText,
    narration_from,
    reject_baked_values,
)


class ScenarioDecorator:
    """Decorator that marks a test for inclusion in the report."""

    def __init__(
        self,
        title: ResolvedTitle,
        tags: list[str],
        *,
        story_ids: tuple[StoryId, ...] = (),
        pins: tuple[Pin, ...] | None = None,
        group_parametrized: bool = True,
    ) -> None:
        self.title: ResolvedTitle = title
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
    title: StepText,
    tags: str | Sequence[str] | None = None,
    *,
    stories: Story | Sequence[Story] | None = None,
    pins: Pins | None = None,
    group_parametrized: bool = True,
) -> ScenarioDecorator:
    """Mark a test for inclusion in the report."""
    resolved_title: ResolvedTitle
    if isinstance(title, templatelib.Template):
        # Glossary handles are in scope at import time and render eagerly to
        # term refs; a parametrize value is not, so it would be baked in.
        resolved_title = narration_from(title)
        reject_baked_values(
            resolved_title,
            '@scenario',
            'module import',
            'a plain string for a static title',
        )
    else:
        resolved_title = title
    return ScenarioDecorator(
        resolved_title,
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


def annotated_given_descriptors(func: object) -> dict[str, StepDescriptor]:
    """Map each parameter carrying ``Annotated[..., given(...)]`` to its
    descriptor.

    A type that cannot be resolved, such as one imported under
    `TYPE_CHECKING`, is no error and leaves the other annotations readable.
    Rejects the forbidden forms — ``when(...)`` / ``then(...)``, a t-string
    label, or more than one descriptor on a single parameter — and a
    descriptor that cannot be evaluated.
    """
    target = inspect.unwrap(cast('Callable[..., object]', func))
    try:
        hints = get_type_hints(target, include_extras=True, format=Format.FORWARDREF)
    except Exception:  # noqa: BLE001 — annotations are arbitrary user code
        return {}
    out: dict[str, StepDescriptor] = {}
    for name, hint in hints.items():
        if name in ('self', 'cls', 'return'):
            continue
        if isinstance(hint, ForwardRef):
            _refuse_unevaluated_step(name, hint, target)
            continue
        metadata = getattr(hint, '__metadata__', None)
        if metadata is None:
            continue
        for item in metadata:
            # As `given` itself is when only a type checker imports it.
            if isinstance(item, ForwardRef):
                _refuse_unevaluated_step(name, item, target)
        descriptors = [m for m in metadata if isinstance(m, StepDescriptor)]
        if not descriptors:
            continue
        if len(descriptors) > 1:
            raise PytestGivenError(
                f'multiple given()/when()/then() in Annotated metadata for '
                f'parameter {name!r} — use exactly one.'
            )
        desc = descriptors[0]
        if desc.phase != 'given':
            raise PytestGivenError(
                f'only given() is supported inside Annotated; parameter '
                f"{name!r} carries {desc.phase}(). Use 'with when(...)' / "
                f"'with then(...)' in the test body for the action and outcome."
            )
        if desc.is_tstring:
            raise _tstring_annotation_error(name)
        out[name] = desc
    return out


def _refuse_unevaluated_step(
    name: str, hint: ForwardRef, target: Callable[..., object]
) -> None:
    """Raise when the unresolved `hint` holds a step, which would otherwise be
    missing from the report without a word.

    `Format.FORWARDREF` leaves a whole annotation unresolved when a call in it
    raises, swallowing the error — a refusal of pytest-given's own included, so
    evaluating it again is what surfaces that one.
    """
    try:
        hint.evaluate(owner=target)
    except PytestGivenError:
        raise
    except Exception as error:
        nodes = list(ast.walk(ast.parse(hint.__forward_arg__, mode='eval')))
        if not any(_calls_a_step(node, target) for node in nodes):
            return
        if any(isinstance(node, ast.TemplateStr) for node in nodes):
            raise _tstring_annotation_error(name) from error
        raise PytestGivenError(
            f'the given(...) annotation on parameter {name!r} cannot be '
            f'evaluated: {error}. Every name in it must exist when the test '
            f'runs.'
        ) from error


def _calls_a_step(node: ast.AST, target: Callable[..., object]) -> bool:
    """Whether `node` calls given(), when() or then(), under whatever name
    `target`'s module imports it. A name that cannot be looked up counts by its
    spelling."""
    if not isinstance(node, ast.Call):
        return False
    written = ast.unparse(node.func)
    try:
        called = ForwardRef(written).evaluate(owner=target)
    except Exception:  # noqa: BLE001 — annotations are arbitrary user code
        return written.rpartition('.')[2] in ('given', 'when', 'then')
    return any(called is step for step in (given, when, then))


def _tstring_annotation_error(name: str) -> PytestGivenError:
    return PytestGivenError(
        f'a given(t"...") annotation on parameter {name!r} is not '
        f'supported: a t-string in an annotation evaluates where the '
        f'parameter value is not in scope. Use '
        f'given(Template("... {{{name}}} ...")) for a per-case '
        f'placeholder, or a plain string.'
    )
