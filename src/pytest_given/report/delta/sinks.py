"""The delta's sinks, JSON and HTML, written as a set like a report's."""

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from ...delta import DeltaData, Side, delta_from_dict, delta_to_dict
from ...model import (
    FileAttachment,
    JsonObject,
    Scenario,
    iter_images,
)
from ..images import (
    LocatedImages,
    beside,
    find_images,
    inside,
    locate_image,
    with_images_beside,
)
from ..sinks import (
    HTML_SUFFIXES,
    JSON_SUFFIXES,
    RenderedFile,
    emit_files,
    require_sink_path,
)
from ..theme import DEFAULT_THEME, Theme
from .html_renderer import render_delta_html


@dataclass(frozen=True)
class DeltaSinkConfig:
    json_path: Path | None = None
    html_path: Path | None = None
    source_link_template: str | None = None
    theme: Theme = DEFAULT_THEME
    embed_attachments: bool = False

    def __post_init__(self) -> None:
        require_sink_path('JSON', self.json_path, JSON_SUFFIXES)
        require_sink_path('HTML', self.html_path, HTML_SUFFIXES)

    def file_paths(self) -> list[Path]:
        return [path for path in (self.json_path, self.html_path) if path is not None]


@dataclass(frozen=True)
class _LoadedDelta:
    delta_dict: JsonObject
    delta: DeltaData
    images: LocatedImages


@dataclass(frozen=True)
class RenderedDelta:
    """The delta as its sinks read it back, and the files they render."""

    delta: DeltaData
    files: list[RenderedFile]
    warnings: tuple[str, ...]


def emit_delta_sinks(
    load: Callable[[], tuple[JsonObject, str | None]],
    config: DeltaSinkConfig,
    *,
    before_images: Sequence[Path] = (Path(),),
    after_images: Sequence[Path] = (Path(),),
) -> RenderedDelta:
    """Load the delta dict and where it came from, render and write both sinks,
    or leave neither behind — the previous delta included, as `emit_sinks` does
    for a report: a delta that can't be built or isn't one fails the same way.
    Each side's image paths are relative to its own directories, as `emit_sinks`
    takes them."""
    directories: dict[Side, Sequence[Path]] = {
        'before': before_images,
        'after': after_images,
    }
    return emit_files(
        lambda: _load_delta(*load(), directories),
        lambda loaded: _render_delta_sinks(loaded, config),
        config.file_paths(),
    )


def _load_delta(
    delta_dict: JsonObject,
    source: str | None,
    directories: Mapping[Side, Sequence[Path]],
) -> _LoadedDelta:
    delta = delta_from_dict(delta_dict, source)
    located = dict.fromkeys(
        locate_image(image, directories[side]) for side, image in _images(delta)
    )
    return _LoadedDelta(delta_dict, delta, tuple(located))


def _render_delta_sinks(loaded: _LoadedDelta, config: DeltaSinkConfig) -> RenderedDelta:
    """The HTML renders from a copy read back through serde, so it shows only
    what the JSON can express."""
    delta, images = loaded.delta, loaded.images
    # Once for both sides: an image one side lost shows from the other's file.
    image_files = find_images(images, config.file_paths())
    files: list[RenderedFile] = []
    if config.json_path is not None:
        written = (
            delta_to_dict(_with_images_beside(delta, config.json_path))
            if images
            else loaded.delta_dict
        )
        files.append(
            RenderedFile(
                config.json_path, json.dumps(written, indent=2), image_files.found
            )
        )
    if config.html_path is not None:
        html_images = (
            inside(image_files)
            if config.embed_attachments
            else beside(config.html_path, image_files)
        )
        html = render_delta_html(
            delta,
            config.source_link_template,
            config.theme,
            html_images.target,
        )
        files.append(RenderedFile(config.html_path, html, html_images.stored))
    return RenderedDelta(delta, files, image_files.warnings)


def _images(delta: DeltaData) -> Iterator[tuple[Side, FileAttachment]]:
    sides: tuple[Side, Side] = ('before', 'after')
    for listed in delta.scenarios:
        for side in sides:
            scenario = listed.on(side)
            if scenario is not None:
                yield from ((side, image) for image in iter_images(scenario))


def _with_images_beside(delta: DeltaData, document: Path) -> DeltaData:
    """The delta with each image named from `document`."""

    def moved(scenario: Scenario | None) -> Scenario | None:
        return None if scenario is None else with_images_beside(scenario, document)

    return replace(
        delta,
        scenarios=tuple(
            replace(listed, before=moved(listed.before), after=moved(listed.after))
            for listed in delta.scenarios
        ),
    )
