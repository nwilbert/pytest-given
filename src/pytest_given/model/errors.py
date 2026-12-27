"""The exception and warning types every package raises."""


class PytestGivenWarning(UserWarning):
    """Anything pytest-given wants to say without refusing to continue.

    Its own type rather than `pytest.PytestWarning`, so `capture/` needs no
    pytest import; a suite can filter it by name, and as a `UserWarning` it
    still lands in pytest's warnings summary.
    """


class PytestGivenError(RuntimeError):
    """Anything pytest-given refuses to do, raised from any layer.

    One type on purpose: every one of these is an authoring mistake carrying
    its own fix in the message, and session finish catches the lot in order to
    discard a run's sinks rather than let a traceback escape `console_main`.
    """


class PytestGivenLookupError(PytestGivenError, LookupError):
    """A subscript naming nothing: a story's sentence or a glossary's term.

    A `LookupError` too, because generic `obj[name]` probes catch only that
    family: Jinja's attribute fallback, reaching a live run's capture story or
    glossary, would otherwise crash the render instead of reading a miss.
    """
