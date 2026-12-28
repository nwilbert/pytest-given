from typing import Annotated

import pytest

from pytest_given import given, then, when
from pytest_given.capture.annotations import annotated_given_descriptors
from pytest_given.model import PytestGivenError


def test_extract_given_descriptor_from_parametrize_param() -> None:
    def f(text: Annotated[str, given(lambda text: t'the name {text}')]) -> None: ...

    descs = annotated_given_descriptors(f)
    assert set(descs) == {'text'}
    assert descs['text'].phase == 'given'


def test_extract_ignores_unannotated_and_plain_annotated_params() -> None:
    def f(a: int, b: Annotated[str, 'just a string'], c: str) -> None: ...

    assert annotated_given_descriptors(f) == {}


def test_extract_skips_self() -> None:
    class T:
        def m(self, text: Annotated[str, given('a name')]) -> None: ...

    descs = annotated_given_descriptors(T.m)
    assert set(descs) == {'text'}


def test_extract_rejects_when_in_annotated() -> None:
    def f(x: Annotated[int, when('an action')]) -> None: ...

    with pytest.raises(PytestGivenError, match='only given'):
        annotated_given_descriptors(f)


def test_extract_rejects_then_in_annotated() -> None:
    def f(x: Annotated[int, then('an outcome')]) -> None: ...

    with pytest.raises(PytestGivenError, match='only given'):
        annotated_given_descriptors(f)


def test_extract_rejects_tstring_label() -> None:
    name = 'frozen'

    def f(x: Annotated[int, given(t'a {name} label')]) -> None: ...

    with pytest.raises(PytestGivenError, match='t-string'):
        annotated_given_descriptors(f)


def test_extract_rejects_multiple_descriptors_on_one_param() -> None:
    def f(x: Annotated[int, given('one'), given('two')]) -> None: ...

    with pytest.raises(PytestGivenError, match='multiple'):
        annotated_given_descriptors(f)


def test_extract_reraises_a_refusal_raised_inside_an_annotation() -> None:
    # Annotations evaluate lazily, so a wrong label is refused only when the
    # descriptors are read, not when the test is defined.
    def f(x: Annotated[int, given(3)]) -> None: ...  # type: ignore[arg-type]

    with pytest.raises(
        PytestGivenError, match='a string or a t-string, or for a step a lambda'
    ):
        annotated_given_descriptors(f)


def test_extract_reads_the_annotations_beside_an_unresolvable_one() -> None:
    def f(
        x: 'DefinitelyNotAType',  # noqa: UP037, F821
        y: Annotated[str, given('a name')],
    ) -> None: ...

    assert set(annotated_given_descriptors(f)) == {'y'}


def test_extract_refuses_a_given_it_cannot_evaluate() -> None:
    """Dropping it would lose the step without a word."""

    def f(x: Annotated[int, given(MISSING_LABEL.upper())]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    with pytest.raises(PytestGivenError, match=r"parameter 'x'.*MISSING_LABEL"):
        annotated_given_descriptors(f)


def test_extract_refuses_a_given_that_only_type_checkers_import() -> None:
    """The type beside it resolves, so only the call is left unevaluated, inside
    the metadata."""

    def f(x: Annotated[int, hidden.given('a name')]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    with pytest.raises(PytestGivenError, match=r"parameter 'x'.*'hidden' is not"):
        annotated_given_descriptors(f)


def test_extract_ignores_foreign_metadata_that_only_type_checkers_import() -> None:
    def f(x: Annotated[int, Missing('a'), given('a name')]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    assert set(annotated_given_descriptors(f)) == {'x'}


def test_extract_ignores_a_foreign_annotation_it_cannot_evaluate() -> None:
    def f(x: Annotated[int, len(MISSING)]) -> None: ...  # type: ignore[name-defined]  # noqa: F821

    assert annotated_given_descriptors(f) == {}


def test_extract_returns_empty_when_an_annotation_raises() -> None:
    def f(x: 1 / 0, y: Annotated[str, given('a name')]) -> None: ...  # type: ignore[valid-type]

    assert annotated_given_descriptors(f) == {}
