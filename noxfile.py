import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import webbrowser
import zipfile
from collections.abc import Generator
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
    'docs/diagram',
    'tools',
]
mypy_paths = ['src', 'noxfile.py', 'docs/diagram', 'tools']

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


def _sync(session: nox.Session, *groups: str, include_project: bool = False) -> None:
    if include_project:
        group_args = [arg for group in groups for arg in ('--group', group)]
        _uv_sync(session, '--no-default-groups', *group_args)
    else:
        group_args = [arg for group in groups for arg in ('--only-group', group)]
        _uv_sync(session, *group_args, '--no-install-project')


def _uv_sync(session: nox.Session, *args: str) -> None:
    # Only the uv backend points `uv sync` at the session venv: under any other,
    # it would sync, and strip down, the repo's `.venv`.
    if session.venv_backend != 'uv':
        session.error(f'needs the uv venv backend, not {session.venv_backend!r}')
    session.run('uv', 'sync', '--locked', *args)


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
    3.14, 2.14 for 3.15. `latest` installs the newest releases past the
    `exclude-newer` cooldown rather than trusting the lock, which only moves on
    `uv lock --upgrade`. pytest 9.0 predates the `max_warnings` option, so there
    an unknown-option warning replaces the warnings gate.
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
    session.run('uv', 'pip', 'install', *installs)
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
    _uv_sync(session, '--all-groups')
    session.run('pip-audit', '--local')


# Run from a throwaway directory against an installed pytest-given, by
# `check_build` (the wheel in `dist/`) and `check_release` (whatever an index
# serves).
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


@nox.session(venv_backend='none')
def build(session: nox.Session) -> None:
    """Build the wheel + sdist and check the wheel carries its package data.

    Installs nothing and builds with the backend uv carries, so the release job
    that uploads `dist/` runs no dependency code but nox's; `check_build` does.
    """
    dist = Path('dist')
    if dist.exists():
        shutil.rmtree(dist)
    session.run('uv', 'build')

    wheel = _built_wheel(session)
    names = _wheel_members(wheel)
    missing = [
        required
        for required in _REQUIRED_WHEEL_PATHS
        if _wheel_is_missing(required, names)
    ]
    if missing:
        session.error(f'{wheel.name} is missing {", ".join(missing)}')
    session.log(f'{wheel.name} passed packaging checks')


@nox.session
def check_build(session: nox.Session) -> None:
    """Install the wheel `build` left in `dist/` the way a consumer would, and run
    a real scenario through it.

    Resolves the wheel's dependencies fresh from PyPI, unlocked, so the release
    workflow runs it in `verify`, on a throwaway build, never beside the upload.
    """
    _sync(session, 'build')
    wheel = _built_wheel(session)
    _smoke_test_install(session, '--with', str(wheel), described_as=wheel.name)
    _check_library_skills_discovery(session, wheel, _wheel_members(wheel))
    session.log(f'{wheel.name} passed a live smoke run')


def _built_wheel(session: nox.Session) -> Path:
    wheels = sorted(Path('dist').glob('*.whl'))
    if len(wheels) != 1:
        session.error(
            f'expected exactly one wheel in dist/, got {wheels}: run `nox -s build`'
        )
    return wheels[0].resolve()


def _wheel_members(wheel: Path) -> list[str]:
    with zipfile.ZipFile(wheel) as archive:
        return archive.namelist()


def _smoke_test_install(
    session: nox.Session,
    *install_args: str,
    described_as: str,
    pyproject: str | None = None,
) -> None:
    """Run the smoke scenario against a pytest-given installed by `install_args`,
    or as a dependency of the throwaway project `pyproject` declares.

    Runs from a throwaway directory: `--isolated`, with `--no-project` or a
    project of its own, keeps uv from resolving this repo, and being outside the
    project keeps pytest from finding the rootdir conftest — together they
    guarantee the import under test is the installed distribution rather than
    `src/`.
    """
    project_args = ['--no-project'] if pyproject is None else []
    with _throwaway_workdir(session, pyproject) as workdir:
        (workdir / 'test_smoke.py').write_text(_SMOKE_TEST, encoding='utf-8')
        session.run(
            'uv',
            'run',
            '--isolated',
            *project_args,
            *install_args,
            'pytest',
            'test_smoke.py',
            '--given-report=smoke.md',
            '--given-report=smoke.html',
            '-q',
        )
        narration = (workdir / 'smoke.md').read_text(encoding='utf-8')
        if 'narration is captured' not in narration:
            session.error(f'{described_as} produced a report without narration')
        if (workdir / 'smoke.html').stat().st_size < 10_000:
            session.error(f'{described_as} produced a suspiciously small report')


# uv finds no project config in a throwaway directory, so `[tool.uv]`'s
# cooldown travels there, as a uv.toml or in a pyproject.toml's own `[tool.uv]`.
_PYPROJECT = tomllib.loads(Path('pyproject.toml').read_text(encoding='utf-8'))
_UV_CONFIG = _PYPROJECT['tool']['uv']
_COOLDOWN_PACKAGES = ', '.join(
    f'{json.dumps(package)} = {json.dumps(cutoff)}'
    for package, cutoff in _UV_CONFIG.get('exclude-newer-package', {}).items()
)
_COOLDOWN_TOML = f"""\
exclude-newer = {json.dumps(_UV_CONFIG['exclude-newer'])}
exclude-newer-package = {{ {_COOLDOWN_PACKAGES} }}
"""


@contextmanager
def _throwaway_workdir(
    session: nox.Session, pyproject: str | None = None
) -> Generator[Path]:
    """Run the block from a fresh temporary directory, then restore the cwd.

    A `pyproject` holds the cooldown itself: uv ignores the `[tool.uv]` settings
    that a uv.toml beside it sets too."""
    project_root = Path.cwd()
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        if pyproject is None:
            (workdir / 'uv.toml').write_text(_COOLDOWN_TOML, encoding='utf-8')
        else:
            (workdir / 'pyproject.toml').write_text(pyproject, encoding='utf-8')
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
        session.run('uv', 'venv', '--quiet', '.venv')
        session.run('uv', 'pip', 'install', '--quiet', '--python', '.venv', str(wheel))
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


def _rehearsal_pyproject(requirement: str) -> str:
    """A project taking pytest-given, and nothing else, from TestPyPI.

    Anyone can register a dependency's name there, so the index is `explicit`:
    uv asks it only for the packages `sources` names. An `--index` flag cannot
    say that, and would offer TestPyPI's version of every dependency."""
    return f"""\
[project]
name = "consumer"
version = "0.0.0"
requires-python = {json.dumps(_PYPROJECT['project']['requires-python'])}
dependencies = [{json.dumps(requirement)}]

[tool.uv]
{_COOLDOWN_TOML}
[[tool.uv.index]]
name = "testpypi"
url = "https://test.pypi.org/simple/"
explicit = true

[tool.uv.sources]
pytest-given = {{ index = "testpypi" }}
"""


@nox.session
def check_release(session: nox.Session) -> None:
    """Install pytest-given from an index and smoke-test what it serves.

    `uv run nox -s check_release` checks PyPI; `-- testpypi <run number>` checks
    the rehearsal that Release run published to TestPyPI.
    Verifies a release after the fact, so it is not in the default session list.
    """
    # Pinned, or an index that doesn't serve the new version yet would pass on
    # the previous one.
    requirement = f'pytest-given=={_PYPROJECT["project"]["version"]}'
    match session.posargs:
        case [] | ['pypi']:
            target = 'pypi'
        case ['testpypi', run_number] if run_number.isdecimal():
            target = 'testpypi'
            requirement += f'.dev{run_number}'
        case _:
            session.error('usage: nox -s check_release [-- testpypi <run number>]')

    # uv caches index responses, so a rehearsal published moments ago can be
    # invisible without forcing a re-read.
    install_args = ['--refresh-package', 'pytest-given']
    # A release checked right after publishing is younger than the cooldown.
    install_args += ['--exclude-newer-package', 'pytest-given=false']
    pyproject = None
    if target == 'testpypi':
        pyproject = _rehearsal_pyproject(requirement)
    else:
        install_args += ['--with', requirement]

    _smoke_test_install(
        session,
        *install_args,
        described_as=f'{requirement} from {target}',
        pyproject=pyproject,
    )
    session.log(f'{requirement} from {target} passed a live smoke run')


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
    report = f'examples/{slug}/{slug}.json'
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
            f'--given-report=examples/{slug}/{slug}.json',
            f'--given-report=examples/{slug}/{slug}.html',
            f'--given-report=examples/{slug}/{slug}.md',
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
        'rendering (coffeeshop: test_failing, plus test_setup_error for the error '
        'status; hotel-booking: gift-card decline case). '
        'coffeeshop uses --given-all-frames to demonstrate the internal-frames '
        'toggle; hotel-booking uses the default filter. '
        'table-glossary has no intentional failures.'
    )


_DELTA_EXAMPLE = Path('examples/delta')
_DELTA_EXAMPLE_JSON = _DELTA_EXAMPLE / 'delta.json'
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
                    f'--given-report={report.as_posix()}',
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
    session.run('python', 'docs/diagram/build_diagram.py', 'full-size')
    for slug in _EXAMPLE_REPORTS:
        session.run(
            'pytest-given',
            'report',
            f'examples/{slug}/{slug}.json',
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


_ANIMATION_SOURCE = _DOCS_SITE / 'assets' / 'pytest-given-animation.svg'


@nox.session(venv_backend='none')
def diagram(session: nox.Session) -> None:
    """Derive the README's light and dark diagrams from the site's inline SVG.
    Rerun after editing the source SVG or the tokens in docs/diagram/, and
    commit the result."""
    session.run(sys.executable, 'docs/diagram/build_diagram.py', 'readme')


@nox.session
def animation(session: nox.Session) -> None:
    """Generate the Home page's animation. Rerun after editing docs/animation/,
    and commit the SVG."""
    _sync(session, 'animation')
    session.run('python', 'docs/animation/build_animation.py', str(_ANIMATION_SOURCE))


@nox.session
def docs_deploy(session: nox.Session) -> None:
    """Build the site strictly, then commit it to the local gh-pages branch with
    mike. Nothing is pushed: the Deploy docs workflow pushes from a job that
    runs none of the documentation's dependencies.

    `-- <version> [alias]`: `dev` for main, `<major.minor>` for a release,
    `latest` as the alias that the site root should follow.
    """
    if not 1 <= len(session.posargs) <= 2:
        session.error('usage: nox -s docs_deploy -- <version> [alias]')
    version, *aliases = session.posargs
    # mike runs its own (non-strict) build; this one is the gate.
    _build_docs(session, version)
    session.run('mike', 'deploy', '--update-aliases', version, *aliases)
    # The site root follows `latest` once a release exists; before that, `dev`.
    if 'latest' in aliases:
        session.run('mike', 'set-default', 'latest')
    elif version == 'dev':
        listing = session.run('mike', 'list', silent=True)
        assert isinstance(listing, str)
        if not re.search(r'\blatest\b', listing):
            session.run('mike', 'set-default', 'dev')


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
        '--given-report=examples/self-report/self-report.json',
        '--given-report=examples/self-report/self-report.html',
        '--given-report=examples/self-report/self-report.md',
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
                [
                    executable,
                    'delta',
                    delta_json.as_posix(),
                    '--html',
                    rendered,
                    # The docs build copies the HTML file alone.
                    '--embed-attachments',
                ],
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
    every report of that version names. Refuses to change an existing file
    unless `-- --same-contract` says the change keeps its contract.
    """
    _sync(session, include_project=True)
    session.run('python', 'tools/write_schemas.py', *session.posargs)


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
        '--given-report=benchmarks/large-scenarios.json',
        '--given-report=benchmarks/large-scenarios.html',
        '--given-source-link=github',
        # A report URL turns on the copy buttons and their citation lines.
        '--given-report-url=https://example.invalid/large-scenarios.html',
        '--tb=no',
        '--no-header',
        '-q',
        success_codes=[0, 1],
    )
