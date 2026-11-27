# TypeScript Integration — Design Spec

## Goal

Let TypeScript and JavaScript test suites narrate scenarios the way pytest-given suites do:
given/when/then steps inline in ordinary test bodies, step text with typed values and term refs,
parameterized tests merged into one scenario with a parameter table, a glossary and stories.

The TypeScript side is a recorder of its own, in its own repository. It builds the report itself,
including grouping, the glossary and slugs, and writes the report JSON that the
[language-neutral report schema](../2026-11-22-language-neutral-schema-design.md) defines. That
JSON is the whole interface to pytest-given ([Other languages](../2026-11-22-language-neutral-schema-design.md#other-languages)):
`pytest-given report` renders it as HTML or Markdown, and `delta`, `citations` and `coverage` read
it as they read a pytest report.

## Intent

JavaScript's BDD tools are Gherkin (cucumber-js, jest-cucumber), the screenplay pattern
(Serenity/JS), and step reporters that wrap code in named steps (Allure's `allure.step`,
Playwright's `test.step`). None narrates a test body with typed values, and none carries a
glossary, stories, parameter tables, citations or a delta.

The .NET and JVM designs each found a compiler feature to get a hole's source text:
`CallerArgumentExpression` in C#, a placeholder name or a compiler plugin on the JVM. JavaScript
has the closest counterpart of Python's t-strings, tagged templates, but a tag receives a hole's
value without its source text, and the runners load TypeScript through four different transform
pipelines. This design reads the source text at run time instead, from the call site, the way
Jest's and Vitest's inline snapshots find the call they rewrite.

Checking the report schema against JavaScript's runners found four gaps, which the schema spec
closed before this design (see [What this asked of the schema](#what-this-asked-of-the-schema)).

## Goals, non-goals, anti-goals

**Goals**

- A TypeScript authoring surface that feels native: a `scenario` function beside the runner's own
  `test`, tagged templates for step text, generated glossary handles the type checker checks.
- Vitest (4 or later) first, then Playwright Test, then Jest, each through one adapter package.
- Plain JavaScript test files work the same, without type checks.
- Parameterized scenarios (`scenario.each` with object rows) merged into one scenario with a
  parameter table, under the rules pytest-given applies.
- A valid v1 report JSON from a run with no Python installed.
- The narration lint: its static half as an ESLint plugin, its runtime half in the reporter.

**Non-goals**

- Vitest's browser mode, Bun's and Deno's test runners, `node:test` and Mocha. Browser mode runs
  tests where `AsyncLocalStorage` does not exist. The others are later adapters.
- Concurrent scenarios within one worker (`test.concurrent`, `describe.concurrent`). See
  [Finding the current test](#finding-the-current-test).
- Gherkin feature files.
- Playwright's videos and traces in the report. The report holds images only, by the image
  attachments spec's [non-goal](2026-11-27-image-attachments-design.md#non-goals).
- Node.js below 22.
- Merging the reports of a sharded Jest run (see [Shards](#shards)).

**Anti-goals**

- Re-implementing the HTML and Markdown renderers, the delta, citations or coverage in TypeScript.
  They read report JSON, so `pytest-given` serves every recorder.
- A runtime dependency on Python. Only rendering and the commands above need `pytest-given`.
- A required build step. A suite runs and reports under every runner's own TypeScript loading,
  with no Babel, SWC or Vite plugin of ours in the pipeline.
- Depending on the `typescript` package's compiler API (see [Risks](#risks)).

## Approaches

- **Tagged templates, with hole source read from the call site** (chosen). `` When`I pay ${euros} €` ``
  is ordinary JavaScript. At the call, the recorder maps the caller's stack frame to the original
  file and line through its source map, parses the tagged template there and takes each hole's
  source text. It works under every runner, since each already maps stack frames for its own error
  output.
- **A transform plugin that passes hole source text** (rejected as the primary mechanism). It needs
  a plugin per pipeline (Vite for Vitest, babel-jest, ts-jest and SWC for Jest), and Playwright
  Test and `node:test` load TypeScript with no plugin hook. A Vite plugin may later serve Vitest as
  a faster path that records the same expressions.
- **Naming holes in the value** (rejected). `` When`I pay ${{euros}} €` `` passes an object whose
  one key names the hole and needs nothing at run time. Every named hole gets double braces, and an
  object with one key becomes ambiguous with an object value.
- **Building on `test.step` or Allure** (rejected). Neither has phases, typed values or term refs,
  so a report built from them would hold only text.
- **Handing a capture to Python to build the report** (rejected). It would keep grouping and
  glossary resolution in one place, at the cost of Python on every run, a second versioned
  contract, and a grouping that has to bend to TypeScript's notion of cases and formatting through
  seams. The schema spec's [Other languages](../2026-11-22-language-neutral-schema-design.md#other-languages)
  makes the report JSON the only contract.

## Across the integrations

| | .NET | JVM | TypeScript |
|---|---|---|---|
| First runner | xUnit.net v3 | JUnit Jupiter | Vitest, then Playwright Test |
| Scenario marker | `[Scenario]` beside `[Fact]` | `@Scenario` beside `@Test` | `scenario(…)` in place of `test(…)` |
| Step text | interpolated string handler | template and arguments, Kotlin string templates | tagged template |
| A hole's source text | `CallerArgumentExpression` | the placeholder's name, the Kotlin compiler plugin | read from the call site at run time |
| Step shapes | `using` block, delegate | try-with-resources, `run` | a callback only |
| Open steps | `AsyncLocal` | thread-local, `GivenContext` for coroutines | `AsyncLocalStorage` |
| Phrases | `{served:is served\|is refused}` | the same, `.phrase(…)` in Kotlin | `${served ? 'is served' : 'is refused'}` |
| Literal hole | open question | open question | `${literal(x)}` |
| Outcomes | the platform's message bus | the platform listener | the runner's reporter |
| Glossary handles | source generator, PascalCase | build task, UPPER_SNAKE_CASE | generated module, term names as keys |
| Pins | `[Pin<TStory>("name")]` | `@Pin(story = …, sentence = "…")` | `checkout.place`, a property the type checker checks |
| Static lint | Roslyn analyzers | javac plugin | ESLint plugin and the type checker |
| `id` | fully qualified method name | `class#method` | file, `describe` titles and scenario title |

Two differences matter beyond spelling. A JavaScript test has no method name, so its title is
its identity: retitling a scenario renames it, and the delta's [rename log](../../site/delta-report.md)
matters more than on the other platforms. And a literal hole costs nothing in JavaScript, since
a wrapper call is idiomatic there. The .NET and JVM specs list `Literal(x)` among their options,
and this design's choice speaks for it.

## Architecture

```
 Node.js test project                                         optional, needs Python
┌──────────────────────────────────────────────────────┐
│ @given/core       steps, the tag, source reading,    │
│                   recorder, grouping, glossary,      │      pytest-given report  → HTML / MD
│                   kind inference, slugs, runtime     │─────▶ pytest-given delta
│                   lint, report writer, generator     │ JSON  pytest-given citations
│ @given/vitest     scenario, setup file, reporter,    │       pytest-given coverage
│                   Vite plugin                        │
│ @given/playwright scenario, fixture, reporter        │
│ @given/jest       scenario, setup, reporter          │
│ @given/eslint-plugin  static lint rules              │
└──────────────────────────────────────────────────────┘
```

Package names are working names (see [Open questions](#open-questions)). `@given/core` depends on
no test runner. Each adapter depends on Core and has its runner as a peer dependency, and
re-exports Core's authoring API, so a test file imports from one package. All packages are ESM,
with TypeScript declarations.

The work splits as in the pytest plugin. Workers record steps. The reporter, in the main process,
gathers every case at the end of the run and builds the report: grouping, glossary resolution,
kind inference, unique slugs, the runtime lint, then the JSON.

## Authoring

### A first example

```ts
import { describe, beforeEach, expect } from 'vitest';
import { scenario, named, Given, When, Then, attach } from '@given/vitest';
import { CoffeeMachine } from '../src/coffee';

describe('Coffee machine', () => {
  let machine: CoffeeMachine;

  beforeEach(() => {
    machine = Given`a coffee machine with 10 coffees`(() => new CoffeeMachine(10, 2));
  });

  scenario('Buying a coffee takes one from the machine', { tags: ['checkout'] }, () => {
    When`I buy a coffee`(() => machine.buy());
    Then`the machine has 9 coffees left`(() => {
      expect(machine.coffees).toBe(9);
      attach('Machine state', machine.state);
    });
  });

  scenario.each([
    named('a-euro-short', { euros: 1, served: false }),
    { euros: 2, served: true },
    { euros: 3, served: true },
  ])('Paying for a coffee', { tags: ['pricing'] }, ({ euros, served }) => {
    const paid = When`I pay ${euros} €`(() => machine.pay(euros));
    Then`the coffee ${served ? 'is served' : 'is refused'}`(() => expect(paid).toBe(served));
  });
});
```

`Paying for a coffee` reports as one scenario with a parameter table of three rows, `euros` and
`served` as columns, and `a-euro-short` as a custom case ID. The `beforeEach` step leads every
scenario of the block.

### pytest-given to TypeScript, at a glance

| pytest-given | TypeScript |
|---|---|
| `@scenario('Title', tags=[…])` | `scenario('Title', { tags: […] }, () => …)` |
| `@scenario(..., group_parametrized=False)` | `scenario.each(rows)('…', { groupCases: false }, …)` |
| `@scenario(Template('… {col} …'))` | `scenario.each(rows)('… {col} …', …)`: a title is always template-shaped |
| `@pytest.mark.parametrize` + `pytest.param(…, id=…)` | `scenario.each([named('id', { … }), { … }])` |
| `with given(t'… {x} …'):` | ``Given`… ${x} …`(() => { … })`` |
| `when_then(w, t)` + `pytest.raises` | ``WhenThen(When`…`, Then`…`, () => expect(…).toThrow())`` |
| `attach(label, content)` | `attach(label, content)` |
| a fixture + `@given('label')` | a `Given` step in `beforeEach` or in a test fixture |
| `g['Guest']`, `.l`, `.s`, `g['x']('other')` | `Pg.Guest`, `.l`, `.s`, `Pg.x('other')`, `Pg['Markdown glossary']` |
| `story(title, [sentence(…)])` | `story(title, { name: sentence(…), … })` |
| `pins=[story['name']]` | `{ pins: [checkout.place] }` |
| `-m pytest_given` | Playwright's `--grep @given`. Vitest and Jest select by file. |

### Scenarios

`scenario(title, options?, body)` defines a test through the runner's own `test` and records the
scenario's metadata with it. It passes `body` to the runner unwrapped, because Vitest and
Playwright read the body's first parameter to decide which fixtures to set up, and a wrapper would
hide it. So fixtures, timeouts and the test context work as in a plain `test`.

The runner's modifiers have scenario counterparts: `scenario.skip`, `scenario.only`,
`scenario.todo`, and `scenario.fails` (Vitest's `test.fails`, Jest's `test.failing`, Playwright's
`test.fail`), which records `xfailed` when the body fails. A body may call the runner's own skip
(`ctx.skip(note)`, `test.skip(condition, reason)`) as usual.

Options: `tags` (`string[]`), `stories` (`Story[]`), `pins` (`Pin[]`, `[]` stating the scenario's
own pins as empty) and, on `scenario.each`, `groupCases` (`boolean`, default `true`). Where the
runner has tags of its own, `scenario` passes them on: Playwright gets each tag with the leading
`@` it requires, plus `@given`, and the report shows the tag without the `@`.

**The source location** of a scenario is the `scenario` call, from the stack (see
[Source reading](#source-reading)).

**Titles are template-shaped**, as the .NET and JVM specs' attribute strings are, since a title is
read before any case runs: `{name}` names a row key, `{name:true phrase|false phrase}` words a
Boolean, `{@Term}`, `{@Term.l}`, `{@Term.s}` and `{@Term:other form}` are term refs, and `{{` and
`}}` are literal braces. A title's type is a template literal type the row type constrains, so
the type checker rejects a placeholder naming no row key, and, once the glossary module is
generated, a term token naming no term.

### Steps

`Given`, `When` and `Then` are tags. Each takes a template and returns a `Step`, which runs when
called with the body, closes when the body returns or throws, and returns the body's result:

```ts
const receipt = Given`a printed receipt`(() => Receipt.of(order));
const total = await When`the total line is read back`(() => reader.readTotal(receipt));
Then`it shows the 2.00 total`(() => expect(total).toBe(2.0));
```

**A body that returns a promise** keeps its step open until the promise settles, and the step
returns the promise. A step whose promise the test neither awaits nor returns is still open when
the next sibling step opens, which raises `GivenError` and fails the test. The ESLint plugin
reports it earlier, as typescript-eslint's `no-floating-promises` does.

**They are capitalized** because a module that exports `then` turns its namespace object into a
thenable: `await import('@given/vitest')` and Vitest's `importOriginal` in a `vi.mock` factory
would call it. cucumber-js capitalizes them for the same reason, as do C# and Kotlin.

**The callback is the only shape.** TypeScript's `using` declaration looks like the .NET and JVM
block shape, but it holds the step to the end of the enclosing block, as C#'s `using` declaration
does, and its `Symbol.dispose` cannot tell whether the block threw. Nor can it enter an
`AsyncLocalStorage` context for the block's code, which nesting needs. A closure can assign an
outer `let`, unlike a Java lambda. The type checker then reports the `let` as used before it is
assigned, so a value a later step needs is the step's return value.

**A step that is never called** opens nothing and records nothing. The ESLint plugin reports it
(`given/step-without-body`).

**Nesting follows Python's rules.** A step may nest inside a step of the same phase, and a step of
another phase raises `GivenError`, which fails the test. Concurrent branches inside one step
(`await Promise.all([a(), b()])`, each opening its own step) each see the right parent, since the
open step lives in an `AsyncLocalStorage`. Their steps append to the parent in the order they open.

**`WhenThen(When`…`, Then`…`, body)`** records a `when` around the body and a sibling `then` once
the body returns or its promise resolves, the TypeScript shape of `when_then`. The two steps are
passed uncalled.

**`attach(label, content)`** attaches to the innermost open step. A `string` is stored as text, a
`Uint8Array` or a `Buffer` as an image, by the rules of the
[image attachments spec](2026-11-27-image-attachments-design.md#writing), and anything
else as `json` through `JSON.stringify`. In Playwright, `attach('Cart', await page.screenshot())`
is the usual screenshot. Called with no step open, `attach` raises.

**Pins** go on a step before it runs: ``When`…`.pin(checkout.place)(() => …)``.

**Plain strings.** `When('I buy a coffee')` takes a string, exactly Python's plain string. A
template without holes needs no such call, as ``When`I buy a coffee` `` holds no values either.

### Step text: tagged templates

A tag receives the template's literal parts (`strings`, with `strings.raw`) and the holes' values,
which map onto narration parts directly. What a tag does not receive is each hole's source text,
which grouping matches against row keys. The recorder reads it from the call site (see
[Source reading](#source-reading)), so a hole records:

- **`${euros}`**: a value with its rendering and `euros` as its expression. `${order.total}`
  records the expression `order.total`, which renders fine and cannot become a column, as in
  Python. A row is destructured in the body's parameter list, so its keys are bare names in the
  holes.
- **`${served ? 'is served' : 'is refused'}`**: a phrase. A conditional whose test is a bare name
  and whose branches are string literals records a value with the expression `served` and the
  part's `phrases`. Any other conditional is an ordinary value. The ESLint plugin reports a phrase
  whose test the type checker does not type as `boolean` (`given/non-boolean-phrase`).
- **`${fmt(price, { minimumFractionDigits: 2 })}`** and **`${fmt(price, (p) => p.toFixed(2))}`**: a
  formatted value. `fmt` takes `Intl.NumberFormatOptions`, `Intl.DateTimeFormatOptions` or a
  function, and returns the text. Its expression is `price`, and the recorder keeps the formatter
  with the value, so grouping can render a row's value the way the hole did.
- **`${literal(name)}`**: sets the placeholder's `literal`, for values whose exact characters
  matter, as Python's `!r` does.
- **`${Pg.Guest}`**, **`${Pg.Guest.l}`**, **`${Pg.Guest('guests')}`**: a term ref.

The expression and the formatter stay in the recorder. The report carries neither, as a pytest
report carries no expression.

**Values render with one printer**, not JavaScript's `String()`, so a report reads the same on
every machine and an object shows its contents rather than `[object Object]`. A string renders as
it is, a number, `bigint` or Boolean as `String()` writes it, `null` and `undefined` by name, a
`Date` as its ISO string, and anything else compactly through Node's `util.inspect` with colors
off. `fmt`'s `Intl` options use the locale `en-US` unless the adapter's `locale` option names
another.

**When the source cannot be read**, the holes record their values with no expression. The text
still reports. A hole that varies between cases then fails grouping, and the refusal names the
unread call site and the reason (no source map, a bundled file, a template whose literal parts no
longer match).

### Source reading

At each step call and each `scenario` call, the recorder takes the caller's frame from a V8 stack
trace (`Error.captureStackTrace` with a structured `prepareStackTrace`, so no text is parsed) and
maps it to the original file, line and column through `module.findSourceMap`, falling back to the
runner's own source maps where Node's are switched off. That location is the scenario's source
and the step's anchor for the runtime lint.

For a step, it then parses that file, finds the tagged template at the column, and takes each
hole's source text and shape (bare name, conditional, `fmt`, `literal`). It confirms the match by
comparing the template's literal parts with the tag's `strings.raw`. A mismatch drops the
expressions, as an unreadable file does.

The cost is one parse per file and one lookup per call site. The engine hands a tag the same
`strings` object every time one call site runs, so the result is cached on it, and a step in a
loop or a 1,000-row `scenario.each` parses nothing after its first call. *Builder's call:* the
parser (`oxc-parser` or `@babel/parser`), as long as it reads TypeScript and JSX.

### Parameterized scenarios

`scenario.each(rows)(title, options?, body)` registers one runner test per row, named
`<title> [<case ID>]`, so every runner shows the cases the same way. The body receives the row
first, then what the runner passes a plain body (Vitest's test context, Playwright's fixtures and
`testInfo`).

- **Rows are objects.** Their keys are the columns, in the first row's key order, and every row has
  the same keys. Rows with other keys fail at definition. Array rows have no names to make columns
  from, so `scenario.each` takes none.
- **Case IDs** are the row's values printed with the value printer and joined with `, `: `2, true`.
  `named('a-euro-short', row)` gives a custom ID and sets `custom_id`. Duplicates get numeric
  suffixes (`2, true (2)`), since the schema requires case IDs unique within a table.
- **Parameter cells** are each value printed as a string, a Boolean as a JSON Boolean.
- **A Playwright project is a parameter.** Playwright runs each test once per configured project
  (`chromium`, `firefox`, `webkit`), as pytest-playwright parametrizes a test by browser. With more
  than one project, each case carries a `project` parameter, so a plain scenario becomes a grouped
  one whose table has one row per project. A row key named `project` then fails at definition.

### Grouping

The reporter groups each `scenario.each`'s cases into one scenario with a parameter table, by the
rules of [Per-case columns](../2026-08-14-parametrized-case-columns-design.md), which stay the
authority for every recorder: the grouped step tree shows only what every case shares, and
anything that varies becomes a column.

- A varying hole whose expression names a row key becomes a placeholder for that key's `param`
  column.
- A varying hole whose expression is another bare name becomes a `derived` column named for it.
- An attachment whose content varies under one label becomes an `attachment` column, its badge
  staying on its step.
- A term ref bound to a row key becomes a column of term refs.

The five [rejected authoring forms](../2026-08-14-parametrized-case-columns-design.md#rejected-authoring-forms)
fail the run, each with its TypeScript fix:

1. Step text that varies but records no holes: a plain string built at run time. *Use a tagged
   template.*
2. A varying hole whose expression is not a bare name, or is unknown because the source could not
   be read. *Bind it to a `const` and narrate that*, or the unread call site and its reason.
3. A hole whose expression names a row key but whose value does not render as that key's value
   does, because the body rebound the name. The recorder renders the row's value with the hole's
   own formatter and compares the text. *Rename the local.*
4. A term ref that varies between cases without naming a row key. *Split the term ref from the
   value.*
5. A step whose set of attachment labels differs between cases.

Cases are compared as in Python: rules 1, 2, 4 and 5 only across passed cases whose step structure
matches the first passed case's, rule 3 on every passed case. `{ groupCases: false }`, or a
refusal the author would rather not fix, gives one per-case scenario per row instead, with the
case ID and node ID in `case_identity`.

A refusal writes no report and fails the run, as it does under pytest: the reporter prints the
message and sets a failing exit code. A report known to be false is never written.

*Builder's call:* how Core lays out the comparison. Its tests follow the per-case columns spec's
[Verification](../2026-08-14-parametrized-case-columns-design.md#verification) case by case.

### Setup as `given` steps

- **Per-test setup** (`beforeEach`, test-scoped fixtures of Vitest's `test.extend` and Playwright's
  `test.extend`) runs while the test is current, so `Given` steps record directly. Only `given`
  steps are allowed there (`given/phase-in-setup`, and a runtime check).
- **Shared setup** (`beforeAll`, worker-scoped Playwright fixtures) runs outside any test. A
  `Given` step during a `beforeAll` hook is recorded once and leads every scenario of that hook's
  `describe` block that runs after it, as a cached pytest fixture's step does. Whether each runner
  tells the adapter which block's hook is running is spike 3. Where it cannot, and in a
  worker-scoped fixture, the step records nothing and warns once.

The order in a scenario is shared steps (outermost block first), then `beforeEach` steps and
fixture steps in the order the runner runs them, then the body. A step in `afterEach`, `afterAll`
or a fixture's teardown raises, as a step after a fixture's `yield` does.

### Helpers

A helper narrates itself by opening its own step, its holes naming its parameters:

```ts
function insertCoins(amount: number) {
  return When`I insert ${amount} coins`(() => machine.insert(amount));
}
```

Calling a helper of another phase inside an open step raises, as in Python.

## Glossary and stories

**A Markdown glossary is the default, and Core generates a typed module from it.**

```ts
// vitest.config.ts
import { defineConfig } from 'vitest/config';
import { given } from '@given/vitest/plugin';

export default defineConfig({
  plugins: [
    given({
      glossary: { file: 'GLOSSARY.md', handle: 'Pg', format: 'table', termColumn: 'Term',
                  kindColumn: 'Kind', avoidColumn: 'Avoid', module: 'tests/pg.generated.ts' },
    }),
  ],
});
```

The options are the ones `TableGlossary` and `ParagraphGlossary` take. The Vite plugin regenerates
the module when the glossary changes, and `npx given glossary` does it for Playwright, Jest and
`tsc`. The module exports `Pg`, an object whose keys are the term names as written:

```ts
export const Pg = {
  /** Person booking accommodation. */
  Guest: term('Guest'),
  /** A glossary held in a Markdown file. */
  'Markdown glossary': term('Markdown glossary'),
} as const;
```

So `Pg.Guest` and `Pg['Markdown glossary']` autocomplete, show the definition on hover, and a
misspelled term is a type error. Since no name is transformed, two terms cannot collide, which the
other platforms report as `GIVEN020`. Committing the module lets `tsc` check a project without
running the generator.

**The reporter builds the report's glossary** from the same file: it parses the table with
markdown-it, of which Python's markdown-it-py is a port, derives each term's ID by pytest-given's
rule, resolves every term ref and definition ref, and infers kinds from the stories. A term that a
stale generated module still names but the glossary no longer has raises in the step that refers
to it, as `g['…']` does for an unknown term under pytest. The ID rule matters beyond the report:
a citation's `#view=glossary&term=<id>` must name the same term in a pytest report and a
TypeScript report of one glossary.

**A code glossary** builds terms in a module:

```ts
export const pg = glossary();
export const Guest = pg.actor('Guest', 'Person booking accommodation.');
export const book = pg.activity('book', 'Reserve a room for a stay.');
```

`actor`, `workObject`, `activity` and `section` mirror Python's. The adapter's `glossary: { module:
'tests/language.ts' }` option registers it, and each term keeps its source location for the
report. One glossary per suite, as in Python.

**Stories** are objects whose keys name their sentences:

```ts
export const checkout = story('Checking out', {
  place: sentence(Pg.Guest, Pg.places, 'an', Pg.Order),
  brew: sentence(clause(Pg.Barista, Pg.brews, Pg.Coffee), clause(Pg.Barista, Pg.serves, Pg.Guest)),
});
```

`checkout.place` is a pin, so a pin naming no sentence is a type error. A story with unnamed
sentences takes an array, and `checkout.sentences[2]` pins by position. Stories are found through
the `stories` and `pins` of the suite's scenarios and steps, and through the adapter's `stories`
option for stories no scenario names yet. Kind inference runs over their clauses as pytest-given's
does.

## Runtime capture

### Finding the current test

Each runner runs one test at a time per worker, so the current test is one slot per worker,
which the adapter sets before each test's hooks and clears after its teardown:

- **Vitest**: the Vite plugin adds a setup file whose `beforeEach` runs before the file's own and
  takes `ctx.task`. `scenario` stored the scenario's metadata in the task's `meta` at definition.
- **Playwright**: `@given/playwright` exports `test`, Playwright's `test` extended with an
  automatic fixture that takes `testInfo`. A suite imports `scenario` and `test` from it.
- **Jest**: a `setupFilesAfterEnv` file whose `beforeEach` reads `expect.getState()`.

The current test is a `TestIdentity`: the runner's test ID (Vitest's task ID, Playwright's
`testInfo.testId`) and, for a `scenario.each` case, its row and custom ID. The
runner's reporter receives the same test ID, so the two meet without matching names.

A `beforeEach` that fires while a test is current means two tests share the worker concurrently,
which fails both with a message naming `test.concurrent` (see [Open questions](#open-questions)).

### Recorders

One recorder per test, created by the first step and emptied whenever the test starts, so a
retry records afresh. The open steps live in an
`AsyncLocalStorage`, whose store is the innermost open step, an immutable node pointing at its
parent, as the .NET design keeps them in an `AsyncLocal`. A step body runs inside
`storage.run(node, body)`, so every `await` inside it, and every branch it starts, sees that node.

A step outside any test (an unawaited promise from a finished test, a module's top level) records
nothing and warns once. A step in a test without `scenario` records nothing and warns once per
test.

In Playwright, each step body also runs inside `test.step(text, body)`, so Playwright's trace
viewer and HTML report show the narrated text. Playwright's steps are always asynchronous, so the
Playwright adapter's `Given`, `When` and `Then` return promises.

### From worker to reporter

Tests run in workers, and the reporter runs in the main process. Each adapter carries the recorded
case across through what its runner offers:

- **Vitest**: the setup file's `afterEach` writes the case into `task.meta`, which Vitest
  serializes to the main process, and the reporter reads it from `testCase.meta()`.
- **Playwright**: the automatic fixture attaches the case to the test result as a JSON attachment
  under a reserved name, which reaches the reporter with the result and which the reporter leaves
  out of Playwright's own HTML report.
- **Jest**: the worker writes one JSON file per test into a staging directory under the output
  directory, named by the test ID, and the reporter joins them by test ID at the end of the run.

What crosses is Core's own recorded case: steps with each hole's expression, the case's row and
its outcome. It never leaves the run, so it carries no version, as pytest-given's pytest-xdist
hand-off carries none.

Neither channel tells attempts apart. A runner starts a retry only after the failed attempt has
finished, so each attempt replaces the one before, and what is left at the end of the run is the
last attempt.

At the end of the run the reporter turns every scenario result into a case, with its recorded
steps if any and an empty step list otherwise, so a scenario that narrates nothing still appears.
Then it builds the report.

### Shards

Vitest's and Playwright's `--shard` split one run across machines, and the cases of one
`scenario.each` can land on different shards. Grouping needs all of a scenario's cases, so a shard
writes no report of its own. Both runners merge sharded runs through their blob reporter:
`vitest --merge-reports` and `npx playwright merge-reports` replay every shard's results into the
configured reporters, `task.meta` and attachments included. The reporter then builds one report
from the merged results, as it does for an unsharded run. Whether the replay carries everything
the reporter reads is spike 7.

Jest has `--shard` but no merge. Each Jest shard writes its own report, and a scenario whose cases
are split between shards appears in each with the cases it ran.

### Outcomes

| Runner outcome | Status |
|---|---|
| passed | `passed` |
| failed, Playwright `timedOut` | `failed`, or `error` when the error came from a `beforeEach` hook or a fixture's setup, or from an `afterEach` hook or a teardown after a passing body |
| `scenario.fails` whose body failed | `xfailed` |
| `scenario.fails` whose body passed | `failed` |
| skipped, `scenario.todo`, Playwright `fixme` | `skipped`, with the runner's note or `todo` as `reason` |
| Playwright `interrupted` | `error` |
| a `beforeAll` hook that failed | `error` for each scenario under it that never started, with the hook's error |

Vitest reports a `test.fails` that failed as passed, and Playwright reports a `test.fail()` that
failed with `expectedStatus` `failed`. The reporter reads either, so `xfailed` is never guessed.
Playwright reports hooks as steps of the category `hook`, which tells `error` from `failed`.
Whether Vitest and Jest tell a hook's error from the body's is spike 2. Where they do not, the
status is `failed`.

A test the runner retried records its last attempt, by the schema spec's rule for
[retries](../2026-11-22-language-neutral-schema-design.md#statuses): a Playwright test that failed
once and passed on its retry is `passed`, with the retry's steps. Soft assertions (`expect.soft`)
that failed record the first as the error and the rest as its
[further errors](../2026-11-22-language-neutral-schema-design.md#further-errors).

A skipped or xfailed case keeps its own reason on its parameter table row
(`ParameterCase.reason`), and the grouped scenario's status is rolled up from its cases as the
schema describes.

### Tracebacks

The recorder builds `ErrorInfo` from the error the runner reports:

- **Frames**: Vitest hands over parsed, source-mapped frames (`stacks`). Playwright and Jest hand
  over the stack as text, which the recorder parses line by line (`at fn (file:line:column)`), as
  a recorder may parse its own runner's output. Paths are relative to the project root, and `code`
  is the source line.
- **`is_internal`** is true for frames under `node_modules`, in `node:` modules, and in the
  `@given` packages.
- **`message`** is the error's `message`, without its name.
- **`error_tail`** is `Name: message`, as V8 prints it, then the runner's diff of expected and
  actual values, so the diff shows below the frames rather than as the headline.
- **Causes** come from `error.cause`, root first, where the runner hands it over. The connector
  reads "The error above caused the one below." An `AggregateError`'s inner errors are left out, as
  the JVM leaves out suppressed exceptions.

### Identities, suites and slugs

The identity fields take what a JavaScript developer already sees, with ` > ` as Vitest and Jest
print a full name, and ` › ` as Playwright does:

| Field | Value | Example |
|---|---|---|
| `id` | The file relative to the project root, each `describe` title, and the scenario's title as declared, joined as the runner joins them. | `tests/coffee.test.ts > Coffee machine > Paying for a coffee` |
| `case_identity.id` | The case ID (see [Parameterized scenarios](#parameterized-scenarios)). | `2, true` |
| `case_identity.node_id` | The case's full name as the runner prints it, with the project first in Playwright. It ends in the case ID, so it is unique and never positional. | `tests/coffee.test.ts > Coffee machine > Paying for a coffee [2, true]` |
| `suite` | The file's directory segments, the file name, then each `describe` title. | `["tests", "coffee.test.ts", "Coffee machine"]` |
| `slug` | The file name without its test suffix and extension, and the title folded to lowercase words joined by `-`. | `coffee/paying-for-a-coffee` |

Two scenarios with the same `id` (one title declared twice in one block) get ` (2)` appended to the
later one's title, with a warning. The schema's uniqueness check then holds.

The project root is the directory holding `package.json` nearest the runner's configuration file.
The slug's folding keeps letters and digits of every script, so a title in German or Japanese keeps
its words.

The reporter makes slugs unique after grouping, by the escalation the schema spec's
[Slugs](../2026-11-22-language-neutral-schema-design.md#slugs) describes: where two collide, the
case ID comes back first for a per-case scenario, then the directories above the file, innermost
first. Reading a report refuses two equal slugs, so a mistake here fails loudly in
`pytest-given report`.

## The report

At the end of the run the reporter writes one report JSON, `report.json` in the output directory,
with the published schema's URL as `$schema`. Scenarios are listed in the order of each one's first
case as the runner discovered it, since readers keep the order the JSON lists. Image attachments
are files beside the report, by the [image attachments spec](2026-11-27-image-attachments-design.md#the-schema).

`metadata.tools` names a language for each language the scenarios are written in (`TypeScript`
with the `typescript` package's version where one is installed, `JavaScript` with the ECMAScript
edition the runtime supports), the runtime (`Node.js` and its version), the runner (`vitest`,
`@playwright/test` or `jest` and its version) and the recorder (the adapter package and its
version). It names no `builder`, since the recorder built the report.

The packages document the lowest `pytest-given` that reads the reports they write. A release that
writes a v1 addition raises it. The schema's versioning across recorders is the schema spec's
[Other languages](../2026-11-22-language-neutral-schema-design.md#other-languages).

## Static analysis

The lint has two halves, as in pytest-given.

**The runtime rules** read the built report and run in the reporter: `missing-phase`,
`tag-shadows-term`, `avoided-word`, `unresolved-definition-ref` and the opt-in `dead-term`, with
pytest-given's names, defaults and messages in TypeScript spellings. They are configured through
the adapter's `lint` option (`rules`, `ignore`), which mirrors the `given_lint_*` settings, and an
`ignore` entry that matches nothing is a `stale-ignore` finding. Findings print in a summary at the
end of the run. An `error` finding fails the run, after the report is written, as pytest-given's
`--given-lint` does.

**The rules that read a step body's syntax** become rules in `@given/eslint-plugin`, built on
typescript-eslint so they see types, with a `recommended` config. ESLint names rules, so each takes
the Python rule's name where one exists, and the table gives the matching .NET and JVM id.
`// eslint-disable-next-line given/conditional-check` silences a rule, replacing
`given_lint_ignore` for these rules.

| Rule | .NET/JVM id | Severity | Rule |
|---|---|---|---|
| `given/step-without-body` | `GIVEN001` | error | A step never called with a body, or an asynchronous step neither awaited nor returned. |
| `given/phase-in-setup` | `GIVEN002` | error | A `When` or `Then` step in `beforeEach`, `beforeAll` or a fixture. |
| `given/phase-nesting` | `GIVEN003` | error | A step of one phase nested lexically inside a step of another. |
| `given/title-placeholder` | `GIVEN010` | error | A title placeholder naming no row key, or a malformed one, in a JavaScript file the type checker does not see. |
| `given/unknown-term` | `GIVEN011` | error | A title's term token naming no glossary term, in a JavaScript file. |
| `given/untagged-template` | | error | A template literal passed to a step as an argument, ``When(`I pay ${euros}`)``, which is a plain string. |
| `given/dynamic-step-text` | `GIVEN013` | warn | A step called with a string built at run time. |
| `given/non-boolean-phrase` | | error | A phrase whose test is not typed `boolean`. |
| `given/empty-step` | `GIVEN101` | error | A step body with no statement that does anything, or, for `When` and `Then`, only an `attach` call. |
| `given/then-without-check` | `GIVEN102` | error | A `Then` with no checking call. |
| `given/conditional-check` | `GIVEN103` | warn | A `Then` whose checks all sit under an `if`, a loop, a `switch` or a `catch`. |
| `given/check-outside-then` | `GIVEN104` | warn | A checking call inside a `Given` or `When`, the `WhenThen` body excepted. |
| `given/action-in-then` | `GIVEN105` | warn | No `When` performs an action, and a `Then` folds it into its check. |
| `given/unused-interpolation` | `GIVEN106` | warn | A hole naming a local or parameter the step's body never uses. |

A *checking call* is a call to `expect` or `expect.soft` with a matcher, a call on `assert` (Node's
`node:assert`, chai), or a call whose name starts with `assert`, `verify` or `should`. A rule
option extends the list.

The type checker does what `GIVEN011`, `GIVEN020` and `GIVEN021` do on the other platforms:
a misspelled term or sentence is a missing property.

## Running it

```ts
// vitest.config.ts
plugins: [given({ output: 'reports/given', formats: ['html'] })]
```

```ts
// playwright.config.ts
reporter: [['list'], ['@given/playwright/reporter', { output: 'reports/given' }]],
```

Outputs are opt-in, as with pytest-given: without an `output` option or the `GIVEN_OUTPUT`
environment variable naming a directory, a run writes nothing. With one, it writes `report.json`.

`formats` (`html`, `md`), or `GIVEN_FORMATS`, also renders the report at the end of the run
through the command in `GIVEN_REPORT_COMMAND`, defaulting to
`uvx pytest-given==<version the release was tested with> report`. A missing `uvx` is a warning
with the manual command printed, never a failed run. The JSON is written either way.

## What this asked of the schema

Checked against Vitest, Playwright and Jest, the language-neutral schema had four gaps, which its
spec closed:

1. **`expression` leaves the report.** The schema spec said every language has an interpolation's
   source text. A tagged template does not hand it over, and source reading can fail. No reader of
   a report needed it, so the report drops it on values and term refs.
2. **`ErrorInfo.further`.** Soft assertions record several errors for one test, in Playwright,
   Vitest, JUnit's `assertAll` and xUnit's `Assert.Multiple`, and `error` held one.
3. **A `runtime` tool role.** The same TypeScript runs on Node.js or Bun, and a Node.js upgrade
   belongs in the delta's version warnings as a runner upgrade does.
4. **Encoded IDs in fragments.** `#scenario=` and citations accept an `id` or `node_id` besides a
   slug, and JavaScript IDs hold titles: spaces, `&`, `#`. The schema spec has writers
   percent-encode them and readers decode them.

It also lists the status mappings for Vitest's and Playwright's outcomes, states that a retried
test records its last attempt, and names Playwright's videos and traces under the attachment
non-goal. Nothing else in pytest-given changes for this design.

## Repository and testing

The TypeScript code lives in a repository of its own, a pnpm workspace with one package per box of
the [Architecture](#architecture). Its CI runs on Node.js 22 and the current release, against each
supported runner version. This spec moves there when the repository is created.

- **Golden reports.** The coffee shop and hotel booking examples, ported to Vitest, and a small
  Playwright suite against a static page, write their reports into `examples/`. The committed JSON
  is compared without the fields every run rewrites (timestamps, durations), and the Markdown that
  `pytest-given report` renders from it makes a change's effect readable in review, as the `.md`
  reports do in pytest-given.
- **The contract.** Every golden report is validated against the published
  `report-v1.schema.json`, and then read by `pytest-given report` twice: the release the packages
  name, and pytest-given's main branch. The second run shows a reader change before it is
  released.
- **Grouping and the glossary** have unit tests of their own, following the per-case columns spec's
  verification cases and pytest-given's glossary tests, so the two recorders' rules can be
  compared case by case.
- **Unit tests** cover the tag, source reading, the value printer, the recorder and the report
  writer without a runner. The ESLint rules use ESLint's `RuleTester`.
- **End-to-end tests** run the example suites under each runner, sharded and not, and compare the
  reports with the committed ones.
- **Self-report.** The TypeScript packages' own tests are narrated with them.

`@given/core` ships a TypeScript companion to pytest-given's authoring skill, restating the
narration rules with the TypeScript spellings, and `npx given skills install` installs it.

## Phases

1. **Spikes** (below).
2. **Vitest MVP.** Core, the Vitest adapter and reporter, steps, tagged templates with source
   reading, phrases, `fmt` and `literal`, `attach`, `scenario` and `scenario.each`, grouping,
   unique slugs and the report writer. Term refs through `Pg['Guest']` against a hand-written
   module, resolved against the Markdown glossary.
3. **Domain model.** The glossary generator, code glossaries, kind inference, stories and pins,
   shared steps.
4. **Playwright.** The adapter, the reporter, projects as a parameter, image attachments,
   `test.step`, merged shards.
5. **Lint and polish.** The runtime lint, the ESLint plugin, the Jest adapter, the skill.

## Spikes

1. **Source reading under each runner.** Does `module.findSourceMap` map a step's call site to the
   `.ts` line and column under Vitest, Playwright's transform and Jest with ts-jest and SWC? What
   does it cost per call site and per file on a suite of 2,000 tests?
2. **Hook errors.** Can the Vitest and Jest adapters tell an error from a `beforeEach` hook or a
   fixture from one in the body, so the recorder can record `error`?
3. **Shared steps.** Can each adapter learn which `describe` block's `beforeAll` hook is running?
4. **`task.meta` at definition.** Can `scenario` reach the task Vitest just created through
   `vitest/suite`'s public API, to store the metadata on it?
5. **Title types.** Do template literal types that check a title's placeholders against the row
   type give readable errors, and how do they slow the type checker on a suite of 500 titles?
6. **`test.step` nesting.** Does Playwright's step tree follow ours when steps nest and when
   branches run concurrently inside a step?
7. **Merged shards.** Do `vitest --merge-reports` and `npx playwright merge-reports` hand the
   reporter each case's `task.meta` or reserved attachment, and its test ID, as an unsharded run
   does?

## Risks

- **Source reading is the foundation.** A runner that drops source maps, or a bundler that inlines
  test files, leaves every hole without an expression. Text still reports, and only varying holes
  in grouped scenarios fail, with a message naming the cause.
- **Two implementations of grouping and the glossary.** The TypeScript rules can drift from
  pytest-given's: a table pytest-given would refuse, or a term ID derived differently. The per-case
  columns spec stays the one authority, the tests follow it case by case, and reading a report
  refuses what the schema can see, such as repeated column IDs, empty or equal slugs and malformed
  suites. A table that misleads within a valid shape is what no reader catches.
- **Two glossary parsers.** markdown-it and markdown-it-py share their parsing rules. A project
  whose Python and TypeScript suites share a glossary is where a disagreement would show, as one
  term with two IDs.
- **TypeScript 7.** The native compiler ships with a different, still-settling API, which is why
  the recorder parses with a parser of its own. typescript-eslint's support for it decides when
  the ESLint plugin can follow.
- **Runner churn.** Vitest has changed its reporter API in recent majors. Each adapter keeps
  runner-specific code to its setup file and reporter.
- **Version skew** between an npm release and a PyPI release. A report that uses a v1 addition
  needs a `pytest-given` that knows it, which the packages document and the `formats` command pins.

## Open questions

- **The name.** The npm scope, the package names and the repository's name need to say "the
  TypeScript side of pytest-given". `@given` is a placeholder.
- **Concurrent tests.** A body that receives the test context could bind its steps to it, as
  Vitest asks of `expect` in concurrent tests. Worth it only if users ask.
- **Array rows.** `scenario.each` could read column names from the body's parameter list, as the
  source reader already parses the file, to accept `[1, false]` rows.
- **A Vite plugin** that passes hole source text at transform time, for Vitest suites where source
  maps are switched off.
- **A shared conformance corpus.** Report JSON files that pytest-given's readers accept or refuse,
  published by pytest-given, would let every recorder test against the same cases.

## Left to the builder

- The parser that source reading uses.
- The value printer's `util.inspect` options.
- The Jest staging directory's layout and file names.
- The reserved attachment name in Playwright.
- How grouping lays out its comparison.
- Whether the glossary generator also runs as a TypeScript language service plugin.
