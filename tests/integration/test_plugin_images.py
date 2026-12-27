"""Images through a whole run: attached, staged, and written beside each report."""

import json
import re
import tempfile
from pathlib import Path

import pytest

from pytest_given import given, scenario, then, when
from tests.image_files import OTHER, PNG, image_hash, image_name, stored_files
from tests.ubiquitous_language import pg

_OK = pytest.ExitCode.OK.value
_FAILED = pytest.ExitCode.TESTS_FAILED.value


def _suite(content: str) -> str:
    return f"""
        from pathlib import Path

        from pytest_given import attach, given, scenario

        @scenario('A checkout page')
        def test_page():
            with given('the page is open'):
                page = 'open'
                attach('Screenshot', {content})
    """


@pytest.fixture(autouse=True)
def temp_dir(pytester, monkeypatch) -> Path:
    """The system's temp folder, as this run and the inner one see it."""
    path = pytester.path / 'tmp'
    path.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(path))
    return path


@scenario(
    t'An image {pg["attachment"]} lands in a folder beside each {pg["report"]} '
    t'file, which names it by path and hash',
    tags=['spec/image-attachments'],
)
def test_an_attached_image_is_stored_beside_each_report_file(pytester):
    with given(t'a {pg["step"]} that attaches the bytes of a PNG screenshot'):
        pytester.makepyfile(_suite(repr(PNG)))
    with when('the suite writes its JSON, HTML and Markdown reports'):
        result = pytester.runpytest(
            '--given-report=report.json',
            '--given-report=report.html',
            '--given-report=report.md',
        )
    with then('the run passes'):
        assert result.ret == _OK
    with then('each file has an .attachments folder of its own holding the image'):
        for name in ('report.json', 'report.html', 'report.md'):
            assert stored_files(pytester.path / name) == [image_name(PNG)]
    with then('the JSON names the image by its relative path, format and sha256'):
        report = json.loads((pytester.path / 'report.json').read_text('utf-8'))
        assert report['scenarios'][0]['steps'][0]['attachments'] == [
            {
                'label': 'Screenshot',
                'content_type': 'image/png',
                'path': f'report.json.attachments/{image_name(PNG)}',
                'sha256': image_hash(PNG),
            }
        ]
    with then('the HTML shows the image and the Markdown links it'):
        html = (pytester.path / 'report.html').read_text('utf-8')
        assert f'src="report.html.attachments/{image_name(PNG)}"' in html
        markdown = (pytester.path / 'report.md').read_text('utf-8')
        assert f'![Screenshot](report.md.attachments/{image_name(PNG)})' in markdown


@scenario(
    'With `--given-embed-attachments`, the HTML holds its images and travels as one '
    'file',
    tags=['spec/image-attachments'],
)
def test_embedded_images_leave_the_html_one_file(pytester):
    with given(t'a {pg["step"]} that attaches the bytes of a PNG screenshot'):
        pytester.makepyfile(_suite(repr(PNG)))
    with when('the suite writes its JSON and HTML with `--given-embed-attachments`'):
        result = pytester.runpytest(
            '--given-report=report.json',
            '--given-report=report.html',
            '--given-embed-attachments',
        )
    with then('the run passes'):
        assert result.ret == _OK
    with then('the HTML has the image as a data URI, and no folder'):
        html = (pytester.path / 'report.html').read_text('utf-8')
        assert re.search('<img[^>]* src="data:image/png;base64,', html)
        assert not (pytester.path / 'report.html.attachments').exists()
    with then('the JSON keeps its folder'):
        assert stored_files(pytester.path / 'report.json') == [image_name(PNG)]


@scenario(
    'Markdown printed to stdout names an image, having no folder to link into',
    tags=['spec/image-attachments'],
)
def test_markdown_on_stdout_names_an_image(pytester):
    with given(t'a {pg["step"]} that attaches the bytes of a PNG screenshot'):
        pytester.makepyfile(_suite(repr(PNG)))
    with when('the suite runs with `--given-report -`'):
        result = pytester.runpytest('--given-report=-')
    with then('the image shows as `[image: Screenshot, image/png]`'):
        assert '[image: Screenshot, image/png]' in result.stdout.str()


@scenario(
    t'A test that attaches `bytes` or a path that is no image, or not of the '
    t'format it names, fails the run, and the message says what to pass',
    tags=['validation', 'spec/image-attachments'],
)
@pytest.mark.parametrize(
    ('content', 'remedy'),
    [
        ("b'%PDF-1.7'", "content_type='image/svg+xml'"),
        ("Path('app.log')", 'attach(label, path.read_text())'),
        (f"{PNG!r}, content_type='image/jpeg'", 'leave content_type= out'),
    ],
    ids=['unknown bytes', 'a text file', 'another format'],
)
def test_what_is_no_image_fails_the_run(pytester, content, remedy):
    with given(t'a test that calls attach with the label Screenshot and {content}'):
        (pytester.path / 'app.log').write_text('a line', encoding='utf-8')
        pytester.makepyfile(_suite(content))
    with when('the suite runs with a JSON `--given-report`'):
        result = pytester.runpytest('--given-report=report.json')
    with then('the run fails and writes no report'):
        assert result.ret == _FAILED
        assert not (pytester.path / 'report.json').exists()
    with then(t'the message suggests {remedy}'):
        assert remedy in result.stdout.str()


def test_a_bad_image_fails_a_run_that_writes_no_report(pytester):
    pytester.makepyfile(_suite("b'%PDF-1.7'"))
    result = pytester.runpytest()
    assert result.ret == _FAILED
    result.stdout.fnmatch_lines(['*its bytes are no PNG*'])


@pytest.mark.parametrize('args', [[], ['--given-lint'], ['--given-report=-']])
def test_a_run_that_writes_no_file_stages_nothing(pytester, monkeypatch, args):
    made: list[str | None] = []
    mkdtemp = tempfile.mkdtemp

    def recorded(suffix=None, prefix=None, dir=None):  # noqa: A002
        made.append(prefix)
        return mkdtemp(suffix, prefix, dir)

    monkeypatch.setattr(tempfile, 'mkdtemp', recorded)
    pytester.makepyfile(_suite(repr(PNG)))
    result = pytester.runpytest(*args)
    assert result.ret == _OK
    assert 'pytest-given-' not in made


@pytest.mark.parametrize(
    ('content', 'args'),
    [
        (repr(PNG), []),
        ("b'%PDF-1.7'", []),
        (repr(PNG), ['--collect-only']),
        (repr(PNG), ['-k', 'nothing']),
    ],
    ids=['passed', 'refused', 'collect-only', 'deselected'],
)
def test_the_staging_folder_goes_with_the_session(pytester, temp_dir, content, args):
    pytester.makepyfile(_suite(content))
    pytester.runpytest('--given-report=report.json', *args)
    assert list(temp_dir.glob('pytest-given-*')) == []


def test_a_path_that_is_not_there_fails_its_test_and_keeps_the_report(pytester):
    """The test failed to take its screenshot, which the report should show."""
    pytester.makepyfile(_suite("Path('missing.png')"))
    result = pytester.runpytest('--given-report=report.json')
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(['*FileNotFoundError*missing.png*'])
    report = json.loads((pytester.path / 'report.json').read_text('utf-8'))
    assert report['scenarios'][0]['status'] == 'failed'


def test_a_staged_image_lost_during_the_run_warns(pytester):
    pytester.makepyfile(
        _suite(repr(PNG))
        + """
        def test_clean_temp():
            import tempfile
            [staged] = Path(tempfile.gettempdir()).glob('pytest-given-*/*.png')
            staged.unlink()
    """
    )
    result = pytester.runpytest('--given-report=report.html')
    result.assert_outcomes(passed=2, warnings=1)
    result.stdout.fnmatch_lines(['*PytestGivenWarning*is missing*'])
    assert (pytester.path / 'report.html').exists()


@pytest.mark.parametrize('scope', ['function', 'module', 'session'])
def test_an_image_attached_under_a_fake_file_system_is_stored(pytester, scope):
    """As with pyfakefs, whose fixture hides the real temp folder."""
    pytester.makeconftest(f"""
        import tempfile
        from pathlib import Path

        import pytest

        @pytest.fixture(scope={scope!r}, autouse=True)
        def hidden_temp_folder():
            [staging] = Path(tempfile.gettempdir()).glob('pytest-given-*')
            hidden = staging.rename(staging.with_name('hidden'))
            yield
            hidden.rename(staging)
    """)
    pytester.makepyfile(
        _suite(repr(PNG))
        + """
        def test_while_a_wider_fixture_still_hides_it():
            pass
    """
    )
    result = pytester.runpytest('--given-report=report.html')
    result.assert_outcomes(passed=2)
    assert stored_files(pytester.path / 'report.html') == [image_name(PNG)]


def test_a_failing_finalizer_costs_no_image(pytester):
    pytester.makeconftest("""
        import pytest

        @pytest.fixture(autouse=True)
        def broken():
            yield
            raise RuntimeError('teardown')
    """)
    pytester.makepyfile(_suite(repr(PNG)))
    result = pytester.runpytest('--given-report=report.html')
    result.assert_outcomes(passed=1, errors=1)
    assert stored_files(pytester.path / 'report.html') == [image_name(PNG)]


def test_xdist_workers_stage_into_one_folder(pytester, temp_dir):
    pytester.makepyfile(
        test_a=_suite(repr(PNG)),
        test_b=_suite(repr(PNG)),
        test_c=_suite(repr(OTHER)),
    )
    result = pytester.runpytest('-n', '2', '--given-report=report.html')
    result.assert_outcomes(passed=3)
    assert stored_files(pytester.path / 'report.html') == sorted(
        [image_name(PNG), image_name(OTHER)]
    )
    assert list(temp_dir.glob('pytest-given-*')) == []


def test_a_worker_on_another_machine_refuses_images(pytester):
    """Such a worker is handed a folder that is not on its machine."""
    pytester.makeconftest("""
        import pytest

        @pytest.hookimpl(trylast=True)
        def pytest_configure_node(node):
            node.workerinput['pytest_given_staging_dir'] = '/on/the/main/machine'
    """)
    pytester.makepyfile(_suite(repr(PNG)))
    result = pytester.runpytest('-n', '1', '--given-report=report.html')
    assert result.ret == _FAILED
    result.stdout.fnmatch_lines(['*/on/the/main/machine*same machine*'])
    assert not (pytester.path / 'report.html').exists()
