"""Narration lint: rules that catch steps whose narration lies about their body
(docs/specs/2026-07-05-narration-lint-design.md).

Pure inspection of the built report model plus the AST of the step bodies the
run itself identified, with no pytest imports.
"""

from .catalog import LintFinding
from .config import LintConfig, parse_lint_config
from .runner import run_lint
from .summary import error_count, summary_rows, summary_title

__all__ = [
    'LintConfig',
    'LintFinding',
    'error_count',
    'parse_lint_config',
    'run_lint',
    'summary_rows',
    'summary_title',
]
