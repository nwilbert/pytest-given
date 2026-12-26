"""The folder a run's images wait in until its report is written.

In the system's temp folder, so a killed run leaves nothing in the project.
Under pytest-xdist the main process makes the one folder and hands it to every
worker, whose captures then name images the main process can read.
"""

import shutil
import tempfile
from functools import partial
from pathlib import Path

import pytest

from ..capture import ImageStaging
from ..model import PytestGivenError

STAGING_DIR_KEY = 'pytest_given_staging_dir'


def make_staging_dir(config: pytest.Config, *, writes_files: bool) -> Path | None:
    """The run's staging folder, removed when the session ends; the main
    process's on a worker, and None on a run that writes no file."""
    worker_input = getattr(config, 'workerinput', None)
    if worker_input is not None:
        handed = worker_input.get(STAGING_DIR_KEY)
        return None if handed is None else Path(handed)
    if not writes_files:
        return None
    path = Path(tempfile.mkdtemp(prefix='pytest-given-'))
    config.add_cleanup(partial(shutil.rmtree, path, ignore_errors=True))
    return path


def finish_staging(staging: ImageStaging) -> None:
    """Stage what a teardown left, or refuse: no later call will come."""
    if not staging.flush():
        raise PytestGivenError(
            f'the attached images cannot reach the report: {staging.directory}, '
            'the folder they wait in, does not exist here. A pytest-xdist '
            'worker can attach images only on the same machine as the main '
            'process.'
        )
