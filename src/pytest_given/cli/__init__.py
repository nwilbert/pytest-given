"""The ``pytest-given`` console script.

Owns the argparse root; every subcommand registers its own parser and binds its
handler with ``set_defaults``.
"""

import argparse
import sys
from collections.abc import Callable

from ..model import PytestGivenError
from ..report import write_console_as_utf8
from .citations import add_citations_parser
from .coverage import add_coverage_parser
from .delta import add_delta_parser
from .report import add_report_parser
from .skills import add_skills_parser

__all__ = ['main']


def main(argv: list[str] | None = None) -> int:
    write_console_as_utf8()
    parser = argparse.ArgumentParser(
        prog='pytest-given',
        description='pytest-given command-line tools.',
    )
    subparsers = parser.add_subparsers(required=True)
    add_report_parser(subparsers)
    add_citations_parser(subparsers)
    add_coverage_parser(subparsers)
    add_delta_parser(subparsers)
    add_skills_parser(subparsers)
    args = parser.parse_args(argv)
    handler: Callable[[argparse.Namespace], int] = args.handler
    try:
        return handler(args)
    except (PytestGivenError, OSError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 2
