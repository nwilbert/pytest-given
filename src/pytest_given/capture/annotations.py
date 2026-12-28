"""Reading the given annotations of a test: `Annotated[..., given(...)]` on its
parameters."""

import ast
import inspect
import types
from annotationlib import Format, ForwardRef, get_annotations
from collections.abc import Callable
from typing import TypeIs, cast, get_type_hints

from ..model import PHASES, PytestGivenError
from .steps import (
    StepDescriptor,
    check_deferred_names,
    given,
    signature_of,
    then,
    when,
)


def annotated_given_descriptors(
    func: object, *, leave_out_unreadable: bool = False
) -> dict[str, StepDescriptor]:
    """Map each parameter carrying ``Annotated[..., given(...)]`` to its
    descriptor.

    A type that cannot be resolved, such as one imported under
    `TYPE_CHECKING`, is no error and leaves the other annotations readable.

    A step that cannot be evaluated raises, unless *leave_out_unreadable*: a
    test may be skipped for want of the very name an annotation needs.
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
            if not leave_out_unreadable:
                _refuse_unevaluated_step(name, hint, target)
            continue
        metadata = getattr(hint, '__metadata__', None)
        if metadata is None:
            continue
        for item in metadata:
            # As `given` itself is when only a type checker imports it.
            if isinstance(item, ForwardRef) and not leave_out_unreadable:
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
            if not desc.deferred.knows_its_module:
                if leave_out_unreadable:
                    continue
                _refuse_broken_annotation(name, target)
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
        annotation = ast.parse(hint.__forward_arg__, mode='eval')
        steps = [node for node in ast.walk(annotation) if _is_step_call(node, target)]
        if not steps:
            return
        if any(isinstance(arg, ast.TemplateStr) for step in steps for arg in step.args):
            raise _tstring_annotation_error(name) from error
        raise PytestGivenError(
            f'the given(...) annotation on parameter {name!r} cannot be '
            f'evaluated: {error}. Every name in it must exist when the test '
            f'runs.'
        ) from error


def _is_step_call(node: ast.AST, target: Callable[..., object]) -> TypeIs[ast.Call]:
    """Whether `node` calls given(), when() or then(), under whatever name
    `target`'s module imports it. A name that cannot be looked up counts by its
    spelling."""
    if not isinstance(node, ast.Call):
        return False
    written = ast.unparse(node.func)
    try:
        called = ForwardRef(written).evaluate(owner=target)
    except Exception:  # noqa: BLE001 — annotations are arbitrary user code
        return written.rpartition('.')[2] in PHASES
    return any(called is step for step in (given, when, then))


def _refuse_broken_annotation(name: str, target: Callable[..., object]) -> None:
    """Raise the error of the annotation that keeps the lambda on parameter
    `name` from finding its names."""
    try:
        get_annotations(target, format=Format.VALUE)
    except Exception as error:
        raise PytestGivenError(
            f'the lambda on parameter {name!r} cannot be read, because an '
            f'annotation of {target.__name__} raises {error!r}. Correct that '
            f'annotation, or put its type in quotes.'
        ) from error


def _tstring_annotation_error(name: str) -> PytestGivenError:
    return PytestGivenError(
        f'a given(t"...") annotation on parameter {name!r} is not '
        f'supported: a t-string in an annotation evaluates where the '
        f'parameter value is not in scope. Use '
        f'given(lambda {name}: t"... {{{name}}} ...") instead, or a plain '
        f'string.'
    )
