"""The report schema: what is serialized into the JSON report.

Every field of these dataclasses is in the JSON, except `CapturedStep.source`,
which only a session capture carries.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Annotated, Final, Literal, NewType, Self

from annotated_types import Ge, MinLen

from ..markdown import unwrapped_text
from .report_url import REPORT_URL_FORBIDDEN, REPORT_URL_START, ReportUrl
from .text import name_key, name_keys

if TYPE_CHECKING:
    from pydantic import GetJsonSchemaHandler
    from pydantic.json_schema import JsonSchemaValue, core_schema

# Bumped with every change to the report JSON's shape; a test pins the shape.
type ReportSchemaVersion = Literal[1]
REPORT_SCHEMA_VERSION: Final[ReportSchemaVersion] = 1


def schema_file_name(kind: Literal['report', 'delta'], version: int) -> str:
    return f'{kind}-v{version}.schema.json'


# Where the documentation site serves each version's JSON Schema, as a written
# report's `$schema` names it.
SCHEMAS_URL: Final = 'https://nwilbert.github.io/pytest-given/latest/schemas/'
REPORT_SCHEMA_URL: Final = SCHEMAS_URL + schema_file_name(
    'report', REPORT_SCHEMA_VERSION
)


@dataclass(frozen=True)
class SchemaDoc:
    """What the published JSON Schema says of a field beyond its type, as
    `Annotated` metadata: Pydantic calls the hook, and this module never
    imports Pydantic."""

    description: str | None = None
    format: str | None = None
    pattern: str | None = None
    # Schema-only, for a field a session capture still leaves empty.
    min_length: int | None = None
    # A pattern no value may match anywhere. It says what a lookahead would,
    # which not every regex engine supports, and what a `$`-anchored pattern
    # cannot: Python's `$` also matches before a final newline.
    not_pattern: str | None = None

    def __get_pydantic_json_schema__(
        self, schema: core_schema.CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        generated = handler(schema)
        if self.description is not None:
            generated['description'] = self.description
        if self.format is not None:
            generated['format'] = self.format
        if self.pattern is not None:
            generated['pattern'] = self.pattern
        if self.min_length is not None:
            generated['minLength'] = self.min_length
        if self.not_pattern is not None:
            generated['not'] = {'pattern': self.not_pattern}
        return generated


# A parameter-table column's identity — what the DOM keys on and what a
# placeholder or attachment badge points at. Distinct from the column's display
# `name`, which the two conflate for a `param` column: both are the argname
# there, so nothing but the type keeps a header from being passed as an id.
ColumnId = NewType('ColumnId', str)


def param_id(name: str) -> ColumnId:
    """The column id a parametrize argname takes.

    Both packages that mint one derive it the same way and cannot import each
    other: `capture` points a placeholder at a column it has not seen yet,
    `grouping` creates that column later and has to land on the same id.
    """
    return ColumnId(name)


@dataclass(frozen=True, kw_only=True)
class NarrationLiteral:
    value: str


@dataclass(frozen=True, kw_only=True)
class NarrationValue:
    """An interpolation whose value was known when it was narrated."""

    rendered: str


@dataclass(frozen=True, kw_only=True)
class Phrases:
    """What a Boolean reads as, by its value."""

    true: str
    false: str

    @property
    def both(self) -> str:
        """Both phrases, as a grouped step shows them: ` / ` rather than the
        spec's `|`, which Markdown would write as `\\|`."""
        return f'{self.true} / {self.false}'


@dataclass(frozen=True, kw_only=True)
class NarrationPlaceholder:
    """A deferred placeholder — resolved at render time from a per-case mapping.

    `name` supplies the `{price}` token, unless `phrases` replace it, and the
    color-palette entry; `column_id` identifies the parameter-table column the
    DOM keys on. For a `param` column the two coincide; a `derived` column's
    id is generated (`derived:0`), so the field is always populated rather
    than falling back to `name`.
    """

    name: str
    column_id: Annotated[
        ColumnId, SchemaDoc('The parameter column whose cells fill it in.')
    ]
    literal: Annotated[
        bool,
        SchemaDoc(
            'The value shows exactly as it is: in monospace, with its whitespace kept.'
        ),
    ] = False
    phrases: Annotated[
        Phrases | None,
        SchemaDoc(
            'A Boolean worded by phrases: the token reads both, and a case shows '
            'the one its Boolean picks.'
        ),
    ] = None


# The runner's own ID of a test or case, e.g. "tests/test_billing.py::test_buy[1]",
# or one the recorder builds where the runner has none.
NodeId = NewType('NodeId', str)
# A parametrize case's ID as its runner shows it, unique within its table.
CaseId = NewType('CaseId', str)
# What pairs a scenario across two reports: see `scenario_identity`.
ScenarioIdentity = NewType('ScenarioIdentity', str)


_CASE_NODE_ID_DOC: Final = SchemaDoc(
    "The runner's own ID of the case, which names it by its case ID, or one the "
    'recorder builds from the scenario ID and the case ID.'
)


@dataclass(frozen=True, kw_only=True)
class CaseIdentity:
    """The one case a per-case scenario narrates."""

    id: Annotated[CaseId, SchemaDoc("The case's ID, as the runner shows it.")]
    node_id: Annotated[NodeId, _CASE_NODE_ID_DOC]


def scenario_identity[S: Step](scenario: Scenario[S]) -> ScenarioIdentity:
    """What names a scenario across reports, unique within one."""
    if scenario.case_identity is not None:
        return ScenarioIdentity(scenario.case_identity.node_id)
    return ScenarioIdentity(scenario.id)


def case_node_ids[S: Step](scenario: Scenario[S]) -> tuple[NodeId, ...]:
    """The node IDs of the cases a scenario narrates: a per-case scenario's
    one, a grouped scenario's each."""
    if scenario.case_identity is not None:
        return (scenario.case_identity.node_id,)
    if scenario.parameters is not None:
        return tuple(case.node_id for case in scenario.parameters.cases)
    return ()


# What a fragment value (`#scenario=<slug>`) cannot hold: `&` ends it, `=`
# splits it, `+` decodes to a space, `#` ends the fragment.
SLUG_FORBIDDEN: Final = r'[&=+#%\s]'


# What a flat display joins a suite's segments with, and so what no segment
# may hold: a `#suite=` link is the joined text.
SUITE_SEP: Final = ' \u203a '  # a single right-pointing angle quotation mark


def suite_text(suite: Sequence[str]) -> str:
    return SUITE_SEP.join(suite)


def suite_problem(suite: Sequence[str]) -> str | None:
    """Why `suite`'s segments cannot be browsed and linked to, or None when they
    can. Validation refuses an empty suite or segment before this runs."""
    if any(SUITE_SEP in segment for segment in suite):
        return f'has a segment holding {SUITE_SEP!r}'
    return None


def slug_problem(slug: str) -> str | None:
    """Why `slug` cannot address a scenario, or None when it can."""
    if not slug:
        return 'is empty'
    if re.search(SLUG_FORBIDDEN, slug) is not None:
        return 'holds &, =, +, #, % or whitespace'
    return None


TermId = NewType('TermId', str)
SentenceId = NewType('SentenceId', int)
# What an author may call a sentence, so a pin survives a sentence inserted
# before it. A lookup key only: never a report key or HTML id, so no slug rules.
SentenceName = NewType('SentenceName', str)
StoryId = NewType('StoryId', str)


@dataclass(frozen=True, kw_only=True)
class NarrationTermRef:
    """Reference to a glossary term — kind resolved via glossary[term_id].kind."""

    term_id: TermId
    display: str


type NarrationPart = (
    NarrationLiteral | NarrationValue | NarrationPlaceholder | NarrationTermRef
)


# The capture model's parts: what the report says, and the interpolation as
# the author wrote it, which grouping and the lint read and the report leaves
# out, as it leaves out `CapturedStep.source`.


@dataclass(frozen=True, kw_only=True)
class CapturedValue(NarrationValue):
    """`expression` is the interpolation's source text."""

    expression: str
    format_spec: str = ''
    conversion: str | None = None


@dataclass(frozen=True, kw_only=True)
class CapturedPlaceholder(NarrationPlaceholder):
    format_spec: str = ''
    conversion: str | None = None


@dataclass(frozen=True, kw_only=True)
class CapturedTermRef(NarrationTermRef):
    expression: str = ''


type CapturedPart = (
    NarrationLiteral | CapturedValue | CapturedPlaceholder | CapturedTermRef
)


@dataclass(frozen=True)
class Narration[P: NarrationPart = NarrationPart]:
    """The text of a step or scenario, plus optional structured parts.

    `text` is the rendered string for display. `parts` is empty for plain-string
    inputs; non-empty when the source was a t-string or a lambda returning one, in
    which case the parts reconstruct `text` and carry per-part highlighting metadata.
    """

    text: str
    parts: tuple[P, ...] = ()


type CapturedNarration = Narration[CapturedPart]


# What a glossary term is: who acts, what is acted on, or the action itself.
# None while a term's kind is still deferred to `infer_glossary_kinds`.
type TermKind = Literal['actor', 'object', 'activity']


@dataclass(frozen=True)
class SourceLocation:
    """A file/line pointer into the suite's source. The project root itself is
    never serialized, so no local path leaks."""

    relpath: Annotated[
        str, SchemaDoc("The file's POSIX path, relative to the project root.")
    ]
    line: Annotated[int, Ge(1)]


type DefinitionPart = NarrationLiteral | NarrationTermRef


def definition_part_text(part: DefinitionPart) -> str:
    """A part as its definition's `text` spells it: a ref in bold."""
    match part:
        case NarrationLiteral(value=value):
            return value
        case NarrationTermRef(display=display):
            return f'**{display}**'


@dataclass(frozen=True)
class Definition:
    """A glossary definition as authored, and its definition refs resolved:
    the bold spans naming a term are term ref parts, the rest literals.

    Not a `Narration`, whose `text` spells a ref as its bare `display`.
    """

    text: str
    parts: tuple[DefinitionPart, ...]

    def __post_init__(self) -> None:
        joined = ''.join(definition_part_text(part) for part in self.parts)
        assert joined == self.text, f'parts spell {joined!r}, not {self.text!r}'

    @classmethod
    def literal(cls, text: str) -> Definition:
        """`text` with no ref resolved, as every definition is declared."""
        return cls(text, (NarrationLiteral(value=text),))


@dataclass(frozen=True, kw_only=True)
class GlossaryTerm:
    id: Annotated[
        TermId,
        SchemaDoc(
            'Derived from the canonical name: lowercased, each run of characters '
            'other than ASCII letters and digits folded to one `-`, and trimmed of '
            '`-` at both ends, so `Markdown glossary` is `markdown-glossary`. '
            'Citations and `term_id` name the term by it, so every recorder derives '
            'it the same way.'
        ),
    ]
    kind: Annotated[
        TermKind | None, SchemaDoc('Null when no kind was declared or inferred.')
    ]
    canonical: str
    definition: Definition | None = None
    source: SourceLocation | None = None
    section: str | None = None
    avoid: tuple[str, ...] = ()

    @property
    def definition_text(self) -> str | None:
        return None if self.definition is None else self.definition.text


# A clause, like a definition, is words and term refs.
type ClausePart = NarrationLiteral | NarrationTermRef


@dataclass(frozen=True, kw_only=True)
class Clause:
    parts: tuple[ClausePart, ...]


@dataclass(frozen=True, kw_only=True)
class Sentence:
    id: SentenceId
    clauses: tuple[Clause, ...]
    name: SentenceName | None = None


@dataclass(frozen=True, kw_only=True)
class Story:
    id: StoryId
    title: str
    sentences: tuple[Sentence, ...]
    source: SourceLocation | None = None


@dataclass(frozen=True, kw_only=True)
class Pin:
    """A sentence bound explicitly, instead of left to narration matching."""

    story_id: StoryId
    sentence_id: SentenceId


@dataclass(eq=False)
class Glossary:
    """Mutable container of glossary terms with an id-keyed index.

    Storage only, which the report carries and the deserializer rebuilds; the
    registration API is a subclass in `pytest_given.capture.glossary`.

    `eq=False` keeps identity equality and, with it, hashability: the glossary
    registry keys on glossaries.
    """

    # `register` and the constructor are the only writers, and both keep the
    # indexes current; rebuild by constructing rather than by mutating in place.
    terms: list[GlossaryTerm] = field(default_factory=list)

    def __post_init__(self) -> None:
        # Plain attributes, not fields: the JSON and the schema leave them out.
        self._by_id: dict[TermId, GlossaryTerm] = {}
        self._by_name: dict[str, GlossaryTerm] = {}
        for term in self.terms:
            self._index(term)

    def get(self, key: TermId) -> GlossaryTerm | None:
        return self._by_id.get(key)

    def register(self, term: GlossaryTerm) -> None:
        assert self.get(term.id) is None, f'term id {term.id!r} already registered'
        self.terms.append(term)
        self._index(term)

    def resolve_ref(self, text: str) -> GlossaryTerm | None:
        """The term a definition's bold span names: its canonical name or
        S-form in any case, the canonical name winning a collision."""
        return self._by_name.get(name_key(text))

    def _index(self, term: GlossaryTerm) -> None:
        self._by_id[term.id] = term
        self._by_name[name_key(term.canonical)] = term
        for key in name_keys(term.canonical):
            self._by_name.setdefault(key, term)


_PINS_DOC: Final = SchemaDoc(
    'Null when nothing pins it. An empty array when pinning turned narration '
    'matching off.'
)

# Step phase
type Phase = Literal['given', 'when', 'then']

# Canonical Given/When/Then order, the order the lint reports missing phases in.
PHASES: tuple[Phase, ...] = ('given', 'when', 'then')

# A `str` here would let a typo ('pass') through every comparison site.
type Status = Annotated[
    Literal['passed', 'failed', 'error', 'skipped', 'xfailed'],
    SchemaDoc(
        'How a scenario or a parametrize case came out. `error` means the test '
        'could not reach a verdict on the behavior it checks, such as a fixture '
        'failing outside the test body. A runner maps its own outcomes onto '
        'these: a JUnit XML `<error>`, an NUnit `Error`, a Playwright '
        '`interrupted` and a failing `beforeAll` or `beforeEach` hook are '
        '`error`; a timeout is `failed`; a Jest `todo`, a Mocha `pending`, a '
        'Playwright `fixme`, a JUnit `@Disabled` and an aborted JUnit test are '
        '`skipped`; a Jest `test.failing`, a Vitest `test.fails`, a Playwright '
        '`test.fail()` or an RSpec `pending` that fails is `xfailed`. A retried '
        'test records its last attempt.'
    ),
]

STATUSES: tuple[Status, ...] = ('passed', 'failed', 'error', 'skipped', 'xfailed')

# The outcomes that report the test itself as broken.
FAILING_STATUSES: Final[frozenset[Status]] = frozenset({'failed', 'error'})

_ROLLUP_PRECEDENCE: tuple[Status, ...] = ('failed', 'error', 'xfailed', 'passed')


def rolled_up_status(statuses: Iterable[Status]) -> Status:
    """A group whose members are all skipped, or that has none, is skipped."""
    present = set(statuses)
    return next(
        (status for status in _ROLLUP_PRECEDENCE if status in present), 'skipped'
    )


# A cell as every reader prints it: the recorder's language wrote the value as a
# string, and only a Boolean stays a JSON value, for a phrase to word it.
type ParamValue = str | bool | None


type ContentType = Literal['text', 'json']

type ImageType = Literal[
    'image/png', 'image/jpeg', 'image/gif', 'image/webp', 'image/svg+xml'
]

# What no attachment path may match, so that it stays below its document's
# directory on every platform.
FILE_PATH_FORBIDDEN: Final = r'^/|^[A-Za-z]:|\\|(?:^|/)\.\.(?:/|$)'
SHA256_PATTERN: Final = '^[0-9a-f]{64}$'


# What an attachment's payload is called: the plain text an author passes as
# `attach(label, content)`. Display *and* identity — the badge shows it, and it
# is what pairs one case's attachment with another's, since position does not
# survive a case attaching the same labels in a different order. Hence rule 5:
# every case of a grouped scenario must attach the same set of them.
AttachmentLabel = NewType('AttachmentLabel', str)


@dataclass(frozen=True)
class Attachment:
    """A labeled blob bound to the step that was active when it was attached."""

    label: AttachmentLabel
    content: str
    content_type: ContentType = 'text'


@dataclass(frozen=True)
class FileAttachment:
    """An image bound to the step that was active when it was attached, its
    bytes in a file beside the document."""

    label: AttachmentLabel
    content_type: ImageType
    path: Annotated[
        str,
        SchemaDoc(
            "The file, relative to the document's directory, with `/` between "
            'segments and not percent-encoded.',
            min_length=1,
            not_pattern=FILE_PATH_FORBIDDEN,
        ),
    ]
    sha256: Annotated[
        str,
        SchemaDoc(
            "The file's SHA-256: what tells a changed image from an unchanged one.",
            pattern=SHA256_PATTERN,
        ),
    ]


@dataclass(frozen=True)
class AttachmentRef:
    """A badge pointing at the parameter-table column that holds the payload.

    Emitted in a grouped parametrized scenario when an attachment's content
    varies across cases. Carrying no `content` is the point: the grouped tree
    then *cannot* speak for the baseline case.
    """

    # The column's display name, not the attachment's own label: a label
    # attached twice gives two columns, and a badge repeating the bare label
    # would point the reader at the wrong one.
    label: str
    content_type: ContentType | ImageType
    column_id: Annotated[
        ColumnId,
        SchemaDoc(
            'The parameter column whose cells hold the content, which varies by case.'
        ),
    ]


type AttachmentPayload = Attachment | FileAttachment

# What may sit on a grouped step: a real payload, or a pointer to a column.
# Both unions name every type: validation would list an alias as a branch of its
# own in an error's path.
type StepAttachment = Attachment | FileAttachment | AttachmentRef


def location_suffix(location: SourceLocation | None) -> str:
    """The `` (filename:line)`` locator appended to a message about a scenario,
    or ``''`` when there is no source location."""
    if location is None:
        return ''
    return f' ({PurePosixPath(location.relpath).name}:{location.line})'


@dataclass(frozen=True)
class TracebackFrame:
    """One frame of the error's traceback.

    `path` is POSIX-normalized (backslashes converted) so renderer logic
    doesn't need per-OS branches. `code` may span multiple lines (caret
    rows, multi-line statements); newlines are preserved verbatim.
    """

    path: str
    line: int
    func: str
    code: str
    is_internal: Annotated[
        bool,
        SchemaDoc(
            "Marks frames of the runner, the recorder and the language's own "
            'libraries, which the UI hides by default.'
        ),
    ]


# Which text goes where, since a recorder could put the same text in either:
# the HTML shows `message` above the frames and `error_tail` below them, and the
# Markdown report the first line of `message`.
_ERROR_TAIL_DOC: Final = SchemaDoc(
    "What the language or runner prints below the frames: the exception's type "
    'and message, then any detail such as an assertion diff.'
)


@dataclass(frozen=True)
class ErrorCause:
    """An exception an error was raised from or while handling."""

    frames: list[TracebackFrame]
    error_tail: Annotated[str | None, _ERROR_TAIL_DOC]
    connector: Annotated[
        str,
        SchemaDoc(
            'The sentence that joins this exception to the next one of the '
            "chain, as the recorder's language words it."
        ),
    ]


@dataclass(frozen=True)
class ErrorInfo:
    message: Annotated[
        str,
        SchemaDoc(
            "The error's own message, without its type: the headline a reader "
            'sees first, and empty where the error has none.'
        ),
    ]
    frames: list[TracebackFrame] = field(default_factory=list)
    error_tail: Annotated[str | None, _ERROR_TAIL_DOC] = None
    # Root cause first, the order pytest prints them in above `frames`.
    causes: list[ErrorCause] = field(default_factory=list)
    further: Annotated[
        list[ErrorInfo],
        SchemaDoc(
            'The errors the same test recorded after this one, in order, each '
            'with an empty `further`: a soft assertion in another runner, or an '
            'exception that carries several failures. pytest records none.'
        ),
    ] = field(default_factory=list)


@dataclass
class Step:
    phase: Phase
    narration: Narration
    children: list[Self] = field(default_factory=list)
    attachments: list[StepAttachment] = field(default_factory=list)
    pins: Annotated[tuple[Pin, ...] | None, _PINS_DOC] = None
    fixture_name: str | None = None


@dataclass
class CapturedStep(Step):
    narration: CapturedNarration
    # Anchor of the step's body for the narration lint; captured only when
    # lint is enabled, so the report, which has no field for it, stays
    # byte-identical either way.
    source: SourceLocation | None = None


# Which kind of variance a parameter-table column records.
type ColumnKind = Literal['param', 'derived', 'attachment']


@dataclass(frozen=True, kw_only=True)
class ParameterColumn:
    """One parameter-table column. `name` is the display header."""

    id: Annotated[
        ColumnId,
        SchemaDoc(
            'What a placeholder or an attachment badge points at, unique within '
            "its table. A param column's ID is its parameter's name; the "
            '`derived:` and `attachment:` prefixes are reserved for the '
            'generated columns, numbered per kind (`derived:0`).'
        ),
    ]
    name: str
    kind: ColumnKind


# One table cell. A `param` cell holds the parametrize value as printed, a
# `derived` cell the already-rendered string or the Boolean behind a phrase, an
# `attachment` cell the payload object. `None` in any column is "no value here".
type CellValue = ParamValue | Attachment | FileAttachment


@dataclass(frozen=True)
class ParameterCase:
    """One parametrize case: its cells, positionally aligned with the table's
    columns."""

    id: Annotated[
        CaseId,
        SchemaDoc("The case's ID, as the runner shows it, unique within its table."),
    ]
    node_id: Annotated[NodeId, _CASE_NODE_ID_DOC]
    values: Annotated[
        list[CellValue],
        SchemaDoc(
            "One cell per column, in the order of the table's columns. What a "
            "cell holds depends on its column's kind. Null is no value."
        ),
    ]
    status: Status = 'passed'
    error: ErrorInfo | None = None
    custom_id: Annotated[
        bool,
        SchemaDoc(
            "Whether the case's ID was written by hand, not generated by the "
            "runner from the case's values."
        ),
    ] = False
    reason: Annotated[
        str | None,
        SchemaDoc(
            'Why the case was skipped or expected to fail, as its status says. '
            'Null for any other status.'
        ),
    ] = None


@dataclass(frozen=True)
class ParameterTable:
    columns: list[ParameterColumn]
    cases: list[ParameterCase] = field(default_factory=list)

    def cells(self, case: ParameterCase) -> list[tuple[ParameterColumn, CellValue]]:
        """A case's cells paired with the columns they sit under.

        `ParameterCase.values` is positionally aligned with `columns`, and
        `strict=True` asserts it, so a short `values` raises rather than
        silently truncating the row.
        """
        return list(zip(self.columns, case.values, strict=True))

    @property
    def has_status_column(self) -> bool:
        """Whether the cases differ in status, or give a reason the scenario's
        status cannot show for them all: a column of one glyph repeats the
        scenario's status on every row."""
        return len({case.status for case in self.cases}) > 1 or (
            shared_case_reason(self) is None
            and any(case.reason is not None for case in self.cases)
        )

    @property
    def has_custom_ids(self) -> bool:
        """Whether any case's id is custom, which is what earns the
        table its leading case ID column."""
        return any(case.custom_id for case in self.cases)


def shared_case_reason(table: ParameterTable) -> str | None:
    """The reason every case of the table's rolled-up status gives, or None
    when they differ: a grouped scenario cannot speak one case's reason for
    another."""
    status = rolled_up_status(case.status for case in table.cases)
    reasons = {case.reason for case in table.cases if case.status == status}
    return reasons.pop() if len(reasons) == 1 else None


@dataclass
class Scenario[S: Step = Step]:
    id: Annotated[
        NodeId,
        SchemaDoc(
            "The test's identity, without any case. A grouped scenario's cases all "
            'share it.'
        ),
    ]
    narration: Annotated[
        Narration,
        SchemaDoc("The title as authored, without a per-case scenario's case ID."),
    ]
    suite: Annotated[
        # The schema states what `suite_problem` refuses; the reader still checks.
        list[Annotated[str, MinLen(1), SchemaDoc(not_pattern=SUITE_SEP)]],
        MinLen(1),
        SchemaDoc(
            'Where the scenario sits in its test suite, outermost first, as '
            'the recorder chose the levels: pytest writes the dotted module '
            "name's parts, a JavaScript recorder its directory, file and "
            '`describe` blocks. No segment is empty or holds " \u203a ", which a '
            'flat display and a `#suite=` link join them with.'
        ),
    ]
    case_identity: Annotated[
        CaseIdentity | None,
        SchemaDoc('Only on a per-case scenario: the one case it narrates.'),
    ] = None
    # Empty only between capture and session finish, which assigns it.
    slug: Annotated[
        str,
        SchemaDoc(
            'What `#scenario=<slug>` addresses the scenario by, unique within the '
            'report.',
            min_length=1,
            not_pattern=SLUG_FORBIDDEN,
        ),
    ] = ''
    tags: list[str] = field(default_factory=list)
    status: Status = 'passed'
    duration_ms: Annotated[int, Ge(0)] = 0
    steps: list[S] = field(default_factory=list)
    parameters: ParameterTable | None = None
    error: Annotated[
        ErrorInfo | None,
        SchemaDoc(
            'Null on a grouped parametrized scenario, whose cases each hold their own.'
        ),
    ] = None
    reason: Annotated[
        str | None,
        SchemaDoc(
            'Why it was skipped or expected to fail, as its status says. Null for '
            'any other status, and on a grouped parametrized scenario, whose cases '
            'each hold their own.'
        ),
    ] = None
    source: SourceLocation | None = None
    story_ids: tuple[StoryId, ...] = ()
    pins: Annotated[tuple[Pin, ...] | None, _PINS_DOC] = None

    @property
    def is_per_case(self) -> bool:
        return self.case_identity is not None

    @property
    def skip_reason(self) -> str | None:
        return self._shown_reason if self.status == 'skipped' else None

    @property
    def xfail_reason(self) -> str | None:
        return self._shown_reason if self.status == 'xfailed' else None

    @property
    def _shown_reason(self) -> str | None:
        """The reason beside the status: a grouped scenario's cases', which it
        holds none of its own."""
        if self.parameters is None:
            return self.reason
        return shared_case_reason(self.parameters)


@dataclass
class CapturedScenario(Scenario[CapturedStep]):
    """What capture, grouping, the lint and the plugin hold: a scenario whose
    narration keeps its raw interpolations and whose steps keep their
    sources, before the report leaves them out."""

    narration: CapturedNarration
    steps: list[CapturedStep] = field(default_factory=list)


# What a tool did for a report or delta: a language its tests are written in,
# the platform they ran on where the language does not name it, the runner that
# ran them, the library that recorded their narration, and the pytest-given
# that built the document when that is not the recorder.
type ToolRole = Literal['language', 'runtime', 'runner', 'recorder', 'builder']


@dataclass(frozen=True, kw_only=True)
class Tool:
    role: ToolRole
    name: str
    version: Annotated[
        str | None,
        SchemaDoc("Null where the recorder cannot know the tool's version."),
    ]

    def __str__(self) -> str:
        return self.name if self.version is None else f'{self.name} {self.version}'


@dataclass(frozen=True)
class Metadata:
    project: Annotated[
        str,
        SchemaDoc(
            "The project's name, which the pytest recorder takes from the rootdir."
        ),
    ]
    timestamp: Annotated[str, SchemaDoc(format='date-time')]
    tools: Annotated[
        tuple[Tool, ...],
        SchemaDoc(
            'A language for each language the tests are written in, in the '
            'order the recorder first met them; the runtime at most once; the '
            'runner and the recorder once each; and the builder at most once. '
            'pytest-given is the recorder on a pytest run. A recorder that '
            'builds the report itself names no builder: that role is for a '
            'separate tool that built the report from what the recorder wrote, '
            'last.'
        ),
    ]
    commit_sha: Annotated[
        str | None,
        SchemaDoc(
            'The commit the run tested, which fills `{sha}` in a source-link '
            'template. Null where it is unknown.'
        ),
    ] = None
    title: Annotated[
        str | None,
        SchemaDoc(
            "The report's display name. Null shows `project` instead, which stays "
            'the name `{project}` fills in a source-link template.'
        ),
    ] = None
    report_url: Annotated[
        Annotated[
            ReportUrl,
            SchemaDoc(
                format='uri',
                pattern=REPORT_URL_START,
                not_pattern=REPORT_URL_FORBIDDEN,
            ),
        ]
        | None,
        SchemaDoc(
            'The public URL the HTML report is served from: where the citations it '
            'copies link, and what `pytest-given citations` reads report links '
            'against. Null leaves the copied links alone.'
        ),
    ] = None
    kind: Literal['report'] = 'report'
    schema_version: ReportSchemaVersion = REPORT_SCHEMA_VERSION

    @property
    def display_name(self) -> str:
        return self.title or self.project

    def tool(self, role: ToolRole) -> Tool | None:
        return next((tool for tool in self.tools if tool.role == role), None)

    @property
    def builder(self) -> Tool | None:
        """The pytest-given that built the report: on a pytest run, the recorder."""
        return self.tool('builder') or self.tool('recorder')


@dataclass(frozen=True)
class ReportData[S: Step = Step]:
    metadata: Metadata
    scenarios: list[Scenario[S]] = field(default_factory=list)
    glossary: Glossary | None = None
    stories: list[Story] = field(default_factory=list)


def avoided_word(entry: str) -> str:
    """The text of an avoid entry the lint matches: before its trailing
    parenthesized note, markup unwrapped. Empty for a note alone."""
    text = entry.strip()
    if text.endswith(')'):
        depth = 0
        for index in range(len(text) - 1, -1, -1):
            depth += {')': 1, '(': -1}.get(text[index], 0)
            if depth == 0:
                text = text[:index]
                break
    return unwrapped_text(text).strip()
