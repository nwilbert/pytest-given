"""The public URL a report is served from."""

import re
from typing import Final, NewType
from urllib.parse import urlsplit

from .errors import PytestGivenError

# A URL `resolve_report_url` accepted — the only way to get one, so a function
# taking it never has to validate it again.
ReportUrl = NewType('ReportUrl', str)

# What the published schema states of a report URL, the characters shared with
# `_is_citable`. Still refused past them: other non-printable characters, and a
# host `urlsplit` cannot parse.
REPORT_URL_START: Final = r'^[hH][tT][tT][pP][sS]?://[^/?]'
REPORT_URL_FORBIDDEN: Final = r'[#\s<>()\\\x00-\x1f\x7f-\x9f]'


def resolve_report_url(value: str, setting: str) -> ReportUrl | None:
    """`value` as a report URL, or None when it is empty.

    A citation appends `#<fragment>` to it and writes it as a bare Markdown
    link destination, so only an absolute http(s) URL without a fragment of its
    own, and without a character that would end or escape within that
    destination, can be one.
    """
    if not value:
        return None
    if not _is_citable(value):
        raise PytestGivenError(
            f'{setting} must be an absolute http(s) URL without a #fragment, '
            f'whitespace, control characters, <, >, (, ) or \\, but got {value!r}.'
        )
    return ReportUrl(value)


def _is_citable(value: str) -> bool:
    try:
        parts = urlsplit(value)
    except ValueError:  # a malformed IPv6 host, say
        return False
    return (
        parts.scheme in ('http', 'https')
        and bool(parts.netloc)
        and re.search(REPORT_URL_FORBIDDEN, value) is None
        and value.isprintable()
    )
