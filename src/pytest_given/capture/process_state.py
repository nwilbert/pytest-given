"""The process-global state `capture` keeps, and the one way to swap it.

Four globals back a recording run: the rootdir, the story registry, the
glossary registry, and the ContextVar naming the collector currently recording.
A nested in-process run (pytester, `pytest.main`) has to displace every one on
the way in and put every one back on the way out. Missing one is a silent bug
the *outer* session pays for: a stranded rootdir makes every later step record
`source=None`, which takes the lint's whole AST surface down with it.
"""

from dataclasses import dataclass
from pathlib import Path

from ..model import Glossary, SourceLocation, StoryId
from .collector import Collector, get_active_collector, set_active_collector
from .glossary import registered_glossaries, restore_glossary_registry
from .source import current_rootdir, restore_rootdir, set_rootdir
from .story import Story, restore_story_registry, snapshot_story_registry


@dataclass(frozen=True)
class CaptureState:
    """Everything `capture` holds process-wide, as one value."""

    rootdir: Path | None
    stories: dict[StoryId, Story]
    glossaries: dict[Glossary, SourceLocation | None]
    collector: Collector | None


def capture_snapshot() -> CaptureState:
    return CaptureState(
        rootdir=current_rootdir(),
        stories=snapshot_story_registry(),
        glossaries=registered_glossaries(),
        collector=get_active_collector(),
    )


def restore_capture_state(state: CaptureState) -> None:
    """Reinstate a `capture_snapshot`."""
    restore_rootdir(state.rootdir)
    restore_story_registry(state.stories)
    restore_glossary_registry(state.glossaries)
    set_active_collector(state.collector)


def begin_capture_session(rootdir: Path, *, clear_registry: bool = True) -> None:
    """Point capture at a session's rootdir with no collector active, and on
    cleared story and glossary registries unless `clear_registry` is false.

    Take a `capture_snapshot` first when the caller may be nested inside
    another run, and `restore_capture_state` when this one is done. The
    collector is cleared too, or a nested run's conftest import would record
    into the outer session's open scenario.
    """
    set_rootdir(rootdir)
    if clear_registry:
        restore_story_registry({})
        restore_glossary_registry({})
    set_active_collector(None)
