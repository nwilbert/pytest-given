import io
import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import pytest

from pytest_given import attach, given, scenario, then, when
from pytest_given.capture import get_active_collector, images, set_active_collector
from pytest_given.capture.collector import Collector
from pytest_given.capture.images import ImageStaging, stage_image
from pytest_given.model import Attachment, FileAttachment, PytestGivenError
from tests.image_files import PNG, image_hash, image_name

JPEG = b'\xff\xd8\xff\xe0 rest'
GIF87 = b'GIF87a rest'
GIF89 = b'GIF89a rest'
WEBP = b'RIFF\x04\x00\x00\x00WEBPVP8 '
SVG = '<svg xmlns="http://www.w3.org/2000/svg"><title>é</title></svg>'


@pytest.fixture
def staging(tmp_path: Path) -> Path:
    path = tmp_path / 'staging'
    path.mkdir()
    return path


@contextmanager
def _recording(staging: Path | None) -> Iterator[Collector]:
    """A scenario open in a collector of the test's own."""
    outer = get_active_collector()
    collector = Collector(staging=ImageStaging(staging))
    collector.start_scenario('t.py::test_x', 'X', ['t'], [])
    set_active_collector(collector)
    try:
        yield collector
    finally:
        set_active_collector(outer)
    collector.staging.flush()


def _attached(staging, *attachments):
    """What each `(label, content[, content_type])` was recorded as."""
    with _recording(staging) as collector, given('a page'):
        for label, content, *content_type in attachments:
            if content_type:
                attach(label, content, content_type=content_type[0])
            else:
                attach(label, content)
    return collector.finish_scenario(status='passed').steps[0].attachments


@pytest.mark.parametrize(
    ('data', 'content_type', 'extension'),
    [
        (PNG, 'image/png', 'png'),
        (JPEG, 'image/jpeg', 'jpg'),
        (GIF87, 'image/gif', 'gif'),
        (GIF89, 'image/gif', 'gif'),
        (WEBP, 'image/webp', 'webp'),
    ],
)
def test_bytes_are_an_image_of_the_format_their_signature_tells(
    staging, data, content_type, extension
):
    [image] = _attached(staging, ('Shot', data))
    sha256 = image_hash(data)
    name = f'{sha256}.{extension}'
    assert image == FileAttachment('Shot', content_type, name, sha256)
    assert (staging / name).read_bytes() == data


def _saved_into_a_buffer() -> io.BytesIO:
    """As Pillow or matplotlib leave one: its position at the end."""
    buffer = io.BytesIO()
    buffer.write(PNG)
    return buffer


@pytest.mark.parametrize(
    'content',
    [bytearray(PNG), memoryview(PNG), _saved_into_a_buffer()],
    ids=['bytearray', 'memoryview', 'BytesIO'],
)
def test_other_holders_of_bytes_are_an_image_too(staging, content):
    [image] = _attached(staging, ('Shot', content))
    assert image == _attached(staging, ('Shot', PNG))[0]


def test_a_path_is_read_when_attached(staging, tmp_path):
    shot = tmp_path / 'shot.png'
    shot.write_bytes(PNG)
    [image] = _attached(staging, ('Shot', shot))
    shot.unlink()
    assert (staging / image.path).read_bytes() == PNG


@scenario(
    "An attached file's format comes from its signature, and only an SVG's, which "
    'has none, from its extension',
    tags=['spec/image-attachments'],
)
@pytest.mark.parametrize(
    ('holds', 'name', 'content_type'),
    [
        ('JPEG', 'shot.png', 'image/jpeg'),
        ('PNG', 'shot.svg', 'image/png'),
        ('PNG', 'shot', 'image/png'),
        ('SVG', 'shot.svg', 'image/svg+xml'),
        ('SVG', 'SHOT.SVG', 'image/svg+xml'),
    ],
)
def test_a_files_signature_beats_its_extension(
    staging, tmp_path, holds, name, content_type
):
    with given(t'a file named {name} that holds a {holds} image'):
        shot = tmp_path / name
        shot.write_bytes({'JPEG': JPEG, 'PNG': PNG, 'SVG': SVG.encode()}[holds])
    with when('a step attaches its path'):
        [image] = _attached(staging, ('Shot', shot))
    with then(t'it is recorded as {content_type}'):
        assert image.content_type == content_type


def test_an_svg_is_stated_for_text_bytes_or_a_path_of_another_name(staging, tmp_path):
    shot = tmp_path / 'chart.xml'
    shot.write_bytes(SVG.encode())
    images = _attached(
        staging,
        ('text', SVG, 'image/svg+xml'),
        ('bytes', SVG.encode(), 'image/svg+xml'),
        ('path', shot, 'image/svg+xml'),
    )
    assert {image.content_type for image in images} == {'image/svg+xml'}
    # One file for the three: text is stored as UTF-8.
    assert len({image.sha256 for image in images}) == 1
    [stored] = staging.iterdir()
    assert stored.read_bytes() == SVG.encode()


def test_a_raster_type_may_be_stated_when_the_signature_agrees(staging, tmp_path):
    shot = tmp_path / 'shot'
    shot.write_bytes(JPEG)
    images = _attached(
        staging, ('bytes', PNG, 'image/png'), ('path', shot, 'image/jpeg')
    )
    assert [image.content_type for image in images] == ['image/png', 'image/jpeg']


@pytest.mark.parametrize('content', [SVG, 'shot.png'])
def test_a_str_without_a_content_type_is_text(staging, content):
    assert _attached(staging, ('Shot', content)) == [Attachment('Shot', content)]


def test_bytes_of_no_known_format_raise(staging):
    with pytest.raises(PytestGivenError, match=r"'Shot'.*content_type="):
        _attached(staging, ('Shot', b'%PDF-1.7'))


def test_a_file_that_is_no_image_raises(staging, tmp_path):
    log = tmp_path / 'log.txt'
    log.write_text('a line', encoding='utf-8')
    with pytest.raises(PytestGivenError, match=r'attach\(label, path\.read_text\(\)\)'):
        _attached(staging, ('Log', log))


@pytest.mark.parametrize(
    ('content', 'content_type'),
    [
        ('text', 'image/png'),
        (PNG, 'image/jpeg'),
        (PNG, 'image/svg+xml'),
        (b'plain', 'image/png'),
        ({}, 'image/png'),
        ({}, 'image/svg+xml'),
        ('x', 'text/plain'),
        ('x', 'text'),
        (b'x', 'application/pdf'),
    ],
)
def test_a_content_type_the_content_does_not_have_raises(
    staging, content, content_type
):
    with pytest.raises(PytestGivenError, match=re.escape(repr(content_type))):
        _attached(staging, ('Shot', content, content_type))
    assert list(staging.iterdir()) == []


def test_a_path_that_cannot_be_read_raises_its_own_error(staging, tmp_path):
    with pytest.raises(FileNotFoundError):
        _attached(staging, ('Shot', tmp_path / 'missing.png'))


def test_an_image_attached_twice_is_staged_once(staging):
    first, second = _attached(staging, ('One', PNG), ('Two', PNG))
    assert first.path == second.path
    assert [path.name for path in staging.iterdir()] == [first.path]


def test_threads_can_stage_one_image_at_once(staging):
    data = PNG * 1000
    with ThreadPoolExecutor(8) as pool:
        for _ in range(50):
            list(pool.map(lambda _: stage_image(data, staging / 'a.png'), range(8)))
            [stored] = staging.iterdir()
            assert stored.read_bytes() == data
            stored.unlink()


@pytest.mark.parametrize('stored', [True, False], ids=['stored', 'not-stored'])
def test_a_refused_rename_is_an_error_only_when_the_image_is_not_there(
    staging, monkeypatch, stored
):
    """Windows refuses to replace a file another worker has open."""
    target = staging / image_name(PNG)

    def refuse(self: Path, target: Path) -> Path:
        if stored:
            target.write_bytes(PNG)
        raise PermissionError('in use')

    monkeypatch.setattr(Path, 'replace', refuse)
    if stored:
        stage_image(PNG, target)
    else:
        with pytest.raises(PermissionError):
            stage_image(PNG, target)
    assert len(list(staging.iterdir())) == stored


def test_without_a_staging_folder_an_image_is_still_checked():
    [image] = _attached(None, ('Shot', PNG))
    assert image.sha256 == image_hash(PNG)
    with pytest.raises(PytestGivenError, match='content_type='):
        _attached(None, ('Shot', b'%PDF-1.7'))


def test_images_are_told_apart_while_a_fake_file_system_replaces_path(
    monkeypatch, tmp_path
):
    """pyfakefs puts an object that is no class where a module has `Path`."""
    file = tmp_path / 'a.png'
    file.write_bytes(PNG)
    monkeypatch.setattr(images, 'Path', object())
    for content in (PNG, io.BytesIO(PNG), file):
        [image] = _attached(None, ('Shot', content))
        assert image.sha256 == image_hash(PNG)
    with pytest.raises(PytestGivenError, match='its bytes are no PNG'):
        _attached(None, ('Shot', b'%PDF-1.7'))


def test_an_image_outside_any_step_is_refused_and_not_staged(staging):
    with (
        _recording(staging),
        pytest.raises(PytestGivenError, match='no step is open'),
    ):
        attach('Shot', PNG)
    assert list(staging.iterdir()) == []
