"""Recording a run. What the package root re-exports is the authoring surface;
the rest is public only because `plugin/` may import solely from a subpackage
root."""

from .collector import (
    Collector,
    FixtureRecording,
    get_active_collector,
    set_active_collector,
)
from .file_glossary import ParagraphGlossary, TableGlossary
from .glossary import Glossary, GlossarySection, registered_glossaries
from .glossary_resolution import session_glossary
from .images import ImageStaging
from .process_state import (
    begin_capture_session,
    capture_snapshot,
    restore_capture_state,
)
from .scenario import (
    ScenarioDecorator,
    annotated_given_descriptors,
    scenario,
    scenario_marker,
)
from .source import item_source
from .steps import (
    StepDescriptor,
    attach,
    given,
    signature_of,
    step_descriptor,
    then,
    when,
    when_then,
)
from .story import (
    clause,
    registered_stories,
    sentence,
    story,
)
from .template import (
    case,
    resolved_placeholder_part,
    try_term_ref,
)
from .traceback import is_internal_path, parse_short_repr

__all__ = [
    'Collector',
    'FixtureRecording',
    'Glossary',
    'GlossarySection',
    'ImageStaging',
    'ParagraphGlossary',
    'ScenarioDecorator',
    'StepDescriptor',
    'TableGlossary',
    'annotated_given_descriptors',
    'attach',
    'begin_capture_session',
    'capture_snapshot',
    'case',
    'clause',
    'get_active_collector',
    'given',
    'is_internal_path',
    'item_source',
    'parse_short_repr',
    'registered_glossaries',
    'registered_stories',
    'resolved_placeholder_part',
    'restore_capture_state',
    'scenario',
    'scenario_marker',
    'sentence',
    'session_glossary',
    'set_active_collector',
    'signature_of',
    'step_descriptor',
    'story',
    'then',
    'try_term_ref',
    'when',
    'when_then',
]
