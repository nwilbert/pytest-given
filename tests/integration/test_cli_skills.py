import sys
from pathlib import Path

import pytest

from pytest_given import given, scenario, then, when
from pytest_given.cli import main

if sys.platform == 'win32':
    import _winapi

AUTHORING = 'pytest-given-authoring'


def _install(dest: Path) -> int:
    return main(['skills', 'install', '--dest', str(dest)])


def _link_dir(link: Path, target: Path) -> None:
    """A junction on Windows, which needs no privilege there; a symlink elsewhere."""
    link.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == 'win32':
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def _outside(tmp_path: Path) -> Path:
    """A directory out of the skills' reach, holding files of its own."""
    outside = tmp_path / 'outside'
    (outside / 'nested').mkdir(parents=True)
    (outside / 'scenarios.md').write_text('mine', encoding='utf-8')
    (outside / 'nested' / 'keep.md').write_text('mine too', encoding='utf-8')
    return outside


def _untouched(outside: Path) -> bool:
    return (
        sorted(p.relative_to(outside).as_posix() for p in outside.rglob('*'))
        == [
            'nested',
            'nested/keep.md',
            'scenarios.md',
        ]
        and (outside / 'scenarios.md').read_text(encoding='utf-8') == 'mine'
    )


def test_install_writes_bundled_skill(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    assert _install(dest) == 0
    skill_md = dest / AUTHORING / 'SKILL.md'
    assert skill_md.read_text(encoding='utf-8').startswith('---')
    assert (dest / AUTHORING / 'references' / 'scenarios.md').is_file()


def test_install_overwrites_local_edits(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    _install(dest)
    skill_md = dest / AUTHORING / 'SKILL.md'
    original = skill_md.read_bytes()
    skill_md.write_text('locally edited', encoding='utf-8')
    assert _install(dest) == 0
    assert skill_md.read_bytes() == original


def test_install_removes_stale_files_inside_owned_dirs(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    _install(dest)
    stale = dest / AUTHORING / 'references' / 'obsolete.md'
    stale.write_text('from an older version', encoding='utf-8')
    assert _install(dest) == 0
    assert not stale.exists()


@scenario(
    '`skills install` removes what no bundled file accounts for, the directories '
    'it empties included'
)
def test_install_prunes_directories_emptied_by_stale_file_removal(
    tmp_path: Path,
) -> None:
    """A stale file's directory must not linger once the file is gone: the
    mirror owns the bundled trees, and an empty directory is drift too. A
    nested chain prunes in one pass, deepest first."""
    with given('installed skills holding a stale file two directories deep'):
        dest = tmp_path / 'skills'
        _install(dest)
        deep = dest / AUTHORING / 'references' / 'old' / 'older'
        deep.mkdir(parents=True)
        (deep / 'obsolete.md').write_text('from an older version', encoding='utf-8')
    with when('skills install runs again'):
        exit_code = _install(dest)
    with then('it succeeds'):
        assert exit_code == 0
    with then('the stale file and both directories it emptied are gone'):
        assert not (dest / AUTHORING / 'references' / 'old').exists()
    with then('a bundled file beside them stays in place'):
        assert (dest / AUTHORING / 'references' / 'scenarios.md').is_file()


def test_install_prunes_a_manually_created_empty_directory(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    _install(dest)
    empty = dest / AUTHORING / 'empty-dir'
    empty.mkdir()
    assert _install(dest) == 0
    assert not empty.exists()


def test_install_prunes_a_stale_directory_holding_a_symlink(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    _install(dest)
    stale = dest / AUTHORING / 'old'
    stale.mkdir()
    try:
        (stale / 'link').symlink_to(tmp_path, target_is_directory=True)
    except OSError:  # Windows without the right to create symlinks
        pytest.skip('this OS user cannot create symlinks')
    assert _install(dest) == 0
    assert not stale.exists()
    assert tmp_path.is_dir()


@scenario(
    '`skills install` removes a link among the bundled skills, never deleting or '
    'writing through it'
)
def test_install_removes_a_link_where_a_skill_directory_goes(tmp_path: Path) -> None:
    """A cloned repository can hold such a link, pointing out of the project."""
    with given('a skill directory that is a link to a directory of other files'):
        outside = _outside(tmp_path)
        dest = tmp_path / 'skills'
        _link_dir(dest / AUTHORING, outside)
    with when('skills install runs'):
        exit_code = _install(dest)
    with then('it succeeds'):
        assert exit_code == 0
    with then('the files the link pointed at are all still there, unchanged'):
        assert _untouched(outside)
    with then('the skill directory is a real one, holding the bundled skill'):
        assert not (dest / AUTHORING).is_symlink()
        assert not (dest / AUTHORING).is_junction()
        assert (dest / AUTHORING / 'SKILL.md').is_file()


def test_install_writes_nothing_through_a_link_inside_a_skill(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    _install(dest)
    outside = _outside(tmp_path)
    references = dest / AUTHORING / 'references'
    for path in references.iterdir():
        path.unlink()
    references.rmdir()
    _link_dir(references, outside)
    assert _install(dest) == 0
    assert _untouched(outside)
    assert (references / 'scenarios.md').read_text(encoding='utf-8') != 'mine'


def test_install_removes_a_link_where_a_bundled_file_goes(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    outside = _outside(tmp_path)
    _link_dir(dest / AUTHORING / 'SKILL.md', outside)
    assert _install(dest) == 0
    assert _untouched(outside)
    assert (dest / AUTHORING / 'SKILL.md').read_text(encoding='utf-8').startswith('---')


def test_install_writes_nothing_through_a_link_to_a_file(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    outside = _outside(tmp_path)
    skill_md = dest / AUTHORING / 'SKILL.md'
    skill_md.parent.mkdir(parents=True)
    try:
        skill_md.symlink_to(outside / 'scenarios.md')
    except OSError:  # Windows without the right to create symlinks
        pytest.skip('this OS user cannot create symlinks')
    assert _install(dest) == 0
    assert _untouched(outside)
    assert skill_md.read_text(encoding='utf-8').startswith('---')


def test_install_keeps_directories_holding_bundled_files(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    _install(dest)
    assert (dest / AUTHORING / 'references').is_dir()
    assert _install(dest) == 0
    assert (dest / AUTHORING / 'references' / 'scenarios.md').is_file()


def test_install_leaves_sibling_skills_alone(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    own = dest / 'my-own-skill' / 'SKILL.md'
    own.parent.mkdir(parents=True)
    own.write_text('mine', encoding='utf-8')
    assert _install(dest) == 0
    assert own.read_text(encoding='utf-8') == 'mine'


def test_check_in_sync_returns_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = tmp_path / 'skills'
    _install(dest)
    assert main(['skills', 'install', '--dest', str(dest), '--check']) == 0
    assert 'in sync' in capsys.readouterr().out


def test_check_reports_drift(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = tmp_path / 'skills'
    _install(dest)
    (dest / AUTHORING / 'SKILL.md').write_text('edited', encoding='utf-8')
    (dest / AUTHORING / 'references' / 'scenarios.md').unlink()
    (dest / AUTHORING / 'extra.md').write_text('stale', encoding='utf-8')
    capsys.readouterr()
    assert main(['skills', 'install', '--dest', str(dest), '--check']) == 1
    out = capsys.readouterr().out
    assert 'differs' in out
    assert 'missing' in out
    assert 'stale' in out


def test_check_reports_an_empty_directory_as_drift(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A directory the mirror would prune is drift a `--check` must name, or
    an in-sync report lies about an install that would still write."""
    dest = tmp_path / 'skills'
    _install(dest)
    empty = dest / AUTHORING / 'empty-dir'
    empty.mkdir()
    capsys.readouterr()
    assert main(['skills', 'install', '--dest', str(dest), '--check']) == 1
    out = capsys.readouterr().out
    assert 'stale' in out
    assert 'empty-dir' in out
    assert '(directory)' in out


def test_check_reports_a_link_where_a_skill_directory_goes_as_stale(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mirror = tmp_path / 'mirror'
    _install(mirror)
    dest = tmp_path / 'skills'
    _install(dest)
    for path in sorted((dest / AUTHORING).rglob('*'), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    (dest / AUTHORING).rmdir()
    _link_dir(dest / AUTHORING, mirror / AUTHORING)
    capsys.readouterr()
    assert main(['skills', 'install', '--dest', str(dest), '--check']) == 1
    assert capsys.readouterr().out == f'stale: {dest / AUTHORING}\n'


def test_check_writes_nothing(tmp_path: Path) -> None:
    dest = tmp_path / 'skills'
    assert main(['skills', 'install', '--dest', str(dest), '--check']) == 1
    assert not dest.exists()


def test_skills_without_subcommand_reports_its_own_usage(capsys) -> None:
    """The usage names `install` — the root parser's help never did."""
    with pytest.raises(SystemExit) as excinfo:
        main(['skills'])
    assert excinfo.value.code == 2
    assert 'install' in capsys.readouterr().err


REPO_SKILLS = Path(__file__).resolve().parents[2] / '.claude' / 'skills'


def test_repo_dogfood_copy_is_in_sync() -> None:
    """`.claude/skills/` is regenerated via `uv run pytest-given skills install`."""
    assert main(['skills', 'install', '--dest', str(REPO_SKILLS), '--check']) == 0


def test_skills_install_reports_a_write_failure_as_a_cli_error(
    tmp_path, monkeypatch, capsys
) -> None:
    """An unwritable destination is a CLI error, not a traceback."""

    def refuse(self: Path, data: bytes) -> int:
        raise PermissionError('read-only file system')

    monkeypatch.setattr(Path, 'write_bytes', refuse)
    assert main(['skills', 'install', '--dest', str(tmp_path)]) == 2
    assert 'read-only file system' in capsys.readouterr().err
