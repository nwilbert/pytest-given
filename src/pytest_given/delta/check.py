"""Whether two reports can be compared at all."""

from ..model import (
    REPORT_SCHEMA_VERSION,
    JsonObject,
    PytestGivenError,
    ReportData,
    Tool,
    is_delta_dict,
    is_schema_version,
    schema_version,
)


def check_schema_versions(
    before: JsonObject, after: JsonObject, before_source: str, after_source: str
) -> None:
    """Refuses reports of another schema, whose defaulted fields would read as
    changes. Runs on the dicts, before reading one as a report can fail on a
    field its schema lacks; a delta passes, for `report_from_dict` to name."""
    if is_delta_dict(before) or is_delta_dict(after):
        return
    before_version, after_version = schema_version(before), schema_version(after)
    if all(
        is_schema_version(version, REPORT_SCHEMA_VERSION)
        for version in (before_version, after_version)
    ):
        return
    raise PytestGivenError(
        f'cannot compare {before_source} (report schema version '
        f'{_version(before_version)}) with {after_source} (report schema version '
        f'{_version(after_version)}): a delta needs both at version '
        f'{REPORT_SCHEMA_VERSION}. Regenerate the older report with a current '
        'release of the recorder that wrote it; for a pytest suite, the '
        'pytest-given-delta skill describes how'
    )


def version_warnings(
    before: ReportData, after: ReportData, before_source: str, after_source: str
) -> tuple[str, ...]:
    """Warns when the versions that narrate the suite differ."""
    warnings: list[str] = []
    old, new = before.metadata, after.metadata
    # On a pytest run the recorder is the builder: one warning for both.
    warned: set[tuple[Tool | None, Tool | None]] = set()
    for what, before_tool, after_tool in (
        (
            'another one can run the same test differently',
            old.tool('runtime'),
            new.tool('runtime'),
        ),
        (
            'another one can generate other case IDs for the same values',
            old.tool('runner'),
            new.tool('runner'),
        ),
        (
            'another one can narrate the same test differently',
            old.tool('recorder'),
            new.tool('recorder'),
        ),
        (
            'another one can build the same scenarios differently',
            old.builder,
            new.builder,
        ),
    ):
        if _differ(before_tool, after_tool) and (before_tool, after_tool) not in warned:
            warned.add((before_tool, after_tool))
            warnings.append(
                f'{before_source} comes from {_named(before_tool)} and '
                f'{after_source} from {_named(after_tool)}: {what}, which the '
                'delta reads as a change'
            )
    return tuple(warnings)


def _differ(before: Tool | None, after: Tool | None) -> bool:
    """By name, and by version only where both sides know it."""
    if before is None or after is None or None in (before.version, after.version):
        return _name(before) != _name(after)
    return before != after


def _name(tool: Tool | None) -> str | None:
    return None if tool is None else tool.name


def _named(tool: Tool | None) -> str:
    return 'none' if tool is None else str(tool)


def _version(version: object) -> str:
    return 'none' if version is None else str(version)
