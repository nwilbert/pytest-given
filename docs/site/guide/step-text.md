# Step text & placeholders

You can write step text in several forms. Which form to use depends on where the step is.

## Forms

| Form | Example | How it renders |
|---|---|---|
| Plain string (including f-strings) | `with given('a cup')` <br> `with given(f'a {cup_size} cup')` | Shown as written. Python fills in an f-string before pytest-given sees it, so its values aren't highlighted. |
| T-string | `with given(t'a {cup_size} cup')` | pytest-given fills in the values when the step runs. A value gets a color when its expression matches a parametrize argument, and a neutral highlight otherwise. |
| T-string in `@scenario(...)` | `@scenario(t'Brew {case.cup_size} ml')` <br> `@scenario(t'A {guest.l} checks in')` | `case.cup_size` shows a parametrize argument (see [Scenario titles](parametrized.md#scenario-titles)), and a glossary handle becomes a term ref. Any other value raises `PytestGivenError`. |
| Lambda on a helper-function decorator | `@when(lambda amount: t'I insert {amount}')` | Called with the helper's arguments on each call. Each of its parameters must have the name of one of the helper's; `*args` and `**kwargs` don't count. Any other name raises `PytestGivenError` when the helper is decorated. |
| Lambda in a given annotation | `def test(size: Annotated[int, given(lambda size: t'a {size} ml cup')])` | Called with the test's arguments, parametrized or from a fixture, before the test body runs. Each of its parameters must have the name of one of the test's. |

## Formatting

Scenario titles, step text, glossary definitions and avoided words can use a little Markdown. Everything else shows exactly as written, in the HTML report, the Markdown report and citations alike.

| Text | Bold, italic, code | A newline shows as | `<br>` | Where it shows |
|---|---|---|---|---|
| Scenario title | rendered | a space | literal | HTML, Markdown, citations |
| Step text | rendered | a space | literal | HTML, Markdown, narrated citations |
| Glossary term definition | rendered | a line break | a line break | HTML: Glossary tab, term ref tooltip |
| Avoided word | rendered | a line break | a line break | HTML: Glossary tab |
| Markdown glossary term names, kind cells and section headings | removed: `**Guest**` reads as `Guest` | — | literal | wherever the term or section shows |
| Everything else | literal | — | literal | |

*Rendered* means `**bold**` shows as bold, `*italic*` as italic and `` `code` `` as code. *Literal* means the characters show as written in every output, the Markdown report included. *Everything else* is the report title, term names and term refs, interpolated values, case IDs, story titles and clauses, tags, skip and xfail reasons, parameter column names and values, attachments and error messages.

Spans are read as [CommonMark](https://spec.commonmark.org/0.31.2/#emphasis-and-strong-emphasis) reads them, with these differences:

- **Code takes single backticks.** A run like ` `` ` shows as written.
- **Underscores never format**, so `__init__`, `_private_` and `snake_case` show as written.
- **One level:** bold and italic can contain code, but nothing else.
- **No escapes:** a backslash shows as written. To show a marker, put it in a code span.

Markdown is read only in the text you write, never in a value or a term ref: a value such as `'*'` is always just an asterisk. So a span can't hold a value or a term ref. `t'**{guest}** books'` or ``t'`run {command}`'`` raises `PytestGivenError`, since its markers would show as written. Keep the span within the text beside it, as in ``t'`run` {command}'``.

## Lambdas

A t-string is evaluated right away, so its values must exist at that point. In a test body they do. The text on a helper's decorator or in a given annotation is written before any test runs. Wrap the t-string in a **lambda** there, so that pytest-given can call it later:

```python
@when(lambda amount: t'I insert {amount}')
def insert(machine, amount):
    ...
```

The lambda's parameters must have the same names as the helper's or the test's parameters. List only the ones you need, in any order.

- **On a helper**, pytest-given calls the lambda each time the helper is called, with the helper's arguments.
- **In a given annotation**, it calls the lambda before the test body runs, with the test's arguments, fixtures included.

The t-string can contain expressions, as in the test body: `lambda room: t'room {room.number}'`. The same limit applies too: in a [parametrized scenario](parametrized.md#rejected-authoring-forms), a value that changes between cases must be a plain name. A lambda has no local variables to assign it to, so write that step in the body of the helper or test instead.

Inside the helper, the values exist and no lambda is needed:

```python
def insert(machine, amount):
    with when(t'I insert {amount}'):
        ...
```

Adjacent t-strings join, so a long text can take several lines:

```python
@when(
    lambda machine, amount: (
        t'{amount} coins are inserted into the {machine} that stands '
        t'in the lobby of the building'
    )
)
def insert(machine, amount):
    ...
```

To work something out first, write the text in a function and call it in the lambda:

```python
def insertion(machine, amount):
    coins = 'coin' if amount == 1 else 'coins'
    return t'{amount} {coins} go into the {machine}'

@when(lambda machine, amount: insertion(machine, amount))
def insert(machine, amount):
    ...
```

These raise `PytestGivenError`:

- a lambda in a test-body step, as in `with given(lambda size: ...)`: pass the t-string itself
- a lambda on a fixture's `@given`
- a lambda as a scenario title: use [`case`](parametrized.md#scenario-titles)
- `case` anywhere but in a scenario title
- a lambda that returns anything but a t-string, such as an f-string
- a function in place of the lambda, as in `@when(insertion)`: call it in a lambda
- a t-string with a value on a decorator or in a given annotation. A t-string of glossary handles alone works on every decorator, because the handles exist when the module is imported.

## Boolean phrases

To word a Boolean in a step, write two phrases in its format spec, separated by a `|`. The true phrase comes first:

```python
@scenario('Pinning a step')
@pytest.mark.parametrize('pinned', [False, True])
def test_pin(pinned):
    with given(t'a step that {pinned:pins it|does not pin it}'):
        ...
```

The step shows `a step that {pins it / does not pin it}`, and the parameter table keeps `True` and `False`. Hovering a row in the HTML report puts that row's phrase into the sentence.

This works in every t-string, inside a lambda too. The two phrases should complete the same sentence and word what the column's name says.

- **Phrases are literal.** Spaces around each phrase are removed. A phrase holds no Markdown and no term ref.
- **An apostrophe needs double quotes.** `t'{pinned:doesn't pin it|pins it}'` is a Python syntax error, so write `t"{pinned:doesn't pin it|pins it}"`.
- **Only a `bool` can take phrases**, and the two phrases must differ. Anything else, or a conversion such as `!r`, raises `PytestGivenError`.
- **The shape is reserved.** A spec like `{when:%H|%M}` on a `datetime` reads as phrases and raises. Format the text into a local variable first (`clock = when.strftime('%H|%M')`) and use `{clock}`.
