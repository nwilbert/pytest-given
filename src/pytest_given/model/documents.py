"""The JSON documents pytest-given reads and writes, as Pydantic models over the
schema's dataclasses: validation reads them, dumping writes them, and the
schema generator describes them.

A document's root restates the fields of the dataclass it rebuilds; its
config reaches the nested dataclasses, which a dataclass root's would not.
Its field validators check what is not shape, on read alone.
"""

# No `__lazy_modules__`: the `BaseModel` subclasses below import Pydantic as
# this module loads.

import dataclasses
import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Annotated, ClassVar, Final

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError
from pydantic.json_schema import (
    GenerateJsonSchema,
    JsonSchemaMode,
    JsonSchemaValue,
    core_schema,
)

from .errors import PytestGivenError
from .images import iter_images
from .report_url import resolve_report_url
from .schema import (
    FILE_PATH_FORBIDDEN,
    REPORT_SCHEMA_URL,
    REPORT_SCHEMA_VERSION,
    SHA256_PATTERN,
    FileAttachment,
    Glossary,
    Metadata,
    ParameterTable,
    Scenario,
    Story,
    scenario_identity,
    slug_problem,
    suite_problem,
)

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

    # Type-only: `serde` imports this module.
    from .serde import JsonObject, JsonValue

_LISTED_ERRORS: Final = 10


class Document(BaseModel):
    # `defer_build`: a module that loads builds no validator it never uses.
    model_config = ConfigDict(extra='forbid', defer_build=True)
    # A versioned document of another version is refused before validation,
    # whose errors would only list the fields the versions disagree on.
    current_version: ClassVar[int | None] = None
    stale_remedy: ClassVar[str] = ''


def with_resolved_report_url[M: Metadata](metadata: M, setting: str) -> M:
    """A `ValueError` for an uncitable URL, which validation lists as a problem."""
    try:
        report_url = resolve_report_url(metadata.report_url or '', setting)
    except PytestGivenError as error:
        raise ValueError(str(error)) from error
    return dataclasses.replace(metadata, report_url=report_url)


def _with_citable_report_url(metadata: Metadata) -> Metadata:
    return with_resolved_report_url(metadata, 'report_url')


def scenario_problems(scenario: Scenario) -> list[str]:
    """What reading refuses in one scenario: a slug no fragment can hold, a
    suite no `#suite=` link can name, a table whose case or column IDs repeat
    or whose `param` column takes a generated column's prefix, or an image
    outside the document's directory or without a real hash."""
    problems: list[str] = []
    suite = suite_problem(scenario.suite)
    if suite is not None:
        problems.append(f'{scenario.id}: suite {scenario.suite!r} {suite}')
    problem = slug_problem(scenario.slug)
    if problem is not None:
        problems.append(f'{scenario.id}: slug {scenario.slug!r} {problem}')
    if scenario.parameters is not None:
        problems += _table_problems(scenario.id, scenario.parameters)
    for image in iter_images(scenario):
        problems += _image_problems(scenario.id, image)
    return problems


def _image_problems(scenario_id: str, image: FileAttachment) -> list[str]:
    problems: list[str] = []
    if not image.path or re.search(FILE_PATH_FORBIDDEN, image.path) is not None:
        problems.append(
            f'{scenario_id}: attachment path {image.path!r} must be relative to '
            'the document, with forward slashes and no ".."'
        )
    # `fullmatch`, since `$` also matches before a final newline.
    if re.fullmatch(SHA256_PATTERN, image.sha256) is None:
        problems.append(
            f'{scenario_id}: attachment sha256 {image.sha256!r} is not 64 '
            'lowercase hex digits'
        )
    return problems


def _table_problems(scenario_id: str, table: ParameterTable) -> list[str]:
    problems = [
        f'{scenario_id}: case ID {case_id!r} repeats in the parameter table'
        for case_id in _repeated(case.id for case in table.cases)
    ]
    problems += [
        f'{scenario_id}: column ID {column_id!r} repeats in the parameter table'
        for column_id in _repeated(column.id for column in table.columns)
    ]
    problems += [
        f'{scenario_id}: param column ID {column.id!r} takes a prefix reserved '
        'for generated columns'
        for column in table.columns
        if column.kind == 'param' and column.id.startswith(_GENERATED_PREFIXES)
    ]
    return problems


_GENERATED_PREFIXES = ('derived:', 'attachment:')


def checked_scenarios(scenarios: list[Scenario]) -> list[Scenario]:
    """Every scenario readable, and no two sharing a slug or an identity,
    which every reader keys on."""
    problems = [
        problem for scenario in scenarios for problem in scenario_problems(scenario)
    ]
    problems += [
        f'slug {slug!r} is shared by more than one scenario'
        for slug in _repeated(scenario.slug for scenario in scenarios)
    ]
    problems += [
        f'scenario identity {identity!r} is shared by more than one scenario'
        for identity in _repeated(scenario_identity(scenario) for scenario in scenarios)
    ]
    if problems:
        raise ValueError('; '.join(problems))
    return scenarios


def _repeated[T](values: Iterable[T]) -> list[T]:
    return [value for value, count in Counter(values).items() if count > 1]


class ReportDocument(Document):
    current_version: ClassVar[int | None] = REPORT_SCHEMA_VERSION
    stale_remedy: ClassVar[str] = (
        'Regenerate it by running the suite under this pytest-given.'
    )
    schema_url: str = Field(default=REPORT_SCHEMA_URL, alias='$schema')
    metadata: Annotated[Metadata, AfterValidator(_with_citable_report_url)]
    scenarios: Annotated[list[Scenario], AfterValidator(checked_scenarios)]
    glossary: Glossary | None = None
    stories: list[Story] = []


def dump_document(document_type: type[Document], root: DataclassInstance) -> JsonObject:
    """The root's fields as the document type declares them, and `$schema`: a
    step written through a `Scenario` has no source, whatever its class.
    `model_construct` validates nothing."""
    document = document_type.model_construct(
        **{field.name: getattr(root, field.name) for field in dataclasses.fields(root)}
    )
    return document.model_dump(mode='json', by_alias=True)


def load_document[Root: DataclassInstance](
    document_type: type[Document],
    root_type: type[Root],
    data: Mapping[str, object],
    kind: str,
    source: str | None,
) -> Root:
    """The root rebuilt from the validated document, whose fields are the
    root's in name and type."""
    if document_type.current_version is not None:
        _refuse_another_schema_version(
            data,
            kind,
            document_type.current_version,
            document_type.stale_remedy,
            source,
        )
    try:
        # Strict, so no value of the wrong JSON type is coerced, and on JSON
        # text: on a dict, strict validation would demand dataclass instances.
        document = document_type.model_validate_json(json.dumps(data), strict=True)
    except ValidationError as error:
        raise PytestGivenError(_problems(error, kind, source)) from error
    return root_type(
        **{
            field.name: getattr(document, field.name)
            for field in dataclasses.fields(root_type)
        }
    )


def is_schema_version(version: JsonValue, current: int) -> bool:
    # `True == 1`, and validation would read `true` or `1.0` as version 1.
    return type(version) is int and version == current


def _refuse_another_schema_version(
    data: Mapping[str, object],
    kind: str,
    current: int,
    remedy: str,
    source: str | None,
) -> None:
    """A `metadata` that is no object is left to validation to name."""
    metadata = data.get('metadata')
    if not isinstance(metadata, dict):
        return
    version = metadata.get('schema_version')
    if is_schema_version(version, current):
        return
    named = 'no schema version' if version is None else f'schema version {version!r}'
    raise PytestGivenError(
        f'{source or "input"} is a {kind} of {named}; this pytest-given reads '
        f'version {current}. {remedy}'
    )


def json_schema(document_type: type[Document]) -> JsonObject:
    generated = document_type.model_json_schema(
        mode='serialization', schema_generator=_SchemaGenerator
    )
    return {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        '$id': document_type.model_fields['schema_url'].default,
        **generated,
    }


class _SchemaGenerator(GenerateJsonSchema):
    """The JSON as the writer emits it: every field present, so none with a
    default, each definition named by its class, and only the descriptions a
    `SchemaDoc` gives. Neither a class's docstring, which speaks to the code's
    reader, nor a title Pydantic derives from a name."""

    def field_title_should_be_set(self, schema: object) -> bool:
        return False

    def field_is_required(
        self,
        field: core_schema.ModelField
        | core_schema.DataclassField
        | core_schema.TypedDictField,
        total: bool,
    ) -> bool:
        # `json_schema_serialization_defaults_required` reaches only some
        # nested dataclasses, so the generator decides it itself.
        return self.mode == 'serialization' or super().field_is_required(field, total)

    def default_schema(self, schema: core_schema.WithDefaultSchema) -> JsonSchemaValue:
        return self.generate_inner(schema['schema'])

    def generate(
        self, schema: core_schema.CoreSchema, mode: JsonSchemaMode = 'validation'
    ) -> JsonSchemaValue:
        generated = _named_by_title(super().generate(schema, mode))
        for class_schema in [generated, *generated.get('$defs', {}).values()]:
            class_schema.pop('title', None)
            if 'properties' in class_schema:
                class_schema.pop('description', None)
        _wrap_refs_with_siblings(generated)
        return generated


def _wrap_refs_with_siblings(node: object) -> None:
    """Every `$ref` with a description beside it moved into a one-element
    `allOf`: most type generators would read the pair as a new type."""
    if isinstance(node, list):
        for item in node:
            _wrap_refs_with_siblings(item)
    if not isinstance(node, dict):
        return
    for value in node.values():
        _wrap_refs_with_siblings(value)
    if '$ref' in node and len(node) > 1:
        siblings = {key: value for key, value in node.items() if key != '$ref'}
        wrapped = {'allOf': [{'$ref': node['$ref']}], **siblings}
        node.clear()
        node.update(wrapped)


def _named_by_title(generated: JsonSchemaValue) -> JsonSchemaValue:
    """Each definition under its class's name where Pydantic named it after
    its type arguments too (`IdentityPair_NewType_`), unless two would share
    one."""
    definitions = generated.get('$defs', {})
    titles = [definition.get('title') for definition in definitions.values()]
    renamed = {
        name: title
        for name, definition in definitions.items()
        if (title := definition.get('title')) not in (None, name)
        and titles.count(title) == 1
        and title not in definitions
    }
    if not renamed:
        return generated
    text = json.dumps(generated)
    for name, title in renamed.items():
        text = text.replace(f'"#/$defs/{name}"', f'"#/$defs/{title}"')
    rewritten: JsonSchemaValue = json.loads(text)
    rewritten['$defs'] = {
        renamed.get(name, name): definition
        for name, definition in rewritten['$defs'].items()
    }
    return rewritten


def _problems(error: ValidationError, kind: str, source: str | None) -> str:
    problems: list[str] = []
    for problem in error.errors(include_url=False):
        path = '.'.join(str(part) for part in problem['loc']) or '<root>'
        # A check's own `ValueError` reads without Pydantic's "Value error, ".
        is_check = problem['type'] == 'value_error'
        reason = problem['ctx']['error'] if is_check else problem['msg']
        problems.append(f'  {path}: {reason}')
    lines = [
        f'{source or "input"} is not a valid pytest-given {kind}:',
        *problems[:_LISTED_ERRORS],
    ]
    if len(problems) > _LISTED_ERRORS:
        lines.append(f'  and {len(problems) - _LISTED_ERRORS} more')
    return '\n'.join(lines)
