"""Collection-time validation of what `@scenario` declared, and the
`pytest_given` mark that makes it selectable with `-m`.

Only the checks that need the item's `callspec`: `@scenario` and
`@pytest.mark.parametrize` can appear in either order, and decoration-time
inspection only sees markers from earlier (bottom-up) decorators. Anything
decidable from `@scenario`'s own arguments is rejected in `capture.scenario`
instead, where the traceback points at the decorator.
"""

import pytest

from ..capture import registered_glossaries
from ..model import (
    CapturedPlaceholder,
    NodeId,
    PytestGivenError,
)
from .state import scenario_marker, session_state

_PYTEST_GIVEN_MARK = 'pytest_given'


def register_pytest_given_mark(config: pytest.Config) -> None:
    config.addinivalue_line(
        'markers',
        f'{_PYTEST_GIVEN_MARK}: applied by pytest-given to every @scenario '
        f"test, so '-m {_PYTEST_GIVEN_MARK}' runs the scenarios alone.",
    )


def pytest_itemcollected(item: pytest.Item) -> None:
    """Translate `@scenario` into the marker, and note the item's place for
    the report order. Here rather than in `capture`, which stays free of
    pytest; and before `pytest_collection_modifyitems`, where `-m` deselects
    and a reordering plugin rearranges."""
    order = session_state(item.config).collection_order
    order.setdefault(NodeId(item.nodeid), len(order))
    if scenario_marker(item) is not None:
        item.add_marker(_PYTEST_GIVEN_MARK)


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Validate the columns a scenario title names at collection: a mistyped
    one would otherwise surface opaquely at session-finish
    grouping, and `group_parametrized=False` on an unparametrized test never,
    since such a scenario does not reach grouping.

    `trylast`, so `items` is what the run will actually execute: entry-point
    plugins register after core and hook impls run LIFO, so without it this
    would also refuse items `-k` is about to deselect.

    A `pytest.UsageError`, because any other exception from a collection hook
    renders as an INTERNALERROR stack dump.
    """
    try:
        for item in items:
            _validate_scenario_marker(item)
    except PytestGivenError as error:
        raise pytest.UsageError(str(error)) from error


def pytest_collection_finish(session: pytest.Session) -> None:
    session_state(session.config).glossaries = registered_glossaries()


def _validate_scenario_marker(item: pytest.Item) -> None:
    """The collection-time checks for one item, or nothing when it carries no
    `@scenario`."""
    marker = scenario_marker(item)
    if marker is None:
        return
    callspec = getattr(item, 'callspec', None)
    if not marker.group_parametrized and callspec is None:
        raise PytestGivenError(
            f'@scenario(group_parametrized=False) on {item.nodeid!r} has '
            f'nothing to opt out of; the test is not parametrized. Drop '
            f'the argument, or add @pytest.mark.parametrize.'
        )
    placeholders = [
        part.name
        for part in marker.title.parts
        if isinstance(part, CapturedPlaceholder)
    ]
    if not placeholders:
        return
    if callspec is None:
        raise PytestGivenError(
            f'the title of {item.nodeid!r} takes {placeholders[0]!r} from '
            f'@pytest.mark.parametrize, but the test is not parametrized. '
            f'Use a plain string or a t-string of glossary handles, or add '
            f'@pytest.mark.parametrize.'
        )
    param_names = list(callspec.params.keys())
    for placeholder in placeholders:
        if placeholder not in param_names:
            raise PytestGivenError(
                f"'{{case.{placeholder}}}' in the title of {item.nodeid!r} does not "
                f'match any parametrize column (have: {sorted(param_names)}).'
            )
