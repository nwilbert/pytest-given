from pathlib import Path

import pytest


def symlink_or_skip(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:  # Windows without the right to create symlinks
        pytest.skip('this OS user cannot create symlinks')
