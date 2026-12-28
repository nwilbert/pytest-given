"""The parametrize carriers the plugin hands grouping. None of it is in the
JSON report."""

import contextlib
import copy
from dataclasses import fields, is_dataclass
from typing import NamedTuple

from ..model import NodeId, Scenario, Step

# A parametrize argument as pytest handed it over — an arbitrary object. Kept
# raw on ParamSpec so grouping can re-apply an interpolation's conversion and
# format spec to the value the t-string actually saw (see the rebound-parameter
# rule in the per-case-columns design).
type RawParamValue = object


class ParamSpec(NamedTuple):
    """The raw parameter values of a single parametrized test run, by name.

    `group` carries `@scenario(group_parametrized=...)`: False declines the
    merge and emits this case as its own scenario. `custom_id` is whether
    the case's id is custom, written by hand. `setup_passed` is False for a case
    whose setup failed or skipped, which may lack steps its test describes.
    """

    params: dict[str, RawParamValue]
    group: bool = True
    custom_id: bool = False
    setup_passed: bool = True


# Maps node IDs to their parameter specification.
type ParamInfo = dict[NodeId, ParamSpec]


class ParamSnapshots:
    """Snapshots a session's parametrize values, taking the last one of a name
    again while its value is the same object and unchanged: a session-scoped
    fixture hands one object to every test, and it may be a large dataset."""

    def __init__(self) -> None:
        self._last: dict[str, tuple[RawParamValue, RawParamValue]] = {}

    def take(self, name: str, value: RawParamValue) -> RawParamValue:
        if name in self._last:
            taken_of, snapshot = self._last[name]
            if taken_of is value and _unchanged(value, snapshot):
                return snapshot
        snapshot = snapshot_param_value(value)
        self._last[name] = (value, snapshot)
        return snapshot


def _unchanged(value: RawParamValue, snapshot: RawParamValue) -> bool:
    """Equal as well as rendering alike: a format spec may show what neither
    `str` nor `repr` does, and `==` may ignore what they show."""
    with contextlib.suppress(Exception):
        return bool(value == snapshot) and _renderings(value) == _renderings(snapshot)
    return False


def snapshot_param_value(value: RawParamValue) -> RawParamValue:
    """A copy of a parametrize value that can stand for it, or the value itself.
    It is read again at session finish, so a body that mutates one in place, or
    plain data it holds, would otherwise put the post-test state in the
    parameter table and make rule 3 compare the narration against a value it
    never rendered.

    A copy that fails or renders differently is no use: an object inheriting
    the default `__repr__`, or a `MagicMock`, renders its own address, so the
    copy would put a value in the cell that no case narrated.
    """
    for copied in (_copied_plain_data, _shallow_copied):
        with contextlib.suppress(Exception):
            candidate = copied(value)
            if candidate is not value and _renderings(candidate) == _renderings(value):
                return candidate
    return value


def _copied_plain_data(value: RawParamValue) -> RawParamValue:
    """`value` with the plain data it is made of copied at every depth, and any
    other object in it shared: that may be a live one, such as a connection."""
    if type(value) is dict:
        return {key: _copied_plain_data(member) for key, member in value.items()}
    if type(value) is list or type(value) is tuple:
        return type(value)(_copied_plain_data(member) for member in value)
    if type(value) is set:
        return set(value)
    if is_dataclass(value) and not isinstance(value, type):
        copied = _shallow_copied(value)
        if copied is value:
            return value
        for field in fields(value):
            # Past the `__setattr__` of a frozen one.
            member = _copied_plain_data(getattr(value, field.name))
            object.__setattr__(copied, field.name, member)
        return copied
    return value


def _shallow_copied(value: RawParamValue) -> RawParamValue:
    """`value` itself if its type has a `__del__`. That may release a resource
    a copy shares, so discarding the copy would release it under the test."""
    return value if hasattr(type(value), '__del__') else copy.copy(value)


def _renderings(value: RawParamValue) -> tuple[str, str]:
    """Both, since an interpolation may ask for either: `!r` takes `repr` and a
    bare `{x}` takes `str`, and a type can define one by value and inherit the
    other from `object`."""
    return str(value), repr(value)


def case_key[S: Step](case: Scenario[S]) -> NodeId:
    """The node ID of a captured case, which `ParamInfo` and every per-case
    map grouping builds key on."""
    assert case.case_identity is not None, case.id
    return case.case_identity.node_id
