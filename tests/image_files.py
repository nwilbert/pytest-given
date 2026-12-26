"""Image files, and where a written document keeps them, for tests that read them
back."""

import hashlib
import re
from pathlib import Path

from pytest_given.model import FileAttachment
from tests.unit.model.builders import image

PNG = b'\x89PNG\r\n\x1a\n one'
OTHER = b'\x89PNG\r\n\x1a\n two'


def image_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def image_name(data: bytes) -> str:
    """What pytest-given stores a PNG as."""
    return f'{image_hash(data)}.png'


def written_image(
    directory: Path, data: bytes, path: str = 'page.png', **fields: object
) -> FileAttachment:
    """An image whose file a recorder laid out as `path` in `directory`."""
    file = directory / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)
    return image(path=path, sha256=image_hash(data), **fields)


def stored_files(document: Path) -> list[str]:
    folder = document.with_name(f'{document.name}.attachments')
    return sorted(path.name for path in folder.iterdir())


def image_sources(html: Path | str) -> list[str]:
    if isinstance(html, Path):
        html = html.read_text(encoding='utf-8')
    return re.findall(r'<img[^>]* src="([^"]*)"', html)
