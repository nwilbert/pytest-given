"""pytest-given plugin entry point — the hook surface pluggy registers.

`pytest11` points at this package, and pluggy collects hooks by scanning a
module's attributes for `pytest_*` names, so re-exporting them here is what
registers them.
"""

from .collection import (
    pytest_collection_finish,
    pytest_collection_modifyitems,
    pytest_itemcollected,
)
from .fixtures import pytest_fixture_setup
from .options import pytest_addoption, pytest_configure
from .runtest import (
    pytest_runtest_call,
    pytest_runtest_makereport,
    pytest_runtest_setup,
    pytest_runtest_teardown,
)
from .session import (
    pytest_load_initial_conftests,
    pytest_sessionfinish,
    pytest_sessionstart,
    pytest_terminal_summary,
)
from .workers import (
    pytest_configure_node,
    pytest_testnodedown,
    pytest_testnodeready,
)

__all__ = [
    'pytest_addoption',
    'pytest_collection_finish',
    'pytest_collection_modifyitems',
    'pytest_configure',
    'pytest_configure_node',
    'pytest_fixture_setup',
    'pytest_itemcollected',
    'pytest_load_initial_conftests',
    'pytest_runtest_call',
    'pytest_runtest_makereport',
    'pytest_runtest_setup',
    'pytest_runtest_teardown',
    'pytest_sessionfinish',
    'pytest_sessionstart',
    'pytest_terminal_summary',
    'pytest_testnodedown',
    'pytest_testnodeready',
]
