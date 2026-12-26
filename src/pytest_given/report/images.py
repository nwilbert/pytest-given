"""A document's images: found and checked where its input names them, then
stored in a folder of the document's own.

Each document owns `<file name>.attachments/`, so re-rendering one never
removes an image another still names. The files are named by their hash, which
is what lets a cleanup tell them from a user's own.
"""

import contextlib
import hashlib
import shutil
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from urllib.parse import quote

from ..model import (
    AttachmentRef,
    CellValue,
    ColumnId,
    FileAttachment,
    PytestGivenError,
    Scenario,
    Step,
    is_stored_name,
    iter_images,
    map_steps,
    stored_name,
    with_image_paths,
)
from .html_assets import file_data_url
from .staged_write import temporary_beside

# What a document writes for an image, as a link or an `<img>` source, or None
# for one whose file is missing.
type ImageTarget = Callable[[FileAttachment], str | None]

# The images an input names, each with the directory its `path` is relative to.
type LocatedImages = Sequence[tuple[FileAttachment, Path]]

# What a document's folder holds: the file to copy each image from, by the name
# it is stored under.
type StoredImages = Mapping[str, Path]

# The same words for the plugin's flag and both commands'.
EMBED_ATTACHMENTS_HELP = (
    'Put attached images into the HTML instead of a folder beside it, so that it '
    'travels as one file.'
)


@dataclass(frozen=True)
class ImageFiles:
    found: StoredImages
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class DocumentImages:
    """How a document shows its images, and what its folder holds for that: one
    choice, as a page must link to no image its folder lacks."""

    target: ImageTarget
    stored: StoredImages


def image_directories(document: Path) -> tuple[Path, ...]:
    """Where a document's images may be: beside it, and beside the real file if
    it is a symlink to another directory."""
    beside_real = document.resolve().parent
    if beside_real == document.parent.resolve():
        return (document.parent,)
    return (document.parent, beside_real)


def locate_image(
    image: FileAttachment, directories: Sequence[Path]
) -> tuple[FileAttachment, Path]:
    """The image with the first directory that has its file, or the first of all
    if none has."""
    return image, next(
        (path for path in directories if (path / image.path).is_file()),
        directories[0],
    )


def find_images(images: LocatedImages, documents: Sequence[Path]) -> ImageFiles:
    """Each image's file, `path` read against the directory beside it. A file
    that does not match its hash is refused, as the report would show the wrong
    image. A missing one warns, unless another entry has the same image or the
    folder of one of `documents` still holds a copy from an earlier run."""
    found: dict[str, Path] = {}
    missing: dict[Path, FileAttachment] = {}
    checked: set[tuple[Path, str]] = set()
    for image, directory in images:
        file = directory / image.path
        if not file.is_file():
            missing.setdefault(file, image)
            continue
        if (file, image.sha256) not in checked:
            _check_hash(image, file)
            checked.add((file, image.sha256))
        found.setdefault(_stored_name(image), file)
    warnings: list[str] = []
    folders = _folders_of(documents) if missing else []
    for file, image in missing.items():
        name = _stored_name(image)
        if name in found:
            continue
        copy = next(filter(_is_stored, (folder / name for folder in folders)), None)
        if copy is not None:
            found[name] = copy
        else:
            warnings.append(
                f'{file.as_posix()} is missing, so the image {image.label!r} shows '
                'as its label.'
            )
    return ImageFiles(found, tuple(warnings))


def without_images(scenario: Scenario) -> Scenario:
    """The scenario for a document with no folder of images beside it. A column
    of nothing but images goes with the badges pointing at it; an image among a
    column's text cells leaves its cell blank."""
    if not any(iter_images(scenario)):
        return scenario
    parameters = scenario.parameters
    dropped: set[ColumnId] = set()
    if parameters is not None:
        dropped = {
            column.id
            for index, column in enumerate(parameters.columns)
            if _holds_only_images([case.values[index] for case in parameters.cases])
        }
        parameters = replace(
            parameters,
            columns=[
                column for column in parameters.columns if column.id not in dropped
            ],
            cases=[
                replace(
                    case,
                    values=[
                        None if isinstance(value, FileAttachment) else value
                        for column, value in parameters.cells(case)
                        if column.id not in dropped
                    ],
                )
                for case in parameters.cases
            ],
        )

    def stripped(step: Step) -> Step:
        return replace(
            step,
            attachments=[
                attachment
                for attachment in step.attachments
                if not (
                    isinstance(attachment, FileAttachment)
                    or (
                        isinstance(attachment, AttachmentRef)
                        and attachment.column_id in dropped
                    )
                )
            ],
        )

    return replace(
        scenario,
        steps=map_steps(scenario.steps, stripped),
        parameters=parameters,
    )


def _holds_only_images(cells: Sequence[CellValue]) -> bool:
    filled = [cell for cell in cells if cell is not None]
    return bool(filled) and all(isinstance(cell, FileAttachment) for cell in filled)


def _check_hash(image: FileAttachment, file: Path) -> None:
    actual = _sha256(file)
    if actual != image.sha256:
        raise PytestGivenError(
            f'{file.as_posix()} is not the image {image.label!r} the report names: '
            f'its sha256 is {actual}, not the recorded {image.sha256}. The file '
            'changed after the report was written, or its recorder hashed it wrong.'
        )


def _stored_name(image: FileAttachment) -> str:
    return stored_name(image.content_type, image.sha256)


def _sha256(file: Path) -> str:
    with file.open('rb') as opened:
        return hashlib.file_digest(opened, 'sha256').hexdigest()


def with_images_beside(scenario: Scenario, document: Path) -> Scenario:
    """The scenario with each image named from `document`."""
    return with_image_paths(scenario, partial(_path_in, _folder_name(document)))


def _path_in(folder_name: str, image: FileAttachment) -> str:
    return f'{folder_name}/{_stored_name(image)}'


def _folder_name(document: Path) -> str:
    """A symlinked document's folder is named after the link and the real file:
    each directory may hold another document with the other one's name, and a
    cleanup would remove that document's images from a folder they shared."""
    real_name = document.resolve().name
    if real_name == document.name:
        return f'{document.name}.attachments'
    return f'{document.name}.{real_name}.attachments'


def _folders(document: Path) -> list[Path]:
    """The document's folder. A symlinked document, which is written through its
    link, has one at each end, as its relative links are read from either."""
    name = _folder_name(document)
    return [directory / name for directory in image_directories(document)]


def _folders_of(documents: Sequence[Path]) -> list[Path]:
    return [folder for document in documents for folder in _folders(document)]


def link_target(image: FileAttachment) -> str:
    return quote(image.path)


def beside(document: Path, files: ImageFiles) -> DocumentImages:
    """Links into the document's own folder, wherever the image's `path` is."""
    folder_name = _folder_name(document)

    def link(image: FileAttachment) -> str | None:
        if _stored_name(image) not in files.found:
            return None
        return quote(_path_in(folder_name, image))

    return DocumentImages(link, files.found)


def inside(files: ImageFiles) -> DocumentImages:
    """Data URIs, encoded anew for each use: the template environment outlives
    the render, and would keep any that were cached."""

    def data_uri(image: FileAttachment) -> str | None:
        file = files.found.get(_stored_name(image))
        return None if file is None else file_data_url(file, image.content_type)

    return DocumentImages(data_uri, {})


def _is_stored(file: Path) -> bool:
    """Whether a file in a document's folder is the image its name says."""
    return file.is_file() and _sha256(file) == file.stem


def store_images(document: Path, images: StoredImages) -> None:
    """Copy in what the document's folder lacks."""
    targets = [
        (folder / name, source)
        for folder in _folders(document)
        for name, source in images.items()
    ]
    for target, source in targets:
        if _is_stored(target):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = temporary_beside(target)
        try:
            shutil.copyfile(source, temporary)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def protected_images(
    images: LocatedImages, documents: Sequence[Path]
) -> frozenset[Path]:
    """The files no cleanup may remove, resolved: the input's own images, which
    another recorder may keep in a document's folder, and each document's copy
    of one the input lost, which may be the last."""
    protected: set[Path] = set()
    folders = _folders_of(documents)
    for image, directory in images:
        file = directory / image.path
        protected.add(file.resolve())
        if not file.is_file():
            protected.update(
                (folder / _stored_name(image)).resolve() for folder in folders
            )
    return frozenset(protected)


def prune_images(
    document: Path, keep: Collection[str], protected: Collection[Path]
) -> None:
    """Remove the images the document no longer names, and the folder once it
    is empty. A file that cannot go is left: it is only an extra one."""
    for folder in _folders(document):
        with contextlib.suppress(OSError):
            for path in list(folder.iterdir()):
                if (
                    is_stored_name(path.name)
                    and path.name not in keep
                    and path.resolve() not in protected
                ):
                    with contextlib.suppress(OSError):
                        path.unlink()
            # Refused while the folder still holds a file.
            folder.rmdir()
