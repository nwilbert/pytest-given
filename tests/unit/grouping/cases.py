"""Captured cases as the pytest recorder hands them to grouping."""

from typing import Any

from pytest_given.model import CapturedScenario, CaseId, CaseIdentity, NodeId
from tests.unit.delta.builders import split_node_id


def captured(*, id: NodeId, **fields: Any) -> CapturedScenario:  # noqa: A002
    """A scenario captured under the pytest node ID `id`: a case of a
    parametrized test where the node ID has a parametrize tail."""
    base, case = split_node_id(id)
    case_identity = (
        None if case is None else CaseIdentity(id=CaseId(case), node_id=NodeId(id))
    )
    return CapturedScenario(id=NodeId(base), case_identity=case_identity, **fields)
