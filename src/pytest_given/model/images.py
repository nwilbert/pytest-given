"""The image attachments of a scenario, wherever they sit, and the names their
files are stored under."""

import re
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Final

from .schema import FileAttachment, ImageType, Scenario, Step
from .step_tree import iter_steps, map_steps

_EXTENSIONS: Final[dict[ImageType, str]] = {
    'image/png': 'png',
    'image/jpeg': 'jpg',
    'image/gif': 'gif',
    'image/webp': 'webp',
    'image/svg+xml': 'svg',
}
_STORED_NAME = re.compile(rf'[0-9a-f]{{64}}\.(?:{"|".join(_EXTENSIONS.values())})')


def stored_name(content_type: ImageType, sha256: str) -> str:
    """The file name pytest-given writes an image under. A reader follows the
    attachment's `path` instead, which another recorder lays out its own way."""
    return f'{sha256}.{_EXTENSIONS[content_type]}'


def is_stored_name(name: str) -> bool:
    """Whether `stored_name` could have written `name`: a cleanup deletes by it."""
    return _STORED_NAME.fullmatch(name) is not None


def iter_images(scenario: Scenario) -> Iterator[FileAttachment]:
    """The steps' images depth-first, then the parameter table's."""
    for step in iter_steps(scenario.steps):
        for attachment in step.attachments:
            if isinstance(attachment, FileAttachment):
                yield attachment
    if scenario.parameters is not None:
        for case in scenario.parameters.cases:
            for value in case.values:
                if isinstance(value, FileAttachment):
                    yield value


def with_image_paths(
    scenario: Scenario, path_of: Callable[[FileAttachment], str]
) -> Scenario:
    """The scenario with each image's path replaced, or the scenario itself,
    uncopied, when it has none."""
    if not any(iter_images(scenario)):
        return scenario

    def moved[T](value: T) -> T | FileAttachment:
        if isinstance(value, FileAttachment):
            return replace(value, path=path_of(value))
        return value

    def moved_step(step: Step) -> Step:
        return replace(
            step,
            attachments=[moved(attachment) for attachment in step.attachments],
        )

    parameters = scenario.parameters
    if parameters is not None:
        parameters = replace(
            parameters,
            cases=[
                replace(case, values=[moved(value) for value in case.values])
                for case in parameters.cases
            ],
        )
    return replace(
        scenario,
        steps=map_steps(scenario.steps, moved_step),
        parameters=parameters,
    )
