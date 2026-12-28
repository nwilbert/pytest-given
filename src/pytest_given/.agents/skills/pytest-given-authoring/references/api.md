# API quick reference

Everything is a top-level export of `pytest_given`:

```python
from pytest_given import (
    Glossary, GlossarySection, ParagraphGlossary, PytestGivenError,
    PytestGivenWarning, TableGlossary, attach, clause, given,
    scenario, sentence, story, then, when, when_then,
)
```

Setup (installation, report flags, source links, lint configuration) is in the project documentation at <https://nwilbert.github.io/pytest-given/>.

## Core

- **`@scenario(title, *, tags=None, stories=None, pins=None, group_parametrized=True)`** marks a test for the report. A test only appears in the report with it. `title` is a plain string, or a t-string of glossary handles, which render as term refs, and parametrize arguments, written `{case.<name>}`. `tags=` takes one string or a sequence of them. `stories=` takes one or more stories whose sentences the steps are matched against. `pins=` takes sentence handles (`the_story['name']`, `the_story[3]`). The scenario then covers those sentences plus its steps' pins, with no narration matching. `pins=[]` keeps only the steps' pins. Bare numbers and names raise an error. The plugin marks every scenario test, each parametrized case included, with the registered `pytest_given` marker, so `-m pytest_given` selects the scenarios and `-m "not pytest_given"` the plain tests. Don't apply the marker by hand: a plain test carrying it is selected but records nothing.
- **`given(text, *, pins=None)`, `when(text, *, pins=None)` and `then(text, *, pins=None)`** each have several uses. `pins=` binds the step to story sentences instead of narration matching, and `pins=[]` turns matching off for the step (see [stories.md](stories.md)).
  - **As a context manager** in a test body: `with when('…'): result = sut(x)`. A step created without its `with` raises `PytestGivenError` when the test ends. Steps can nest within one phase (a `when` inside a `when`). Nesting a step of another phase raises `PytestGivenError`. That includes calling a decorated helper of another phase inside an open step.
  - **As a fixture decorator**, with `@given` only. `@pytest.fixture` and `@given('…')` stack in either order. The label must be a plain string. Generator fixtures work, at any scope. A step or attachment after `yield` raises an error.
  - **As a helper-function decorator**, in any phase. The helper records its own step on each call. Use a lambda to narrate the helper's arguments (`@when(lambda amount: t'I insert {amount}')`); each of its parameters must name one of the helper's named parameters. An `async def` helper works too: the step stays open while the awaited body runs.
  - **As a given annotation**, via `Annotated` on a test parameter, with `given` only: `def test(text: Annotated[str, given(lambda text: t'the name {text}')])` shows a fixture or parametrize value as a `given` step. Only a plain string or a lambda works here; a t-string is rejected. The lambda's parameters name the test's own, fixtures included. On a step fixture, the annotation's `pins=` replaces the pins of the fixture's own label, and `pins=[]` clears them.
- **`when_then(when_text, then_text)`** is one `with` block that records a `when` around the body and a sibling `then`. The `then` is recorded once the body exits cleanly. Combine it with a nested `pytest.raises(...)` for scenarios that expect a raise. If the body raises an uncaught error, the `then` is skipped.
- **`attach(label, content, *, content_type=None)`** attaches data to the current step. A step must be open: calling it from the test body outside every `given`, `when` and `then` raises an error. `label` must be a plain `str`; a t-string or a lambda raises. Strings are stored as they are, `bytes`, an `io.BytesIO` and a `pathlib.Path` as an image, and other types are serialized to JSON.
  - **An image** is PNG, JPEG, GIF or WebP, told by its bytes, or a `.svg` path. `content_type='image/svg+xml'` says that a `str`, `bytes` or a path of another name is an SVG. Bytes or a path holding anything else raise: for a text file, pass `path.read_text()`.
  - A path is read during the call. One that doesn't exist raises its own `FileNotFoundError`, which fails the test like any other error.
  - Images are files in `<report file name>.attachments/` beside each report, so move the two together. `--given-embed-attachments` puts them into the HTML instead. A pytest-xdist worker on another machine cannot attach one.
- **`PytestGivenError`** marks a mistake in using pytest-given. A test that raises it fails the run and no report is written, even under `xfail` or when a rerun passes.

## Step text forms

| Form | Where | Behavior |
|---|---|---|
| Plain string / f-string | anywhere | Rendered as written, braces included, so a handle in a plain string is no term ref. f-string values are not highlighted. In a parametrized scenario, text that varies between cases fails the run, so use a t-string. |
| T-string `t'a {cup_size} cup'` | test-body steps only | Interpolated at runtime. A value is color-coded when its expression matches a parametrize column. Any expression is allowed. |
| T-string `t'{g["Guest"]} books {case.nights} nights'` | `@scenario(...)` title | Evaluated at import. Each handle renders as a term ref. `case.nights` (`from pytest_given import case`) names a parametrize argument: the title shows `{nights}`, the parameter table its values. Any other value or expression is rejected, because values aren't available at import. |
| Lambda `lambda amount: t'… {amount} …'` | helper decorators, `Annotated[..., given(...)]` | Called later, with the helper's arguments (decorators) or the test's (`Annotated`). |

Hard rules (each raises `PytestGivenError`):

1. **A lambda returns a t-string, never an f-string.** Each of its parameters gets the value of the same name: list only the ones the text needs, in any order. For a long text, join adjacent t-strings in parentheses (`lambda n: (t'…' t'…')`). A function in place of the lambda is rejected (`@when(insertion)`): call it in one (`@when(lambda n: insertion(n))`). The t-string takes expressions, except one whose value varies between the cases of a grouped scenario: a lambda has no local to bind it to, so open that step in the body of the helper or test. Any helper can open its step itself that way: `with when(t'…'):` around its body.
2. **Each form works only where the table puts it.** A lambda in a test-body step, on a fixture's `@given` or as a title is rejected, and `case` anywhere but in a title. A t-string that interpolates a value is rejected on a fixture or helper decorator and in a title, and any t-string in `Annotated[..., given(...)]`: wrap it in a lambda.
3. **`case.<name>` stands alone in its braces:** `{case.nights}`, `{case.nights:02d}`, `{case.name!r}`, or a phrase spec for a Boolean (`{case.paid:paid|unpaid}`). An expression or a condition over it is rejected: parametrize any other value as an argument of its own. Without `case`, a title's `{nights}` is a `NameError` at import, because the name doesn't exist outside the test.
4. **A spec with one `|` and text on both sides words a Boolean:** `{flag:true phrase|false phrase}`. Spaces around a phrase are removed, and a phrase holds no Markdown or term ref. The step shows `{true phrase / false phrase}` and the column keeps the Boolean. A non-`bool` value, a conversion or two identical phrases raise, so `{when:%H|%M}` on a `datetime` does too: bind the text to a local and narrate that. In a step, a helper's text or `Annotated`, it fails its test. In a `@scenario` title it fails the run when a case passes with that value, or for any case under `group_parametrized=False`.

## Parametrized tests

- All cases are grouped into **one scenario with a parameter table**. A t-string interpolation that names a parametrize column shows as a `{name}` token in the step, and the table holds each case's value.
- **The steps of the first passing case are the template for every row**, but only their *structure*. A narrated value or an attachment content that varies between cases becomes its own column in the parameter table. When an authoring form can't be shown honestly against that template, pytest-given raises `PytestGivenError` instead of writing a wrong report, and each message names its fix. The habits that avoid these errors are in [parameter-tables.md](parameter-tables.md).
- **When the narration really differs per case**, use `@scenario(..., group_parametrized=False)`. It declines the merge and records one scenario per case, titled `<title> [<parametrize id>]`, with the values of a title's `case` arguments filled in per case. There is no parameter table. On a test that isn't parametrized, it raises an error at collection.
- **Stacking:** `@scenario(...)` and `@pytest.mark.parametrize(...)` work in either order. `@scenario` returns the function unwrapped, so it keeps its own signature and neither hides the other's marks.

## Glossary

- `Glossary()` offers `g.actor(name, definition=…, *, avoid=())`, `g.work_object(…)`, `g.activity(…)` and `g.term('foo')` (uncategorized). `avoid=` lists the term's avoided words. `g.section(name)` returns a `GlossarySection` with the same four declarations, each putting its term in that glossary section.
- `TableGlossary(path, *, term_column=0, definition_column=1, kind_column=None, avoid_column=None)` loads the pipe tables of a Markdown file. `ParagraphGlossary(path)` loads its term paragraphs (`**Term**:`).
- `g['guest']` looks a term up, case-insensitive, whatever its section, and reads as you spell it.

Handle forms, discovery, kinds, sections, avoided words and the one-glossary-per-suite rule are in [glossaries.md](glossaries.md).

## Stories

- **`story(title, [sentence(...), ...])`**: sentences are numbered by position (1 to N, never set by hand) and read from left to right: `sentence(actor, activity, work_object, ..., name=None)`. Each part is a handle or a bare string. Several arrow chains under one number take one `clause(...)` each: `sentence(clause(...), clause(...))`.
- **Sentence handles** for `pins=`: `the_story['cancel']` (by `name=`) or `the_story[3]` (by number, starting at 1).

Coverage matching, pins, and when a sentence counts as coverage-tracked are in [stories.md](stories.md).
