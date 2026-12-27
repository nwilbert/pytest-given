"""Paragraph glossary example: a lending library.

Demonstrates ParagraphGlossary reading `**Term**:` paragraphs from a Markdown
file in the format Matt Pocock's `domain-modeling` skill writes.

Key behaviours shown:
- Subheadings under `## Language` (Lending, Penalties, Q&A) become the
  glossary's sections, and the `Language` heading itself names none.
- `_Avoid_:` lines give the words the team does not use for a term.
- `## Relationships` and `## Flagged ambiguities` are not term text, so the
  reader skips them.
- Definition refs (`**Member**` inside a definition) link terms to each other.
- No story places the terms in a sentence, so every term stays uncategorized.
"""

from datetime import date, timedelta
from pathlib import Path

from pytest_given import ParagraphGlossary, given, scenario, then, when

g = ParagraphGlossary(Path(__file__).parent / 'GLOSSARY.md')


class Library:
    LOAN_DAYS = 21

    def __init__(self):
        self.loans = {}

    def lend(self, item, member, on):
        self.loans[item] = {'member': member, 'due': on + timedelta(self.LOAN_DAYS)}
        return self.loans[item]

    def renew(self, item):
        self.loans[item]['due'] += timedelta(self.LOAN_DAYS)

    def fine(self, item, on):
        days_late = (on - self.loans[item]['due']).days
        return max(days_late, 0) * 10


@scenario('A member borrows an item for a loan')
def test_lend_an_item():
    with given(t'a {g["member"]} and an {g["item"]}'):
        member, item = 'Ada', 'Dune'
    with when(t'the library {g["lend"].s} the {g["item"]}'):
        loan = Library().lend(item, member, date(2026, 1, 1))
    with then(t'the {g["loan"]} ends on its {g["due date"]}'):
        assert loan['due'] == date(2026, 1, 22)


@scenario('A renewal moves the due date later')
def test_renewal():
    with given(t'a {g["loan"]} of an {g["item"]}'):
        library = Library()
        library.lend('Dune', 'Ada', date(2026, 1, 1))
    with when(t'the {g["member"]} asks for a {g["renewal"]}'):
        library.renew('Dune')
    with then(t'the {g["due date"]} moves three weeks later'):
        assert library.loans['Dune']['due'] == date(2026, 2, 12)


@scenario('A late return costs a fine')
def test_fine_for_late_return():
    with given(t'a {g["loan"]} that is past its {g["due date"]}'):
        library = Library()
        library.lend('Dune', 'Ada', date(2026, 1, 1))
    with when(t'the {g["member"]} returns the {g["item"]} four days late'):
        fine = library.fine('Dune', date(2026, 1, 26))
    with then(t'the {g["member"]} owes a {g["fine"]}'):
        assert fine == 40


@scenario('A timely return costs no fine')
def test_no_fine_for_timely_return():
    with given(t'a {g["loan"]} that is not yet past its {g["due date"]}'):
        library = Library()
        library.lend('Dune', 'Ada', date(2026, 1, 1))
    with when(t'the {g["member"]} returns the {g["item"]}'):
        fine = library.fine('Dune', date(2026, 1, 10))
    with then(t'the {g["member"]} owes no {g["fine"]}'):
        assert fine == 0
