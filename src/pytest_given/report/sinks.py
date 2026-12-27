"""The sinks a run writes, rendered as a set and written as a set.

JSON, HTML and Markdown have to agree with each other: a render that raises
must not leave this run's JSON beside the previous run's HTML. So
`render_sinks` does everything that can fail on content and touches no file,
`write_all_or_none` touches files and cannot fail on content, and
`discard_files` removes a previous run's report that would otherwise read as
current. `emit_sinks` is the whole transaction and the entry point callers
want: the sequencing *is* the guarantee.
"""

import json
import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final, Literal, NamedTuple, Protocol

from ..model import (
    FILE_PATH_FORBIDDEN,
    FileAttachment,
    JsonObject,
    PytestGivenError,
    ReportData,
    ReportUrl,
    iter_images,
    report_from_dict,
    report_to_dict,
)
from .function_source import read_function_sources
from .html_renderer import render_html_string, tab_visibility
from .images import (
    LocatedImages,
    StoredImages,
    beside,
    find_images,
    inside,
    locate_image,
    protected_images,
    prune_images,
    store_images,
    with_images_beside,
)
from .md_renderer import render_md
from .staged_write import write_all_or_none
from .theme import DEFAULT_THEME, Theme

# Where the CLI reads and writes a report unless told otherwise.
# Report-layout facts, so both entry points read them from here rather than
# each spelling their own.
DEFAULT_JSON_PATH = Path('given-report/report.json')
DEFAULT_HTML_PATH = Path('given-report/report.html')
DEFAULT_DELTA_JSON_PATH = Path('given-report/delta.json')
DEFAULT_DELTA_HTML_PATH = Path('given-report/delta.html')

# What each sink's path may end in, which is also how `--given-report` and the
# `-o` of `pytest-given report` tell the format.
type SinkFormat = Literal['json', 'html', 'md']
SINK_SUFFIXES: Final[Mapping[SinkFormat, tuple[str, ...]]] = {
    'json': ('.json',),
    'html': ('.html', '.htm'),
    'md': ('.md', '.markdown'),
}
_SINK_NAMES: Final[Mapping[SinkFormat, str]] = {
    'json': 'JSON',
    'html': 'HTML',
    'md': 'Markdown',
}


def sink_format(path: Path) -> SinkFormat | None:
    """The format a report path's suffix names, or None for any other file."""
    suffix = path.suffix.lower()
    return next(
        (name for name, suffixes in SINK_SUFFIXES.items() if suffix in suffixes), None
    )


@dataclass(frozen=True)
class SinkConfig:
    """Which sinks a run was told to write, and how to render them.

    `md_to_stdout` is its own flag rather than a sentinel path, so nothing
    downstream has to know what `-` means. `source_root`
    is the rootdir a live run's source paths are relative to; None for a saved
    report, which does not carry it. `report_url` replaces the report's own in
    the HTML, for a saved report re-rendered to be served elsewhere.
    `html_glossary_only` renders the HTML without scenarios, stories or report
    URL: a term citation counts its scenarios, so a copied one would be stale.
    `md_source` reads the test functions from under `source_root`, so only a
    live run sets it. `embed_attachments` puts the images into the HTML, which
    then has no folder of them.
    """

    json_path: Path | None = None
    html_path: Path | None = None
    md_path: Path | None = None
    md_to_stdout: bool = False
    md_lines: bool = True
    md_source: bool = False
    source_link_template: str | None = None
    source_root: Path | None = None
    theme: Theme = DEFAULT_THEME
    report_url: ReportUrl | None = None
    html_glossary_only: bool = False
    embed_attachments: bool = False

    def __post_init__(self) -> None:
        require_sink_path('json', self.json_path)
        require_sink_path('html', self.html_path)
        require_sink_path('md', self.md_path)
        if self.html_glossary_only and self.html_path is None:
            raise PytestGivenError(
                'A glossary-only report is HTML, but no HTML path is set.'
            )
        if self.html_glossary_only and self.report_url is not None:
            raise PytestGivenError(
                'A glossary-only report has no citations, so it takes no report URL.'
            )

    def file_paths(self) -> list[Path]:
        """The paths this run would write, in sink order. Only real files —
        Markdown bound for stdout has no path to overwrite or discard."""
        return [
            path
            for path in (self.json_path, self.html_path, self.md_path)
            if path is not None
        ]

    def writes_anything(self) -> bool:
        """Whether any sink is configured — `file_paths()` plus stdout Markdown,
        which writes no file but still has to be rendered."""
        return bool(self.file_paths()) or self.md_to_stdout


def require_sink_path(sink: SinkFormat, path: Path | None) -> None:
    """Refuse a sink path that could not be a report file.

    A mistyped path could aim the renderer at the author's own source — and
    `discard_files` would then unlink it on a run that failed to render.

    The file name, and the real file's behind a symlink, also name the folder of
    the report's images, whose paths no reader accepts with a backslash or a
    drive in them.
    """
    if path is None:
        return
    if sink_format(path) != sink:
        raise PytestGivenError(
            f'The {_SINK_NAMES[sink]} report path must end in '
            f'{" or ".join(SINK_SUFFIXES[sink])}, '
            f'but got {str(path)!r}.'
        )
    if re.search(FILE_PATH_FORBIDDEN, path.name) or re.search(
        FILE_PATH_FORBIDDEN, path.resolve().name
    ):
        raise PytestGivenError(
            f"The {_SINK_NAMES[sink]} report's file name must hold no backslash "
            f'and not start like a Windows drive, but got {str(path)!r}.'
        )


class RenderedFile(NamedTuple):
    path: Path
    text: str
    # What the document's folder holds: nothing for one that embeds its images.
    images: StoredImages


class Loaded(Protocol):
    @property
    def images(self) -> LocatedImages: ...


class Rendered(Protocol):
    @property
    def files(self) -> Sequence[RenderedFile]: ...


@dataclass(frozen=True)
class LoadedReport:
    """A report as its JSON has it and as read back from that, with its images."""

    report_dict: JsonObject
    report: ReportData
    images: LocatedImages


@dataclass(frozen=True)
class RenderedSinks:
    """Every configured sink rendered to text, before any of them is written."""

    files: list[RenderedFile] = field(default_factory=list)
    md_stdout: str | None = None
    warnings: tuple[str, ...] = ()


def emit_sinks(
    load: Callable[[], JsonObject],
    config: SinkConfig,
    source: str | None = None,
    *,
    images_from: Sequence[Path] = (Path(),),
) -> RenderedSinks:
    """Load the report dict, render and write every configured sink, or leave
    none of them behind: an input that can't be loaded fails the same way.
    `images_from` are the directories the report's image paths may be relative
    to, the first that has an image's file winning."""
    return emit_files(
        lambda: load_report(load(), source, images_from),
        lambda loaded: render_sinks(loaded, config),
        config.file_paths(),
    )


def refuse_writing_over_an_input(
    outputs: Mapping[str, Path | None], inputs: Sequence[Path]
) -> None:
    """A failed run discards its outputs, so an output that is an input would
    delete it. `outputs` maps each sink's name to its path."""
    for name, output in outputs.items():
        if output is None:
            continue
        for input_path in inputs:
            if output.resolve() == input_path.resolve():
                raise PytestGivenError(
                    f'the {name} {output.as_posix()} is the input '
                    f'{input_path.as_posix()}; write it elsewhere'
                )


def emit_files[Input: Loaded, Files: Rendered](
    load: Callable[[], Input], render: Callable[[Input], Files], paths: list[Path]
) -> Files:
    """Load, render, then write every file, or leave none of `paths` behind — the
    *previous* run's included, which would otherwise sit there reading as
    current.

    The discard notes are folded into the raised message, so a caller reports
    the failure by printing it. An input that could not be loaded may keep its
    images in any folder here, so a failure to load removes none.
    """
    protected: frozenset[Path] | None = None
    try:
        loaded = load()
        protected = protected_images(loaded.images, paths)
        rendered = render(loaded)
        # Before the documents, so that none ever names an image not yet there.
        for file in rendered.files:
            store_images(file.path, file.images)
        # A truncated file would read as current, so none is written in place.
        write_all_or_none((file.path, file.text) for file in rendered.files)
    except _RenderRefusedError:
        raise
    except (PytestGivenError, OSError) as error:
        raise PytestGivenError(_failure_discarding(error, paths, protected)) from error
    except BaseException:
        # A renderer bug (an undefined template name, a missing color key) or
        # a Ctrl-C is not a user error and keeps its own traceback — but it
        # fails the same way for the stale files on disk, which must still go.
        discard_files(paths, protected)
        raise
    for file in rendered.files:
        prune_images(file.path, file.images, protected)
    return rendered


def load_report(
    report_dict: JsonObject,
    source: str | None = None,
    images_from: Sequence[Path] = (Path(),),
) -> LoadedReport:
    report = report_from_dict(report_dict, source)
    images = dict.fromkeys(_images(report))
    return LoadedReport(
        report_dict,
        report,
        tuple(locate_image(image, images_from) for image in images),
    )


def render_sinks(loaded: LoadedReport, config: SinkConfig) -> RenderedSinks:
    """Render the configured sinks to text, and check every image a document
    will name. Nothing here writes to the filesystem.

    The JSON sink writes the dict itself, unless its images move, while the
    other two render from a copy that has been through serde, so every sink
    shows exactly what the JSON can express.
    """
    report, images = loaded.report, loaded.images
    # Neither Markdown for stdout nor a glossary-only HTML names an image's file.
    html_path = None if config.html_glossary_only else config.html_path
    needs_files = any((config.json_path, html_path, config.md_path))
    image_files = find_images(images if needs_files else (), config.file_paths())
    files: list[RenderedFile] = []
    if config.json_path is not None:
        written = (
            report_to_dict(_with_images_beside(report, config.json_path))
            if images
            else loaded.report_dict
        )
        files.append(
            RenderedFile(
                config.json_path, json.dumps(written, indent=2), image_files.found
            )
        )
    if config.html_path is not None:
        no_folder = config.embed_attachments or config.html_glossary_only
        html_images = (
            inside(image_files) if no_folder else beside(config.html_path, image_files)
        )
        html = render_html_string(
            _html_report(report, config),
            source_link_template=config.source_link_template,
            theme=config.theme,
            source_root=config.source_root,
            image_target=html_images.target,
        )
        files.append(RenderedFile(config.html_path, html, html_images.stored))
    sources = None
    if config.md_source and (config.md_path is not None or config.md_to_stdout):
        assert config.source_root is not None, 'md_source needs a live run'
        sources = read_function_sources(report.scenarios, config.source_root)
    if config.md_path is not None:
        md_images = beside(config.md_path, image_files)
        md = render_md(
            report,
            with_lines=config.md_lines,
            sources=sources,
            image_target=md_images.target,
        )
        files.append(RenderedFile(config.md_path, md, md_images.stored))
    md_stdout = None
    if config.md_to_stdout:
        md_stdout = render_md(report, with_lines=config.md_lines, sources=sources)
    return RenderedSinks(
        files=files, md_stdout=md_stdout, warnings=image_files.warnings
    )


def _html_report(report: ReportData, config: SinkConfig) -> ReportData:
    if config.html_glossary_only:
        return _glossary_only(report)
    if config.report_url is not None:
        return replace(
            report, metadata=replace(report.metadata, report_url=config.report_url)
        )
    return report


def _images(report: ReportData) -> Iterator[FileAttachment]:
    return (image for scenario in report.scenarios for image in iter_images(scenario))


def _with_images_beside(report: ReportData, document: Path) -> ReportData:
    """The report with each image named from `document`."""
    return replace(
        report,
        scenarios=[
            with_images_beside(scenario, document) for scenario in report.scenarios
        ],
    )


class _RenderRefusedError(PytestGivenError):
    """A readable input that cannot be rendered as asked: nothing failed, so
    `emit_files` keeps the previous run's files."""


def _glossary_only(report: ReportData) -> ReportData:
    if not tab_visibility(report).glossary:
        raise _RenderRefusedError(
            'A glossary-only report needs glossary terms, but the report has none.'
        )
    return replace(
        report,
        scenarios=[],
        stories=[],
        metadata=replace(report.metadata, report_url=None),
    )


def sink_failure(error: Exception, config: SinkConfig) -> str:
    """What to report when a run produces no report: the failure, and what
    discarding the stale sinks did. `emit_sinks` covers a failure inside
    itself, but a report that fails to *build* never reaches it."""
    return _failure_discarding(error, config.file_paths())


def _failure_discarding(
    error: Exception, paths: Sequence[Path], protected: Collection[Path] | None = ()
) -> str:
    return '\n'.join([str(error), *discard_files(paths, protected)])


def discard_files(
    paths: Sequence[Path], protected: Collection[Path] | None = ()
) -> list[str]:
    """Delete each existing file with its images, and say what happened: the
    *previous* run's report left in place would read as current. With
    `protected` None, the images stay: which are safe to delete is not known.

    Cannot raise: the caller is already handling a failure, and the usual
    reason a write failed (an unwritable directory) is also a reason the unlink
    will.
    """
    notes = []
    for path in paths:
        if path.is_file():
            try:
                path.unlink()
            except OSError as error:
                notes.append(f'Could not remove the previous {path}: {error}')
                continue
            notes.append(f'Removed the previous {path} — it would read as current.')
        if protected is not None:
            prune_images(path, (), protected)
    return notes
