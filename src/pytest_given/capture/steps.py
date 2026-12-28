"""The step front doors: `given` / `when` / `then` / `when_then` / `attach`.
They share `collector.recording_collector`, which decides whether a call
records, no-ops with a warning, or refuses."""

import contextlib
import copy
import functools
import inspect
import json
import types
from annotationlib import Format
from collections.abc import Callable, Generator, Mapping
from string import templatelib
from typing import (
    Self,
    cast,
)

from ..model import (
    CapturedNarration,
    ImageType,
    Phase,
    Pin,
    PytestGivenError,
    SourceLocation,
)
from .collector import get_active_collector, recording_collector
from .images import IMAGE_SOURCES, read_image
from .source import capture_caller_source, code_source
from .story import Pins, pins_of
from .template import (
    DeferredText,
    StepText,
    deferred_text,
    narration_from,
    reject_baked_values,
)


def given(text: StepText, *, pins: Pins | None = None) -> StepDescriptor:
    """Create a Given step (context manager or decorator)."""
    return _awaiting_opening(StepDescriptor('given', text, pins=pins_of(pins)))


def when(text: StepText, *, pins: Pins | None = None) -> StepDescriptor:
    """Create a When step (context manager or decorator)."""
    return _awaiting_opening(StepDescriptor('when', text, pins=pins_of(pins)))


def then(text: StepText, *, pins: Pins | None = None) -> StepDescriptor:
    """Create a Then step (context manager or decorator)."""
    return _awaiting_opening(StepDescriptor('then', text, pins=pins_of(pins)))


def when_then(
    when_text: StepText,
    then_text: StepText,
) -> WhenThen:
    """Pair a When action with its Then outcome as two sibling steps."""
    pair = WhenThen(when_text, then_text)
    # Entering the pair opens its `when`, so that half stands for both.
    _awaiting_opening(pair._when)
    return pair


def _awaiting_opening(step: StepDescriptor) -> StepDescriptor:
    """`step`, noted as unopened when a scenario is recording: a call without
    its `with` would otherwise leave no trace."""
    collector = get_active_collector()
    if collector is not None and collector.recording:
        collector.note_created_step(step)
    return step


def attach(
    label: str, content: object, *, content_type: ImageType | None = None
) -> None:
    """Attach data to the current step.

    *label* is plain text — an f-string is the way to vary it. A ``str`` is
    stored verbatim. ``bytes``, an ``io.BytesIO`` and a ``pathlib.Path`` are an
    image: PNG, JPEG, GIF or WebP, told by its signature, or a ``.svg`` path.
    Any other type is serialized as indented JSON.

    ``content_type='image/svg+xml'`` says that a ``str``, ``bytes`` or a path of
    another name is an SVG.
    """
    if not isinstance(label, str):
        raise PytestGivenError(
            'attachment labels are plain text; f-strings are fine — '
            'attach(f"{kind} log", …). In a parametrized scenario keep the '
            'label the same in every case and let the content vary.'
        )
    collector = recording_collector('attach', label)
    if collector is None:
        return
    if content_type is not None or isinstance(content, IMAGE_SOURCES):
        collector.attach_image(label, read_image(label, content, content_type))
    elif isinstance(content, str):
        collector.attach(label, content, content_type='text')
    else:
        try:
            payload = json.dumps(content, indent=2, default=str)
        except (TypeError, ValueError) as error:
            raise PytestGivenError(
                f'cannot serialize the attachment {label!r} as JSON: {error}. '
                'Give attach() JSON-ready values — strings, numbers, lists, '
                'dicts with string keys — or pass the text to show instead: '
                'attach(label, str(content)).'
            ) from error
        collector.attach(label, payload, content_type='json')


def step_descriptor(func: object) -> StepDescriptor | None:
    """The descriptor a step decorator hung on `func`, or None for anything
    else."""
    descriptor = getattr(func, '_step_descriptor', None)
    return descriptor if isinstance(descriptor, StepDescriptor) else None


class StepDescriptor:
    """Dual context-manager / decorator for Given/When/Then steps.

    As a context manager:
        with given("a coffee machine"):
            ...

    As a decorator:
        @given("a coffee machine")
        def coffee_machine():
            ...
    """

    def __init__(
        self,
        phase: Phase,
        text: StepText | CapturedNarration,
        *,
        pins: tuple[Pin, ...] | None = None,
    ) -> None:
        self.phase = phase
        # Whether the label was written as a t-string (`t"…"`). The t-string
        # itself is not kept, since it holds the live values it interpolates.
        self.is_tstring = isinstance(text, templatelib.Template)
        self.deferred = deferred_text(text)
        self._narration = None if self.deferred is not None else narration_from(text)
        self.pins = pins

    @property
    def narration(self) -> CapturedNarration:
        assert self._narration is not None, 'a lambda has no narration until bound'
        return self._narration

    @property
    def label(self) -> str:
        """The step as a message names it."""
        text = 'a lambda' if self._narration is None else self._narration.text
        return f'{self.phase}: {text}'

    def in_module(self, module: dict[str, object]) -> StepDescriptor:
        """This descriptor with a lambda read over the names of `module`."""
        if self.deferred is None:
            return self
        descriptor = copy.copy(self)
        descriptor.deferred = self.deferred.in_module(module)
        return descriptor

    def bound(self, values: Mapping[str, object]) -> StepDescriptor:
        """This descriptor with a lambda's text read over `values`."""
        if self.deferred is None:
            return self
        narration = self.deferred.bound(values)
        return StepDescriptor(self.phase, narration, pins=self.pins)

    def __enter__(self) -> Self:
        return self._open()

    def _open(self, pinned_source: SourceLocation | None = None) -> Self:
        """Open this step, optionally against an anchor its caller already has:
        `when_then` enters its `then` half from `__exit__`, where the user's
        line has moved on, so it passes the pair's `with` line.

        Every test-body entry lands here, so the refusal of a lambda sits here
        rather than in `__enter__`.
        """
        self._settle()
        if self.deferred is not None:
            raise PytestGivenError(
                f'{self.phase}(lambda ...) is not supported in a test body, '
                f'where the values are already in scope: pass the t-string '
                f'itself, {self.phase}(t"...").'
            )
        collector = recording_collector(self.phase, self.narration.text)
        if collector is None:
            return self
        source: SourceLocation | None = pinned_source
        if source is None and collector.capture_step_source:
            source = capture_caller_source()
        collector.push_step(self.phase, self.narration, pins=self.pins, source=source)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: types.TracebackType | None,
    ) -> None:
        collector = get_active_collector()
        if collector is None or not collector.recording:
            return
        collector.pop_step()

    def __call__[F: Callable[..., object]](self, func: F) -> F:
        """Decorate `func`, refusing the forms this label cannot take.

        Typed as returning `F`, so a decorated helper keeps its signature for a
        type checker — a loss the in-repo mypy run, which checks no tests,
        would not catch.
        """
        self._settle()
        # `@pytest.fixture` below this decorator: pytest reads the function its
        # definition object wraps, so the descriptor belongs on that one, and
        # the definition goes back as it is. pytest>=9 is the floor, so
        # `_fixture_function_marker` is the only spelling.
        if getattr(func, '_fixture_function_marker', None) is not None:
            body: Callable[..., object] = func.__wrapped__  # type: ignore[attr-defined]
            self._validated(body)
            marked = step_descriptor(body)
            if marked is not None:
                raise PytestGivenError(
                    f'{self.label!r} cannot label {body.__name__}, which is '
                    f'already {marked.label!r}, and a fixture shows the label of '
                    f'its function. Write a function for each fixture.'
                )
            self._marked(body)
            return func
        return self._wrapped(func, self._validated(func))

    def _settle(self) -> None:
        """Take this step off the unopened ones: it was opened, or decorates a
        helper that opens it per call."""
        collector = get_active_collector()
        if collector is not None:
            collector.note_opened_step(self)

    def _validated(self, func: Callable[..., object]) -> inspect.Signature | None:
        """Reject the label forms `func` cannot carry, returning the signature
        a lambda label binds against (None for every other label)."""
        if self.is_tstring:
            self._check_tstring_decorator_safety()
        if self.deferred is not None:
            sig = signature_of(func)
            check_deferred_names(
                self.deferred, sig, f'@{self.phase}(lambda ...)', func.__name__
            )
            return sig
        return None

    def _wrapped[F: Callable[..., object]](
        self, func: F, sig: inspect.Signature | None
    ) -> F:
        """`func` behind the wrapper its flavor needs, carrying this
        descriptor.

        The branch order matters: an async generator is neither
        `isgeneratorfunction` nor `iscoroutinefunction`, so it has to be asked
        about before the call-time wrappers can claim it.
        """
        # A generator function is a fixture body: `pytest_fixture_setup` has
        # already made the recording's root from this descriptor, so there is
        # nothing to do at call time and nothing to wrap — marking it in place
        # keeps the real function, the way `@scenario` does.
        if inspect.isgeneratorfunction(func) or inspect.isasyncgenfunction(func):
            return self._marked(func)

        # A coroutine function needs its own wrapper: the sync one would call
        # `func(...)`, get back an un-awaited coroutine, and pop in `finally`
        # — closing the step before a line of the body had run.
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: object, **kwargs: object) -> object:
                with self._call_step(func, sig, args, kwargs):
                    return await func(*args, **kwargs)

            return self._marked(cast('F', async_wrapper))

        @functools.wraps(func)
        def wrapper(*args: object, **kwargs: object) -> object:
            with self._call_step(func, sig, args, kwargs):
                return func(*args, **kwargs)

        return self._marked(cast('F', wrapper))

    def _marked[F: Callable[..., object]](self, func: F) -> F:
        """Hang this descriptor on `func`, where the read sites find it."""
        func._step_descriptor = self  # type: ignore[attr-defined]
        return func

    @contextlib.contextmanager
    def _call_step(
        self,
        func: Callable[..., object],
        sig: inspect.Signature | None,
        args: tuple[object, ...],
        kwargs: Mapping[str, object],
    ) -> Generator[None]:
        """This step, open for the duration of one helper call, or nothing when
        the call passes straight through: a decorated helper is an ordinary
        function its module may call outside any test, and pytest invokes this
        very descriptor as a fixture body, whose root the fixture hook has
        already recorded."""
        collector = get_active_collector()
        if (
            collector is None
            or not collector.recording
            or collector.active_fixture_descriptor is self
        ):
            yield
            return
        narration = (
            self._narration_for_call(sig, args, kwargs)
            if sig is not None
            else self.narration
        )
        # The helper's FunctionDef *is* the step body — anchor there, no frame
        # walk needed.
        source = code_source(func.__code__) if collector.capture_step_source else None
        collector.push_step(self.phase, narration, pins=self.pins, source=source)
        try:
            yield
        finally:
            collector.pop_step()

    def _check_tstring_decorator_safety(self) -> None:
        reject_baked_values(
            self.narration,
            f'@{self.phase}',
            'module load',
            'a lambda for a value known later, with that value as its parameter '
            '(lambda name: t"...{name}..."); or move the text into the test body '
            '(with given/when/then(t"...")) where the value is in scope',
        )

    def _narration_for_call(
        self,
        sig: inspect.Signature,
        args: tuple[object, ...],
        kwargs: Mapping[str, object],
    ) -> CapturedNarration:
        assert self.deferred is not None
        bound = sig.bind(*args, **kwargs)
        bound.apply_defaults()
        return self.deferred.bound(bound.arguments)


class WhenThen:
    """Narrate an action and its outcome as two sibling steps in one ``with``.

    Reach for it when a single expression is both the action under test and
    the thing you assert about — most often an expected raise, where forcing
    one ``then`` step to carry both reads awkwardly. The body runs inside the
    ``when``; the ``then`` sibling is emitted once the body exits cleanly, so
    pair it with a vanilla ``pytest.raises`` *inside* the same ``with`` (the
    inner context manager swallows the error before this one's ``__exit__``
    runs)::

        with when_then('the parser reads a table-less document',
                       'no pipe table is reported'), \\
             pytest.raises(PytestGivenError, match=r'no .*table'):
            parse_glossary_tables(text, term_column=0, ...)

    If the body raises and nothing catches it, the outcome never held: the
    ``when`` is recorded, the ``then`` is skipped, and the exception
    propagates.
    """

    def __init__(
        self,
        when_text: StepText,
        then_text: StepText,
    ) -> None:
        self._when = StepDescriptor('when', when_text)
        self._then = StepDescriptor('then', then_text)
        self._source: SourceLocation | None = None

    def __enter__(self) -> Self:
        collector = get_active_collector()
        if collector is not None and collector.capture_step_source:
            # Both steps share the pair's `with` statement as their anchor —
            # captured here because the `then` half opens from `__exit__`,
            # where the user's current line is the end of the body.
            self._source = capture_caller_source()
        self._when._open(self._source)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: types.TracebackType | None,
    ) -> None:
        self._when.__exit__(exc_type, exc_val, exc_tb)
        if exc_type is None:
            self._then._open(self._source)
            self._then.__exit__(None, None, None)


def signature_of(func: Callable[..., object]) -> inspect.Signature:
    """`func`'s signature, whatever its annotations name: a type imported under
    `TYPE_CHECKING` cannot be evaluated, and no caller reads one."""
    return inspect.signature(func, annotation_format=Format.FORWARDREF)


def check_deferred_names(
    deferred: DeferredText, sig: inspect.Signature, form: str, function: str
) -> None:
    """Refuse a lambda parameter that names no named parameter of `function`."""
    available = sorted(
        name
        for name, parameter in sig.parameters.items()
        if parameter.kind in _NAMED_PARAM_KINDS
    )
    for name in deferred.names:
        if name not in available:
            raise PytestGivenError(
                f'{form} takes {name!r}, which is not a named parameter of '
                f'{function}. Available parameters: {available}. Rename the '
                f"lambda's parameter, or add it to {function}."
            )


_NAMED_PARAM_KINDS = frozenset(
    {
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
        inspect.Parameter.KEYWORD_ONLY,
        inspect.Parameter.POSITIONAL_ONLY,
    }
)
