"""Step text: the authoring forms and what they parse to."""

import inspect
import types
from collections.abc import Callable, Mapping, Sequence
from string import templatelib
from typing import NoReturn

from ..model import (
    CapturedNarration,
    CapturedPart,
    CapturedPlaceholder,
    CapturedTermRef,
    CapturedValue,
    InterpolatedPart,
    Narration,
    NarrationLiteral,
    PytestGivenError,
    captured_placeholder,
    narration_of,
    param_id,
    render_interpolation,
    spanned_part,
    written_format,
)
from .glossary import TermHandleBase
from .source import argument_text

# What an author may write as a scenario title, and as step text. The callable
# is a lambda.
type TitleText = str | templatelib.Template
type StepText = TitleText | Callable[..., templatelib.Template]


def title_narration(text: TitleText) -> CapturedNarration:
    """A scenario title, which is written once for every case: an argument of
    `case` becomes a placeholder, and no other value may be in it."""
    deferred = deferred_text(text)
    if deferred is not None:
        name = next(iter(deferred.names), 'name')
        raise PytestGivenError(
            f'a scenario title takes no lambda. Name a parametrize argument with '
            f'case, as in t"… {{case.{name}}} …", after from pytest_given import '
            f'case.'
        )
    if callable(text):
        raise PytestGivenError(
            f'a scenario title is a string or a t-string; got {argument_text(text)}. '
            f'A decorator needs its text, as in @scenario("…"). To show a parametrize '
            f'argument, name it with case, as in @scenario(t"… {{case.size}} …").'
        )
    if not isinstance(text, templatelib.Template):
        return narration_from(text)
    narration = _tstring_narration(text)
    reject_baked_values(
        narration,
        '@scenario',
        'module import',
        'case.<name> for a parametrize argument (from pytest_given import case), '
        'so parametrize any other value as an argument of its own; or a plain '
        'string for a static title',
    )
    return narration


def reject_baked_values(
    narration: Narration, form: str, when: str, remedy: str
) -> None:
    """Refuse a decorator-time t-string that interpolates a non-glossary value.

    Such a t-string evaluates once, at *when*, so the value is frozen into
    every recorded step. Glossary handles are safe to bake in: they identify a
    concept, not a per-call datum. *remedy* is the caller's, because a step's
    text and a scenario *title* fall back to different things.
    """
    for part in narration.parts:
        if not isinstance(part, CapturedValue):
            continue
        raise PytestGivenError(
            f'{form}(t"...") interpolates non-glossary value '
            f'{{{part.expression}}} (rendered as {part.rendered!r}); '
            f't-strings on a decorator evaluate once at {when}, so the value '
            f'is baked in. Use a glossary handle '
            f'(g.actor/g.work_object/g.activity) for a term reference; {remedy}.'
        )


def reject_spanned_parts(parts: Sequence[CapturedPart]) -> None:
    """Refuse a span whose markers sit on either side of a value, placeholder
    or term ref: Markdown is read within each literal alone, so the span would
    silently not render."""
    spanned = spanned_part(parts)
    if spanned is None:
        return
    kind, part = spanned
    raise PytestGivenError(
        f'narration puts {_as_written(part)} in {kind}, but Markdown is read '
        f'only in the text around a value, placeholder or term ref, so that span '
        f'would not render. Keep the span within the text beside it, or drop its '
        f'markers.'
    )


def _as_written(part: InterpolatedPart) -> str:
    if isinstance(part, CapturedTermRef):
        return '{' + (part.expression or part.display) + '}'
    assert isinstance(part, CapturedPlaceholder | CapturedValue), part
    name = (
        f'case.{part.name}'
        if isinstance(part, CapturedPlaceholder)
        else part.expression or part.rendered
    )
    return '{' + name + written_format(part.conversion, part.format_spec) + '}'


def narration_from(value: StepText | CapturedNarration) -> CapturedNarration:
    """Build a Narration from a plain string, a t-string or an already-rendered
    Narration, which passes through unchanged. A lambda is the caller's to read
    first, through `deferred_text`."""
    if isinstance(value, Narration):
        return value
    if isinstance(value, templatelib.Template):
        narration = _tstring_narration(value)
        for part in narration.parts:
            if isinstance(part, CapturedPlaceholder):
                raise PytestGivenError(
                    f'case.{part.name} works only in a scenario title. In a test '
                    f'body, interpolate the value itself: {{{part.name}}}. On a '
                    f'helper or in a given annotation, use a lambda: '
                    f'lambda {part.name}: t"… {{{part.name}}} …".'
                )
        return narration
    if not isinstance(value, str):
        hint = (
            ' A decorator needs its text, as in @when("…"). To take the text from '
            'a function, call it in a lambda: @when(lambda size: cup(size)).'
            if callable(value)
            else ''
        )
        raise PytestGivenError(
            f'a step text or scenario title is a string or a t-string, or for a '
            f'step a lambda returning a t-string; got {argument_text(value)}.{hint}'
        )
    return Narration[CapturedPart](text=value)


def _tstring_narration(tstring: templatelib.Template) -> CapturedNarration:
    parts = parse_tstring(tstring)
    reject_spanned_parts(parts)
    return narration_of(parts)


class DeferredText:
    """A lambda returning a t-string: narration whose values are not known
    where it is written. Its parameters name them."""

    def __init__(self, function: types.FunctionType) -> None:
        self._function = function
        parameters = inspect.signature(function).parameters.values()
        for parameter in parameters:
            if parameter.kind not in _NAMED_KINDS:
                raise PytestGivenError(
                    f'{parameter.name!r} names no single value in a lambda for '
                    f'a text. Give the lambda plain parameters.'
                )
        self.names = tuple(parameter.name for parameter in parameters)

    @property
    def knows_its_module(self) -> bool:
        """Whether the lambda finds the names of the module it is written in.
        Python evaluates a function's annotations without them when one raises
        anything but a `NameError`."""
        return '__name__' in self._function.__globals__

    def in_module(self, module: dict[str, object]) -> DeferredText:
        """This lambda over the names of `module`, where it is written.

        Beside a type that cannot be resolved, Python evaluates a function's
        annotations over globals that invent every missing name, so a misspelled
        one would be narrated instead of raising. A lambda from a shared alias
        already has the globals of its own module, a plain `dict`.
        """
        function = self._function
        if type(function.__globals__) is dict:
            return self
        return DeferredText(
            types.FunctionType(function.__code__, module, closure=function.__closure__)
        )

    def bound(self, values: Mapping[str, object]) -> CapturedNarration:
        """The narration over the values its parameters name."""
        text = self._function(**{name: values[name] for name in self.names})
        if not isinstance(text, templatelib.Template):
            raise PytestGivenError(
                f'a lambda for a text returns a t-string, but this one returned '
                f'{argument_text(text)}. Write lambda {", ".join(self.names)}: t"…".'
            )
        return narration_from(text)


_NAMED_KINDS = frozenset(
    {inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY}
)


class CaseArgument:
    """A parametrize argument named in a scenario title, as `case.nights`. It
    knows its name and no value, since one title is written for all cases.

    It refuses what every object can do by default: a title that reads its text,
    truth or equality would say the same wrong thing for every case. Arithmetic
    and the like would fail anyway, but in words that don't say what to write.
    """

    def __init__(self, name: str) -> None:
        self._name = name

    def __repr__(self) -> str:
        return f'case.{self._name}'

    def __getattr__(self, name: str) -> NoReturn:
        # Python and pytest look dunder names up on any object.
        if name.startswith('__'):
            raise AttributeError(name)
        self._refuse()

    def _refuse(self, *_args: object) -> NoReturn:
        raise PytestGivenError(
            f'{self!r} has no value: one title is written for all cases, before '
            f'any of them runs. Interpolate it on its own, as in {{{self!r}}}, and '
            f'parametrize any other value as an argument of its own. To word a '
            f'Boolean, use a phrase spec: {{case.paid:paid|unpaid}}.'
        )

    __bool__ = __eq__ = __hash__ = __str__ = __format__ = _refuse
    __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = _refuse
    __truediv__ = __rtruediv__ = __floordiv__ = __mod__ = _refuse
    __lt__ = __le__ = __gt__ = __ge__ = __getitem__ = __call__ = _refuse


class _Case:
    """The parametrize arguments of the test a title belongs to, by name."""

    def __getattr__(self, name: str) -> CaseArgument:
        # Python and pytest look dunder names up on any object.
        if name.startswith('__'):
            raise AttributeError(name)
        return CaseArgument(name)


case = _Case()


def deferred_text(value: object) -> DeferredText | None:
    """`value` as deferred text when it is a lambda, else None.

    Not any function: `@when` without its call would pass the helper itself,
    which is no text.
    """
    if isinstance(value, types.FunctionType) and value.__name__ == '<lambda>':
        return DeferredText(value)
    return None


def parse_tstring(
    tstring: templatelib.Template,
) -> tuple[CapturedPart, ...]:
    """Convert a t-string Template into its structured parts.

    An interpolation of a glossary handle (or one of its instances) records a
    `CapturedTermRef`, one of an argument of `case` a `CapturedPlaceholder`, and
    every other value a `CapturedValue`.
    """
    parts: list[CapturedPart] = []
    for chunk in tstring:
        match chunk:
            case str() as literal:
                parts.append(NarrationLiteral(value=literal))
            case templatelib.Interpolation(
                value=value,
                expression=expression,
                conversion=conversion,
                format_spec=format_spec,
            ):
                term_ref = try_term_ref(
                    value, expression, format_spec=format_spec, conversion=conversion
                )
                if term_ref is not None:
                    parts.append(term_ref)
                    continue
                if isinstance(value, CaseArgument):
                    # Refuses identical phrases here, before any value is bound.
                    parts.append(
                        captured_placeholder(
                            value._name, param_id(value._name), format_spec, conversion
                        )
                    )
                    continue
                rendered = render_interpolation(value, conversion, format_spec)
                parts.append(
                    CapturedValue(
                        rendered=rendered,
                        expression=expression,
                        format_spec=format_spec,
                        conversion=conversion,
                    )
                )
    return tuple(parts)


def try_term_ref(
    value: object,
    expression: str = '',
    *,
    format_spec: str = '',
    conversion: str | None = None,
) -> CapturedTermRef | None:
    """Return a CapturedTermRef if `value` is a glossary handle, instance, or
    inflection — else None (fall back to CapturedValue).

    Glossary handles render as kind-colored term refs carrying the handle's
    `display`; format_spec and conversion have no
    meaningful target on a term ref, so a non-empty value is rejected at
    parse time rather than silently dropped.
    """
    if not isinstance(value, TermHandleBase):
        return None
    display = value.display
    if format_spec or conversion:
        written = expression + written_format(conversion, format_spec)
        raise PytestGivenError(
            f'glossary term interpolation {{{written}}} '
            f'cannot carry a format spec or conversion — glossary handles '
            f'render as kind-colored term refs with a fixed display ({display!r}). '
            f'Drop the spec, or interpolate the underlying value separately.'
        )
    return CapturedTermRef(term_id=value.id, display=display, expression=expression)


def resolved_placeholder_part(part: CapturedPlaceholder, value: object) -> CapturedPart:
    """One title slot resolved against the value bound to its name. A
    glossary term instance becomes a real term ref, as a t-string interpolation
    of it does.

    Only an unformatted slot unwraps: a term ref can hold no spec, and the
    grouped path renders a spec'd slot through `render_interpolation` too, so
    the two paths agree.
    """
    if not part.conversion and not part.format_spec:
        term_ref = try_term_ref(value, part.name)
        if term_ref is not None:
            return term_ref
    return CapturedValue(
        rendered=render_interpolation(value, part.conversion, part.format_spec),
        expression=part.name,
        format_spec=part.format_spec,
        conversion=part.conversion,
    )
