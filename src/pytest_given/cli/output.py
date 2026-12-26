"""Output more than one subcommand prints, so that each reads the same."""

import sys
from collections.abc import Iterable


def print_warnings(warnings: Iterable[str]) -> None:
    for warning in warnings:
        print(f'Warning: {warning}', file=sys.stderr)
