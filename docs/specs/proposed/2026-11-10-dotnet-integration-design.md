# .NET Integration — Design Spec

> **To be rewritten.** The report JSON is now the interface for other languages, and each
> recorder lives in its own repository and builds its report itself. This spec's capture file,
> `pytest-given ingest` and repository layout no longer hold. See
> [Other languages](../2026-11-22-language-neutral-schema-design.md#other-languages).
>
> For how the recorder runs pytest-given, replace the `uvx` default under [Running it](#running-it)
> with what Given.js does: see *Running it* in
> [its spec](https://github.com/nwilbert/given-js/blob/main/docs/specs/2026-11-22-typescript-integration-design.md#running-it)
> and [the script it ships](https://github.com/nwilbert/given-js/blob/main/packages/core/pytest-given/pytest-given.py).
> `uv run` runs that script against a uv lock, which pins pytest-given and its dependencies by
> version and hash. `uvx` would not check the hashes. Check there too how the lock holds back
> new dependency releases, how it is updated and audited, and how a user names another command.

## Goal

Let C# test suites narrate scenarios the way pytest-given suites do: given/when/then blocks inline
in ordinary test bodies, step text with typed values and term refs, parametrized tests merged into
one scenario with a parameter table, a glossary and stories. The C# side only *captures*. Grouping,
glossary resolution, kind inference, the runtime half of the narration lint, citations and every
renderer stay in Python, reached through a new `pytest-given ingest` command.

## Intent

A pytest-given report reads the same whatever produced it, so the report is the product and the
pytest plugin is one way to feed it. .NET teams have code-first BDD tools (LightBDD, BDDfy) and a
Gherkin tool (Reqnroll), but none narrates plain test bodies inline, and none carries a glossary,
stories, parameter tables or citations. A thin C# capture layer opens all of that to them at the
cost of one cross-language contract, the capture file.

Keeping the C# side thin is the point. Grouping is the hardest code in this repository, and two
implementations of it would drift. So the capture file holds exactly what pytest-given's own
capture holds before `group_parametrized` runs, and everything downstream is shared.

This design builds on the [language-neutral report schema](../2026-11-22-language-neutral-schema-design.md),
which lands first. It gives scenarios and cases explicit identity fields instead of pytest node IDs,
a `suite` of segments, recorder-written slugs, semantic placeholder fields and printed parameter
cells, so nothing below has to imitate pytest's syntax.

## Goals, non-goals, anti-goals

**Goals**

- A C# authoring surface that feels native: attributes for scenario metadata, `using` blocks for
  steps, interpolated strings for step text, typed glossary handles with IntelliSense.
- First-class support for xUnit.net v3 (4.x), the most widely used .NET test framework, with an
  adapter seam small enough that TUnit and MSTest each cost one class.
- Parametrized tests (`[Theory]` with `[InlineData]`, `[MemberData]`, `TheoryData<…>`) merged into
  one scenario with a parameter table, under the same rules pytest-given applies.
- The static half of the narration lint (the rules that read a step body's syntax) as Roslyn
  analyzers, so findings show in the IDE as the author types.
- `pytest-given ingest` turns one or more capture files into the normal report JSON, HTML or
  Markdown, with the same flags as `pytest-given report`.

**Non-goals**

- F# and VB. Their string interpolation offers no handler hook, so typed step text is out of reach.
- NUnit at first. It reaches Microsoft.Testing.Platform only through the VSTest bridge, and its
  `TestContext` model differs the most. The adapter seam leaves the door open.
- VSTest. The integration requires Microsoft.Testing.Platform (MTP), which the .NET 10 SDK's
  `dotnet test` runs natively and which xUnit v3, TUnit and MSTest all host.
- Gherkin feature files.
- Java and Kotlin, which the [JVM integration](2026-11-22-jvm-integration-design.md) designs on
  the same capture file and `ingest`, and TypeScript, which
  [Given.js](https://github.com/nwilbert/given-js/blob/main/docs/specs/2026-11-22-typescript-integration-design.md)
  designs in a repository of its own.

**Anti-goals**

- Re-implementing grouping, glossary resolution, kind inference or rendering in C#.
- A second report format. The capture file is an input to `ingest`, never something a viewer or a
  citation reads.
- Weaving or IL rewriting. Everything works through public compiler features and test-framework
  extension points.

## The .NET test landscape, and where to hook in

pytest gives pytest-given one host with hooks for everything: collection, per-test setup, the
call, the outcome and session finish. .NET splits that across two layers.

- **The test framework** owns discovery, the per-test lifecycle and the *current test*:
  xUnit.net's `TestContext.Current`, TUnit's `TestContext.Current`, MSTest's `TestContext`.
- **Microsoft.Testing.Platform** owns the process: command-line options, the session lifetime and a
  message bus that carries every test result (`TestNodeUpdateMessage`) to in-process extensions.
  xUnit v3 hosts MTP natively (v2 of the platform since xUnit 4.0, August 2026), TUnit is built only
  on MTP, and MSTest 4 runs on it too.

**xUnit.net v3 is the first target.** It is the most widely used framework and the usual pick for
new projects, and its v3 line added the two things this design needs: `TestContext.Current` to
reach the running test from anywhere, and native MTP hosting. **TUnit is the second target**: it
is the modern, source-generated challenger with a `TestContext.Current` of its own, so it costs one
adapter class. MSTest follows the same pattern later.

**The design hooks into both layers, each for what only it can answer.** The framework adapter
answers "which test is running, with which arguments?". The MTP extension answers "how did each
test end, and when does the session finish?". No framework-specific results API is used, so most
of the integration is shared across frameworks.

## Architecture

```
 C# test project                                        Python (unchanged downstream)
┌──────────────────────────────────────────────┐
│ GivenNet.Core        steps, StepText handler,│
│                      recorder, capture writer│
│ GivenNet.Xunit       ICurrentTest over       │       pytest-given ingest *.capture.json
│                      TestContext.Current     │──────▶  read + validate capture
│ GivenNet.Platform    MTP extension: options, │ JSON     group_parametrized
│                      results, session end    │          resolve glossary, infer kinds
│ GivenNet.Analyzers   lint rules, glossary    │          runtime lint rules
│                      source generator        │          emit_sinks → JSON / HTML / MD
└──────────────────────────────────────────────┘
```

Package names are working names. `Given` alone is too generic for a NuGet id and collides with the
static `Given(...)` method, so the namespace is `GivenNet` (see [Open questions](#open-questions)).

`GivenNet.Core` depends on no test framework. `GivenNet.Xunit` and `GivenNet.TUnit` each reference
Core and their framework. `GivenNet.Platform` references Core and
`Microsoft.Testing.Platform` and registers itself through a `TestingPlatformBuilderHook` in the
package's `.props`, so a project gets it by referencing the adapter, which depends on it.
`GivenNet.Analyzers` ships inside the Core package as an analyzer asset.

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
| `@scenario(Template('… {col} …'))` | `[Scenario("… {col} …")]`: an attribute string is always template-shaped |
| `with given(t'… {x} …'):` | `using (Given($"… {x} …")) { … }` |
| `when_then(w, t)` + `pytest.raises` | `WhenThen(w, t, () => Assert.Throws<E>(…))` |
| `attach(label, content)` | `Attach(label, content)` |
| `@pytest.fixture` + `@given('label')` | `[GivenFixture("label")]` on a fixture class, or a `Given` block in the constructor |
| `Annotated[str, given(Template('{x}'))]` | `[Given("… {x} …")] string x` on a theory parameter |
| `@when(Template('I insert {amount}'))` helper | a helper whose body is `using (When($"I insert {amount}")) …` |
| `g['Guest']`, `.l`, `.s`, `g['x']('other')` | `Pg.Guest`, `.L`, `.S`, `Pg.X.As("other")`, or `Pg["Guest"]` |
| `story(title, [sentence(…)])` | a class deriving from `Story` |
| `pins=[story['name']]` | `[Pin<CheckoutStory>("name")]`, `pins: [Pin.Of<CheckoutStory>("name")]` |
| `-m pytest_given` | `--filter-trait "given=scenario"` |

### Scenarios

`[Scenario(title)]` marks a test for the report. It sits next to the framework's own test
attribute (`[Fact]`, `[Theory]`, `[Test]`) rather than replacing it, so every framework feature
(`Skip`, `Timeout`, `Explicit`, data attributes) keeps working unchanged. Each adapter ships its own
`ScenarioAttribute`, deriving from Core's, because each framework marks tests its own way: the
xUnit one implements `ITraitAttribute` and adds the trait `given=scenario`, so
`--filter-trait "given=scenario"` selects the scenarios as `-m pytest_given` does.

Named arguments: `Tags` (`string[]`), `Stories` (`Type[]`, each deriving from `Story`),
`GroupCases` (`bool`, default `true`). Pins take their own attribute, `[Pin<TStory>("name")]` or
`[Pin<TStory>(3)]`, repeatable, because an attribute argument cannot hold a sentence handle.
`[NoPins]` states the scenario's own pins as empty, as `pins=[]` does.

The scenario's source location comes from `[CallerFilePath]` and `[CallerLineNumber]` on the
attribute's constructor, which the compiler fills at the attribute's position, the same trick xUnit
v3's `FactAttribute` uses for its own source information.

**Attribute strings are template-shaped.** An attribute argument must be a compile-time constant,
so a title cannot hold a typed handle. Titles, `[GivenFixture]` labels and `[Given]` parameter
labels therefore read the `Template` grammar from a constant string:

- `{name}`, `{name:format}` is a placeholder naming a theory parameter, filled per case. Bare
  identifiers only, as with `Template`.
- `{name:true phrase|false phrase}` words a Boolean, as in Python.
- `{@Term}`, `{@Term.l}`, `{@Term.s}`, `{@Term.l.s}` and `{@Term:other form}` are term refs, resolved
  against the glossary.
- `{{` and `}}` are literal braces.

The analyzer checks every placeholder against the method's parameters and every term token against
the glossary at compile time (rules `GIVEN010` and `GIVEN011` below). A title that combines a term
ref with a per-case value is allowed in C#, unlike Python: Python's restriction comes from
evaluating t-string titles at import time, and a constant template has no such moment.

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

**The using declaration is rejected.** `using var _ = When(...);` would hold the step open to the
end of the method, nesting every later step inside it. The analyzer reports it as an error
(`GIVEN001`), and the runtime catches what slips through: the next `Then` would nest inside a
`When` and raise.

**Nesting follows Python's rules.** A step may nest inside a step of the same phase, and a step of
another phase raises `GivenException`, which fails the test. A scope disposed out of order (an
outer step closing while an inner one is open) raises too. Disposing a scope twice does nothing.

**`WhenThen(whenText, thenText, body)`** records a `when` around the body and a sibling `then` once
the body returns normally, the C# shape of `when_then`. The delegate form makes "the body exited
cleanly" trivial to detect, which a `using` block's `Dispose` cannot do.

**`Attach(label, content)`** attaches to the innermost open step. A `string` is stored as text,
anything else serialized with `System.Text.Json` as `json`. Called with no step open, it raises.

### Step text: the `StepText` handler

Every step method takes its text as `StepText`, a type marked `[InterpolatedStringHandler]`. That
compiler feature, available since C# 10, is the exact counterpart of Python's t-strings: for
`$"I pay {euros:0.00} €"` the compiler calls `AppendLiteral("I pay ")`, then
`AppendFormatted(euros, "0.00")`, then `AppendLiteral(" €")`, instead of building a string. Each
call becomes one narration part.

- **`AppendLiteral(string)`** records a `NarrationLiteral`.
- **`AppendFormatted<T>(T value, string? format = null, [CallerArgumentExpression(nameof(value))] string expression = "")`**
  records a `NarrationValue` with the rendered value and the hole's source text as `expression`.
  The format string goes into the capture as the part's capture-only `format_spec`, where it keys
  the case's `renderings` (see [Theories and parameter tables](#theories-and-parameter-tables)),
  and never reaches the report. `conversion` stays empty, as C# has none.
  `CallerArgumentExpression` on an `AppendFormatted` parameter is established practice
  (structured-logging handlers name their placeholders this way). It gives the expression text
  pytest-given matches against parametrize columns.
- **`AppendFormatted(TermHandle)`** records a `NarrationTermRef`.
- **A Boolean phrase spec** (`{served:is served|is refused}`) is handled by the handler itself,
  since `bool` has no format strings. It records the part's `phrases`, which the report keeps. A
  non-`bool` value with a phrase spec raises, as in Python.
- **Alignment** (`{x,10}`) does not compile: it pads for a monospaced console and has no meaning in
  a narrated sentence, so `StepText` has no `AppendFormatted` overload that takes one. The
  compiler's error names only the missing overload, so the analyzer reports the hole as well
  (`GIVEN012`), with the fix.
- **Every hole is evaluated.** The handler's constructor takes no `out bool` parameter and its
  `Append` methods return `void`, so the handler never skips the holes after it. A hole's
  expression runs whether or not anything is captured, and a test behaves the same with capture on
  or off.
- **`StepText` is a plain struct, not a `ref struct`**, so a hole may hold an `await`:
  `Then($"the order has {await repo.CountAsync()} items")`. A `ref struct` would save nothing,
  since the handler collects its parts in a list on the heap anyway.
- **Values render with the invariant culture**, so a report reads the same on every machine.
  `IFormattable` values get their format string, anything else `ToString()`, `null` renders as
  `null`. `[assembly: GivenCulture("de-DE")]` overrides it for a suite narrated in another
  language.
- **A plain `string` converts implicitly** to a `StepText` of no parts, exactly Python's plain
  string. Concatenation and `string.Format` produce a plain string too, so text that varies between
  cases fails the run under grouping's existing rule, and the analyzer flags it earlier
  (`GIVEN013`).

### Theories and parameter tables

A `[Theory]` with `[Scenario]` is grouped like a parametrized pytest test. The parameter names come
from the test method's parameters, the values from the case's arguments, which the adapter reads
from the framework's current-test context.

A hole whose expression equals a theory parameter's name narrates that column, subject to the same
rebound-parameter rule pytest-given already applies: the cell has to read the way the hole
rendered. Python decides that by re-rendering the raw value with Python's `format()`, which cannot
read .NET format strings such as `C2` or `yyyy-MM-dd`. So the C# side renders instead: whenever a
hole names a parameter, the handler also renders that parameter's *original* argument with the
hole's format string and records the pair in the case's `renderings`. Grouping looks a rendering
up there rather than calling `render_interpolation` (see [Python-side changes](#python-side-changes)).

The original argument is the instance the framework passed in. `[InlineData]` arguments are
compile-time constants and cannot be mutated. A `[MemberData]` object mutated in place before the
hole renders is the same best-effort limit Python's `snapshot_param_value` documents.

**Case IDs** are the case's arguments as the runner shows them in its display name, rendered
with the invariant culture and joined with `, `: `2, True`. A data row's `Label` (xUnit 4, exposed
as `TestContext.Current.Test.TestLabel`) or TUnit's `DisplayName` is a custom ID and sets
`custom_id`. A case ID only has to be unique within its test. Duplicates get numeric suffixes
(`2, True (2)`), so the delta, the rename log and the case's `node_id` can key cases on it.

**Parameter cells** are what the report's table shows: each argument printed with the invariant
culture as a string, a `bool` as a JSON Boolean, and a `null` argument as the string `"null"`. A
`bool` without a phrase prints `true` or `false`, as in every report.

**`[Given("a {size} cup")] string size`** on a theory parameter is the counterpart of
`Annotated[str, given(Template(…))]`. Its placeholders must name that parameter (`GIVEN010`).

### Setup as `given` steps

pytest-given turns fixtures into `given` steps. .NET splits setup three ways, and each gets one
mechanism.

- **Per-test setup** (the test class's constructor, xUnit's `IAsyncLifetime.InitializeAsync`,
  TUnit's `[Before(Test)]`) runs inside the test's context, so ordinary `Given` blocks record
  directly. Only `given` steps are allowed there (`GIVEN002`, and a runtime check).
- **Shared fixtures** (`IClassFixture<T>`, collection fixtures, assembly fixtures) are built once,
  outside any test, so they cannot record per test. Their class takes `[GivenFixture("label")]`
  with a constant label instead, and every scenario whose class consumes the fixture gets that
  `given` step, as a cached pytest fixture does. A `Given(...)` call inside a shared fixture records
  nothing and warns once.
- **Theory parameters** take `[Given(...)]`, as above.

The order in a scenario is shared fixtures (outermost scope first, then declaration order),
parameter labels in parameter order, constructor and `InitializeAsync` steps, then the body. That
matches pytest's fixture-setup order as closely as .NET's lifecycle allows.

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

That replaces both Python helper decorators and their `Template`: the handler records `amount`
as the expression, which is what a `Template` placeholder on a decorated helper records. An
`async Task` helper works the same way. Calling a helper of another phase inside an open step
raises, as in Python.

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

A source generator in `GivenNet.Analyzers` reads the table and emits `internal static partial class
Pg` with one `TermHandle` property per term, carrying the definition as its XML doc comment. So
`Pg.Guest` autocompletes, shows its definition on hover, and a misspelled term is a compile error.
Property names are the term in PascalCase (`Markdown glossary` becomes `Pg.MarkdownGlossary`). Two
terms that collide report `GIVEN020` and stay reachable through `Pg["Markdown glossary"]`, which
the analyzer also checks against the table. A handle offers `.L`, `.S` and `.As("other form")`, the
C# spelling of `.l`, `.s` and the called form.

The generator also records the glossary file's path, format and column options in an assembly
attribute, and the capture file carries them, so `ingest` loads the same file with Python's
`TableGlossary` or `ParagraphGlossary`.
That file is the authority: the generator's parse only offers handles and early errors. When the
two parsers disagree on a name, `ingest` fails with the unresolved term refs listed, so a parser
difference can never mislabel a term.

**A code glossary** builds terms where the tests live:

```csharp
public static class Language
{
    public static readonly Glossary Pg = new();
    public static readonly TermHandle Guest = Pg.Actor("Guest", "Person booking accommodation.");
    public static readonly TermHandle Book = Pg.Activity("book", "Reserve a room for a stay.");
}
```

`Pg.Actor`, `Pg.WorkObject` and `Pg.Activity` mirror `actor`, `work_object` and `activity`, and
`Pg.Section("Booking")` groups the terms built through it, as `g.section(...)` does.
`[assembly: GivenGlossary(typeof(Language))]` registers it, the counterpart of binding a glossary
in `conftest.py`. The capture file carries each term's name, kind, definition text, section and
avoid entries with its source location, and `ingest` builds the glossary from them, so definition
refs resolve in Python. One glossary per suite, as in Python.

### Stories

A story is a class, so an attribute can name it with `typeof`:

```csharp
public sealed class CheckoutStory() : Story("Checking out",
    Sentence(Pg.Guest, Pg.Places, "an", Pg.Order, name: "place"),
    Sentence(Clause(Pg.Barista, Pg.Brews, Pg.Coffee), Clause(Pg.Barista, Pg.Serves, Pg.Guest)));

[Fact, Scenario("A guest orders a flat white", Stories = [typeof(CheckoutStory)])]
public void Ordering() { … }
```

Step pins take `Pin.Of<CheckoutStory>("place")` or `Pin.Of<CheckoutStory>(1)`:
`When("…", pins: [Pin.Of<CheckoutStory>("place")])`. An unknown sentence name raises at the call,
and the analyzer reports a constant one it can read (`GIVEN021`). Stories are found through the
`Stories` and `Pin` attributes of the assembly's scenarios and through
`[assembly: GivenStories(typeof(…), …)]` for stories no scenario names yet. The capture file
carries each story with its sentences' parts as term names, and Python's kind inference runs over
them unchanged.

## Runtime capture

### Finding the current test

Every step call asks the adapter for the current test through one interface:

```csharp
public interface ICurrentTest
{
    // null outside a test: in a shared fixture, a static constructor, a background thread
    // that outlived its test.
    TestIdentity? Current { get; }
}

public sealed record TestIdentity(
    string Key,                 // the id the MTP result for this test carries
    MethodInfo Method,
    IReadOnlyList<object?> Arguments,
    string? Label);
```

The xUnit adapter implements it over `TestContext.Current.Test`. The TUnit adapter implements it
over `TestContext.Current`. Adapters register through an assembly attribute in their package, so a
test project never wires anything up.

### Recorders

The Core keeps one recorder per running test, in a `ConcurrentDictionary` keyed by
`TestIdentity.Key`, created lazily by the first step call. A lazy recorder needs no
before-test hook, which is why constructor steps record without any framework cooperation, and why
the adapter surface stays one property.

The open steps live in an `AsyncLocal<StepNode?>`, where each node points at its parent and never
changes. `Given(...)` sets the slot to a new child node, and disposing its scope sets it back to the
parent. Because .NET restores an `AsyncLocal` at every async method boundary and nodes are never
mutated, concurrent branches inside one step (`await Task.WhenAll(A(), B())`, each opening its own
step) each see the right parent. Their steps append to the shared parent node in the order they
open, under a lock.

A step call from a test without `[Scenario]` records nothing and warns once per test, as
pytest-given's stray step does, through the platform's warning output.

### Outcomes, from the platform

`GivenNet.Platform` is one class implementing MTP's `IDataConsumer` and
`ITestSessionLifetimeHandler`, registered through `CompositeExtensionFactory` so both roles share
state. From each `TestNodeUpdateMessage` it takes:

- the status: passed, failed (`FailedTestNodeStateProperty`, `TimeoutTestNodeStateProperty`),
  error (`ErrorTestNodeStateProperty`), or skipped (`SkippedTestNodeStateProperty`, whose
  explanation becomes the scenario's `reason`). A test whose exception escaped its constructor,
  `InitializeAsync` or a before-test hook is `error` too, since it never reached its body. Spike 8
  says whether the platform reports that as an error already or the recorder has to tell. Nothing
  in xUnit or TUnit maps to `xfailed`, so they never report it.
- the duration, from `TimingProperty`.
- the exception, from the failed state's `Exception`.
- the method, from `TestMethodIdentifierProperty`.

At session finish it walks every result. A result whose method carries `[Scenario]` becomes a
case, with the recorder for its key if one exists and an empty step list otherwise, so a scenario
that narrates nothing still appears, as in Python. Then it writes the capture file.

**Retries** record their last attempt, by the schema spec's rule for
[retries](../2026-11-22-language-neutral-schema-design.md#statuses). MTP's retry extension
(`--retry-failed-tests`) reruns the failed tests in a new test host process, which writes a capture
of its own, so a capture file is named per process and an attempt never overwrites the one before
it (see [The capture file](#the-capture-file)). `ingest` keeps, for each node ID, the case from the
latest capture. A retry attribute that reruns a test inside one process, such as xRetry's
`[RetryFact]`, may reuse the test's key, so the recorder would hold every attempt's steps. A step
call that sees a test class instance other than the one its recorder started with
(`TestContext.Current.TestClassInstance`) therefore empties the recorder first. Spike 9 checks that
signal.

Two facts need a spike before this is final (see [Spikes](#spikes)): that the key `ICurrentTest`
returns equals the `TestNode.Uid` the platform reports for the same test, and that xUnit puts a
real `Exception` on its failed state rather than a synthesized one. The fallback for the first is
matching on the method identifier plus the display name. The fallback for the second is a
`FirstChanceException` handler that remembers, per recorder, the last exception thrown inside the
test, used when its type and message match the reported failure.

### Tracebacks

The C# side builds `ErrorInfo` from the `Exception` object, never from stack-trace text: .NET
localizes the "at … in …:line N" wording, so parsing it would break on a German runtime.

- **Frames** come from `new StackTrace(exception, fNeedFileInfo: true)`, one `TracebackFrame` per
  frame with file information. `code` is the frame's source line, read from the file, which is on
  disk while tests run. Paths go through the same relativization as source locations.
- **`is_internal`** is true for frames in the `GivenNet`, `Xunit`, `TUnit`, `System` and
  `Microsoft` namespaces, and for methods marked `[StackTraceHidden]`.
- **`message`** is the exception's `Message`.
- **`error_tail`** is `ExceptionType: message`.
- **Causes** come from `InnerException`, root first, as pytest prints chained exceptions. The
  connector reads "The exception above caused the one below." `TargetInvocationException` and a
  single-child `AggregateException` are unwrapped first, since they only record how the exception
  traveled.

### Source locations, identities, suites and slugs

Every source location is a path relative to the source root, POSIX-separated, plus a line, exactly
what `SourceLocation` holds. The C# compiler bakes absolute paths into `[CallerFilePath]` values,
and a deterministic CI build maps them through `PathMap` to `/_/…`. The capture writer handles both:

- A path under a `PathMap` target is relative already: the writer strips the target prefix.
- Any other path is made relative to `GivenSourceRoot`, an MSBuild property the package's
  `.props` defaults to the repository root (the directory holding `.git`) and bakes into an assembly
  attribute at build time.

The identity fields take what a .NET developer already sees:

| Field | Value | Example |
|---|---|---|
| `id` | The test method's fully qualified name, what `dotnet test --filter FullyQualifiedName=…` takes. A nested class reads `Outer+Inner`, as .NET writes it. | `Shop.Tests.CoffeeTests.Paying` |
| `case_identity.id` | The case ID (see [Theories and parameter tables](#theories-and-parameter-tables)). | `2, True` |
| `case_identity.node_id` | Built from `id` and the case ID, since two rows with equal values share a display name. | `Shop.Tests.CoffeeTests.Paying[2, True]` |
| `suite` | The namespace's segments, then the class, then each nested class. | `["Shop", "Tests", "CoffeeTests"]` |
| `slug` | The class and method: see below. | `CoffeeTests/Paying` |

**Slugs** need the grouped scenarios, which only `ingest` has. So each case in the capture carries
its test's preferred slug, `<Class>/<Method>`, the same for every case of a test. `ingest` takes it
for a grouped scenario, appends `-<case ID>` folded to a fragment-safe form for a per-case one, and
makes them unique across the merged captures: two scenarios that share a slug both take the
namespace segments their suites differ in as a prefix, and an ordinal over their sorted `id`s as a
last resort, so the slug never depends on the order the captures were read in. *Builder's call:*
whether this shares code with the pytest recorder's slug algorithm, which escalates by directory
the same way.

## The capture file

The capture file is a document like the report and the delta: `metadata.kind` is `"capture"`, and
`metadata.schema_version` is its own integer. A `CaptureDocument` in `model/documents.py` reads it
through `load_document`, so a capture of another version is refused before validation, with a
remedy naming the `pytest-given` release that reads it. Its JSON Schema is published beside the
report's and the delta's as `capture-v1.schema.json`, written by the `schemas` nox session, and the
C# writer's tests validate their output against it. The C# package documents the lowest
`pytest-given` version that reads its output.

It is not the session capture a pytest-xdist worker sends, which holds scenarios already grouped,
is never written to disk and carries no version.

One file per test host process, written at session finish into the `--given-capture` directory
(default `TestResults/given/`) as `<assembly>-<random suffix>.capture.json`. A run of one assembly
writes one file, and each retry attempt adds one. A sketch:

```json
{
  "$schema": "https://nwilbert.github.io/pytest-given/latest/schemas/capture-v1.schema.json",
  "metadata": {"kind": "capture", "schema_version": 1,
               "tools": [{"role": "language", "name": "C#", "version": "14.0"},
                         {"role": "runtime", "name": ".NET", "version": "10.0.0"},
                         {"role": "runner", "name": "xunit.v3", "version": "4.0.2"},
                         {"role": "recorder", "name": "GivenNet", "version": "0.1.0"}],
               "project": "Shop", "timestamp": "2026-11-21T10:00:00+00:00",
               "title": null, "report_url": null},
  "glossary": {"markdown": {"format": "table", "path": "GLOSSARY.md", "term_column": "Term",
                            "definition_column": 1, "kind_column": "Kind",
                            "avoid_column": "Avoid"}},
  "stories": [
    {"id": "checking-out", "title": "Checking out",
     "source": {"relpath": "tests/Shop.Tests/Stories.cs", "line": 3},
     "sentences": [{"id": 1, "name": "place", "clauses": [{"parts": [
       {"term_id": "Guest", "display": "Guest"}, {"term_id": "places", "display": "places"},
       {"value": "an"}, {"term_id": "Order", "display": "Order"}]}]}]}
  ],
  "cases": [
    {
      "scenario": {"id": "Shop.Tests.CoffeeTests.Paying",
                   "case_identity": {"id": "2, True",
                                     "node_id": "Shop.Tests.CoffeeTests.Paying[2, True]"},
                   "slug": "CoffeeTests/Paying",
                   "narration": {"text": "Paying for a coffee", "parts": []},
                   "suite": ["Shop", "Tests", "CoffeeTests"], "tags": ["pricing"],
                   "status": "passed", "duration_ms": 3, "steps": ["…"],
                   "source": {"relpath": "tests/Shop.Tests/CoffeeTests.cs", "line": 31}},
      "params": {"names": ["euros", "served"], "values": ["2", true],
                 "renderings": [{"name": "euros", "format_spec": "", "rendered": "2"}],
                 "group": true, "custom_id": false}
    }
  ]
}
```

- **`scenario`** is a `CapturedScenario`, ungrouped, as pytest-given's collector holds it before
  `group_parametrized`. Its steps are `CapturedStep`s whose `source` is the step anchor the lint
  reads, which the report leaves out. The C# side always writes it, since `ingest --lint` decides
  later whether it is read. The schema's dataclasses stay the single source of truth for the
  shape.
- **`scenario.id`** is the test's identity, shared by its cases, and grouping groups the cases
  that share it. Every case of a theory carries a `case_identity` with its case ID and node ID, which
  grouping moves onto the parameter table's cases, or keeps on a per-case scenario. A fact's
  `case_identity` is `null`.
- **`cases`** are in discovery order. The report lists scenarios in the order of each one's first
  case, so `ingest` needs no ordering of its own: report ordering by node ID stays in the pytest
  recorder.
- **Term refs** carry the term's name in `term_id`, in steps and story clauses alike. `ingest`
  derives the real id with `id_derive`, as the Python glossary does, so the slug rule lives once.
- **`params.values`** are the cells of the parameter table, printed as
  [Theories and parameter tables](#theories-and-parameter-tables) describes. Grouping's rule that
  a cell reads the way its hole rendered goes through `renderings`, never through the cell.

**A field with a default may be left out.** Every recorder in another language writes the capture
by hand, so it need not spell out each empty list and `null`. The capture schema is therefore
generated in validation mode, where a field with a default is not required. The report and delta
schemas stay in serialization mode, with every field required, since their readers want one shape.
An absent field takes the report model's default: `null` for a nullable field, an empty list for a
list, `false` for a flag. That keeps `null` and empty apart where they mean different things: an
absent `pins` is `null` (no pins of the scenario's own), never `[]` (explicitly none). One
exception: `status` has no default in the capture, since a recorder that forgot it would report a
pass. `ingest` builds the same report whether a recorder writes a default or leaves it out. The
JVM recorder writes the same capture file, so the rule holds for it too.

## Python-side changes

### `pytest-given ingest`

```
pytest-given ingest CAPTURE.json [CAPTURE.json …] [-o OUTPUT] [--format json|html|md]
                    [--source-link …] [--theme …] [--lines …] [--report-url …] [--lint]
```

It reads every capture file through `load_document`. Before grouping, it pools the cases of all
captures by node ID and keeps, for each node ID, the case from the capture with the latest
`metadata.timestamp`, so a retried test records its last attempt (see
[Outcomes, from the platform](#outcomes-from-the-platform)). Then it builds what the plugin's
session finish builds: `group_parametrized` over each test's cases, whichever captures they came
from, then `session_glossary`, which infers kinds and resolves definition refs. A solution with
several test projects writes captures per assembly and gets one report: `merge_captures` joins the
assemblies' captures as it joins pytest-xdist workers'. Two captures that name different glossaries fail first, as two
glossaries in one pytest suite do, since `merge_captures` keeps the first capture's. From there it
makes the slugs unique (see [Source locations, identities, suites and slugs](#source-locations-identities-suites-and-slugs))
and runs what the plugin runs after its capture: the undeclared-story warning, `ReportData`, and
`emit_sinks`. With `--lint` it runs the runtime lint rules and prints the same
summary the plugin prints.

Flags follow `pytest-given report`, and the exit status is the one every subcommand shares: 0 on
success, 1 when grouping refuses, a glossary or term ref does not resolve, or the lint finds an
error, 2 on a usage error. `--lint` is
a flag here rather than a pytest option, but it reads the same `given_lint_*` settings from the
`[tool.pytest]` table of a `pyproject.toml` next to the first capture, when one exists.

### A rendering seam in grouping

`ParamSpec` (in `grouping/raw_params.py`) gains
`renderings: Mapping[tuple[str, str], str] | None`, keyed by parameter name and format spec. The
two call sites that re-render a raw value (`grouping/checks.py` and
`grouping/columns.py`) go through one function that looks the rendering up when `renderings` is
set and calls `render_interpolation` otherwise. The pytest path passes `None` and behaves exactly as
today. A missing rendering is an `ingest` error naming the case and the hole, since it means the
capture is incomplete, never that the narration is wrong.

### Metadata

The report's `metadata.tools` already names a language, a runtime, a runner and a recorder, so
`ingest` leaves the report's shape alone. It copies the capture's tools and appends itself as the
`builder`: pytest-given is the recorder on a pytest run, and the builder of a report from a
capture. The delta's version warnings already compare the runtime, the runner, the recorder and
the builder, so a delta across a .NET, GivenNet or xUnit upgrade says so.

### Messages that name their fix

Grouping refusals and lint findings name their fix in Python terms: "use a t-string",
"`@scenario(..., group_parametrized=False)`". A C# author needs "use an interpolated string",
"`[Scenario(..., GroupCases = false)]`". The fixes move into a small `Dialect` table in `model/`,
one entry per authoring form, with a Python and a C# spelling. Each message takes its fix from the
dialect of the run's language tool: Python for the plugin, the capture's for `ingest`. The
message's statement of what is wrong stays shared. This is the largest Python-side change by line count, and the one that
keeps C# errors honest.

### What stays untouched

The renderers, the templates, `citations`, the report JSON's scenario shape and the HTML's deep
links. A report built by `ingest` is an ordinary report: `pytest-given report` re-renders it,
`pytest-given delta` compares it with another, `pytest-given coverage` prints its story coverage,
and `pytest-given citations` cites it.

## Static analysis

The pytest-given lint has two halves. The runtime rules read the recorded tree and run in `ingest`
unchanged. The rules that read a step body's syntax read Python's AST, so for C# they become
Roslyn analyzers in `GivenNet.Analyzers`, reported in the IDE and at build. They are configured the
.NET way, through `.editorconfig` severities and `#pragma warning disable`, which replaces
`given_lint_ignore` for these rules.

| Id | Severity | Rule |
|---|---|---|
| `GIVEN001` | error | A step scope held by a `using` declaration instead of a `using` block. |
| `GIVEN002` | error | A `when` or `then` step in a constructor, `InitializeAsync` or a before-test hook. |
| `GIVEN003` | error | A step of one phase nested lexically inside a step of another. |
| `GIVEN004` | warn | `[Scenario]` on a method with no test attribute of a known framework. |
| `GIVEN010` | error | A template placeholder that names no parameter of the method, or that holds anything but a bare identifier. |
| `GIVEN011` | error | A term token or `Pg["…"]` lookup naming no glossary term. |
| `GIVEN012` | error | An alignment component in a step's interpolated text. |
| `GIVEN013` | warn | Step text built by concatenation or `string.Format` in a `[Theory]`. |
| `GIVEN020` | warn | Two glossary terms that generate the same handle name. |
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

`missing-phase`, `tag-shadows-term`, `dead-term`, `unresolved-definition-ref` and `avoided-word`
read the recorded tree and the glossary, and run in `ingest`.

## Running it

```
dotnet test -- --given-capture
uvx pytest-given ingest TestResults/given/*.capture.json -o report.html
```

The MTP extension adds `--given-capture [DIR]` and `--given-report PATH`. The second writes the
capture and then runs `ingest` itself over every capture in the directory, through the command in
`GIVEN_INGEST_COMMAND`, defaulting to `uvx pytest-given==<lowest compatible version> ingest`. Under
`--retry-failed-tests` every attempt rewrites the report, and the last attempt's report is the
complete one. Captures stay in the directory after a run, so the first test host process of a run
clears the captures an earlier run left there. Spike 9 finds how a process tells that it is the
first attempt. A missing `uvx` is a warning with the
manual command printed, never a failed test run. Settings that belong to the build
(`GivenSourceRoot`, `GivenTitle`, `GivenReportUrl`) are MSBuild properties, and options that
belong to a run go on the command line or into MTP's `testconfig.json`.

Outputs are opt-in, as with pytest-given: a bare `dotnet test` writes nothing.

## Repository layout and testing

The C# code lives in this repository under `dotnet/`, so a change to the capture contract and to
`ingest` lands in one commit. A `dotnet` nox session builds and tests it, and a CI job with the
.NET SDK runs that session.

- **Golden captures.** A C# example suite (the coffee shop and hotel booking examples, ported)
  writes its capture files into `examples/dotnet/`. `uv run nox -s dotnet_examples` regenerates them
  and their reports, and `reports_current` covers them like the Python examples. Python's
  `ingest` tests read the committed captures, so the Python suite tests the contract without a .NET
  SDK.
- **C# unit tests** cover the handler, the recorder and the analyzers (Roslyn's analyzer test
  harness), with no test framework involved.
- **End-to-end tests** run the example suite under xUnit and TUnit and compare the capture with the
  committed one.
- **Self-report.** The C# library's own tests are narrated with GivenNet, as the Python suite
  narrates itself.

The authoring skill gains a C# companion, `givennet-authoring`, shipped in the NuGet package and
installed by `pytest-given skills install --dotnet`. It restates the narration rules with the C#
spellings and shares the reviewing skill's rubrics.

## Phases

1. **Spikes**, in a throwaway xUnit v3 project (below).
2. **MVP.** Core, the xUnit adapter and the platform extension. Steps in both shapes, the handler
   with values and phrase specs, `Attach`, `[Scenario]` with tags, theories with case ids and
   renderings, retries, the capture writer. On the Python side `ingest` and the rendering seam.
   Term refs through `Pg["Guest"]` against a Markdown glossary.
3. **Domain model.** The glossary generator, code glossaries, stories and pins, `[GivenFixture]`,
   `[Given]` parameters, and the `GIVEN0xx` analyzers.
4. **Lint and polish.** The `GIVEN1xx` analyzers, the `Dialect` messages, `--given-report`, the
   TUnit adapter, the C# skill.
5. **MSTest**, then NUnit, when someone asks.

## Spikes

Each spike answers one question with a running test project. The design changes only where a spike
says no.

1. **Correlation.** Does xUnit's `TestContext.Current.Test.UniqueID` equal the `TestNode.Uid` its
   MTP bridge reports, for facts, pre-enumerated theory rows and non-serializable `[MemberData]`
   rows? Same question for TUnit's test id. Fallback: the method identifier plus the display name.
2. **The exception object.** Does xUnit's failed state carry the original `Exception`? Fallback:
   the `FirstChanceException` record described above.
3. **The current test in setup.** Is `TestContext.Current.Test` set in an xUnit test class's
   constructor and `InitializeAsync`, and in TUnit's before-test hooks?
4. **The handler.** `CallerArgumentExpression` on `AppendFormatted` across net8.0 and net10.0. What
   the compiler passes when every hole of an interpolated string is a constant. That a hole with an
   alignment component fails to compile, rather than the string being built the ordinary way and
   converted. That an `await` inside a hole compiles with a plain-struct handler.
5. **Arguments.** Which xUnit 4 API exposes the current test's arguments, and does it hand over the
   instances the method received?
6. **Paths.** `[CallerFilePath]` under `PathMap`, `ContinuousIntegrationBuild` and Source Link, and
   finding the repository root when `.git` is a file (a worktree).
7. **Auto-registration.** A `TestingPlatformBuilderHook` in a NuGet `.props`, picked up by xUnit's
   and TUnit's generated entry points.
8. **Errors.** Which state does xUnit report for an exception from a constructor,
   `InitializeAsync` or a class fixture, and does TUnit's before-test hook failure differ? This
   decides how much of the `error` mapping the platform gives for free and how much the recorder
   has to infer.
9. **Retries.** How does a test host process under MTP's `--retry-failed-tests` tell whether it
   runs the first attempt, and can the extension run in the retry orchestrator instead, to clear
   the captures before the first attempt and run `--given-report` once after the last? Does xRetry's
   `[RetryFact]` reuse the test's key, and does each attempt get a new test class instance?

## Risks

- **Extensibility churn.** xUnit 4.0 broke many extensibility APIs. The design touches only
  `TestContext.Current` and the platform's message bus, both public and stable, and keeps each
  adapter to one class.
- **Two glossary parsers.** The generator and Python's `TableGlossary` both read `GLOSSARY.md`.
  `ingest` resolving every term ref against Python's parse keeps a disagreement from going unseen.
- **Version skew.** A NuGet release and a PyPI release must agree on the capture's `schema_version`.
  `--given-report` pins the `pytest-given` version it runs, and `ingest` refuses an unknown version.
- **Native AOT.** TUnit can run AOT-compiled, where reading attributes by reflection at session
  finish may be trimmed away. The generator can emit the scenario metadata as a table instead. Not
  in the MVP.

## Open questions

- **The name.** NuGet ids and the namespace need a name that is free on NuGet and says "the .NET
  side of pytest-given". `GivenNet` is a placeholder.
- **One repository or two.** This spec puts the C# code here for the contract's sake. A separate
  repository would suit a .NET contributor better, at the cost of the contract living across two.
- **TUnit before MSTest.** TUnit is the more modern target and the cheaper adapter. MSTest has the
  larger enterprise base. The order in [Phases](#phases) assumes the first matters more.
- **A literal hole.** Python sets a placeholder's `literal` with `!r`, for values whose exact
  characters matter, such as a padded string. C# has no conversion syntax. A reserved format
  string, a wrapper call (`Literal(x)`) or no spelling at all are the options.
