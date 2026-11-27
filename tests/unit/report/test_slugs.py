"""Making slugs unique from their parts, whatever recorder supplied them."""

import pytest

from pytest_given.model import slug_problem
from pytest_given.report import SlugParts, unique_slugs


def _parts(name: str, *parents: str, tail: str = '', fallback: str = '') -> SlugParts:
    return SlugParts(
        name=name, tail=tail, parents=parents, fallback=fallback or '/'.join(parents)
    )


def test_a_unique_name_is_the_slug() -> None:
    assert unique_slugs({'k': _parts('cart/adds', 'web')}) == {'k': 'cart/adds'}


def test_colliding_names_take_their_tails_then_their_parents() -> None:
    slugs = unique_slugs(
        {
            1: _parts('cart/adds', 'web', tail='[a]', fallback='1'),
            2: _parts('cart/adds', 'web', tail='[b]', fallback='2'),
            3: _parts('cart/adds', 'api', fallback='3'),
        }
    )
    assert slugs == {1: 'cart/adds[a]', 2: 'cart/adds[b]', 3: 'cart/adds'}


@pytest.mark.parametrize(
    'name',
    ['a&b', 'a#b', 'a+b', 'a=b', 'a b', 'añb', 'a\tb', '=+&# '],
)
def test_every_unique_slug_passes_the_reader_check(name: str) -> None:
    slugs = unique_slugs(
        {
            'one': _parts(name, 'x y', fallback='x y::a&b'),
            'two': _parts(name, 'x y', fallback='x y::a#b'),
            'three': _parts(name, fallback=name),
        }
    )
    assert len(set(slugs.values())) == 3
    assert all(slug_problem(slug) is None for slug in slugs.values())
