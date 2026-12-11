"""`tests/conftest.py` restores the session rootdir after each test, since
rootdir-dependent tests overwrite that module global."""

from pytest_given.capture.source import current_rootdir, restore_rootdir


def test_a_test_may_clear_the_session_rootdir() -> None:
    restore_rootdir(None)
    assert current_rootdir() is None


def test_the_next_test_still_sees_the_session_rootdir() -> None:
    assert current_rootdir() is not None
