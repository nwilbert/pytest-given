"""Shared lint vocabulary: the finding models and the rule catalog.

Rules emit `RawLintFinding`s; `config.apply_config` is the only thing that turns
one into a `LintFinding`, which is why severity narrows to what can actually be
printed. Rule ids are constants so a typo is an import-time NameError.
"""

from dataclasses import dataclass
from typing import Literal, NewType

from ..model import SourceLocation

type Severity = Literal['off', 'warn', 'error']
type FindingSeverity = Literal['warn', 'error']

RuleId = NewType('RuleId', str)

MISSING_PHASE = RuleId('missing-phase')
EMPTY_STEP = RuleId('empty-step')
THEN_WITHOUT_CHECK = RuleId('then-without-check')
CONDITIONAL_CHECK = RuleId('conditional-check')
CHECK_OUTSIDE_THEN = RuleId('check-outside-then')
ACTION_IN_THEN = RuleId('action-in-then')
UNUSED_INTERPOLATION = RuleId('unused-interpolation')
TAG_SHADOWS_TERM = RuleId('tag-shadows-term')
DEAD_TERM = RuleId('dead-term')
UNRESOLVED_DEFINITION_REF = RuleId('unresolved-definition-ref')
AVOIDED_WORD = RuleId('avoided-word')

# Pseudo-rule for ignore-list entries that suppressed nothing; always an
# error, never configurable or ignorable — so it is absent from DEFAULTS.
STALE_IGNORE = RuleId('stale-ignore')

SEVERITIES: tuple[Severity, ...] = ('off', 'warn', 'error')

DEFAULTS: dict[RuleId, Severity] = {
    MISSING_PHASE: 'warn',
    EMPTY_STEP: 'error',
    THEN_WITHOUT_CHECK: 'error',
    CONDITIONAL_CHECK: 'warn',
    CHECK_OUTSIDE_THEN: 'warn',
    ACTION_IN_THEN: 'warn',
    UNUSED_INTERPOLATION: 'warn',
    TAG_SHADOWS_TERM: 'warn',
    DEAD_TERM: 'off',
    UNRESOLVED_DEFINITION_REF: 'warn',
    AVOIDED_WORD: 'warn',
}


@dataclass(frozen=True, kw_only=True)
class RawLintFinding:
    """What a rule emits, before configured severities and ignores apply."""

    rule: RuleId
    subject: str
    location: SourceLocation | None
    message: str


@dataclass(frozen=True, kw_only=True)
class LintFinding(RawLintFinding):
    """A raw finding resolved against the configuration, ready to print.

    Extends `RawLintFinding` rather than restating its four fields: the `**vars()`
    splat that builds one then supplies exactly the base's fields by
    construction, so a field added to `RawLintFinding` cannot be silently dropped
    on the way through `_resolved`.
    """

    severity: FindingSeverity
