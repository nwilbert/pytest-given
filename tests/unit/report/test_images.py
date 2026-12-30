"""Each written document's image folder: `report/images.py` and the sinks."""

import json
from dataclasses import replace
from os import PathLike
from pathlib import Path, PurePosixPath

import pytest

from pytest_given import PytestGivenError, given, scenario, then, when
from pytest_given.model import (
    Attachment,
    AttachmentRef,
    FileAttachment,
    Glossary,
    ReportData,
    read_report,
    report_to_dict,
)
from pytest_given.report.html_renderer import render_html_string
from pytest_given.report.images import find_images
from pytest_given.report.md_renderer import narration_body_md, render_md
from pytest_given.report.sinks import RenderedSinks, SinkConfig, emit_sinks
from tests.image_files import (
    OTHER,
    PNG,
    image_hash,
    image_name,
    image_sources,
    stored_files,
    written_image,
)
from tests.symlinks import symlink_or_skip
from tests.ubiquitous_language import pg
from tests.unit.builders import image, report_attaching, scn, step, table, term


def _in_shots(shots: Path, data: bytes, label: str = 'Screenshot') -> FileAttachment:
    return written_image(shots, data, f'{label}.png', label=label)


@pytest.fixture
def shots(tmp_path: Path) -> Path:
    path = tmp_path / 'shots'
    path.mkdir()
    return path


@pytest.fixture
def out(tmp_path: Path) -> Path:
    path = tmp_path / 'out'
    path.mkdir()
    return path


def _emit(report: ReportData, shots: Path, **config: object) -> RenderedSinks:
    return emit_sinks(
        lambda: report_to_dict(report), SinkConfig(**config), images_from=(shots,)
    )


def test_each_document_gets_its_own_copy(shots, out):
    paths = {
        'json_path': out / 'report.json',
        'html_path': out / 'report.html',
        'md_path': out / 'report.md',
    }
    _emit(report_attaching(_in_shots(shots, PNG)), shots, **paths)
    for path in paths.values():
        assert stored_files(path) == [image_name(PNG)]
    [written] = read_report(paths['json_path']).scenarios[0].steps[0].attachments
    assert (out / written.path).read_bytes() == PNG
    assert written.path == f'report.json.attachments/{image_name(PNG)}'
    [src] = image_sources(paths['html_path'])
    assert src == f'report.html.attachments/{image_name(PNG)}'
    assert (
        f'    - 📎 ![Screenshot](report.md.attachments/{image_name(PNG)})\n'
        in paths['md_path'].read_text(encoding='utf-8')
    )


def test_a_report_without_images_is_written_as_before(shots, out):
    report = report_attaching(Attachment('log', 'x'))
    _emit(report, shots, json_path=out / 'report.json')
    assert (out / 'report.json').read_text(encoding='utf-8') == json.dumps(
        report_to_dict(report), indent=2
    )
    assert [path.name for path in out.iterdir()] == ['report.json']


def test_one_image_attached_twice_is_stored_once(shots, out):
    report = report_attaching(
        _in_shots(shots, PNG, 'one'), _in_shots(shots, PNG, 'two')
    )
    _emit(report, shots, html_path=out / 'report.html')
    assert stored_files(out / 'report.html') == [image_name(PNG)]


@scenario(
    t'Writing a {pg["report"]} again removes the images it no longer names, and '
    t'no other file',
    tags=['spec/image-attachments'],
)
def test_an_image_the_document_no_longer_names_is_removed(shots, out):
    html = out / 'report.html'
    with given(t'an HTML {pg["report"]} with an image in its folder'):
        _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=html)
    with given('a `notes.txt` someone put beside the image'):
        notes = out / 'report.html.attachments' / 'notes.txt'
        notes.write_text('mine', encoding='utf-8')
    with when(t'the {pg["report"]} is written again with another image'):
        _emit(report_attaching(_in_shots(shots, OTHER)), shots, html_path=html)
    with then('the folder holds the new image and `notes.txt`'):
        assert stored_files(html) == sorted([image_name(OTHER), 'notes.txt'])


def test_the_folder_goes_with_its_last_image(shots, out):
    html = out / 'report.html'
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=html)
    _emit(report_attaching(), shots, html_path=html)
    assert [path.name for path in out.iterdir()] == ['report.html']


def test_cleaning_up_leaves_files_pytest_given_did_not_write(shots, out):
    folder = out / 'report.html.attachments'
    folder.mkdir()
    own = ['abc.png', 'notes.txt', f'{"a" * 64}.txt']
    for name in own:
        (folder / name).write_text('mine', encoding='utf-8')
    (folder / image_name(OTHER)).write_bytes(OTHER)
    _emit(report_attaching(), shots, html_path=out / 'report.html')
    assert stored_files(out / 'report.html') == sorted(own)


def test_a_damaged_copy_is_replaced(shots, out):
    folder = out / 'report.html.attachments'
    folder.mkdir()
    (folder / image_name(PNG)).write_bytes(PNG[:5])
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=out / 'report.html')
    assert (folder / image_name(PNG)).read_bytes() == PNG


def test_a_document_rendered_beside_its_own_images_keeps_them(shots, out):
    """Re-rendering over the document whose folder the input names."""
    json_path = out / 'report.json'
    _emit(report_attaching(_in_shots(shots, PNG)), shots, json_path=json_path)
    _emit(read_report(json_path), out, json_path=json_path)
    assert stored_files(json_path) == [image_name(PNG)]


def test_a_document_keeps_its_copy_of_an_image_the_input_lost(shots, out):
    """That copy may be the last one."""
    html = out / 'report.html'
    report = report_attaching(_in_shots(shots, PNG))
    _emit(report, shots, html_path=html)
    (shots / 'Screenshot.png').unlink()
    rendered = _emit(report, shots, html_path=html, md_path=out / 'report.md')
    assert rendered.warnings == ()
    assert stored_files(html) == stored_files(out / 'report.md') == [image_name(PNG)]
    assert image_sources(html) == [f'report.html.attachments/{image_name(PNG)}']


def test_a_damaged_copy_does_not_stand_in_for_a_lost_image(shots, out):
    """It stays, being still named, but is not shown."""
    folder = out / 'report.html.attachments'
    folder.mkdir()
    (folder / image_name(PNG)).write_bytes(OTHER)
    report = report_attaching(_in_shots(shots, PNG))
    (shots / 'Screenshot.png').unlink()
    rendered = _emit(report, shots, html_path=out / 'report.html')
    assert len(rendered.warnings) == 1
    assert image_sources(out / 'report.html') == []
    assert stored_files(out / 'report.html') == [image_name(PNG)]


def _in_the_html_folder(out: Path, data: bytes = PNG) -> ReportData:
    """A report whose recorder keeps its images where the HTML's would go."""
    shot = written_image(out, PNG, f'report.html.attachments/{image_name(PNG)}')
    (out / shot.path).write_bytes(data)
    return report_attaching(shot)


def test_embedding_never_removes_the_inputs_own_images(out):
    report = _in_the_html_folder(out)
    _emit(report, out, html_path=out / 'report.html', embed_attachments=True)
    assert stored_files(out / 'report.html') == [image_name(PNG)]


def test_a_failed_run_never_removes_the_inputs_own_images(out):
    report = _in_the_html_folder(out, data=OTHER)
    with pytest.raises(PytestGivenError, match='is not the image'):
        _emit(report, out, html_path=out / 'report.html')
    assert stored_files(out / 'report.html') == [image_name(PNG)]


def test_an_input_that_cannot_be_read_never_costs_its_images(out):
    """It may keep them in the output's own folder, but names none until read."""
    _in_the_html_folder(out)
    html = out / 'report.html'
    html.write_text('previous', encoding='utf-8')
    with pytest.raises(PytestGivenError, match='no scenarios'):
        emit_sinks(_refuse, SinkConfig(html_path=html))
    assert not html.exists()
    assert stored_files(html) == [image_name(PNG)]


def _refuse() -> dict[str, object]:
    raise PytestGivenError('no scenarios')


def _emit_a_damaged_image(shots: Path, **config: object) -> None:
    """A run that fails once its input is read."""
    damaged = _in_shots(shots, OTHER, 'damaged')
    (shots / damaged.path).write_bytes(b'overwritten')
    _emit(report_attaching(damaged), shots, **config)


def test_a_failed_run_discards_the_images_with_the_document(shots, out):
    html = out / 'report.html'
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=html)
    with pytest.raises(PytestGivenError, match='is not the image'):
        _emit_a_damaged_image(shots, html_path=html)
    assert list(out.iterdir()) == []


@pytest.fixture
def linked_html(tmp_path: Path, out: Path) -> tuple[Path, Path]:
    """`out/report.html`, a symlink to `site/page.html`, and that file."""
    link, real = out / 'report.html', tmp_path / 'site' / 'page.html'
    real.parent.mkdir()
    symlink_or_skip(link, real)
    return link, real


def _beside(real: Path) -> Path:
    """The folder the page links into, as a reader of the real file finds it."""
    return real.with_name('report.html.page.html.attachments')


def test_a_symlinked_document_has_its_images_at_both_ends(shots, linked_html):
    link, real = linked_html
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=link)
    [src] = image_sources(real)
    assert (real.parent / src).read_bytes() == PNG
    assert (link.parent / src).read_bytes() == PNG


def test_a_symlinked_documents_old_images_go_at_both_ends(shots, linked_html):
    link, real = linked_html
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=link)
    assert _beside(real).exists()
    _emit(report_attaching(), shots, html_path=link)
    assert not _beside(real).exists()
    assert not _beside(link).exists()


def test_a_symlinked_document_and_its_neighbour_keep_apart(shots, linked_html):
    """`site/report.html` has the link's name, and is another document."""
    link, real = linked_html
    neighbour = real.with_name('report.html')
    _emit(report_attaching(_in_shots(shots, OTHER)), shots, html_path=neighbour)
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=link)
    _emit(report_attaching(_in_shots(shots, OTHER)), shots, html_path=neighbour)
    for document, data in ((neighbour, OTHER), (real, PNG)):
        [src] = image_sources(document)
        assert (document.parent / src).read_bytes() == data


def test_links_of_one_name_to_neighbours_keep_apart(shots, linked_html, tmp_path):
    link, real = linked_html
    other_link, other_real = tmp_path / 'report.html', real.with_name('other.html')
    symlink_or_skip(other_link, other_real)
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=link)
    _emit(report_attaching(_in_shots(shots, OTHER)), shots, html_path=other_link)
    for document, data in ((real, PNG), (other_real, OTHER)):
        [src] = image_sources(document)
        assert (document.parent / src).read_bytes() == data


def test_a_link_with_its_documents_name_shares_the_documents_folder(
    shots, out, tmp_path
):
    link, real = out / 'report.html', tmp_path / 'site' / 'report.html'
    real.parent.mkdir()
    symlink_or_skip(link, real)
    _emit(report_attaching(_in_shots(shots, OTHER)), shots, html_path=real)
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=link)
    assert stored_files(real) == stored_files(link) == [image_name(PNG)]


class _LinkToABackslash(PurePosixPath):
    """Stands in for the symlink, whose target Windows cannot have."""

    def resolve(self) -> PurePosixPath:
        return PurePosixPath('site/a\\b.json')


def test_a_link_to_a_name_no_image_path_can_hold_is_refused():
    """The folder's name holds the real file's too."""
    with pytest.raises(PytestGivenError, match='must hold no backslash'):
        SinkConfig(json_path=_LinkToABackslash('out/report.json'))


def test_a_copy_beside_the_real_document_stands_in_for_a_lost_image(shots, linked_html):
    link, _real = linked_html
    report = report_attaching(_in_shots(shots, PNG))
    _emit(report, shots, html_path=link)
    (shots / 'Screenshot.png').unlink()
    (_beside(link) / image_name(PNG)).unlink()
    assert _emit(report, shots, html_path=link).warnings == ()
    assert (_beside(link) / image_name(PNG)).read_bytes() == PNG


class _LinkTo(Path):
    """Stands in for a symlink, which Windows lets only some users create."""

    def __init__(self, link: Path, real: Path) -> None:
        super().__init__(link)
        self._real = real

    def with_segments(self, *segments: str | PathLike[str]) -> Path:
        """Paths made from the link, such as its parent, are ordinary ones."""
        return Path(*segments)

    def resolve(self, strict: bool = False) -> Path:
        return self._real


@pytest.mark.parametrize('end', ['out', 'site'])
def test_a_lost_images_copy_is_found_at_either_end_of_a_link(shots, tmp_path, end):
    """Covers both ends where the symlink tests here are skipped."""
    lost = _in_shots(shots, PNG)
    link = _LinkTo(tmp_path / 'out' / 'report.html', tmp_path / 'site' / 'page.html')
    folder = tmp_path / end / 'report.html.page.html.attachments'
    folder.mkdir(parents=True)
    copy = (shots / lost.path).rename(folder / image_name(PNG))
    files = find_images([(lost, shots)], [link])
    assert files.found == {image_name(PNG): copy}
    assert files.warnings == ()


def test_a_document_in_a_symlinked_directory_has_one_folder(shots, out, tmp_path):
    symlink_or_skip(tmp_path / 'link', out)
    html = tmp_path / 'link' / 'report.html'
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=html)
    assert sorted(path.name for path in out.iterdir()) == [
        'report.html',
        'report.html.attachments',
    ]


def test_embedding_keeps_the_copy_of_an_image_the_input_lost(shots, out):
    """The HTML holds it as a data URI, but no other file does."""
    html = out / 'report.html'
    report = report_attaching(_in_shots(shots, PNG))
    _emit(report, shots, html_path=html)
    (shots / 'Screenshot.png').unlink()
    _emit(report, shots, html_path=html, embed_attachments=True)
    assert stored_files(html) == [image_name(PNG)]


def test_a_failed_run_keeps_the_copy_of_an_image_the_input_lost(shots, out):
    html = out / 'report.html'
    lost, damaged = _in_shots(shots, PNG), _in_shots(shots, OTHER, 'damaged')
    _emit(report_attaching(lost), shots, html_path=html)
    (shots / lost.path).unlink()
    (shots / damaged.path).write_bytes(b'overwritten')
    with pytest.raises(PytestGivenError, match='is not the image'):
        _emit(report_attaching(lost, damaged), shots, html_path=html)
    assert stored_files(html) == [image_name(PNG)]


def test_a_document_that_cannot_be_removed_keeps_its_images(shots, out, monkeypatch):
    html = out / 'report.html'
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=html)
    _refuse_unlinking(monkeypatch, html.name)
    with pytest.raises(PytestGivenError, match='Could not remove'):
        _emit_a_damaged_image(shots, html_path=html)
    assert stored_files(html) == [image_name(PNG)]


def test_a_failing_cleanup_keeps_the_new_report(shots, out, monkeypatch):
    html = out / 'report.html'
    _emit(report_attaching(_in_shots(shots, PNG)), shots, html_path=html)
    _refuse_unlinking(monkeypatch, image_name(PNG))
    _emit(report_attaching(_in_shots(shots, OTHER)), shots, html_path=html)
    assert image_name(OTHER) in html.read_text(encoding='utf-8')
    assert stored_files(html) == sorted([image_name(PNG), image_name(OTHER)])


def _refuse_unlinking(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    unlink = Path.unlink

    def refuse(self: Path, missing_ok: bool = False) -> None:
        if self.name == name:
            raise PermissionError('in use')
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, 'unlink', refuse)


@pytest.mark.parametrize('embed', [False, True], ids=['linked', 'embedded'])
def test_a_missing_file_warns_once_and_shows_as_its_label(shots, out, embed):
    lost = image(path='lost.png', label='Lost shot')
    rendered = _emit(
        report_attaching(lost, lost),
        shots,
        json_path=out / 'report.json',
        html_path=out / 'report.html',
        md_path=out / 'report.md',
        embed_attachments=embed,
    )
    [warning] = rendered.warnings
    assert (shots / 'lost.png').as_posix() in warning
    html = (out / 'report.html').read_text(encoding='utf-8')
    assert image_sources(html) == []
    assert 'Lost shot' in html
    markdown = (out / 'report.md').read_text(encoding='utf-8')
    assert '    - 📎 Lost shot\n' in markdown
    [kept, _] = read_report(out / 'report.json').scenarios[0].steps[0].attachments
    assert kept.sha256 == lost.sha256
    assert not (out / 'report.json.attachments').exists()


def test_a_file_that_does_not_match_its_hash_is_refused(shots, out):
    shot = _in_shots(shots, PNG)
    (shots / shot.path).write_bytes(OTHER)
    with pytest.raises(PytestGivenError) as refused:
        _emit(report_attaching(shot), shots, html_path=out / 'report.html')
    message = str(refused.value)
    assert (shots / shot.path).as_posix() in message
    assert shot.sha256 in message
    assert image_hash(OTHER) in message
    assert list(out.iterdir()) == []


def test_embedding_puts_the_images_into_the_html_alone(shots, out):
    _emit(
        report_attaching(_in_shots(shots, PNG)),
        shots,
        json_path=out / 'report.json',
        html_path=out / 'report.html',
        embed_attachments=True,
    )
    [src] = image_sources(out / 'report.html')
    assert src.startswith('data:image/png;base64,')
    assert not (out / 'report.html.attachments').exists()
    assert stored_files(out / 'report.json') == [image_name(PNG)]


def test_a_document_name_is_percent_encoded_in_its_links(shots, out):
    html, markdown = out / 'my report #1%.html', out / 'my report #1%.md'
    _emit(
        report_attaching(_in_shots(shots, PNG)), shots, html_path=html, md_path=markdown
    )
    assert image_sources(html) == [
        f'my%20report%20%231%25.html.attachments/{image_name(PNG)}'
    ]
    assert f'(my%20report%20%231%25.md.attachments/{image_name(PNG)})' in (
        markdown.read_text(encoding='utf-8')
    )
    assert stored_files(html) == stored_files(markdown) == [image_name(PNG)]


def test_a_glossary_only_report_looks_for_no_images(shots, out):
    report = replace(report_attaching(image()), glossary=Glossary([term('cup', 'Cup')]))
    rendered = _emit(
        report, shots, html_path=out / 'report.html', html_glossary_only=True
    )
    assert rendered.warnings == ()
    assert [path.name for path in out.iterdir()] == ['report.html']


def test_markdown_for_stdout_names_an_image_without_opening_it(shots):
    rendered = _emit(report_attaching(image()), shots, md_to_stdout=True)
    assert rendered.md_stdout is not None
    assert '    - 📎 [image: Screenshot, image/png]\n' in rendered.md_stdout
    assert rendered.warnings == ()


def _table_report() -> ReportData:
    """Three cases: an image, a skipped case that never attached one, and text."""
    given = step('given', 'a page')
    given.attachments = [AttachmentRef('shot', 'image/png', 'attachment:0')]
    return ReportData(
        metadata=report_attaching().metadata,
        scenarios=[
            scn(
                't.py::test_a',
                'A page',
                given,
                parameters=table(
                    [('size', 'param'), ('shot', 'attachment')],
                    ('1', ['s', image()]),
                    ('2', ['m', None], 'skipped'),
                    ('3', ['l', Attachment('shot', 'no display')]),
                ),
            )
        ],
    )


@pytest.mark.parametrize(
    ('target', 'cell'),
    [
        (lambda _: 'x/a.png', '![Screenshot](x/a.png)'),
        (lambda _: None, 'Screenshot'),
        (None, '[image: Screenshot, image/png]'),
    ],
    ids=['file', 'missing', 'stdout'],
)
def test_a_markdown_table_cell_holds_the_image(target, cell):
    markdown = render_md(_table_report(), image_target=target)
    assert f'| s | {cell} | ✓ |\n| m |  | ○ |\n| l | `no display` | ✓ |' in markdown


def test_an_html_table_shows_only_the_cells_image():
    assert image_sources(render_html_string(_table_report(), None)) == ['shots/a.png']


def test_a_label_cannot_break_its_markdown_image():
    shot = image(label='a] | b\nc')
    markdown = render_md(report_attaching(shot), image_target=lambda _: 'a.png')
    assert '    - 📎 ![a\\] \\| b c](a.png)\n' in markdown


def test_a_narrated_body_leaves_images_out():
    log = Attachment('log', 'brewed')
    [scenario] = report_attaching(image(), log).scenarios
    assert narration_body_md(scenario) == '- **given** a page\n    - 📎 log — `brewed`'


def test_a_narrated_body_drops_a_column_of_images_with_its_badge():
    [scenario] = _table_report().scenarios
    assert scenario.parameters is not None
    scenario.parameters.cases.pop()
    assert narration_body_md(scenario) == (
        '- **given** a page\n\n| size | |\n|---|---|\n| s | ✓ |\n| m | ○ |'
    )


def test_a_narrated_body_blanks_an_image_among_text_cells():
    [scenario] = _table_report().scenarios
    body = narration_body_md(scenario)
    assert '    - 📎 shot — *see parameter table*' in body
    assert '| s |  | ✓ |\n| m |  | ○ |\n| l | `no display` | ✓ |' in body


def test_a_narrated_body_keeps_a_column_no_case_filled():
    [scenario] = _table_report().scenarios
    assert scenario.parameters is not None
    scenario.parameters.cases[:] = scenario.parameters.cases[1:2]
    assert '| size | shot |' in narration_body_md(scenario)
