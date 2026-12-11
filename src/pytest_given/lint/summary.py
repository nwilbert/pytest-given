"""The terminal presentation of a run's lint findings: the title, the aligned
rows, the error tally. It keeps the order `config.apply_config` gave them."""

from ..model import location_suffix, plural
from .catalog import LintFinding


def error_count(findings: list[LintFinding]) -> int:
    return sum(1 for finding in findings if finding.severity == 'error')


def summary_title(findings: list[LintFinding]) -> str:
    """The separator headline: how much was found, and how much of it fails."""
    if not findings:
        return 'pytest-given: narration lint (no findings)'
    errors = error_count(findings)
    return (
        f'pytest-given: narration lint '
        f'({plural(len(findings), "finding")}, {plural(errors, "error")})'
    )


def summary_rows(findings: list[LintFinding]) -> list[str]:
    """One aligned row per finding. Rule and subject are padded to the widest
    in *this* run, so a short run carries no blanks for a rule id it never hit."""
    if not findings:
        return []
    rule_width = max(len(finding.rule) for finding in findings)
    subject_width = max(len(finding.subject) for finding in findings)
    return [
        f'{finding.severity.upper():<5} {finding.rule:<{rule_width}}  '
        f'{finding.subject:<{subject_width}}  {finding.message}'
        f'{location_suffix(finding.location)}'
        for finding in findings
    ]
