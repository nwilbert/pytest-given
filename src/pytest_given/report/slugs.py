"""Making the slugs a recorder writes unique (`#scenario=<slug>`): the step
every entry point that writes a report runs, on parts its recorder derived."""

import re
from collections import Counter
from collections.abc import Hashable, Mapping
from dataclasses import dataclass
from itertools import chain, count


@dataclass(frozen=True)
class SlugParts:
    """`name` is the short slug, `tail` what tells a scenario from siblings of
    the same name, `parents` the directories above it, outermost first, and
    `fallback` a text unique by construction."""

    name: str
    tail: str
    parents: tuple[str, ...]
    fallback: str


def unique_slugs[K: Hashable](parts: Mapping[K, SlugParts]) -> dict[K, str]:
    """Each key's short slug, with what was dropped brought back only where it
    has to disambiguate: the tail first, then parents, innermost first.
    Colliding scenarios escalate together, never greedily, so which slug a
    scenario gets does not depend on the order the report lists them in.

    A pair that survives every parent falls back to its `fallback`.
    """
    name_counts = Counter(part.name for part in parts.values())
    tails = {key: name_counts[part.name] > 1 for key, part in parts.items()}
    slugs = {key: _slug(part, with_tail=tails[key]) for key, part in parts.items()}
    depth = 0
    while colliding := _colliding(slugs):
        depth += 1
        moved = False
        for key in colliding:
            candidate = _slug(parts[key], with_tail=tails[key], depth=depth)
            moved = moved or candidate != slugs[key]
            slugs[key] = candidate
        if not moved:
            # Every parent is already in the slug and the pair still reads
            # the same. Nothing shorter than the fallback can separate them.
            in_group = set(colliding)
            settled = {slug for key, slug in slugs.items() if key not in in_group}
            slugs.update(_fallback_slugs(parts, colliding, reserved=settled))
            break
    return slugs


def _fallback_slugs[K: Hashable](
    parts: Mapping[K, SlugParts], colliding: list[K], *, reserved: set[str]
) -> dict[K, str]:
    """Fragment-safe, unique slugs for keys no parent separates.

    Folding can make two fallbacks collide all over again, so such a group is
    separated by an ordinal over the *sorted* fallbacks, and a folded fallback
    skips any slug in `reserved`, one the escalation settled for another key.
    """
    by_safe: dict[str, list[K]] = {}
    for key in sorted(colliding, key=lambda key: parts[key].fallback):
        by_safe.setdefault(_fragment_safe(parts[key].fallback), []).append(key)
    slugs: dict[K, str] = {}
    for safe, group in by_safe.items():
        candidates = chain(
            [safe] if len(group) == 1 else [],
            (f'{safe}-{ordinal}' for ordinal in count(1)),
        )
        for key in group:
            slug = next(slug for slug in candidates if slug not in reserved)
            reserved.add(slug)
            slugs[key] = slug
    return slugs


def _colliding[K: Hashable](slugs: dict[K, str]) -> list[K]:
    counts = Counter(slugs.values())
    return [key for key, slug in slugs.items() if counts[slug] > 1]


# Stricter than the reader's check (`slug_problem`): anything outside a set
# that reads well in a URL folds. Brackets and the rest of pytest's parametrize
# punctuation survive, so a slug still reads like the ID it came from.
_UNSAFE_IN_FRAGMENT = re.compile(r'[^A-Za-z0-9._~()\[\]!$\'*,;:@/-]+|[+&=#]')


def _slug(part: SlugParts, *, with_tail: bool, depth: int = 0) -> str:
    parents = part.parents[max(len(part.parents) - depth, 0) :]
    name = part.name + (part.tail if with_tail else '')
    return _fragment_safe('/'.join([*parents, name]))


def _fragment_safe(text: str) -> str:
    return _UNSAFE_IN_FRAGMENT.sub('-', text)
