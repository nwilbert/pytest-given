import base64
import json
import re
import shutil
import subprocess
import tempfile
import tomllib
import webbrowser
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, NamedTuple

import nox

# On WSL under /mnt, put virtualenvs on the Linux filesystem
_proc_version = Path('/proc/version')
if (
    _proc_version.exists()
    and 'microsoft' in _proc_version.read_text(encoding='utf-8').lower()
    and Path.cwd().is_relative_to('/mnt')
):
    nox.options.envdir = str(
        Path.home() / '.local' / 'share' / 'nox-envs' / 'pytest-given'
    )

# Linted and formatted everywhere; only `src` and this file are type-checked.
# `tests` and `examples` are test code (heavy fixtures and loose dicts),
# `benchmarks` is throwaway scripting, and `conftest.py` is a one-liner.
code_paths = [
    'src',
    'tests',
    'examples',
    'benchmarks',
    'noxfile.py',
    'conftest.py',
    'docs/animation',
]
mypy_paths = ['src', 'noxfile.py']

nox.options.default_venv_backend = 'uv'
nox.options.reuse_existing_virtualenvs = True
nox.options.sessions = [
    'format',
    'lint',
    'mypy',
    'coverage',
    'citations',
    'audit',
]


_SYNC_FLAGS = ('--locked', '--active')


def _sync(session: nox.Session, *groups: str, include_project: bool = False) -> None:
    if include_project:
        group_args = [arg for group in groups for arg in ('--group', group)]
        session.run(
            'uv',
            'sync',
            '--no-default-groups',
            *group_args,
            *_SYNC_FLAGS,
            external=True,
        )
    else:
        group_args = [arg for group in groups for arg in ('--only-group', group)]
        session.run(
            'uv',
            'sync',
            *group_args,
            *_SYNC_FLAGS,
            '--no-install-project',
            external=True,
        )


@nox.session(name='format')
def format_code(session: nox.Session) -> None:
    if session.posargs:
        session.error('format takes no arguments; `lint` is the read-only check')
    _sync(session, 'lint')
    session.run('ruff', 'check', '--select', 'I', '--fix', *code_paths)
    session.run('ruff', 'format', *code_paths)


@nox.session
def lint(session: nox.Session) -> None:
    """The read-only gate: lint rules, then formatting drift. `format` fixes both."""
    _sync(session, 'lint')
    session.run('ruff', 'check', *code_paths)
    session.run('ruff', 'format', '--check', *code_paths)


@nox.session
def mypy(session: nox.Session) -> None:
    _sync(session, 'typecheck', include_project=True)
    session.run('mypy', *mypy_paths)


@nox.session
def test(session: nox.Session) -> None:
    _sync(session, 'test', include_project=True)
    session.run('pytest', '-n', 'auto', '--maxprocesses=8')


@nox.session(python=['3.14', '3.15'])
@nox.parametrize(
    'pytest_version', ['9.0', 'latest'], ids=['pytest-9.0', 'pytest-latest']
)
def compat(session: nox.Session, pytest_version: str) -> None:
    """Run the suite on every supported Python against pytest 9.0.x and the newest,
    with the oldest supported markdown-it-py and Pydantic and the newest alike.

    Pydantic's oldest is per Python, as `pyproject.toml` declares it: 2.12 for
    3.14, 2.14 for 3.15. `latest` installs the newest releases rather than trusting the
    lock, which only moves on `uv lock --upgrade`. pytest 9.0 predates the
    `max_warnings` option, so there an unknown-option warning replaces the
    warnings gate.
    """
    _sync(session, 'test', include_project=True)
    if pytest_version == 'latest':
        installs = [
            'pytest',
            'markdown-it-py',
            'pydantic',
            '--upgrade-package',
            'pytest',
            '--upgrade-package',
            'markdown-it-py',
            '--upgrade-package',
            'pydantic',
        ]
    else:
        oldest_pydantic = {'3.14': '2.12.0', '3.15': '2.14.0'}[str(session.python)]
        installs = [
            f'pytest~={pytest_version}.0',
            'markdown-it-py~=3.0.0',
            f'pydantic~={oldest_pydantic}',
        ]
    session.run('uv', 'pip', 'install', *installs, external=True)
    session.run('pytest', '-n', 'auto', '--maxprocesses=8')


@nox.session
def coverage(session: nox.Session) -> None:
    _sync(session, 'coverage', 'test', include_project=True)
    session.run('coverage', 'erase')
    session.run('coverage', 'run', '-m', 'pytest', '-n', 'auto', '--maxprocesses=8')
    session.run('coverage', 'combine', '--quiet')
    try:
        session.run('coverage', 'report', '--fail-under', '100', '--show-missing')
    finally:
        if 'html' in session.posargs:
            session.run('coverage', 'html', '--skip-covered')
            webbrowser.open((Path.cwd() / 'htmlcov' / 'index.html').as_uri())


@nox.session
def audit(session: nox.Session) -> None:
    # Not _sync: pip-audit needs every declared group plus the project.
    session.run(
        'uv',
        'sync',
        '--all-groups',
        *_SYNC_FLAGS,
        external=True,
    )
    session.run('pip-audit', '--local')


# Run from a throwaway directory against an installed pytest-given, by `build`
# (the freshly built wheel) and `check_release` (whatever an index serves).
# Kept inline rather than as a file under the project so the run cannot pick up
# the repo's rootdir conftest and silently fall back to importing `src/`.
_SMOKE_TEST = """\
from pytest_given import given, scenario, then, when


@scenario('An installed pytest-given records narration')
def test_smoke():
    with given('a freshly installed pytest-given'):
        installed = True
    with when('the plugin renders a report'):
        rendered = installed
    with then('narration is captured'):
        assert rendered
"""

# Wheel paths that no in-repo test can vouch for: the suite imports from
# `src/`, so a package-data file missing from the wheel passes every test here
# and only fails on a user's first install. A trailing slash means "this
# directory must contain something"; anything else must match a member exactly,
# so a stray `py.typed.bak` cannot satisfy the `py.typed` requirement.
_WHEEL_SKILLS_DIR = 'pytest_given/.agents/skills/'
_REQUIRED_WHEEL_PATHS = (
    'pytest_given/py.typed',
    'pytest_given/report/templates/',
    'pytest_given/report/templates/fonts/',
    _WHEEL_SKILLS_DIR,
)


def _wheel_is_missing(required: str, names: list[str]) -> bool:
    if required.endswith('/'):
        return not any(name.startswith(required) for name in names)
    return required not in names


@nox.session
def build(session: nox.Session) -> None:
    """Build the wheel + sdist, then verify them the way a consumer would.

    Run before dispatching the release workflow; the workflow runs this same
    session, so a green run here means the artifacts are release-shaped.
    """
    _sync(session, 'build')
    dist = Path('dist')
    if dist.exists():
        shutil.rmtree(dist)
    session.run('uv', 'build', external=True)

    wheels = sorted(dist.glob('*.whl'))
    assert len(wheels) == 1, f'expected exactly one wheel, got {wheels}'
    wheel = wheels[0].resolve()

    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
    missing = [
        required
        for required in _REQUIRED_WHEEL_PATHS
        if _wheel_is_missing(required, names)
    ]
    if missing:
        session.error(f'{wheel.name} is missing {", ".join(missing)}')

    _smoke_test_install(session, '--with', str(wheel), described_as=wheel.name)
    _check_library_skills_discovery(session, wheel, names)
    session.log(f'{wheel.name} passed packaging checks and a live smoke run')


def _smoke_test_install(
    session: nox.Session, *install_args: str, described_as: str
) -> None:
    """Run the smoke scenario against a pytest-given installed by `install_args`.

    Runs from a throwaway directory: `--isolated --no-project` keeps uv from
    resolving this repo, and being outside the project keeps pytest from finding
    the rootdir conftest — together they guarantee the import under test is the
    installed distribution rather than `src/`.
    """
    with _throwaway_workdir(session) as workdir:
        (workdir / 'test_smoke.py').write_text(_SMOKE_TEST, encoding='utf-8')
        session.run(
            'uv',
            'run',
            '--isolated',
            '--no-project',
            *install_args,
            'pytest',
            'test_smoke.py',
            '--given-md=smoke.md',
            '--given-html=smoke.html',
            '-q',
            external=True,
        )
        narration = (workdir / 'smoke.md').read_text(encoding='utf-8')
        if 'narration is captured' not in narration:
            session.error(f'{described_as} produced a report without narration')
        if (workdir / 'smoke.html').stat().st_size < 10_000:
            session.error(f'{described_as} produced a suspiciously small report')


@contextmanager
def _throwaway_workdir(session: nox.Session) -> Iterator[Path]:
    """Run the block from a fresh temporary directory, then restore the cwd."""
    project_root = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        session.chdir(workdir)
        try:
            yield workdir
        finally:
            # Windows cannot remove a directory that is still the cwd.
            session.chdir(project_root)


# `library-skills scan` lists skills of the project's direct dependencies only,
# so the throwaway consumer has to name pytest-given as one.
_CONSUMER_PYPROJECT = """[project]
name = "consumer"
version = "0.0.0"
dependencies = ["pytest-given"]
"""


def _check_library_skills_discovery(
    session: nox.Session, wheel: Path, names: list[str]
) -> None:
    """Verify that `library-skills` discovers every skill the wheel carries.

    `_REQUIRED_WHEEL_PATHS` only proves the skills directory is in the wheel;
    this proves the scanner's convention (`.agents/skills/<name>/SKILL.md`,
    name matching the directory) holds for each skill, which is what makes
    `uvx library-skills install` work for consumers.
    """
    expected = sorted(
        name.removeprefix(_WHEEL_SKILLS_DIR).removesuffix('/SKILL.md')
        for name in names
        if name.startswith(_WHEEL_SKILLS_DIR) and name.endswith('/SKILL.md')
    )
    assert expected, f'{wheel.name} carries no SKILL.md under {_WHEEL_SKILLS_DIR}'
    with _throwaway_workdir(session) as workdir:
        (workdir / 'pyproject.toml').write_text(_CONSUMER_PYPROJECT, encoding='utf-8')
        session.run('uv', 'venv', '--quiet', '.venv', external=True)
        session.run(
            'uv',
            'pip',
            'install',
            '--quiet',
            '--python',
            '.venv',
            str(wheel),
            external=True,
        )
        # nox exports UV_PROJECT_ENVIRONMENT=<session venv>, which
        # library-skills honors before the nearest `.venv` — so point it
        # at the consumer's environment explicitly.
        scan = session.run(
            'library-skills',
            'scan',
            '--json',
            env={'UV_PROJECT_ENVIRONMENT': '.venv'},
            silent=True,
        )
    assert isinstance(scan, str)
    discovered = sorted(skill['name'] for skill in json.loads(scan)['skills'])
    if discovered != expected:
        session.error(
            f'library-skills discovered {discovered} in {wheel.name}, '
            f'expected {expected}'
        )
    session.log(f'library-skills discovers {", ".join(discovered)}')


@nox.session
def check_release(session: nox.Session) -> None:
    """Install pytest-given from an index and smoke-test what it serves.

    `uv run nox -s check_release` checks PyPI; `-- testpypi` checks TestPyPI.
    Verifies a release after the fact, so it is not in the default session list.
    """
    target = session.posargs[0] if session.posargs else 'pypi'
    if target not in ('pypi', 'testpypi'):
        session.error(f"unknown index {target!r}; expected 'pypi' or 'testpypi'")

    # uv caches index responses, so a rehearsal published moments ago can be
    # invisible without forcing a re-read.
    install_args = ['--refresh-package', 'pytest-given']
    if target == 'testpypi':
        install_args += [
            '--index',
            'https://test.pypi.org/simple/',
            # pytest and jinja2 are not on TestPyPI and must still resolve
            # against real PyPI.
            '--index-strategy',
            'unsafe-best-match',
            # Rehearsals publish `.devN` versions, which are excluded by default.
            '--prerelease',
            'allow',
        ]
    install_args += ['--with', 'pytest-given']

    _smoke_test_install(
        session, *install_args, described_as=f'pytest-given from {target}'
    )
    session.log(f'the {target} release of pytest-given passed a live smoke run')


_ZENSICAL_CONFIG = tomllib.loads(Path('zensical.toml').read_text(encoding='utf-8'))


def _examples_url(docs_version: str) -> str:
    return f'{_ZENSICAL_CONFIG["project"]["site_url"]}{docs_version}/examples'


# The `/dev/` docs, which every push to `main` publishes.
_PAGES_EXAMPLES_URL = _examples_url('dev')


class _Example(NamedTuple):
    test_file: str
    slug: str
    title: str
    extra: tuple[str, ...] = ()


# coffeeshop runs with --given-all-frames so it demonstrates the "show internal
# frames" toggle on a real failure; the others use the default filter so they
# show the clean user-only frames most users see.
_EXAMPLES = (
    _Example(
        'examples/coffeeshop/test_coffeeshop.py',
        'coffeeshop',
        'Coffee Shop Example',
        ('--given-all-frames',),
    ),
    _Example(
        'examples/hotel-booking/test_hotel_booking.py',
        'hotel-booking',
        'Hotel Booking Example',
    ),
    _Example(
        'examples/table-glossary/test_table_glossary.py',
        'table-glossary',
        'Table Glossary Example',
    ),
    _Example(
        'examples/paragraph-glossary/test_paragraph_glossary.py',
        'paragraph-glossary',
        'Paragraph Glossary Example',
    ),
)
_EXAMPLE_REPORTS = (*(example.slug for example in _EXAMPLES), 'self-report')
# The reports a document cites: `pytest-given citations` refuses one that no
# document links, so a report the docs only embed stays out.
_CITED_REPORTS = ('coffeeshop', 'hotel-booking', 'self-report')


def _run_citations(
    session: nox.Session, verb: Literal['check', 'update'], slug: str
) -> None:
    """Hold the documents citing one report to it: the site's pages, which link
    it relatively, for the self-report the specs, which link the hosted one,
    and for coffeeshop the README, which links the `/latest/` one like its
    other links into the site."""
    report = f'examples/{slug}/{slug}-data.json'
    session.run(
        'pytest-given',
        'citations',
        verb,
        _DOCS_SITE.as_posix(),
        '--report',
        report,
        '--report-path',
        (_DOCS_SITE / 'examples' / f'{slug}.html').as_posix(),
    )
    if slug == 'self-report':
        session.run(
            'pytest-given', 'citations', verb, 'docs/specs/', '--report', report
        )
    if slug == 'coffeeshop':
        session.run(
            'pytest-given',
            'citations',
            verb,
            'README.md',
            '--report',
            report,
            f'--report-url={_examples_url("latest")}/{slug}.html',
        )


@nox.session
def citations(session: nox.Session) -> None:
    """Hold the documents' citations to the committed reports. A cited failure
    fails it, so a site page cites nothing an example fails on purpose."""
    _sync(session, include_project=True)
    for slug in _CITED_REPORTS:
        _run_citations(session, 'check', slug)


@nox.session
def reports_current(session: nox.Session) -> None:
    """Fail on a stale committed report, which `citations` would check documents
    against unnoticed: regenerate every report, then diff the tracked Markdown —
    the reports' `.md` and the documents whose citations that updated. Markdown
    alone, as it carries no commit SHA, timestamp or duration. The example delta
    has no Markdown, so its JSON is compared without those fields."""
    _sync(session, 'test', include_project=True)
    _regenerate_examples(session)
    _regenerate_self_report(session)
    session.run('git', 'diff', '--exit-code', '--', '*.md', external=True)
    _check_delta_example_current(session)


@nox.session
def examples(session: nox.Session) -> None:
    """Regenerate the example reports and the example delta."""
    _sync(session, include_project=True)
    _regenerate_examples(session)


def _regenerate_examples(session: nox.Session) -> None:
    for test_file, slug, title, extra in _EXAMPLES:
        session.run(
            'pytest',
            test_file,
            f'--given-json=examples/{slug}/{slug}-data.json',
            f'--given-html=examples/{slug}/{slug}.html',
            f'--given-md=examples/{slug}/{slug}.md',
            f'--given-title={title}',
            '--given-source-link=github',
            f'--given-report-url={_PAGES_EXAMPLES_URL}/{slug}.html',
            # These suites have intentional failures, so the run already
            # returns a tolerated exit 1 (success_codes below), which masks
            # error-level lint findings. The printed summary is the signal
            # here.
            '--given-lint',
            # `given_lint_ignore` in pyproject.toml scopes an exemption to the
            # backend suite in `tests/`. An entry that suppresses nothing is
            # an error-level `stale-ignore` by design, so leaving the list in
            # place would print a spurious error on every examples run — the
            # entry's node is never collected here. Clear it for this suite.
            '-o',
            'given_lint_ignore=',
            '--tb=no',
            '--no-header',
            '-q',
            *extra,
            success_codes=[0, 1],
        )
        if slug in _CITED_REPORTS:
            _run_citations(session, 'update', slug)
    _regenerate_delta_example(session)
    session.log(
        'Note: coffeeshop and hotel-booking have intentional failures for failure '
        'rendering (coffeeshop: test_failing; hotel-booking: gift-card decline case). '
        'coffeeshop uses --given-all-frames to demonstrate the internal-frames '
        'toggle; hotel-booking uses the default filter. '
        'table-glossary has no intentional failures.'
    )


_DELTA_EXAMPLE = Path('examples/delta')
_DELTA_EXAMPLE_JSON = _DELTA_EXAMPLE / 'delta-data.json'
_DELTA_EXAMPLE_FILE = 'test_delta_booking.py'
# Unset for the staged runs, whatever CI exports, but the first: it hands each
# run its side's made-up commit, as a real pair of runs would record one. The
# rename log names no `rev`, so the delta never asks git about them. A copy of
# `git/commands.py`'s, since nox runs without the package; a test holds the
# two equal.
_COMMIT_ENV_VARS = ('GITHUB_SHA', 'CI_COMMIT_SHA', 'BUILDKITE_COMMIT')
_DELTA_EXAMPLE_SHAS = {
    'before': 'e13e037f15df9e15ad79727d874f8457819b872c',
    'after': 'f801e68a529717ed6f9f00492be6753acc62e9c0',
}


def _regenerate_delta_example(session: nox.Session) -> None:
    """Run the example's two versions and build their delta.

    Each version is staged under the same relative path, so their node IDs
    agree, beside an empty `pytest.ini` that keeps the repo's own pytest
    configuration out of the run. The delta JSON is the committed output, its
    HTML the page the docs site and the Playwright checks open.
    """
    project_root = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        reports: list[Path] = []
        for side in ('before', 'after'):
            workdir = Path(tmp) / side / 'delta-example'
            workdir.mkdir(parents=True)
            shutil.copyfile(
                _DELTA_EXAMPLE / side / _DELTA_EXAMPLE_FILE,
                workdir / _DELTA_EXAMPLE_FILE,
            )
            (workdir / 'pytest.ini').write_text('', encoding='utf-8')
            report = Path(tmp) / f'{side}.json'
            reports.append(report)
            session.chdir(workdir)
            try:
                session.run(
                    'pytest',
                    _DELTA_EXAMPLE_FILE,
                    '--rootdir=.',
                    f'--given-json={report.as_posix()}',
                    '--given-title=Delta Example',
                    # The after version fails a case on purpose.
                    '--tb=no',
                    '--no-header',
                    '-q',
                    env={
                        **dict.fromkeys(_COMMIT_ENV_VARS),
                        _COMMIT_ENV_VARS[0]: _DELTA_EXAMPLE_SHAS[side],
                    },
                    success_codes=[0, 1],
                )
            finally:
                session.chdir(project_root)
        session.run(
            'pytest-given',
            'delta',
            *(report.as_posix() for report in reports),
            '--renames',
            (_DELTA_EXAMPLE / 'given-renames.toml').as_posix(),
            '--json',
            _DELTA_EXAMPLE_JSON.as_posix(),
            '--html',
            (_DELTA_EXAMPLE / 'delta.html').as_posix(),
            '--before-label',
            'v1',
            '--after-label',
            'v2',
            '--title',
            'Delta Example for v2',
        )


def _check_delta_example_current(session: nox.Session) -> None:
    """Fail when the regenerated example delta differs from the staged one in
    more than what every regeneration rewrites. The delta has no Markdown, so
    this comparison is where a contributor reads its real change."""
    # subprocess, since session.run folds git's stderr into the output it returns.
    staged = subprocess.run(
        ['git', 'show', f':{_DELTA_EXAMPLE_JSON.as_posix()}'],
        capture_output=True,
        encoding='utf-8',
        check=False,
    )
    if staged.returncode != 0:
        session.log(f'{_DELTA_EXAMPLE_JSON} is not staged yet; nothing to compare')
        return
    regenerated = _stable_part(
        json.loads(_DELTA_EXAMPLE_JSON.read_text(encoding='utf-8'))
    )
    if _stable_part(json.loads(staged.stdout)) != regenerated:
        session.error(
            f'{_DELTA_EXAMPLE_JSON} differs from its staged version beyond its '
            'metadata and durations: read `git diff` on it, then stage it if the '
            'change is intended'
        )


type _Json = dict[str, _Json] | list[_Json] | str | int | float | bool | None


def _stable_part(delta: dict[str, _Json]) -> _Json:
    """The delta JSON without its `metadata` and every `duration_ms`."""
    return _without_durations(
        {key: value for key, value in delta.items() if key != 'metadata'}
    )


def _without_durations(node: _Json) -> _Json:
    if isinstance(node, dict):
        return {
            key: _without_durations(value)
            for key, value in node.items()
            if key != 'duration_ms'
        }
    if isinstance(node, list):
        return [_without_durations(item) for item in node]
    return node


@nox.session
def bdd_example(session: nox.Session) -> None:
    """Run the pytest-bdd contrast, which has no report. A session of its own, so
    pytest-bdd's plugin joins no other run."""
    _sync(session, 'bdd', include_project=True)
    session.run(
        'pytest',
        'examples/pytest-bdd',
        '--gherkin-terminal-reporter',
        '-vv',
        '--no-header',
    )


_DOCS_SITE = Path('docs/site')
_REPORT_TEMPLATES = Path('src/pytest_given/report/templates')
_REPORT_FONTS = _REPORT_TEMPLATES / 'fonts'
_REPORT_LOGO = _REPORT_TEMPLATES / 'logo.svg'
_KEPT_DELTAS = Path('docs/deltas')


def _build_docs(session: nox.Session, docs_version: str) -> None:
    """Stage the files the site embeds, then build it strictly.

    The staged files are single-sourced elsewhere in the repo: the full-size
    diagram the Home page links to (derived like the README's, see `diagram`), every
    example's report — rendered from its JSON, so its copy buttons link the
    `docs_version` being built rather than the committed HTML's `/dev/` —
    the example delta, rendered from its JSON likewise, every kept release delta
    (`docs/deltas/*.html`), the two upright font faces the report package embeds
    (the site's italic faces have no other home and stay committed), and the
    report's logo, which is the site's logo and favicon alike. Each copy lands
    under docs_dir (Zensical builds everything there and has no exclude list),
    and every target is gitignored. CHANGELOG.md needs no copy:
    docs/site/changelog.md embeds it with a pymdownx.snippets include.
    """
    _sync(session, 'docs', include_project=True)
    staged = [
        *(
            (font, _DOCS_SITE / 'assets' / 'fonts' / font.name)
            for font in sorted(_REPORT_FONTS.glob('*.woff2'))
        ),
        (_REPORT_LOGO, _DOCS_SITE / 'assets' / 'logo.svg'),
    ]
    for source, target in staged:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        session.log(f'staged {source} -> {target}')
    # The site has a theme switch, so its full-size view follows the colour scheme.
    _DIAGRAM_FULL_SIZE.write_text(
        _standalone_diagram(_DIAGRAM_TOKENS_LIGHT, _DIAGRAM_TOKENS_DARK),
        encoding='utf-8',
        newline='\n',
    )
    session.log(f'wrote {_DIAGRAM_FULL_SIZE}')
    for slug in _EXAMPLE_REPORTS:
        session.run(
            'pytest-given',
            'report',
            f'examples/{slug}/{slug}-data.json',
            '-o',
            (_DOCS_SITE / 'examples' / f'{slug}.html').as_posix(),
            '--source-link=github',
            f'--report-url={_examples_url(docs_version)}/{slug}.html',
        )
    session.run(
        'pytest-given',
        'delta',
        _DELTA_EXAMPLE_JSON.as_posix(),
        '--html',
        (_DOCS_SITE / 'examples' / 'delta.html').as_posix(),
    )
    # Cleared first, so a kept delta deleted since the last build is not published.
    staged_deltas = _DOCS_SITE / 'deltas'
    shutil.rmtree(staged_deltas, ignore_errors=True)
    staged_deltas.mkdir(parents=True)
    for kept_html in sorted(_KEPT_DELTAS.glob('*.html')):
        target = staged_deltas / kept_html.name
        shutil.copyfile(kept_html, target)
        session.log(f'staged {kept_html} -> {target}')
    # --clean: the page cache is keyed on the Markdown source alone, so an edited
    # snippet include (the diagram SVG, CHANGELOG.md) would otherwise go stale.
    session.run('zensical', 'build', '--strict', '--clean')


@nox.session
def docs_build(session: nox.Session) -> None:
    """Stage the embedded reports and full-size diagram, then build the site."""
    _build_docs(session, 'dev')


_DIAGRAM_SOURCE = _DOCS_SITE / 'assets' / 'pytest-given-diagram.svg'
_DIAGRAM_FONT = _REPORT_FONTS / 'source-sans-3-latin-wght-normal.woff2'
# The README shows the light copy (the path the released READMEs on PyPI link)
# and, through a <picture> <source>, the dark one. PyPI strips <source>, and its
# page stays light whatever the reader's colour scheme.
_DIAGRAM_README_LIGHT = Path('docs/pytest-given-diagram.svg')
_DIAGRAM_README_DARK = Path('docs/pytest-given-diagram-dark.svg')
_DIAGRAM_FULL_SIZE = _DOCS_SITE / 'assets' / 'pytest-given-diagram-full.svg'
_ANIMATION_SOURCE = _DOCS_SITE / 'assets' / 'pytest-given-animation.svg'
_ANIMATION_MONO_FONT = _REPORT_FONTS / 'source-code-pro-latin-wght-normal.woff2'
_ANIMATION_README_LIGHT = Path('docs/pytest-given-animation.svg')
_ANIMATION_README_DARK = Path('docs/pytest-given-animation-dark.svg')

# The site defines these tokens from the theme's variables (stylesheets/extra.css);
# the standalone copies have no theme, so they carry the resolved values. Keep in
# step with extra.css.
_DIAGRAM_TOKENS_LIGHT = {
    'bg': '#fff',
    'line': 'rgba(0, 0, 0, 0.55)',
    'panel': '#f5f5f5',
    'panel-edge': 'rgba(0, 0, 0, 0.32)',
    'people-fill': '#ead9f2',
    'people-ink': '#3f1d4e',
    'artifact-fill': '#5b2c6f',
    'artifact-ink': '#fff',
}
_DIAGRAM_TOKENS_DARK = {
    'bg': '#0b0c0f',
    'line': 'hsla(225, 15%, 90%, 0.56)',
    'panel': 'hsla(225, 20%, 10%, 1)',
    'panel-edge': 'hsla(225, 15%, 90%, 0.32)',
    'people-fill': '#352e3c',
    'people-ink': '#e4d3ec',
    'artifact-fill': '#c9a6dc',
    'artifact-ink': '#0b0c0f',
}


@nox.session(venv_backend='none')
def diagram(session: nox.Session) -> None:
    """Derive the README's light and dark diagrams from the site's inline SVG.

    Rerun after editing the source SVG or the token lists above, and commit the
    result.
    """
    for path, tokens in (
        (_DIAGRAM_README_LIGHT, _DIAGRAM_TOKENS_LIGHT),
        (_DIAGRAM_README_DARK, _DIAGRAM_TOKENS_DARK),
    ):
        path.write_text(_standalone_diagram(tokens), encoding='utf-8', newline='\n')
        session.log(f'wrote {path}')


@nox.session
def animation(session: nox.Session) -> None:
    """Generate the Home page's animation, then its light and dark README copies.

    Rerun after editing docs/animation/, and commit the three SVGs.
    """
    _sync(session, 'animation')
    session.run('python', 'docs/animation/build_animation.py', str(_ANIMATION_SOURCE))
    for path, dark in (
        (_ANIMATION_README_LIGHT, False),
        (_ANIMATION_README_DARK, True),
    ):
        path.write_text(
            _standalone_animation(dark=dark), encoding='utf-8', newline='\n'
        )
        session.log(f'wrote {path}')


def _standalone_animation(*, dark: bool) -> str:
    """The site's animation made standalone, in its light or dark colours.

    The source carries both token sets, the dark one under the site's slate
    scheme; a standalone copy has no scheme, so the dark copy turns that rule
    into one that always applies. Both fonts are embedded, as in the diagram.
    """
    source = _ANIMATION_SOURCE.read_text(encoding='utf-8')
    if dark:
        slate_rule = '[data-md-color-scheme="slate"] .pg-anim-svg {'
        assert source.count(slate_rule) == 1
        # svg.pg-anim-svg outranks the light rule's .pg-anim-svg.
        source = source.replace(slate_rule, 'svg.pg-anim-svg {')
    fonts = (
        '  <style>\n'
        + _embedded_font_face('Source Sans 3', _DIAGRAM_FONT)
        + _embedded_font_face('Source Code Pro', _ANIMATION_MONO_FONT)
        + '  </style>\n'
    )
    open_tag_end = source.index('>\n') + 2
    return (
        '<!-- Generated by `nox -s animation` from '
        'docs/site/assets/pytest-given-animation.svg; '
        'edit docs/animation/, not this file. -->\n'
        + source[:open_tag_end].replace(
            '<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ', 1
        )
        + fonts
        + source[open_tag_end:]
    )


def _embedded_font_face(family: str, font: Path) -> str:
    data = base64.b64encode(font.read_bytes()).decode('ascii')
    return (
        '    @font-face {\n'
        f'      font-family: "{family}";\n'
        '      font-weight: 200 900;\n'
        f'      src: url("data:font/woff2;base64,{data}") format("woff2");\n'
        '    }\n'
    )


def _standalone_diagram(
    tokens: dict[str, str], dark_tokens: dict[str, str] | None = None
) -> str:
    """The site's SVG made standalone, with `dark_tokens` under prefers-color-scheme.

    On the site the SVG is inlined, so page CSS supplies the font and the colour
    tokens; an SVG shown as an image gets neither, so this embeds the Source Sans 3
    subset the site already ships and resolves the tokens. A pure text transform:
    same inputs, same bytes.
    """
    source = _DIAGRAM_SOURCE.read_text(encoding='utf-8')
    dark_query = (
        ''
        if dark_tokens is None
        else '    @media (prefers-color-scheme: dark) {\n'
        '      svg {\n' + _token_block(dark_tokens, '      ') + '      }\n'
        '    }\n'
    )
    standalone_style = (
        '  <style>\n'
        + _embedded_font_face('Source Sans 3', _DIAGRAM_FONT)
        + '    svg {\n'
        '      font-family: "Source Sans 3", system-ui, sans-serif;\n'
        + _token_block(tokens, '    ')
        + '    }\n'
        + dark_query
        + '  </style>\n'
    )
    header = (
        '<!-- Generated by `nox -s diagram` from '
        'docs/site/assets/pytest-given-diagram.svg; edit that file, not this one. -->\n'
    )
    open_tag_end = source.index('>\n') + 2
    artwork_style_end = '  </style>\n'
    assert source.count(artwork_style_end) == 1
    return (
        header
        + source[:open_tag_end].replace(
            '<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ', 1
        )
        + standalone_style
        + source[open_tag_end:].replace(
            artwork_style_end,
            # Own background, so the label halos always match what they sit on.
            artwork_style_end
            + '  <rect width="1000" height="1000" fill="var(--pg-diagram-bg)"/>\n',
        )
    )


def _token_block(tokens: dict[str, str], indent: str) -> str:
    return ''.join(
        f'{indent}  --pg-diagram-{name}: {value};\n' for name, value in tokens.items()
    )


@nox.session
def docs_deploy(session: nox.Session) -> None:
    """Build the site strictly, then publish it to gh-pages with mike.

    `-- <version> [alias]`: `dev` for main, `<major.minor>` for a release,
    `latest` as the alias that the site root should follow.
    """
    if not 1 <= len(session.posargs) <= 2:
        session.error('usage: nox -s docs_deploy -- <version> [alias]')
    version, *aliases = session.posargs
    # mike runs its own (non-strict) build; this one is the gate.
    _build_docs(session, version)
    session.run('mike', 'deploy', '--push', '--update-aliases', version, *aliases)
    # The site root follows `latest` once a release exists; before that, `dev`.
    if 'latest' in aliases:
        session.run('mike', 'set-default', '--push', 'latest')
    elif version == 'dev':
        listing = session.run('mike', 'list', silent=True)
        assert isinstance(listing, str)
        if not re.search(r'\blatest\b', listing):
            session.run('mike', 'set-default', '--push', 'dev')


@nox.session
def self_report(session: nox.Session) -> None:
    """Regenerate the self-documentation report from pytest-given's own backend
    tests. The @scenario-decorated unit tests narrate the plugin's behavior in
    the vocabulary of GLOSSARY.md, loaded as a TableGlossary in
    tests/ubiquitous_language.py.
    """
    _sync(session, 'test', include_project=True)
    _regenerate_self_report(session)


def _regenerate_self_report(session: nox.Session) -> None:
    # The scenarios of the whole backend suite: tests/unit narrates the
    # internals, and tests/integration narrates the plugin's outermost behavior
    # through inner pytester runs. Most of the @scenario text under
    # tests/integration lives in string literals fed to those inner runs, which
    # own their own collectors — only the outer, decorated tests reach this
    # report.
    session.run(
        'pytest',
        'tests',
        '-m',
        'pytest_given',
        '--given-json=examples/self-report/self-report-data.json',
        '--given-html=examples/self-report/self-report.html',
        '--given-md=examples/self-report/self-report.md',
        '--given-title=pytest-given Self-Report',
        '--given-source-link=github',
        f'--given-report-url={_PAGES_EXAMPLES_URL}/self-report.html',
        # The backend suite has no intentional failures, so an error-level
        # lint finding turns this session red — a real gate.
        '--given-lint',
        '--tb=no',
        '--no-header',
        '-q',
    )
    _run_citations(session, 'update', 'self-report')
    _rerender_kept_deltas(session)


def _rerender_kept_deltas(session: nox.Session) -> None:
    """Re-render each kept release delta's HTML beside its JSON. A JSON that a
    later shape change left unreadable exits 2 and keeps its last HTML: each
    renders to a scratch file, since a failed delta discards its outputs."""
    executable = shutil.which('pytest-given', path=session.bin)
    assert executable is not None
    with tempfile.TemporaryDirectory() as tmp:
        rendered = Path(tmp) / 'delta.html'
        for delta_json in sorted(_KEPT_DELTAS.glob('*.json')):
            # subprocess, since session.run does not report which success code it saw.
            completed = subprocess.run(
                [executable, 'delta', delta_json.as_posix(), '--html', rendered],
                check=False,
            )
            assert completed.returncode in (0, 2), completed.returncode
            if completed.returncode == 0:
                shutil.move(rendered, delta_json.with_suffix('.html'))
            else:
                session.log(
                    f'{delta_json.name} is unreadable: its HTML keeps its last render'
                )


@nox.session
def schemas(session: nox.Session) -> None:
    """Write the current versions' JSON Schemas under `docs/site/schemas/`.

    Never deletes an older version's file: the site keeps serving the schema
    every report of that version names. Refuses to change an existing file,
    which would make it describe JSON its version's reports lack, unless
    `-- --same-contract` says the new schema accepts the same JSON.
    """
    _sync(session, include_project=True)
    session.run('python', '-c', _WRITE_SCHEMAS, *session.posargs)


_WRITE_SCHEMAS = """
import json
import sys
from pathlib import Path

from pytest_given import model
from pytest_given.delta.document import DeltaDocument
from pytest_given.delta.schema import DELTA_SCHEMA_VERSION
from pytest_given.model.documents import ReportDocument, json_schema

for kind, version, schema in [
    ('report', model.REPORT_SCHEMA_VERSION, json_schema(ReportDocument)),
    ('delta', DELTA_SCHEMA_VERSION, json_schema(DeltaDocument)),
]:
    path = Path('docs/site/schemas') / model.schema_file_name(kind, version)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(schema, indent=2) + '\\n'
    if path.exists() and path.read_text(encoding='utf-8') == text:
        continue
    if path.exists() and '--same-contract' not in sys.argv[1:]:
        sys.exit(
            f'{path.as_posix()} would change: bump the {kind} schema version, or '
            'rerun with `-- --same-contract` if the schema accepts the same JSON.'
        )
    path.write_text(text, encoding='utf-8', newline='\\n')
    print(f'wrote {path.as_posix()}')
"""


@nox.session
def benchmark(session: nox.Session) -> None:
    """Generate the large-scenarios suite and produce its JSON+HTML report.

    Outputs land in `benchmarks/` and are gitignored. For size sweeps or
    cProfile runs, invoke `benchmarks/bench.py` directly (see its docstring).
    """
    _sync(session, include_project=True)
    session.run('python', 'benchmarks/gen_large_scenarios.py')
    session.run(
        'pytest',
        'benchmarks/test_large_scenarios.py',
        '--given-json=benchmarks/large-scenarios-data.json',
        '--given-html=benchmarks/large-scenarios.html',
        '--given-source-link=github',
        # A report URL turns on the copy buttons and their citation lines.
        '--given-report-url=https://example.invalid/large-scenarios.html',
        '--tb=no',
        '--no-header',
        '-q',
        success_codes=[0, 1],
    )
