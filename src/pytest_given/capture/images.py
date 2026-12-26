"""Images as `attach` takes them: told apart by signature, and staged until the
report is written."""

import hashlib
import io
import tempfile
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Final

from ..model import ImageType, PytestGivenError, stored_name

SVG: Final[ImageType] = 'image/svg+xml'

type ImageSource = bytes | bytearray | memoryview | io.BytesIO | Path
# Read at import, and `Path` nowhere later: under pyfakefs, the name `Path` in
# this module holds no class while a test runs.
_BUFFERS: Final = (bytes, bytearray, memoryview, io.BytesIO)
IMAGE_SOURCES: Final = (*_BUFFERS, Path)


@dataclass(frozen=True)
class Image:
    content_type: ImageType
    data: bytes

    @cached_property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


def read_image(label: str, content: object, content_type: ImageType | None) -> Image:
    """An image from what `attach` was given, or a refusal. A path that cannot
    be read raises its own `OSError`: the test failed to produce the file."""
    if isinstance(content, str) and content_type == SVG:
        return Image(SVG, content.encode())
    if not isinstance(content, IMAGE_SOURCES):
        raise PytestGivenError(
            f'cannot attach {label!r} with content_type={content_type!r}: '
            'content_type= names the image format of bytes or a pathlib.Path, and '
            f'a str can only be {SVG!r}. Leave it out for text and JSON.'
        )
    data = _bytes_of(content)
    signed = _signed_type(data)
    if content_type is not None:
        if content_type != (signed or SVG):
            found = (
                'no known image signature'
                if signed is None
                else f'the signature of {signed}'
            )
            raise PytestGivenError(
                f'cannot attach {label!r} with content_type={content_type!r}: its '
                f'bytes have {found}. An SVG is the one image without a signature; '
                'leave content_type= out for any other.'
            )
        return Image(content_type, data)
    if signed is not None:
        return Image(signed, data)
    if isinstance(content, _BUFFERS):
        raise PytestGivenError(
            f'cannot attach {label!r}: its bytes are no PNG, JPEG, GIF or WebP '
            f'image. Pass content_type={SVG!r} for an SVG, or the text to show '
            'instead, as a str.'
        )
    if content.suffix.lower() == '.svg':
        return Image(SVG, data)
    raise PytestGivenError(
        f'cannot attach {label!r}: {content.as_posix()} is no PNG, JPEG, GIF, WebP '
        'or .svg image. For a text file, pass its text: '
        'attach(label, path.read_text()).'
    )


class ImageStaging:
    """The images attached so far, and the folder they wait in for the report:
    None on a run that writes no file, where an image is named but not kept."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory
        self._unwritten: dict[str, bytes] = {}

    def add(self, image: Image) -> str:
        """The name `flush` will give the image in the folder."""
        name = stored_name(image.content_type, image.sha256)
        if self.directory is not None:
            self._unwritten[name] = image.data
        return name

    def flush(self) -> bool:
        """Write the images added so far, and tell whether none still waits. For
        when a test's fixtures are torn down: a fake file system hides the
        folder, and one of a wider scope still does, so the images then wait for
        a later call."""
        if not self._unwritten:
            return True
        assert self.directory is not None
        if not self.directory.is_dir():
            return False
        while self._unwritten:
            name, data = self._unwritten.popitem()
            stage_image(data, self.directory / name)
        return True


def stage_image(data: bytes, target: Path) -> None:
    """Write the image once. pytest-xdist workers and a test's threads share the
    folder, so each writes a file of its own and renames it into place whole."""
    if target.exists():
        return
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as opened:
        opened.write(data)
    temporary = Path(opened.name)
    try:
        temporary.replace(target)
    except PermissionError:
        temporary.unlink()
        # Windows refuses to replace a file another writer has open, which then
        # holds the same bytes.
        if not target.exists():
            raise


def _bytes_of(content: ImageSource) -> bytes:
    if not isinstance(content, _BUFFERS):
        return content.read_bytes()
    if isinstance(content, io.BytesIO):
        # Not `read()`: whoever just wrote the image left the position at its
        # end.
        return content.getvalue()
    return bytes(content)


def _signed_type(data: bytes) -> ImageType | None:
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if data.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if data.startswith(b'RIFF') and data[8:12] == b'WEBP':
        return 'image/webp'
    return None
