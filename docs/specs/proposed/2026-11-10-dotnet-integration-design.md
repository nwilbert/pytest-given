# .NET Integration — Design Spec

## Goal

Let C# test suites narrate scenarios the way pytest-given suites do: given/when/then blocks inline
in ordinary test bodies, step text with typed values and term refs, parametrized tests merged into
one scenario with a parameter table, a glossary and stories.

The C# side is a recorder of its own, in its own repository. It builds the report itself, including
grouping, the glossary and slugs, and writes the report JSON that the
[language-neutral report schema](../2026-11-22-language-neutral-schema-design.md) defines. That JSON
is the whole interface to pytest-given
([Other languages](../2026-11-22-language-neutral-schema-design.md#other-languages)):
`pytest-given report` renders it as HTML or Markdown, and `delta`, `citations` and `coverage` read
it as they read a pytest report.

[Given.js](https://github.com/nwilbert/given-js/blob/main/docs/specs/2026-11-22-typescript-integration-design.md)
is the first recorder built this way. Where it settled a question that .NET shares, this spec takes
its answer.

## Intent

A pytest-given report reads the same whatever produced it, so the report is the product and the
pytest plugin is one way to feed it. .NET teams have code-first BDD tools (LightBDD, BDDfy) and a
Gherkin tool (Reqnroll), but none narrates plain test bodies inline, and none carries a glossary,
stories, parameter tables or citations. A C# recorder opens all of that to them, and the renderers,
the delta and the citations come with the report format.

The price is a second implementation of grouping and the glossary in C#. It buys a run that needs no
Python, one versioned contract instead of two, and rules that can use what C# knows, such as a
parameter's declared type. The rules themselves stay pytest-given's: this spec names where each is
defined, and the C# tests follow those definitions case by case.

## Goals, non-goals, anti-goals

**Goals**

- A C# authoring surface that feels native: attributes for scenario metadata, `using` blocks for
  steps, interpolated strings for step text, typed glossary handles with IntelliSense.
- First-class support for xUnit.net v3 (4.x), the most widely used .NET test framework, with an
  adapter seam small enough that NUnit, TUnit and MSTest each cost a few small classes.
- Parametrized tests (`[Theory]` with `[InlineData]`, `[MemberData]`, `TheoryData<…>`) merged into
  one scenario with a parameter table, under the same rules pytest-given applies.
- The static half of the narration lint (the rules that read a step body's syntax) as Roslyn
  analyzers, so findings show in the IDE as the author types.
- A valid v1 report JSON from a `dotnet test` run with no Python installed.

**Non-goals**

- F# and VB. Their string interpolation offers no handler hook, so typed step text is out of reach.
- xUnit.net v2. It has no `TestContext.Current` and does not host Microsoft.Testing.Platform. Its
  projects move to v3 first.
- VSTest. The integration requires Microsoft.Testing.Platform (MTP), which the .NET 10 SDK's
  `dotnet test` runs natively and which xUnit v3, NUnit, TUnit and MSTest all host.
- Gherkin feature files.
- One report for a solution's several test projects. Each test project writes its own (see
  [Several test projects](#several-test-projects)).
- Java and Kotlin, which the [JVM integration](2026-11-22-jvm-integration-design.md) designs.

**Anti-goals**

- Re-implementing the HTML and Markdown renderers, the delta, citations or coverage in C#. They read
  report JSON, so `pytest-given` serves every recorder.
- A runtime dependency on Python. Only rendering and the commands above need `pytest-given`.
- A second published format. What one test host process hands the next is internal to a release (see
  [Retries](#retries)).
- Weaving or IL rewriting. Everything works through public compiler features and test-framework
  extension points.

## Approaches

**Who builds the report.**

- **The C# recorder** (chosen). See [Intent](#intent).
- **A capture file that Python turns into a report** (rejected, and the first version of this spec).
  A new `pytest-given ingest` would have kept grouping and the glossary in one place. It needed
  Python on every run, a second versioned contract, a seam in grouping for values that Python
  cannot format, and C# spellings in Python's messages.

**The shape of a step.**

- **`using` blocks, with a delegate shape beside them** (chosen). A block keeps the body ordinary
  code and gives the step an explicit end (see [Steps](#steps)).
- **Statement markers**, as in Given.js, where a step lasts until the next one opens (rejected).
  JavaScript has no block that both scopes a step and leaves the code in it alone, which is why
  Given.js uses them. C# has one, and it can nest steps.

**A hole's source text.** `CallerArgumentExpression` on an interpolated string handler. The compiler
passes it, so nothing is read from the source file at run time, as Given.js has to.

## The .NET test landscape, and where to hook in

pytest gives pytest-given one host with hooks for everything: collection, per-test setup, the
call, the outcome and session finish. .NET splits that across two layers.

- **The test framework** owns discovery, the per-test lifecycle and the *current test*:
  `TestContext.Current` in xUnit.net, TUnit and MSTest, `TestContext.CurrentContext` in NUnit.
- **Microsoft.Testing.Platform** owns the process: command-line options, the session lifetime and a
  message bus that carries every test result (`TestNodeUpdateMessage`) to in-process extensions.
  xUnit v3 hosts MTP natively (v2 of the platform since xUnit 4.0, August 2026), TUnit is built only
  on MTP, MSTest 4 runs on it too, and NUnit's adapter reaches it through the VSTest bridge.

**xUnit.net v3 is the first target.** It is the most widely used framework and the usual pick for
new projects, and its v3 line added the two things this design needs: `TestContext.Current` to
reach the running test from anywhere, and native MTP hosting. **NUnit is the second target**: it is
used nearly as much as xUnit, and its extension points tell an adapter the most. **TUnit is the
third**, the modern, source-generated challenger, with few users so far. **MSTest follows** once its
`TestContext.Current`, still marked experimental in 4.5, is stable.

**The design hooks into both layers, each for what only it can answer.** The framework adapter
answers "which test is running, with which arguments, how far did it get and what did it throw?".
The MTP extension holds the command-line options, hears of the tests that never started, such as
skipped ones, and knows when the session finishes. The platform's results alone are not enough:
every framework replaces the exception with one of its own there, and each has its own idea of which
failure is an error ([spikes 2, 8 and 13](#spikes)).

## Architecture

```
 C# test project                                            optional, needs Python
┌────────────────────────────────────────────────────┐
│ GivenNet.Core        steps, StepText handler,      │
│                      recorder, grouping, glossary, │
│                      slugs, runtime lint rules,    │     pytest-given report  → HTML / MD
│                      report writer                 │────▶ pytest-given delta
│ GivenNet.Xunit       current test, its arguments,  │ JSON pytest-given citations
│                      outcome and exception         │     pytest-given coverage
│ GivenNet.Platform    MTP extension: options, tests │
│                      not started, session end      │
│ GivenNet.Analyzers   lint rules, glossary          │
│                      source generator              │
└────────────────────────────────────────────────────┘
  GivenNet.Tool        dotnet given report | citations | delta | skills
```

Package names are working names. `Given` alone is too generic for a NuGet id and collides with the
static `Given(...)` method, so the namespace is `GivenNet` (see [Open questions](#open-questions)).

`GivenNet.Core` depends on no test framework and not on the platform, so a library of shared test
helpers references Core alone. A library that references `Microsoft.Testing.Platform` counts as a
test project, and `dotnet test` on its solution stops at it. `GivenNet.Xunit`, `GivenNet.NUnit`,
`GivenNet.TUnit` and `GivenNet.MSTest` each reference Core and their framework. `GivenNet.Platform`
references Core and `Microsoft.Testing.Platform` and registers itself through a
`TestingPlatformBuilderHook` in the package's `.props`, so a project gets it by referencing the
adapter, which depends on it. `GivenNet.Analyzers` ships inside the Core package as an analyzer
asset. `GivenNet.Tool` is a .NET tool that runs pytest-given's commands (see [Running
pytest-given](#running-pytest-given)). All packages are released together under one version.

The work splits as in the pytest plugin. Tests record steps. At the end of the session the platform
extension hands every case to Core, which groups them, resolves the glossary, makes the slugs unique
and writes the JSON. Core's grouping, glossary and report code sees only recorded cases, never a
framework or platform type, so it is unit-testable without a session.

## Authoring

### A first example

The coffee shop example, in C#:

```csharp
using GivenNet;
using GivenNet.Xunit;
using static GivenNet.Steps;

namespace Shop.Tests;

public sealed class CoffeeTests
{
    private readonly CoffeeMachine machine;

    public CoffeeTests()
    {
        using (Given("a coffee machine with 10 coffees"))
        {
            machine = new CoffeeMachine(coffees: 10, price: 2);
        }
    }

    [Fact, Scenario("Buying a coffee takes one from the machine", Tags = ["checkout"])]
    public void Buying_a_coffee()
    {
        using (When("I buy a coffee"))
        {
            machine.Buy();
        }
        using (Then("the machine has 9 coffees left"))
        {
            Assert.Equal(9, machine.Coffees);
            Attach("Machine state", machine.State);
        }
    }

    [Theory, Scenario("Paying for a coffee", Tags = ["pricing"])]
    [InlineData(1, false, Label = "a-euro-short")]
    [InlineData(2, true)]
    [InlineData(3, true)]
    public void Paying(int euros, bool served)
    {
        bool paid;
        using (When($"I pay {euros} €"))
        {
            paid = machine.Pay(euros);
        }
        using (Then($"the coffee {served:is served|is refused}"))
        {
            Assert.Equal(served, paid);
        }
    }
}
```

`Paying` reports as one scenario with a parameter table of three rows, `euros` and `served` as
columns, and `a-euro-short` as a custom case id. The constructor's `given` leads every scenario in
the class, because xUnit builds a new instance for each test.

### Python to C#, at a glance

| pytest-given | C# |
|---|---|
| `@scenario('Title', tags=[…])` | `[Fact, Scenario("Title", Tags = […])]` |
| `@scenario(..., group_parametrized=False)` | `[Scenario("…", GroupCases = false)]` |
| `@scenario(t'… {case.col} …')` | `[Scenario("… {col} …")]` (see [Attribute strings](#attribute-strings)) |
| `with given(t'… {x} …'):` | `using (Given($"… {x} …")) { … }` |
| `when_then(w, t)` + `pytest.raises` | `WhenThen(w, t, () => Assert.Throws<E>(…))` |
| `attach(label, content)` | `Attach(label, content)` |
| `@pytest.fixture` + `@given('label')` | `[GivenFixture("label")]` on a fixture class, or a `Given` block in the constructor |
| `Annotated[str, given(lambda x: t'… {x} …')]` | `[Given("… {x} …")] string x` on a theory parameter |
| `@when(lambda amount: t'I insert {amount}')` on a helper | a helper whose body is `using (When($"I insert {amount}")) …` |
| `t'… {name!r} …'` | `$"… {Literal(name)} …"` |
| `g['Guest']`, `g['guest']` | `Pg.Guest` or `Pg["Guest"]`, `Pg.Guest.L` or `Pg["guest"]` |
| `g['guest'].s`, `g['x']('other')` | `Pg["guest"].S`, `Pg.X.As("other")` |
| `g.term('foo')` | `Pg.Term("foo")` on a code glossary |
| `story(title, [sentence(…)])` | a class deriving from `Story` |
| `pins=[story['name']]` | `[Pin<CheckoutStory>("name")]`, `pins: [Pin.Of<CheckoutStory>("name")]` |
| `-m pytest_given` | `--filter-trait "given=scenario"` |

### Scenarios

`[Scenario(title)]` marks a test for the report. It sits next to the framework's own test
attribute (`[Fact]`, `[Theory]`, `[Test]`) rather than replacing it, so every framework feature
(`Skip`, `Timeout`, `Explicit`, data attributes) keeps working unchanged. Each adapter ships its own
`ScenarioAttribute`, deriving from Core's abstract `ScenarioAttributeBase`, because each framework
marks tests its own way: the xUnit one implements `ITraitAttribute` and adds the trait
`given=scenario`, so `--filter-trait "given=scenario"` selects the scenarios as `-m pytest_given`
does. Core's class has another name because a test file imports both namespaces, and two
`ScenarioAttribute`s would make `[Scenario]` ambiguous.

Named arguments: `Tags` (`string[]`), `Stories` (`Type[]`, each deriving from `Story`),
`GroupCases` (`bool`, default `true`). Pins take their own attribute, `[Pin<TStory>("name")]` or
`[Pin<TStory>(3)]`, repeatable, because an attribute argument cannot hold a sentence handle.
`[NoPins]` states the scenario's own pins as empty, as `pins=[]` does.

The scenario's source location comes from `[CallerFilePath]` and `[CallerLineNumber]` on the
attribute's constructor, which the compiler fills at the attribute's position, the same trick xUnit
v3's `FactAttribute` uses for its own source information.

#### Attribute strings

An attribute argument must be a compile-time constant, so a title can hold neither a typed handle
nor a value. Titles, `[GivenFixture]` labels and `[Given]` parameter labels therefore have a small
grammar of their own:

- `{name}`, `{name:format}` is a placeholder naming a theory parameter, filled per case. It takes a
  bare name only, as `{case.name}` does in a pytest-given title.
- `{name:true phrase|false phrase}` words a Boolean, as in Python.
- `{@Guest}` is a term ref. The lookup ignores case and the ref reads as spelled, so `{@guest}`
  shows *guest*, as `g['guest']` does in Python. `{@Guest.l}`, `{@Guest.s}`, `{@Guest.l.s}` and
  `{@Guest:other form}` are the other handle forms.
- `{{` and `}}` are literal braces.

The analyzer checks every placeholder against the method's parameters and every term token against
the glossary at compile time (rules `GIVEN010` and `GIVEN011` below). Placeholders and term refs
combine freely in one title. A `[GivenFixture]` label takes term refs and no placeholder, since a
fixture has no case.

With `GroupCases = false` each case's title shows its values. A format string that does not fit a
value leaves that value unformatted, as in pytest-given.

### Steps

`Given`, `When` and `Then` are static methods on `GivenNet.Steps`, imported with
`using static GivenNet.Steps;`. Each comes in two shapes.

**The block shape** returns an `IDisposable` step scope:

```csharp
using (When($"the guest cancels booking {booking.Id}"))
{
    response = await api.CancelAsync(booking.Id);
}
```

It is the primary shape because it keeps the body ordinary code. Locals assigned inside stay
definitely assigned after it, `await` works inside it, and an exception passes straight through.
The step opens when `When(...)` returns and closes when the block exits, either way.

**The expression shape** takes the body as a delegate and returns its result:

```csharp
var receipt = Given("a printed receipt", () => Receipt.For(order));
var total = await When("the total line is read back", () => reader.ReadTotalAsync(receipt));
Then("it shows the 2.00 total", () => Assert.Equal(2.00m, total));
```

Overloads cover `Action`, `Func<T>`, `Func<Task>` and `Func<Task<T>>`. It suits one-liners and
values a later step needs. A delegate cannot assign a local the caller reads afterwards without
tripping the compiler's definite-assignment check, so multi-statement bodies use the block shape.

**A scope has to be a `using` block.** `using var _ = When(...);` would hold the step open to the
end of the method, nesting every later step inside it, and a bare `When(...);` would never close it.
The analyzer reports both as an error (`GIVEN001`), and the runtime catches what slips through: the
next `Then` would nest inside a `When` and raise, and a step still open when its test ends is an
[authoring error](#authoring-errors).

**Nesting follows Python's rules.** A step may nest inside a step of the same phase, and a step of
another phase raises `GivenException`, which fails the test. A scope disposed out of order (an
outer step closing while an inner one is open) raises too. Disposing a scope twice does nothing.

**`WhenThen(whenText, thenText, body)`** records a `when` around the body and a sibling `then` once
the body returns normally, the C# shape of `when_then`. The delegate form makes "the body exited
cleanly" trivial to detect, which a `using` block's `Dispose` cannot do. It has the expression
shape's four overloads, so `Assert.ThrowsAsync` works in it too.

**`Attach(label, content)`** attaches to the innermost open step. Called with no step open, it
raises.

- A `string` is stored as text, and anything the next point does not name is serialized with
  `System.Text.Json` as `json`.
- **An image** is a `byte[]`, a `MemoryStream` or a `FileInfo`, so `Attach("Cart", await
  page.ScreenshotAsync())` works with Playwright for .NET. Its bytes tell a PNG, JPEG, GIF or WebP,
  a `.svg` file name or `contentType: "image/svg+xml"` an SVG, and anything else raises, by the
  [rules pytest-given applies](../2026-11-27-image-attachments-design.md#writing).

#### Authoring errors

A `GivenException` marks a mistake in using GivenNet, such as a `then` inside a `when`. It fails its
test where it is thrown, and the recorder keeps it as well, so a test that catches it (an
`Assert.Throws<Exception>` around the wrong code) or passes on a retry still fails the run. As in
pytest-given, no report is written then. The run prints each message instead.

### Step text: the `StepText` handler

Every step method takes its text as `StepText`, a type marked `[InterpolatedStringHandler]`. That
compiler feature, available since C# 10, is the exact counterpart of Python's t-strings: for
`$"I pay {euros:0.00} €"` the compiler calls `AppendLiteral("I pay ")`, then
`AppendFormatted(euros, "0.00")`, then `AppendLiteral(" €")`, instead of building a string. Each
call becomes one narration part.

- **`AppendLiteral(string)`** records a `NarrationLiteral`.
- **`AppendFormatted<T>(T value, string? format = null, [CallerArgumentExpression(nameof(value))] string expression = "")`**
  records a `NarrationValue` with the rendered value and the hole's source text as `expression`. The
  recorder keeps the expression and the format string for [grouping](#grouping), and the report
  carries neither. `CallerArgumentExpression` on an `AppendFormatted` parameter is established
  practice (structured-logging handlers name their placeholders this way). It gives the expression
  text pytest-given matches against parametrize columns.
- **`AppendFormatted(TermHandle value, …)`** records a `NarrationTermRef`. A format string on a term
  ref raises.
- **`AppendFormatted<T>(LiteralValue<T> value, …)`**, for `{Literal(name)}`, records a value whose
  exact characters matter, such as a padded string, as Python's `!r` does. Its placeholder in a
  grouped scenario sets `literal`. `Literal(...)` takes its own argument's
  `CallerArgumentExpression`, so the expression is `name` and the hole still matches a theory
  parameter. *My call*, following Given.js's `literal(…)`.
- **All three overloads take the same optional `format` and `expression` parameters.** With
  different ones the compiler finds the call for a `TermHandle` ambiguous, or gives a hole with a
  format string to the generic overload, which would print the handle as a value.
- **A Boolean phrase spec** (`{served:is served|is refused}`) is handled by the handler itself,
  since `bool` has no format strings. A grouped scenario's placeholder keeps both phrases. A
  non-`bool` value with a phrase spec raises, as in Python.
- **Alignment** (`{x,10}`) does not compile: it pads for a monospaced console and has no meaning in
  a narrated sentence, so `StepText` has no `AppendFormatted` overload that takes one. The
  compiler's error says only that `AppendFormatted` has no parameter named `alignment`, so the
  analyzer reports the hole as well (`GIVEN012`), with the fix.
- **Every hole is evaluated.** The handler's constructor takes no `out bool` parameter and its
  `Append` methods return `void`, so the handler never skips the holes after it. A hole's
  expression runs whether or not anything is captured, and a test behaves the same with capture on
  or off.
- **`StepText` is a plain struct, not a `ref struct`**, so a hole may hold an `await`:
  `Then($"the order has {await repo.CountAsync()} items")`. A `ref struct` would save nothing,
  since the handler collects its parts in a list on the heap anyway.
- **Values render with the invariant culture**, so a report reads the same on every machine.
  `IFormattable` values get their format string, a Boolean reads `true` or `false` as it does in the
  report's tables, and `null` renders as `null`. A collection prints its elements, `[1, 2]`, since
  .NET's `ToString()` on one gives only its type name. Anything else is its `ToString()`, so a
  record shows its properties. A C# 15 union prints the value it holds, since its own `ToString()`
  is its type name. `[assembly: GivenCulture("de-DE")]` overrides the culture for a suite narrated
  in another language. *My call* on collections, which Given.js prints by their contents too.
- **Markdown is read within each literal part alone**, as pytest-given reads it. A span whose
  markers sit on either side of a hole (`$"I buy **{n}** coffees"`) would show its markers, so it
  raises.
- **A plain `string` converts implicitly** to a `StepText` of no parts, exactly Python's plain
  string. Concatenation and `string.Format` produce a plain string too, so text that varies between
  cases fails the run under [grouping rule 1](#grouping), and the analyzer flags it earlier
  (`GIVEN013`).

### Theories and parameter tables

A `[Theory]` with `[Scenario]` is grouped like a parametrized pytest test. The parameter names come
from the test method's parameters, the values from the case's arguments, which the adapter reads
from the framework's current-test context.

**Parameter cells** are what the report's table shows: each argument printed as a hole without a
format string renders it, in the same culture, a `bool` as a JSON Boolean, and a `null` argument as
the string `"null"`. The recorder prints them when the case starts, so a test that
changes an argument later does not change the table.

**Case IDs** are the case's parameter cells joined with `, `: `2, true`, as Given.js builds them.
The runner's display name is no source for them: xUnit adds the parameter names and shortens long
values. A data row's `Label` (xUnit 4, exposed as `TestContext.Current.Test.TestLabel`), NUnit's
`TestName` or the `DisplayName` of TUnit and MSTest is a custom ID and sets `custom_id`. A case ID
only has to be unique within its test. Duplicates get numeric suffixes (`2, true (2)`), so the
delta, the rename log and the case's `node_id` can key cases on it.

**A skipped row** never starts. NUnit lists it with its arguments all the same. xUnit announces it
as a test case, with its arguments, before it skips it, so its cells and case ID are the same as in
a run that does not skip it. The exception is a theory whose rows xUnit cannot serialize, such as
`[MemberData]` with plain objects. It runs as one test case, and of its skipped rows only the
display name is known. MSTest reports every skipped row by display name only. Their cells are
`null`, the schema's "no value", and their case ID is that display name. A row skipped in one run
and not in the other is then two different cases in a delta.

**`[Given("a {size} cup")] string size`** on a theory parameter is the counterpart of
`Annotated[str, given(lambda size: t'…')]`. Its placeholders name the method's parameters
(`GIVEN010`).

### Grouping

Core groups a theory's cases into one scenario by pytest-given's rules, which stay the authority for
every recorder: the [per-case columns spec](../2026-08-14-parametrized-case-columns-design.md) for
what becomes a column, and the eight refusals in `grouping/checks.py`, which has gained three since
that spec. The grouped step tree shows only what every case shares, and anything that varies becomes
a column:

- A hole whose expression is a theory parameter's name becomes a placeholder for its `param` column,
  whether or not it varies.
- A varying hole whose expression is another bare name becomes a `derived` column of that name. Its
  cells hold the rendered text, or the JSON Boolean where phrases word it.
- An attachment whose content varies under one label becomes an `attachment` column.

The refusals, each with its C# fix:

| Rule | Refused | Fix the message names |
|---|---|---|
| 1 | Step text that varies but records no holes. | Use an interpolated string. |
| 2 | A varying hole whose expression is not a bare name, such as `{order.Total}`. | Bind it to a local and narrate that. |
| 3 | A hole that names a theory parameter but renders another value than its column holds. | Rename the local, or bind the changed value to a name of its own. |
| 4 | A term ref that varies between cases. | Split the term ref from the value. |
| 5 | A step whose set of attachment labels differs between cases. | Use a constant label. |
| 6 | Cases that narrate different steps, wording, formats or pins. | `GroupCases = false`. |
| 7 | A title's phrase spec over a value that is no Boolean. | Drop the phrase spec. `GIVEN010` finds it at compile time, from the parameter's type. |
| 8 | Two cases with one case ID. | None needed: the recorder numbers duplicates. |

Which cases a rule compares, and against which baseline, is as in Python: the first passed case is
the baseline, and a case that failed is held only to the steps it shares with it. A case that
stopped in setup is held to none, since it can lack a step in the middle.

**Rule 3 is settled when the hole renders**, not at the end of the session, since the argument may
be changed or disposed by then, and a [retry](#retries) builds the report in another process. When a
hole's expression names a parameter, the handler renders the case's original argument the same way,
with the hole's format string, and records whether the two texts agree. A hole without a format
string is compared with the printed cell instead, which also finds an argument that the test changed
in place. A changed argument behind a format string is a miss this design accepts.

**A refusal writes no report and fails the run**, as under pytest. The report is built whether or
not an output is configured, so a refusal fails a run that writes nothing too. `[Scenario("…",
GroupCases = false)]` gives one per-case scenario per row instead, with the case ID and node ID in
`case_identity`.

### Setup as `given` steps

pytest-given turns fixtures into `given` steps. .NET splits setup three ways, and each gets one
mechanism.

- **Per-test setup** (the test class's constructor, xUnit's `IAsyncLifetime.InitializeAsync`,
  NUnit's `[SetUp]`, TUnit's `[Before(Test)]`, MSTest's `[TestInitialize]`) runs inside the test's
  context, so ordinary `Given` blocks record directly. Only `given` steps are allowed there
  (`GIVEN002`, and a runtime check).
- **Shared fixtures** (`IClassFixture<T>`, collection fixtures, assembly fixtures) are built once,
  outside any test, so they cannot record per test. Their class takes `[GivenFixture("label")]`
  with a constant label instead, and every scenario whose class consumes the fixture gets that
  `given` step, as a cached pytest fixture does. A `Given(...)` call inside a shared fixture records
  nothing and warns once.
- **NUnit shares the test class itself.** By default all tests of a class run on one instance, so
  its constructor is shared setup like `[OneTimeSetUp]`, and a `Given(...)` call in either records
  nothing and warns once. The warning names the two ways out: `[SetUp]`, or
  `[FixtureLifeCycle(LifeCycle.InstancePerTestCase)]`, under which the constructor belongs to its
  test. How `[OneTimeSetUp]` takes a constant label is settled with the NUnit adapter.
- **Theory parameters** take `[Given(...)]`, as above.

The order in a scenario is shared fixtures (outermost scope first, then declaration order),
parameter labels in parameter order, constructor and `InitializeAsync` steps, then the body. That
matches pytest's fixture-setup order as closely as .NET's lifecycle allows. A scenario that failed
in setup lists only the steps that opened, after its fixture and parameter labels.

Steps after the test body (in `Dispose` or `[After(Test)]`) raise, as a step after a fixture's
`yield` does.

### Helpers

A helper narrates itself by opening its own step:

```csharp
private void InsertCoins(int amount)
{
    using (When($"I insert {amount} coins"))
    {
        machine.Insert(amount);
    }
}
```

That replaces Python's helper decorators and their lambdas: the handler records `amount` as the
expression, as a lambda's t-string does. An `async Task` helper works the same way. Calling a helper
of another phase inside an open step raises, as in Python.

### Glossary

**A Markdown glossary is the default, and the C# side generates typed handles from it.** The
project lists the Markdown file as an additional file:

```xml
<ItemGroup>
  <AdditionalFiles Include="../../GLOSSARY.md" GivenGlossary="Pg" GivenGlossaryFormat="Table"
                   GivenTermColumn="Term" GivenKindColumn="Kind" GivenAvoidColumn="Avoid" />
</ItemGroup>
```

`GivenGlossaryFormat` is `Table` (the default, read as a `TableGlossary` reads it) or `Paragraphs`
(term paragraphs, as a `ParagraphGlossary` reads them), and the column properties take what
`TableGlossary`'s column arguments take.

A source generator in `GivenNet.Analyzers` reads the table and emits a class with one `TermHandle`
property per term, carrying the definition as its XML doc comment. `Pg` is a static property that
holds its one instance, and a generated `global using static` brings it into every test file. An
instance, because C# allows no indexer on a static class, which `Pg["guest"]` needs. So `Pg.Guest`
autocompletes, shows its definition on hover, and a misspelled term is a compile error. Property
names are the term in PascalCase (`Markdown glossary` becomes `Pg.MarkdownGlossary`), and a property
reads as the glossary spells the term. A handle offers `.L`, `.S` and `.As("other form")`, the C#
spelling of `.l`, `.s` and the called form.

`Pg["markdown glossary"]` looks a term up by name. The lookup ignores case and reads as spelled, as
`g['markdown glossary']` does, and the analyzer checks a constant name against the file. It is also
the only way to a term that gets no property, which `GIVEN020` reports: two terms whose property
names collide, a name that makes no C# identifier (`3D model`), and one that every object has
already (`Equals`).

**The generator embeds the terms it parsed in the assembly**, with their definitions, sections,
avoided words and lines, and Core builds the report's glossary from them. So a run needs no
`GLOSSARY.md` on disk, and the handles and the report cannot disagree. Because the build runs the
generator, the handles cannot go stale either, and Given.js's `given glossary` command has no
counterpart here.

**The rules are pytest-given's.** Core derives a term's ID as the schema's `GlossaryTerm.id`
describes, resolves definition refs, applies the avoided-word rules and infers kinds from the
stories. The ID matters beyond the report: a citation's `#view=glossary&term=<id>` must name the
same term in a pytest report and a C# report of one glossary. *Builder's call:* the Markdown reader,
Markdig or a small one of our own, as long as the generator and Core share it and it adds no
dependency to the test project that could conflict with the version the tested code uses.

**A code glossary** builds terms where the tests live:

```csharp
public static class Language
{
    public static readonly Glossary Pg = new();
    public static readonly TermHandle Guest = Pg.Actor("Guest", "Person booking accommodation.");
    public static readonly TermHandle Book = Pg.Activity("book", "Reserve a room for a stay.");
}
```

`Pg.Actor`, `Pg.WorkObject` and `Pg.Activity` mirror `actor`, `work_object` and `activity`,
`Pg.Term("foo")` declares a term without a kind, and `Pg.Section("Booking")` groups the terms built
through it, as `g.section(...)` does. `[assembly: GivenGlossary(typeof(Language))]` registers it,
since .NET does not run a static class nobody uses, where pytest-given finds a glossary wherever a
test module constructs one. Each term keeps its source location. One glossary per test project: two,
a Markdown and a code one included, fail the run.

### Stories

A story is a class, so an attribute can name it with `typeof`:

```csharp
public sealed class CheckoutStory() : Story("Checking out",
    Sentence([Pg.Guest, Pg.Places, "an", Pg.Order], name: "place"),
    Sentence(Clause(Pg.Barista, Pg.Brews, Pg.Coffee), Clause(Pg.Barista, Pg.Serves, Pg.Guest)));

[Fact, Scenario("A guest orders a flat white", Stories = [typeof(CheckoutStory)])]
public void Ordering() { … }
```

A named sentence takes its parts as a collection expression, since C# allows no parameter after a
`params` one. An unnamed one takes them bare.

Step pins take `Pin.Of<CheckoutStory>("place")` or `Pin.Of<CheckoutStory>(1)`:
`When("…", pins: [Pin.Of<CheckoutStory>("place")])`. An unknown sentence name raises at the call,
and the analyzer reports a constant one it can read (`GIVEN021`). Stories are found through the
`Stories` and `Pin` attributes of the assembly's scenarios and through
`[assembly: GivenStories(typeof(…), …)]` for stories no scenario names yet.

Core numbers the sentences, writes each scenario's `story_ids` and `pins`, and infers kinds from the
clauses as pytest-given does: position 0 is an actor, odd positions are activities, and even
positions from 2 on are work objects, or actors where the term also appears at position 0. A
declared kind its position contradicts fails the run. Which sentences a scenario covers is no work
of the recorder's: `pytest-given` matches narration against stories when it reads the report.

## Runtime capture

### Finding the current test

Every step call asks the adapter for the current test through one interface:

```csharp
public interface ICurrentTest
{
    // null outside a test: in a shared fixture, a static constructor, a background thread
    // that outlived its test.
    string? Key { get; }
}
```

The adapter also tells Core about each scenario's test as it runs: that it started, with its method,
arguments and label, that its body was reached, that the body ended and how, and that the test
ended, with its outcome, duration and exception.

| | xUnit.net v3 | NUnit | TUnit |
|---|---|---|---|
| The current test | `TestContext.Current.Test.UniqueID` | `TestContext.CurrentContext.Test.ID` | `TestContext.Current`'s test ID |
| Started, with arguments | `INotifyTestLifecycle.OnTestStarting`, before the constructor | `IWrapSetUpTearDown`, before `[SetUp]` | the first step, or `ITestStartEventReceiver` |
| Body reached | `IBeforeAfterTestAttribute.Before` | `ITestAction.BeforeTest` | `ITestStartEventReceiver` |
| Body passed, a later step failed | `IBeforeAfterTestAttribute.After` sees a passed state | the result's `FailureSite` is `TearDown` | the exception wraps an `AfterTestException` |
| Ended | `INotifyTestLifecycle.OnTestFinished` | `IWrapSetUpTearDown`, with the result | `ITestEndEventReceiver` |
| The exception | the first-chance record below | `IWrapTestMethod` catches the body's, the first-chance record has the others | the event's result, the original object |

`ScenarioAttribute` implements the interfaces that sit on a test method.

In an NUnit constructor or `[OneTimeSetUp]` the current context is not null but names the class, so
the adapter's `Key` is null unless the ID is a test's. NUnit also hands an assembly-level
`ITestAction` the whole tree of tests before the first one runs, skipped rows included, each with
its arguments and in the order of the source. The adapter reads the rows from there.

**MSTest** has global hooks, `[GlobalTestInitialize]` and `[GlobalTestCleanup]`, that run around
every test. The context object itself is the key, since it carries no ID, and `TestException` is the
original exception. No hook runs between `[TestInitialize]` and the body, so the adapter tells a
failure in one from a failure in the other by whether the test method is among the exception's
frames.

xUnit calls the lifecycle interfaces on an assembly fixture. The adapter's `.targets` compile a
one-line source file with its `[assembly: AssemblyFixture(…)]` into the test project, so a test
project never wires anything up. NUnit's assembly-level attribute gets there the same way.

**xUnit's exceptions.** xUnit hands out a failure's type names, messages and stack-trace text, never
the exception. So the adapter listens to `AppDomain.FirstChanceException`, which runs on the
throwing thread, where the current test is known. It keeps the exceptions of each running test,
unwraps `TargetInvocationException`, and takes the last one whose type and message match what xUnit
reports. A timeout has none, since xUnit never throws that one, and gets a message without frames.

### Recorders

The Core keeps one recorder per running test, in a `ConcurrentDictionary` keyed by
`ICurrentTest.Key`. It is created when the test starts or by the first step call, whichever comes
first, so constructor steps record wherever the constructor belongs to one test.

The open steps live in an `AsyncLocal<StepNode?>`, where each node points at its parent and never
changes. `Given(...)` sets the slot to a new child node, and disposing its scope sets it back to the
parent. Because .NET restores an `AsyncLocal` at every async method boundary and nodes are never
mutated, concurrent branches inside one step (`await Task.WhenAll(A(), B())`, each opening its own
step) each see the right parent. Their steps append to the shared parent node in the order they
open, under a lock.

A step call from a test without `[Scenario]` records nothing and warns once per test, as
pytest-given's stray step does, through the platform's warning output.

### Outcomes, from the platform

**A test that started** takes its outcome from the adapter:

- `passed` and `skipped` as the framework says, a skip with its reason, which becomes the `reason`
  of the scenario, or of the case in a grouped one.
- `error` for a failure before the body was reached (a constructor, `InitializeAsync`, a before-test
  hook) or after a body that passed (`Dispose`, an after-test hook).
- `failed` for any other failure, a timeout included.

NUnit and MSTest know two results more. An *inconclusive* test is `skipped`, with its message as the
reason. A test with an NUnit *warning* is `passed`, since it ran to its end, and the warning's
message is left out. The platform calls both skipped. *My call.* No framework has a result that maps
to `xfailed`, so none reports it.

**A test that never started** is known only to the platform. `GivenNet.Platform` is one class
implementing MTP's `IDataConsumer` and `ITestSessionLifetimeHandler`, registered through
`CompositeExtensionFactory` so both roles share state. From the `TestNodeUpdateMessage` of a test
whose end the adapter did not report it takes:

- the status: `skipped` (`SkippedTestNodeStateProperty`, with its explanation as the reason), or
  `error` for anything else, such as a class fixture that failed, a TUnit constructor that threw, or
  a run that was stopped (`CancelledTestNodeStateProperty`). Its exception has a message and no
  frames.
- the method, from `TestMethodIdentifierProperty`.

A `TestNode.Uid` is xUnit's *test case* ID, not the ID of the test, and the rows of a theory that
xUnit cannot serialize share one. So the two sides meet on that ID and the display name together. In
TUnit the test ID is the `Uid`. In NUnit it is the test's full name, which the adapter knows too,
and which two equal rows share.

At session finish every scenario's test becomes a case, with an empty step list where it recorded
none, so a scenario that narrates nothing still appears, as in Python. Then Core builds the report.

**Failing the run.** An [authoring error](#authoring-errors), a refused grouping and a lint error
fail the run although every test passed, so the process has to end with a failing exit code. The
extension publishes a failed test node of its own, named *GivenNet report*, for each such run. The
run then exits with 2, and the message shows where failures show. The node counts as one more failed
test in the summary, which a run without such an error does not have. Throwing from the
session-finish handler fails the run too, but as a crash with a stack trace.

### Retries

A retried test records its last attempt, by the schema spec's rule for
[retries](../2026-11-22-language-neutral-schema-design.md#statuses). .NET retries in two ways.

**In a new process.** MTP's retry extension (`--retry-failed-tests`) reruns only the failed tests,
in a new test host process. That process holds a few cases, and a report built from them alone would
lose the rest. So when the retry extension is on, each process leaves its recorded cases in a
staging directory, images included. The next attempt reads them, puts the cases it ran in place of
the earlier ones, and builds the whole report again. Every attempt therefore writes a complete
report, and the last one stands. An authoring error of an earlier attempt still fails the run.

A recorded case is plain data by then: printed cells, rendered text, expressions and the rule 3
verdicts, never an argument object. The staged file is internal to one GivenNet release and carries
no version, as pytest-given's pytest-xdist hand-off carries none. The retry extension gives each
attempt a results directory of its own, `Retries/<run>/<attempt>` below the run's, so the staging
directory is `Retries/<run>`. An attempt's number is in the undocumented environment variable
`TESTINGPLATFORM_DOTNETTEST_ATTEMPTNUMBER`, and without it a process neither stages nor reads. The
default report directory is taken from the run's own results directory, never from an attempt's.

The extension reruns the *GivenNet report* node as it reruns any failed test. The next attempt then
runs no test, builds the report from the staged cases, and publishes the node again if the error is
still there.

MTP also has an experimental hook made for this, `IArtifactPostProcessor`, which gets the files of
every attempt once the last one has ended. It is not the design's basis, because it is handed
the run's exit code already settled, so a refused grouping could not fail the run, and because its
API may still change. *My call.*

**In the same process.** MSTest's `[Retry]` reports each attempt with a `RetryAttemptProperty`, and
the extension ignores a result that a later attempt supersedes. A retry attribute that reruns a test
inside one process, such as xRetry's `[RetryFact]` or the `[Retry]` of NUnit and TUnit, reuses the
test's key. Each attempt starts the test anew, and a test that starts again empties its recorder
first, its authoring errors excepted. TUnit starts the test only after its constructor and hooks, so
there a new attempt shows by `CurrentRetryAttempt`.

### Several test projects

`dotnet test` on a solution runs each test project as a process of its own, in parallel, and each
writes a report of its own, into a directory named for its assembly. Nothing merges them.

**A project with several target frameworks** also runs as one process per framework, all of one
assembly name. Its reports go one level deeper, `<assembly>/<framework>/report.json`, so they do not
overwrite each other. The build knows whether the project sets `TargetFrameworks` and writes the
extra level into the settings file (see [Running it](#running-it)).

One report for the solution would need a step after the last process, and one glossary across
projects that each declare theirs. MTP's experimental `IArtifactPostProcessor` offers such a step to
`dotnet test`. A document cites one project's report at a time, and `pytest-given delta` compares
one project's report with its earlier one. *My call*, the same as Given.js's one report per Vitest
project. See [Open questions](#open-questions).

### Tracebacks

The C# side builds `ErrorInfo` from the `Exception` object, never from stack-trace text: .NET
localizes the "at … in …:line N" wording, so parsing it would break on a German runtime.

- **Frames** come from `new StackTrace(exception, fNeedFileInfo: true)`, one `TracebackFrame` per
  frame with file information. `code` is the frame's source line, read from the file, which is on
  disk while tests run. Paths go through the same relativization as source locations.
- **`func`** is the method as written in the source. An `async` method's frame is its state
  machine's `<Buy>d__3.MoveNext`, and a lambda's is `<Buying>b__0`, so both are resolved to the
  method they belong to. Under .NET 11's Runtime Async an `async` method's frame names the method
  itself.
- **The runner's own frames** at the end of the trace, below the test method, are internal.
- **`is_internal`** is true for frames in the `GivenNet`, `Xunit`, `NUnit`, `TUnit`, `System`
  and `Microsoft` namespaces, and for methods marked `[StackTraceHidden]`.
- **`message`** is the exception's `Message`. xUnit's assertion exceptions put the expected and
  actual values into it below a first line that says what failed, so for those
  (`IAssertionException`) it is the first line alone, the headline the schema asks for. The same
  holds for NUnit's `AssertionException`, whose first line is the assertion's source text.
- **`error_tail`** is `ExceptionType: message`, with the whole `Message`, so the values show below
  the frames.
- **Further errors.** xUnit's `Assert.Multiple` throws one exception carrying several failures, and
  an `AggregateException` may hold several too. The first becomes the error and the rest its
  [`further`](../2026-11-22-language-neutral-schema-design.md#further-errors).
- **Causes** come from `InnerException`, root first, as pytest prints chained exceptions. The
  connector reads "The exception above caused the one below." `TargetInvocationException` and a
  single-child `AggregateException` are unwrapped first, since they only record how the exception
  traveled.

### Source locations, identities, suites and slugs

Every source location is a path relative to the source root, POSIX-separated, plus a line, exactly
what `SourceLocation` holds. The C# compiler bakes absolute paths into `[CallerFilePath]` values,
and a deterministic CI build maps them through `PathMap` to `/_/…`. The report writer handles both:

- A path under a `PathMap` target is relative already: the writer strips the target prefix. A stack
  frame's file name is mapped the same way, so reading a frame's source line puts the source root
  back in place of the prefix.
- Any other path is made relative to `GivenSourceRoot`, an MSBuild property. It defaults to the
  repository's `SourceRoot` item, which the SDK finds in a Git worktree too, together with the
  prefix it is mapped to. Outside a repository it is the project's directory.

The identity fields take what a .NET developer already sees:

| Field | Value | Example |
|---|---|---|
| `id` | The test method's fully qualified name, what xUnit's `--filter-method` takes. A nested class reads `Outer+Inner`, as .NET writes it. | `Shop.Tests.CoffeeTests.Paying` |
| `case_identity.id` | The case ID (see [Theories and parameter tables](#theories-and-parameter-tables)). | `2, true` |
| `case_identity.node_id` | Built from `id` and the case ID, since two rows with equal values share a display name. | `Shop.Tests.CoffeeTests.Paying[2, true]` |
| `suite` | The namespace's segments, then the class, then each nested class. | `["Shop", "Tests", "CoffeeTests"]` |
| `slug` | The class and method: see below. | `CoffeeTests/Paying` |

Reading a report refuses two scenarios with one identity, so two situations in C# need care:

- **An inherited test** runs once per derived class. Its `id` names the class that ran, not the one
  that declares the method.
- **Overloaded test methods**, where the framework allows them, share a name. Each overload gets its
  parameter types appended: `…CoffeeTests.Paying(Int32)`. *My call.*

**Slugs** are `<Class>/<Method>`, with every character a fragment cannot hold as written folded to
`-`. Letters and digits of every script stay. A nested class gives its innermost name. A per-case
scenario appends `-<case ID>`, folded the same way. Core makes them unique after grouping, by the
escalation the schema spec's [Slugs](../2026-11-22-language-neutral-schema-design.md#slugs)
describes: scenarios that share a slug take the suite segments above their class as a prefix,
innermost first, until they differ. An ordinal over their sorted identities is the last resort.

**Order.** Readers keep the order the JSON lists, and xUnit runs classes in parallel and orders
tests itself, so the order results arrive in means nothing. Scenarios are listed by source file and
line. A theory's `[InlineData]` cases are listed in the order of the attributes. xUnit tells no
position for the rows of other data attributes, so those are listed by case ID, numbers compared as
numbers. The order also decides which passed case is grouping's
baseline and how duplicate case IDs are numbered, so two runs of one suite write the same report.

## The report

At session finish Core writes `report.json`, with the published schema's URL as `$schema`, and the
images its attachments name in `report.json.attachments/`, laid out as pytest-given's
[image attachments](../2026-11-27-image-attachments-design.md#writing) are.

`metadata.tools` names:

| Role | Name | Version |
|---|---|---|
| `language` | `C#` | The language version the project compiled with, `null` where the build does not state one. |
| `runtime` | `.NET` | The runtime the tests ran on. |
| `runner` | `xunit.v3`, `NUnit`, `TUnit`, `MSTest` | The framework's. |
| `recorder` | `GivenNet` | The packages'. |

It names no `builder`, since the recorder built the report. The delta's version warnings compare the
runtime, the runner and the recorder already, so a delta across a .NET, GivenNet or xUnit upgrade
says so.

The rest of `metadata` follows the pytest recorder's:

- **`project`** is the source root directory's name, as pytest-given takes the rootdir's. It fills
  `{project}` in a source-link template. The `GivenProject` MSBuild property overrides it.
- **`title`** is the `GivenTitle` property, or the assembly's name, which tells a solution's reports
  apart.
- **`report_url`** is the `GivenReportUrl` property.
- **`commit_sha`** comes from the CI variables pytest-given reads (`GITHUB_SHA`, `CI_COMMIT_SHA`,
  `BUILDKITE_COMMIT`), then `git rev-parse HEAD`, and is `null` outside a Git checkout.

The packages document the lowest `pytest-given` that reads the reports they write: 0.7.0, or 0.8.0
for a report with images. A release that writes another v1 addition raises it.

Nothing in pytest-given changes for this design.

## The narration lint

The lint has two halves, as in Given.js: the rules that need the built report run in Core, and the
rules that read a step body's syntax are Roslyn analyzers.

### Runtime rules

`missing-phase`, `tag-shadows-term`, `avoided-word`, `unresolved-definition-ref` and the opt-in
`dead-term` run on the built report, with pytest-given's names and defaults and with messages in C#
spellings. An ignore entry that matches nothing is a `stale-ignore` error.

- **Off by default.** `--given-lint`, or `GIVEN_LINT=true`, turns them on for a run,
  `GIVEN_LINT=false` turns them off, and a `given` section of MTP's `testconfig.json` for the
  project. That section also holds what `given_lint_rules` and `given_lint_ignore` hold. *Builder's
  call:* its keys.
- **An error finding fails the run** after the report is written (see
  [Outcomes, from the platform](#outcomes-from-the-platform)).
- **The report is the same** with the lint on or off.

### Analyzers

The rules that read a step body's syntax read Python's AST, so for C# they become Roslyn analyzers
in `GivenNet.Analyzers`, reported in the IDE and at build. They are configured the .NET way, through
`.editorconfig` severities and `#pragma warning disable`, which replaces `given_lint_ignore` for
these rules.

| Id | Severity | Rule |
|---|---|---|
| `GIVEN001` | error | A step scope held by a `using` declaration, or by nothing, instead of a `using` block. |
| `GIVEN002` | error | A `when` or `then` step in a constructor, `InitializeAsync` or a before-test hook. |
| `GIVEN003` | error | A step of one phase nested lexically inside a step of another. |
| `GIVEN004` | warn | `[Scenario]` on a method with no test attribute of a known framework. |
| `GIVEN010` | error | A placeholder in an attribute string that names no parameter of the method, holds anything but a bare identifier, or words a parameter that is no `bool` by phrases. |
| `GIVEN011` | error | A term token or `Pg["…"]` lookup naming no glossary term. |
| `GIVEN012` | error | An alignment component in a step's interpolated text. |
| `GIVEN013` | warn | Step text built by concatenation or `string.Format` in a `[Theory]`. |
| `GIVEN020` | warn | A glossary term that gets no handle property, because its name collides or makes no C# identifier. |
| `GIVEN021` | error | A constant pin naming no sentence of its story. |
| `GIVEN101` | error | `empty-step`: a step body with no statement that does anything, or, for `when` and `then`, only an `Attach` call. |
| `GIVEN102` | error | `then-without-check`: a `then` with no checking call. |
| `GIVEN103` | warn | `conditional-check`: a `then` whose checks all sit under an `if`, a loop, a `switch` or a `catch`. |
| `GIVEN104` | warn | `check-outside-then`: a checking call inside a `given` or `when`, the `WhenThen` body excepted. |
| `GIVEN105` | warn | `action-in-then`: no `when` performs an action, and a `then` folds it into its check. |
| `GIVEN106` | warn | `unused-interpolation`: a hole naming a local or parameter the step's body never uses. |

A *checking call* is a call on `Assert`, a call whose name starts with `Assert`, `Verify` or
`Should` (Shouldly, FluentAssertions, AwesomeAssertions), or `Assert.Throws`-style calls passed as a
`WhenThen` body. `given_check_methods` in `.editorconfig` extends the list. The `GIVEN1xx` rules
carry the Python rule's name in their title, so the lint documentation stays one catalog.

## Running it

```
dotnet test --given-output --given-formats html
```

Outputs are opt-in, as with pytest-given: a bare `dotnet test` writes nothing. The MTP extension
adds:

- **`--given-output [DIR]`** writes the report JSON. `DIR` defaults to `given` in MTP's results
  directory, and each test project writes to `<DIR>/<assembly>/report.json`, so the projects of a
  solution never overwrite each other's (see [Several test projects](#several-test-projects)).
- **`--given-formats html,md`** also renders the report beside the JSON, through pytest-given.
- **`--given-lint`** turns the runtime lint rules on.

`GIVEN_OUTPUT`, `GIVEN_FORMATS` and `GIVEN_LINT` set the same for one run, and a command-line option
wins over its variable. They are the way to run a solution where only some test projects use
GivenNet: an MTP application refuses an option it does not know, so `--given-output` would fail the
others.

The .NET 10 SDK's `dotnet test` passes extension options on without a `--` once `global.json` names
Microsoft.Testing.Platform as the test runner, and then every test project of the solution has to
run on MTP. The .NET 11 SDK also takes the runner from `DOTNET_TEST_RUNNER`.

`dotnet run --project <tests> -- --given-output` works without that setting. An xUnit project then
needs `UseMicrosoftTestingPlatformRunner`, since `dotnet run` otherwise starts xUnit's own runner,
which knows no such option. The adapter's `.props` sets it, unless the project does. NUnit and
MSTest projects turn the platform on themselves, with `EnableNUnitRunner` or `EnableMSTestRunner`
and an `OutputType` of `Exe`.

A project that always writes its report sets the options in `testconfig.json`, whose
`commandLineOptions` section MTP reads as if they were typed.

A relative `DIR` is resolved against the directory `dotnet test` was started in, which every test
project of a solution runs in.

Settings that belong to the build (`GivenSourceRoot`, `GivenProject`, `GivenTitle`,
`GivenReportUrl`) are MSBuild properties. The build writes them to a settings file beside the test
assembly. An assembly attribute would put the machine's absolute paths into the assembly, which a
deterministic build must not contain. *My call.*

### Running pytest-given

The pytest-given that renders a report is pinned by version and hash, as [Given.js pins
it](https://github.com/nwilbert/given-js/blob/main/docs/specs/2026-11-22-typescript-integration-design.md#running-it).
GivenNet ships [the same
script](https://github.com/nwilbert/given-js/blob/main/packages/core/pytest-given/pytest-given.py)
with its uv lock, and runs it with

```
uv run --frozen --no-build --script pytest-given.py report …
```

- **`uv run` checks every package against the lock's hashes.** `uvx` takes hashes without checking
  them, so it is no substitute. `--no-build` keeps uv from building a source distribution, whose
  build dependencies the lock does not hold.
- **The script pins one pytest-given**, the release GivenNet was tested with. A user gets another
  only with a new GivenNet.
- **`PYTEST_GIVEN_COMMAND` names another command**, split on spaces outside quotes. It serves an
  offline mirror, a container or a pytest-given that is already installed.
- **A command that cannot start is a warning**, never a failed test run. It says to install uv and
  prints the `dotnet given report …` line that renders the JSON by hand. The JSON is written either
  way.
- **Where the script lives.** The platform package's `.targets` copies the script and its lock into
  the test project's output directory, so `dotnet test --no-build` and a published test directory
  find it. `GivenNet.Tool` carries its own copy of the same two files.

**`dotnet given report`, `citations` and `delta`** run pytest-given's commands of those names the
same way, with the arguments as written. A user therefore types no unpinned `uvx pytest-given`.
`GivenNet.Tool` is installed as a local tool, so `.config/dotnet-tools.json` pins it beside the
packages.

**Updating the lock.** The script holds back a dependency released in the last 7 days
(`exclude-newer`), pytest-given itself excepted, so a compromised release has time to be found.
After the pin moves, `uv lock --script <script>` rewrites the lock, `--upgrade` also moves
pytest-given's dependencies, and CI runs `uv lock --check`. A nightly workflow runs `uv audit` on
the lock, and so does the release workflow before it publishes. An advisory is fixed with `uv lock
--upgrade-package <name>` and a GivenNet release, since users get a lock only with one.

## Repository and testing

The C# code lives in a repository of its own, and this spec moves there when it is created, as
Given.js's did. One solution holds a project per box of the [Architecture](#architecture). Its CI
runs on Linux, Windows and macOS.

**Target frameworks.** The packages target `net10.0`, which .NET 11 projects use as well. .NET 8 and
9 left support in November 2026, and .NET 10 and 11 are both supported until November 2028. The
analyzers target `netstandard2.0` and the compiler version of the first .NET 10 SDK, since an older
compiler loads no analyzer built for a newer one. CI runs the tests on .NET 10 and .NET 11, and on
.NET 11 once more with Runtime Async on. *My call.*

- **Golden reports.** The coffee shop and hotel booking examples, ported to xUnit, write their
  reports into `examples/`. The committed JSON is compared without the fields every run rewrites
  (timestamps, durations, versions), and the Markdown that `pytest-given report` renders from it
  makes a change's effect readable in review.
- **The contract.** Every golden report is validated against the published `report-v1.schema.json`
  and then read by `pytest-given report` twice: the pinned release, and pytest-given's main branch.
  The second run shows a reader change before it is released.
- **Grouping and the glossary** have unit tests that follow pytest-given's, rule by rule, so the
  recorders can be compared case by case.
- **Unit tests** cover the handler, the recorder, the report writer and the analyzers (Roslyn's
  analyzer test harness), with no test framework involved.
- **End-to-end tests** run the example suite under every supported framework and compare the reports
  with the committed ones. A suite with a flaky test runs under `--retry-failed-tests`, and its
  report must equal that of a run where the test passes at once.
- **Packed packages.** A test packs the packages, restores them into a project outside the solution
  and runs the example suite there. Only this sees the `.props` and `.targets` that register the
  platform extension and copy the pytest-given script.
- **Self-report.** The C# library's own tests are narrated with GivenNet, as the Python suite
  narrates itself.

**Dependencies.** Every restore is locked and checked by hash: each project commits its
`packages.lock.json`, and CI restores with `--locked-mode`. A version is taken only once it is 7
days old. The .NET 11 SDK holds `dotnet package add` and `update` to that through
`minPublishAgeHours` in `nuget.config`. A restore does not enforce it for the exact versions and
transitive packages, so a CI check compares the lock files with the publish dates. NuGet's audit
fails the build on an advisory.

**Releasing** follows Given.js: a workflow started by hand publishes through NuGet's Trusted
Publishing, with no stored key. It only stages the packages, and each goes live when its owner
promotes it on nuget.org. [Spike 12](#spikes) checks that the two work together.

**Skills.** pytest-given's skills say `pytest` and Python spellings throughout, so GivenNet ships
its own, one for each of pytest-given's five, in `GivenNet.Tool`. `dotnet given skills install`
copies them into `.claude/skills`, and `--check` reports drift, as `pytest-given skills install`
does.

## Phases

1. **Spikes**, in throwaway projects (below). Done but for the last, which the release answers.
2. **MVP.** Core, the xUnit adapter and the platform extension. Steps in both shapes, the handler
   with values, phrase specs and `Literal`, `Attach` with images, `[Scenario]` with tags, theories,
   grouping, unique slugs, retries and the report writer. Term refs through `Pg["guest"]` against a
   Markdown glossary, whose terms the source generator embeds. `--given-output`, `--given-formats`
   and the locked pytest-given.
3. **The glossary and setup.** A generated property per term, code glossaries, `[GivenFixture]`,
   `[Given]` parameters, and the `GIVEN0xx` analyzers.
4. **Stories.** Stories, pins and kind inference, with `GIVEN021`.
5. **Lint and polish.** The runtime rules, the `GIVEN1xx` analyzers, `GivenNet.Tool` and the skills.
6. **NUnit**, then TUnit, then MSTest once its `TestContext.Current` is stable.

## Spikes

Run on 2026-12-30 under Windows, with MTP 2.5.3: xUnit 4.0.4 on the .NET 10.0.405 and 11.0.101 SDKs,
TUnit 1.96.0, NUnit 5.0.0 with its adapter 6.4.0, and MSTest 4.5.3 on the first alone. Spikes 9 and
10 ran under xUnit only, so each later adapter repeats them.

1. **Correlation.** *Done.* A `TestNode.Uid` is xUnit's `TestCase.UniqueID`, not its
   `Test.UniqueID`, and rows that xUnit cannot serialize share one. TUnit's test ID is the `Uid`.
   See [Outcomes, from the platform](#outcomes-from-the-platform).
2. **The exception object.** *Done.* The failed state carries an exception made by the framework,
   with no frames, under every framework. The first-chance record finds the original under xUnit,
   for synchronous and `async` bodies, constructors, `InitializeAsync` and `Dispose`. TUnit's end
   event hands it over.
3. **The current test in setup.** *Done.* It is set in xUnit's constructor and `InitializeAsync`, in
   TUnit's constructor and before-test hooks, and not in an xUnit class fixture.
4. **The handler.** *Done*, with C# 14 and C# 15. `CallerArgumentExpression` gives each hole's
   source text. An interpolated string whose holes are all constants still goes through the handler.
   A hole with an alignment component does not compile. An `await` inside a hole does, with a
   plain-struct handler. The four delegate overloads of a step resolve as intended, `async` lambdas
   included.
5. **Arguments and row order.** *Done.* `IXunitTest.TestMethodArguments` holds the very objects the
   method receives. `INotifyTestCaseLifecycle` hands over a skipped row's, unless xUnit cannot
   serialize the theory's rows. Nothing tells a row's position (see
   [Source locations, identities, suites and slugs](#source-locations-identities-suites-and-slugs)).
6. **Paths.** *Done.* With `ContinuousIntegrationBuild`, `[CallerFilePath]` and a stack frame's file
   name both start with `/_/`, in a worktree too, and the `SourceRoot` item names the prefix and the
   directory.
7. **Auto-registration.** *Done* from a project file: a `TestingPlatformBuilderHook` item registers
   the extension under all four frameworks, and its options work under `dotnet test`, from
   `testconfig.json`, and under `dotnet run` once xUnit's entry point is the platform's. The
   packed-packages test covers the item in a package.
8. **Errors.** *Done.* Under xUnit every exception that is no assertion is an error state, from the
   body too. Under TUnit a failed assertion is one as well. So the adapter tells `error` from
   `failed` by whether the body was reached and how it ended.
9. **Retries.** *Done.* See [Retries](#retries). `[RetryFact]` reuses the test's key and gives each
   attempt a new instance.
10. **Failing the run.** *Done.* A failed node fails the run and shows its message, also when the
    retry extension reruns it. See [Outcomes, from the platform](#outcomes-from-the-platform).
11. **Runtime Async.** *Done.* An `AsyncLocal` behaves the same with it on and off, through `await`
    and `Task.WhenAll`. A stack frame names the `async` method itself.
12. **Staged publishing.** Open. Does `dotnet package stage push` take the short-lived key that
    Trusted Publishing hands out? NuGet's documentation does not say. The first rehearsed release
    answers it.
13. **NUnit and MSTest.** *Done.* Under NUnit the current test is set in `[SetUp]`, the body,
    `[TearDown]` and across `await`, and in the constructor only with an instance per test. The
    body's exception reaches a command wrapper as the original object, and a failure in `[SetUp]`
    shows in the first-chance record. `[Retry]` keeps the test's ID. Under MSTest the current test
    is set from the global initializer to the global cleanup, constructor included. A failed cleanup
    shows a passed outcome in the global cleanup and a failed result. After a constructor that
    threw, the global cleanup does not run.

## Risks

- **Extensibility churn.** xUnit 4.0 broke many extensibility APIs, and the lifecycle interfaces the
  adapter uses are new in it. Each adapter stays a few small classes, and its tests run against the
  oldest and newest supported version of the framework.
- **First-chance exceptions** are undocumented as a way to a test's failure. Where none matches, the
  error keeps xUnit's message and loses its frames.
- **Another implementation of grouping and the glossary.** The C# rules can drift from
  pytest-given's: a table pytest-given would refuse, or a term ID derived differently. The tests
  follow pytest-given's rule by rule, and reading a report refuses what the schema can see, such as
  repeated column IDs or equal slugs. A table that misleads within a valid shape is what no reader
  catches.
- **Two glossary parsers.** A project whose Python and C# suites share a `GLOSSARY.md` is where a
  disagreement between the readers would show, as one term with two IDs.
- **Version skew** between a NuGet release and a PyPI release. A report that uses a v1 addition
  needs a `pytest-given` that knows it. The pinned script keeps the two in step, and a
  `PYTEST_GIVEN_COMMAND` that names an older one fails with pytest-given's own message.
- **Native AOT.** TUnit and xUnit 4 can both run AOT-compiled, where reading attributes by
  reflection at session finish may be trimmed away. xUnit's AOT packages also replace `IXunitTest`
  and `ITraitAttribute`, which its adapter uses, with interfaces of their own. The generator can
  emit the scenario metadata as a table instead. Not in the MVP.

## Open questions

- **The name.** Proposed: *Given.NET* for the project, `GivenNet` for the package IDs and the
  namespace, `given-net` for the repository. The ID is free on NuGet. A dotted `Given.…` namespace
  is ruled out, since `Given("…")` then fails to compile: C# finds the namespace before the method.
  The IDs `Given`, `Given.NUnit` and `Given.MSTest` also belong to another BDD framework. The test
  framework is named by the adapter's package alone.
- **One report for a solution.** `dotnet given merge` could join the reports of several test
  projects that share one glossary, since no theory spans two of them. An `IArtifactPostProcessor`
  could do the same at the end of `dotnet test`, once its API is stable. Worth it only if users ask.
- **NUnit before TUnit.** By use: 45% of the .NET developers who write unit tests named NUnit in
  JetBrains' 2025 survey, 48% xUnit and 16% MSTest, while TUnit has about 11 million downloads
  against NUnit's 780 million. TUnit is the cheaper adapter, so the order turns around if effort
  matters more.
- **A shared conformance corpus.** Given.js asks for one too: report JSON files that pytest-given's
  readers accept or refuse, and grouping cases with their expected tables. With three
  implementations of the rules, it would replace comparing the test suites by hand.

## Left to the builder

- The Markdown reader (see [Glossary](#glossary)).
- The keys of the `given` section in `testconfig.json`.
- How grouping lays out its comparison.
