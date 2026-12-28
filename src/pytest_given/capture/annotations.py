"""Reading the given annotations of a test: `Annotated[..., given(...)]` on its
parameters."""

import inspect
import re
import types
from annotationlib import Format, ForwardRef
from collections.abc import Callable
from typing import cast, get_type_hints

from ..model import PytestGivenError
from .steps import (
    StepDescriptor,
    check_deferred_names,
    signature_of,
)

# By its spelling, since a call that cannot be evaluated has no other identity.
_GIVEN_CALL_RE = re.compile(r'\bgiven\(')


def annotated_given_descriptors(func: object) -> dict[str, StepDescriptor]:
    """Map each parameter carrying ``Annotated[..., given(...)]`` to its
    descriptor.

    A type that cannot be resolved, such as one imported under
    `TYPE_CHECKING`, is no error and leaves the other annotations readable.
    """
    target = inspect.unwrap(cast('types.FunctionType', func))
    try:
        hints = get_type_hints(target, include_extras=True, format=Format.FORWARDREF)
    except Exception:  # noqa: BLE001 — annotations are arbitrary user code
        return {}
    out: dict[str, StepDescriptor] = {}
    for name, hint in hints.items():
        if name in ('self', 'cls', 'return'):
            continue
        if isinstance(hint, ForwardRef):
            _refuse_unevaluated_step(name, hint, target)
            continue
        metadata = getattr(hint, '__metadata__', None)
        if metadata is None:
            continue
        for item in metadata:
            # As `given` itself is when only a type checker imports it.
            if isinstance(item, ForwardRef):
                _refuse_unevaluated_step(name, item, target)
        descriptors = [m for m in metadata if isinstance(m, StepDescriptor)]
        if not descriptors:
            continue
        if len(descriptors) > 1:
            raise PytestGivenError(
                f'multiple given()/when()/then() in Annotated metadata for '
                f'parameter {name!r} — use exactly one.'
            )
        desc = descriptors[0]
        if desc.phase != 'given':
            raise PytestGivenError(
                f'only given() is supported inside Annotated; parameter '
                f"{name!r} carries {desc.phase}(). Use 'with when(...)' / "
                f"'with then(...)' in the test body for the action and outcome."
            )
        if desc.is_tstring:
            raise _tstring_annotation_error(name)
        if desc.deferred is not None:
            check_deferred_names(
                desc.deferred,
                signature_of(target),
                f'the given annotation on parameter {name!r}',
                target.__name__,
            )
        out[name] = desc.in_module(target.__globals__)
    return out


def _refuse_unevaluated_step(
    name: str, hint: ForwardRef, target: Callable[..., object]
) -> None:
    """Raise when the unresolved `hint` holds a step, which would otherwise be
    missing from the report without a word.

    `Format.FORWARDREF` leaves a whole annotation unresolved when a call in it
    raises, swallowing the error — a refusal of pytest-given's own included, so
    evaluating it again is what surfaces that one.
    """
    try:
        hint.evaluate(owner=target)
    except PytestGivenError:
        raise
    except Exception as error:
        if _GIVEN_CALL_RE.search(hint.__forward_arg__) is None:
            return
        raise PytestGivenError(
            f'the given(...) annotation on parameter {name!r} cannot be '
            f'evaluated: {error}. Every name in it must exist when the test '
            f'runs. To show an argument of the test, use a lambda: '
            f'given(lambda {name}: t"... {{{name}}} ...").'
        ) from error


def _tstring_annotation_error(name: str) -> PytestGivenError:
    return PytestGivenError(
        f'a given(t"...") annotation on parameter {name!r} is not '
        f'supported: a t-string in an annotation evaluates where the '
        f'parameter value is not in scope. Use '
        f'given(lambda {name}: t"... {{{name}}} ...") instead, or a plain '
        f'string.'
    )
