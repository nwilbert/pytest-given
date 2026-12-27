# Glossary

A glossary defines the terms of your domain: the words your team uses for the things and actions it deals with. These words should mean the same everywhere: in conversations with stakeholders, in code, in tests, and in guidance for AI agents. pytest-given lets your tests refer to glossary terms, which links them to the glossary. The report highlights each such word and shows the term's definition on hover, and a **Glossary** tab lists all terms.

Referring to glossary terms from your tests is optional: a glossary is useful on its own. It also pairs well with [Domain Storytelling](domain-storytelling.md): story sentences that use glossary terms can be matched against your tests, so the report shows which scenarios cover them.

!!! info "Ubiquitous Language"

    Domain-Driven Design calls this shared vocabulary the [ubiquitous language](https://martinfowler.com/bliki/UbiquitousLanguage.html): one set of terms that domain experts and developers use everywhere. A glossary writes it down, and tests that refer to its terms stay in that language.

## Declaring terms

Create a `Glossary` and declare each term with a definition:

```python
from pytest_given import Glossary

g = Glossary()
guest = g('Guest', definition='Person booking accommodation.')
room = g('Room', definition='A bookable hotel room.')
book = g('book', definition='Reserve a **room** for a stay.')
```

A definition can use [bold, italic, code and line breaks](step-text.md#formatting). Bold marks a reference to another term: in the report, `**room**` shows the Room term's definition on hover and opens its entry in the Glossary tab when clicked. A bold word matches a term's name or its [S-form](#term-refs) in any case, so `**Rooms**` works too. Use italics for emphasis, because the lint flags a bold word that names no term ([`unresolved-definition-ref`](../configuration/narration-lint.md)).

Each call returns a **handle**. Declaring a term again with the same arguments returns its handle. A different kind, definition, section or avoided words raises an error. To only look up a term, use [`g['Guest']`](#looking-up-a-term), which raises an error if the term doesn't exist.

Every declared term appears in the report, whether a test uses it or not.

## Term refs

A **term ref** is a glossary term used in a step or a scenario title. To create one, put a handle into a [t-string](step-text.md), like `t'a {guest} {book.s} a {room}'`. The report shows each term ref as a highlighted word with the term's definition on hover.

A term ref has four forms. Use the simplest one that fits your sentence:

- **`{guest}`** shows the term as declared: *Guest*.
- **`{guest.l}`** shows the term in lowercase: *guest*. This is the usual form in the middle of a sentence. Only capitalized words are lowercased, so acronyms keep their case: `LLM Call` reads *LLM call*.
- **`{room.s}`** shows the term's **S-form**: the plural of a noun (*Rooms*), or the third person singular of a verb (`book.s` reads *books*). It adds -s to the last word, -es after s, x, z, ch or sh, and turns a consonant + y into -ies. An irregular form, such as *people* or *checks in*, needs the called form below.
- **`guest('Alice')`** shows any other text: an irregular form (`person('people')`), another verb form (`search('searches for')`), or a specific instance (`guest('Alice')`). Don't write `guest('Guest')`, `guest('guest')` or `room('rooms')`; use `{guest}`, `{guest.l}` or `{room.l.s}` instead. The Glossary tab lists every called form of a term under *Other forms*, whether it names an instance or is another form of the word.

`.l` and `.s` chain and also apply to the called form: `{room.l.s}` reads *rooms*, `{room('suite').s}` reads *suites*. All forms work on every handle, including handles you look up by name.

### Looking up a term

`g['Guest']` looks a term up by name, in any case, and reads the way you spell it. This saves you the `.l`:

| Lookup | Reads |
|--------|-------|
| `g['Cancellation policy']` | *Cancellation policy* |
| `g['cancellation policy']` | *cancellation policy* |
| `g['cancellation policy'].s` | *cancellation policies* |
| `g['cancellation-policy']` | *cancellation-policy* |

Every spelling names the same term, so the definition, the Glossary tab and story coverage don't depend on it. Write an acronym in capitals yourself, as in `g['LLM call']`. A name that differs from the glossary's by more than case, spaces and hyphens, such as `g['when then']` for the term `when_then`, reads as the glossary spells it.

## Markdown glossary

Instead of declaring terms in Python, you can keep your glossary in a Markdown file. People and AI agents can read and edit it without touching code, and your project may already have a `GLOSSARY.md`. pytest-given reads two formats: terms in tables with `TableGlossary`, and term paragraphs with `ParagraphGlossary`. Loading a file with the wrong class raises an error that names the other one.

[Look up a term](#looking-up-a-term) by name. The result is a handle like any other:

```python
with when(t'the {g["guest"]} {g["book"].s} a {g["room"]}'):
    ...
```

A Markdown glossary is a **closed vocabulary**: you add new terms only in the file. Both `g['foo']` and `g('foo')` only look up a term, and raise an error if it doesn't exist.

### Tables

`TableGlossary` reads the Markdown tables of a file:

```python
from pathlib import Path
from pytest_given import TableGlossary

g = TableGlossary(Path(__file__).parent / 'GLOSSARY.md')
```

The file needs at least one pipe table. Every table is read, except one whose header lacks a column you select by name. By default, the first column is the term and the second is its definition. To use other columns, pass `term_column`, `definition_column`, `kind_column` or `avoid_column`. Each takes a column number (starting at 0) or a header name (case-insensitive):

```python
g = TableGlossary(
    'GLOSSARY.md',
    term_column='Term',
    definition_column='Meaning',
    kind_column='Kind',
    avoid_column='Avoid',
)
```

A term or kind cell may be formatted: `**Guest**` reads as `Guest`. The definition keeps its [formatting](step-text.md#formatting). An avoid cell lists the term's [avoided words](#avoided-words), separated by commas. A comma inside parentheses doesn't separate them.

The table-glossary example reads its [`GLOSSARY.md`](https://github.com/nwilbert/pytest-given/blob/main/examples/table-glossary/GLOSSARY.md) this way and shows it in its [report](../examples/table-glossary.html){ target=_blank }.

### Term paragraphs

`ParagraphGlossary` reads the `GLOSSARY.md` format of Matt Pocock's [skills](https://github.com/mattpocock/skills), where each term is a paragraph of its own, a **term paragraph**:

```markdown
# Ordering

Receives and tracks customer orders.

## Language

**Order**:
A customer's request for goods, placed in one checkout.
_Avoid_: Purchase, transaction

**Invoice**:
A request for payment sent to a customer after delivery, for one **Order**.
_Avoid_: Bill, payment request

## Relationships

- An **Order** produces one **Invoice**.
```

```python
from pathlib import Path
from pytest_given import ParagraphGlossary

g = ParagraphGlossary(Path(__file__).parent / 'GLOSSARY.md')
```

- **A term paragraph starts with a term line:** a line that opens with the term's name in bold, followed directly by a colon, as in `**Order**:`. The term paragraph ends at the next term line or at the end of the paragraph.
- **The definition** is the rest of the term paragraph, on the term line or the lines below it. Its line breaks show as GitHub shows them.
- **An avoid line** starts with `_Avoid_:` or `*Avoid*:` and lists the term's [avoided words](#avoided-words), separated by commas.
- **Everything else is prose**, which pytest-given ignores: the title, the description under it, any text before a paragraph's first term line, lists and blockquotes. A heading reading `Relationships` or `Flagged ambiguities` starts a part that is ignored too, up to the next heading of the same or a higher level.

The format has no place for a kind, so a term in it gets its kind from [kind inference](domain-storytelling.md#kind-inference) or stays uncategorized.

The paragraph-glossary example reads its [`GLOSSARY.md`](https://github.com/nwilbert/pytest-given/blob/main/examples/paragraph-glossary/GLOSSARY.md) this way and shows it in its [report](../examples/paragraph-glossary.html){ target=_blank }.

## Kinds

A term can have a kind, which sets its color in the report. The kinds come from [Domain Storytelling](domain-storytelling.md): **actor**, **work object**, and **activity**. To declare a kind, use `g.actor(...)`, `g.work_object(...)`, or `g.activity(...)` instead of `g(...)`:

```python
guest = g.actor('Guest', definition='Person booking accommodation.')
room = g.work_object('Room', definition='A bookable hotel room.')
book = g.activity('book', definition='Reserve a room for a stay.')
```

In a `TableGlossary`, the kinds come from the column you pass as `kind_column`. A kind cell reads `actor`, `work object` (or `work_object`, `object`) or `activity`, in any case. An empty cell leaves the term without a kind, and any other text raises an error.

If you don't declare a kind, pytest-given [infers it](domain-storytelling.md#kind-inference) from the story sentences that use the term. A term that gets no kind either way is **uncategorized**. The report shows it in a neutral color, and under its own heading when the Glossary tab groups terms by kind.

## Undefined terms

A term without a `definition=` is **undefined**. The Glossary tab marks it with an *Undefined* badge and can filter for these terms.

## Glossary sections

A **glossary section** is a named group of terms. The Glossary tab of the [HTML report](../html-report.md#stories-and-glossary) groups terms by section and filters by them.

In code, declare terms through `g.section(name)`. A section offers the glossary's `actor`, `work_object` and `activity` methods and can be called like it, as in `booking('Guest', …)`. Each term declared through it gets that section:

```python
booking = g.section('Booking')
guest = booking.actor('Guest', definition='Person booking accommodation.')
room = booking.work_object('Room', definition='A bookable hotel room.')

payment = g.section('Payment')
refund = payment.activity('refund', definition='Return the money a **guest** paid for a cancelled stay.')

clerk = g.actor('Clerk', definition='Staff at the front desk.')  # no section
```

Look up a term on the glossary, whatever its section: `g['Guest']`. Calling `g.section('Booking')` again, in the same module or another, adds to the same section. Section names are compared as written, so `Booking` and `booking` are two sections.

In a Markdown glossary, a term's section is the nearest heading above its table or term paragraph, with its formatting removed. Two headings name no section:

- **The title:** a file's only level-1 heading.
- **`Language` and `Terms`** in a `ParagraphGlossary`. They hold the terms rather than group them.

A term above every other heading has no section. Two headings with the same text name one section.

The [paragraph-glossary example](https://github.com/nwilbert/pytest-given/blob/main/examples/paragraph-glossary/GLOSSARY.md) puts its terms under `###` sections inside `## Language`, and the hotel-booking example declares its sections in [code](https://github.com/nwilbert/pytest-given/blob/main/examples/hotel-booking/test_hotel_booking.py). Their reports group the Glossary tab by section: [paragraph-glossary](../examples/paragraph-glossary.html){ target=_blank }, [hotel-booking](../examples/hotel-booking.html){ target=_blank }.

A term belongs to one section. Declaring a term again in another section raises an error, and so does the same term in two sections of a file, even in two identical rows.

## Avoided words

An **avoided word** is a synonym of a term that the team has decided not to use. List a term's avoided words with `avoid=`, on the glossary or on a section:

```python
guest = g.actor('Guest', definition='Person booking accommodation.', avoid=['Customer', 'Client'])
```

A `TableGlossary` reads them from its `avoid_column`, a `ParagraphGlossary` from a term's avoid line. The term's card in the Glossary tab shows them when expanded, and the Glossary search finds the term by them. The [`avoided-word`](../configuration/narration-lint.md) lint rule flags an avoided word used in a step, a scenario title or a story sentence.

- **An entry may end with a note** in parentheses, as in `Reservation (in partner APIs only)`. The card shows the whole entry, and the lint matches only the text before the note. An entry that is only a note raises an error.
- **An entry shows its [formatting](step-text.md#formatting)** on the card, but a bold word in it links no term.
- **An avoided word may not name a term** of the same glossary, by its name or its [S-form](#term-refs), in any case. A glossary that avoids `Booking` while it defines `Booking` or `Bookings` raises an error.
- **Several terms may avoid the same word.** The lint then names each of them, and you pick the one the step means.

## Discovery

pytest-given finds your glossary wherever you construct it: in a `conftest.py`, in a test module, or in a module they import.

A test suite can have only one glossary. If the modules pytest imports construct two `Glossary`, `TableGlossary` or `ParagraphGlossary` objects, pytest-given raises `PytestGivenError` and names where each was constructed. So construct the glossary once, in one module, and import it everywhere. A glossary a test constructs while it runs doesn't count.

## Examples

The hotel-booking, table-glossary and paragraph-glossary [examples](../examples.md) show a glossary in use. All three have avoided words. Hotel-booking and paragraph-glossary also have glossary sections.
