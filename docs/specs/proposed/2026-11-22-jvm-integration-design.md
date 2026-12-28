# JVM Integration — Design Spec

> **To be rewritten.** The report JSON is now the interface for other languages, and each
> recorder lives in its own repository and builds its report itself. This spec's capture file,
> `pytest-given ingest` and repository layout no longer hold. See
> [Other languages](../2026-11-22-language-neutral-schema-design.md#other-languages).
>
> The [.NET spec](2026-11-10-dotnet-integration-design.md) has been rewritten that way. Where this
> spec refers to its capture file, `ingest` or renderings, it means
> [the version before](https://github.com/nwilbert/pytest-given/blob/f25ed3b6/docs/specs/proposed/2026-11-10-dotnet-integration-design.md).
>
> For how the recorder runs pytest-given, replace the `uvx` default under [Running it](#running-it)
> with what Given.js does: see *Running it* in
> [its spec](https://github.com/nwilbert/given-js/blob/main/docs/specs/2026-11-22-typescript-integration-design.md#running-it)
> and [the script it ships](https://github.com/nwilbert/given-js/blob/main/packages/core/pytest-given/pytest-given.py).
> `uv run` runs that script against a uv lock, which pins pytest-given and its dependencies by
> version and hash. `uvx` would not check the hashes. Check there too how the lock holds back
> new dependency releases, how it is updated and audited, and how a user names another command.

## Goal

Let Java and Kotlin test suites narrate scenarios the way pytest-given suites do: given/when/then
blocks inline in ordinary JUnit test methods, step text with typed values and term refs,
parameterized tests merged into one scenario with a parameter table, a glossary and stories. The
JVM side only *captures*. It writes the capture file the [.NET integration](2026-11-10-dotnet-integration-design.md)
defines, and `pytest-given ingest` turns it into a report, so grouping, glossary resolution, kind
inference, the runtime half of the narration lint, citations and every renderer stay in Python.

## Intent

The JVM's established code-first BDD tool is JGiven. It narrates tests too, but through stage
classes whose method names become the step text, and it carries no glossary, stories, citations,
delta or lint (see [JGiven](#jgiven)). Allure, the JVM's most widely used test report, records
steps inside plain test bodies, but as finished strings with no phases (see [Allure](#allure)).
Cucumber covers Gherkin. None of them narrates a plain test body inline with phases.

The .NET spec argues that once the capture file and `ingest` exist, each further platform costs one
thin capture layer. This design is the second such layer. Building it also tests that claim: the
capture file and `ingest` must hold nothing specific to C#.

Like the .NET design, this one builds on the [language-neutral report schema](../2026-11-22-language-neutral-schema-design.md),
which lands first.

## Goals, non-goals, anti-goals

**Goals**

- A Java authoring surface that feels native: an annotation for scenario metadata,
  try-with-resources blocks for steps, template step text, generated glossary constants.
- A Kotlin authoring surface that feels native: inline step functions with trailing lambdas and
  ordinary string templates.
- JUnit Jupiter as the test framework, on JUnit 5.12 or later, JUnit 6 included. Both use the same
  Jupiter API.
- Parameterized tests (`@ParameterizedTest` with any argument source) merged into one scenario with
  a parameter table, under the same rules pytest-given applies.
- The static half of the narration lint as a javac plugin, reported at build.
- Gradle and Maven plugins that wire everything up and run `ingest`.

**Non-goals**

- Authoring on other JUnit Platform engines: Kotest, Spock, TestNG, JUnit 4 through Vintage. The
  platform listener sees their results, but `@Scenario` and the recorder rely on Jupiter's extension
  model. A Kotest adapter would be one class later.
- Scala, Groovy and Clojure.
- Android instrumented tests, which do not run on the JUnit Platform.
- JGiven's stage classes as an authoring form.
- Java below 17. JUnit 6 requires it, and the libraries target Java 17 bytecode.

**Anti-goals**

- Re-implementing grouping, glossary resolution, kind inference or rendering on the JVM.
- Bytecode weaving or a Java agent. Everything goes through JUnit's extension API, javac's plugin
  API and Kotlin's compiler plugin API.
- Depending on JGiven internals.

## Approaches

Four ways of bringing pytest-given to the JVM were weighed, given that JGiven and Allure are already
there.

- **An own JVM recorder** (chosen). Java and Kotlin libraries on JUnit Jupiter capture inline
  narration and write the capture file. This is the only approach that brings inline narration,
  term refs, stories and the static lint to the JVM, and it reuses everything the .NET integration
  adds in Python. It is also the most work.
- **A JGiven extension** (rejected). A JGiven module would add term refs, stories and source
  locations while tests run and write a capture file. The only hook for that is `ScenarioListener`
  in JGiven's `com.tngtech.jgiven.impl.intercept` package: an internal interface with 16 methods
  and one slot, which JGiven's own `ScenarioModelBuilder` fills. Wrapping it ties every release to
  JGiven internals, and it keeps JGiven's stage authoring, which inline narration exists to
  replace. Worth revisiting if JGiven publishes a listener API. Its issue #468 asks for a defined
  public API.
- **Reading Allure's steps** (rejected). Allure has a public listener API
  (`io.qameta.allure.listener.StepLifecycleListener`, loaded through `ServiceLoader`), so a module
  could write a capture file from the steps a suite already records with `Allure.step` and `@Step`.
  But an Allure step is a finished string with no phase, and a `@Step`'s parameters are listed
  beside its name rather than placed in it. The capture would have no phases, no holes for grouping
  to match and no term refs.
- **Importing JGiven's JSON** (an option, not in the phases). `pytest-given ingest` reads the JSON
  JGiven writes and builds a report from it. It costs Python code only and asks nothing of a JGiven
  user, but brings over none of what JGiven lacks. [Option: importing JGiven reports](#option-importing-jgiven-reports)
  designs it.

## JGiven

JVM teams will compare against JGiven (3.0.0, October 2026, Java 21, a `jgiven-junit6` module).

| | JGiven | This design |
|---|---|---|
| Authoring | Stage classes (`Stage<SELF>`). A step is a method whose snake_case name becomes its text, `$` marks where an argument goes, and `@As` overrides the text. Fields annotated `@ProvidedScenarioState` and `@ExpectedScenarioState` carry state between stages. | Steps are blocks inside ordinary test methods. Text is a template string or a Kotlin string template. |
| Parameter tables | `CaseArgumentAnalyser` runs on the report: when every case has the same step structure, the step arguments whose printed values differ become columns, named after a test parameter with equal values or else after the step method's parameter. Structurally different cases are listed one by one, without a message. | Holes are matched to parameters by name, a cell must read the way its hole rendered, and a tree that would mislead fails the run. |
| Domain vocabulary | Tags: annotations meta-annotated with `@IsTag`, with values, descriptions and hierarchies. | Glossary, term refs, stories and pins, and JUnit's own `@Tag`s as tags. |
| Report | One JSON file per test class (`jgiven-reports/json/<class>.json`), with no source locations and the stack trace as lines of text. An HTML5 app, AsciiDoc and plain text. | The pytest-given report, with source links, the delta, citations and story coverage. |
| Lint | None. | Static rules in a javac plugin, runtime rules in `ingest`. |
| JGiven has, this design does not | `@Table` step arguments, `@NestedSteps`, intro and filler words, `@Pending` steps. | |

Two lessons carry over. JGiven's analyser matches parameters by value, after the fact, which is
why it cannot tell a column from a coincidence. This design matches by the name the author gave a
hole, so a JGiven user moving over gains tables that are checked. And JGiven's reach across JUnit 4,
JUnit 5/6, TestNG and Spock came one module at a time, which is why this design starts with one
framework and keeps the framework-specific code to one extension class.

One strength of JGiven's is lost by inline steps. A JGiven step's text is written once, in its stage
method, so every scenario that calls it reads the same, and renaming the method renames the step
everywhere. Inline steps lose that. A helper that opens its own step (see [Helpers](#helpers))
gets it back for a step that recurs, and the lint catches a step's text and body drifting apart
for one that does not.

### Moving from JGiven

| JGiven | This design |
|---|---|
| A stage class | A plain class of helper methods, or helpers on the test class. No `Stage<SELF>` and no proxies. |
| A stage method, its snake_case name the step text | A helper that opens its own step: `void aMachineWith(int coffees) { try (var _ = given("a coffee machine with {coffees} coffees", coffees)) { … } }`, in Kotlin `fun aMachineWith(coffees: Int) = Given("a coffee machine with $coffees coffees") { … }`. |
| `$` and `@As` | A template placeholder, `{coffees}`, naming the parameter. |
| `given()`, `when()`, `then()` and the intro words `and()` and `but()` | The step's phase: `given`, `when` or `then`. |
| `@ProvidedScenarioState` and `@ExpectedScenarioState` | A helper's return value, or a field of the helper class. |
| `@ScenarioStage` | A field or constructor parameter holding the helper class. |
| `@BeforeStage`, `@AfterStage`, `@ScenarioRule` | Jupiter's lifecycle methods and extensions. |
| `@NestedSteps` | A step opened inside a step of the same phase. |
| `@Hidden` | Code outside any step. |
| `@Pending` | `@Disabled`, or `Assumptions.abort` where the step is not written yet. Both report `skipped`. |
| `@IsTag` annotations | JUnit `@Tag`s, and glossary terms for the domain vocabulary. |
| `@Format` and `@Formatf` | A `{name:%…}` spec. |
| `@Table` arguments | `attach` or `attachJson`. |

## Allure

JVM teams that publish a test report beyond JUnit's own output most often use Allure (allure-java,
rendered by the Allure 2 or Allure 3 command-line tool). Its authoring is closer to this design than
JGiven's: steps run inside ordinary test methods.

| | Allure | This design |
|---|---|---|
| Authoring | `Allure.step("text", () -> …)` inside a test method, returning the body's value, with a `StepContext` overload for adding parameters. Or a helper method annotated `@Step("I insert {amount} coins")`, which AspectJ weaves at run time through a `-javaagent`. | Try-with-resources blocks or `run`, with no weaving. A helper opens its own step. |
| Step text | A lambda step's name is a plain string the caller formats. A `@Step` template's placeholders name the method's parameters, and the report shows the formatted name with the argument values listed beside it as step parameters. | A template whose holes stay in the record, each naming the value it shows. |
| Phases | None. A step is a name and a status. | `given`, `when` and `then`, checked at build and at run time. |
| Parameterized tests | One result per invocation, its arguments listed as parameters. | One scenario with a parameter table. |
| Domain vocabulary | Labels: `@Epic`, `@Feature`, `@Story` (a user story, not a domain story), `@Owner`, `@Severity`, and links to issues and test cases. | Glossary, term refs, stories and pins, and JUnit's own `@Tag`s as tags. |
| Report | A results directory with one JSON file per test, rendered by the Allure CLI, with history, trends and retries across runs. Adapters exist for most languages and runners. | The pytest-given report, with source links, the delta, citations and story coverage. |
| Lint | None. | Static rules in a javac plugin, runtime rules in `ingest`. |

Two lessons carry over. Allure's Java lambda steps cannot assign a local the test reads afterwards,
which is why this design's primary shape is the try-with-resources block, with `run` for one-liners.
And Allure's `@Step` needs a Java agent on the test JVM, which this design avoids by having a helper
open its own step. The `{name}` placeholders match `@Step`'s, so an Allure user already knows the
template syntax. Allure's `io.qameta.allure.Story` annotation and this design's `Story` class share
a simple name, so a test class using both writes one of them by its qualified name.

Many teams feed Allure's results into dashboards or Allure TestOps, and would not give that up to
adopt this design. [Option: forwarding steps to Allure](#option-forwarding-steps-to-allure) lets
them keep it.

## Architecture

```
 JVM test project                                        Python (shared with .NET)
┌───────────────────────────────────────────────┐
│ given-core     steps, StepText, recorder,     │
│                capture writer                 │       pytest-given ingest *.capture.json
│ given-junit    Jupiter extension, platform    │──────▶  read + validate capture
│                listener                       │ JSON     group_parametrized
│ given-javac    javac plugin: scenario index,  │          resolve glossary, infer kinds
│                lint rules                     │          runtime lint rules
│ given-kotlin   step functions, compiler       │          emit_sinks → JSON / HTML / MD
│                plugin                         │
│ Gradle plugin, Maven plugin: wiring, glossary │
│                constants, report task         │
└───────────────────────────────────────────────┘
```

Artifact and package names are working names (see [Open questions](#open-questions)). Code
samples use the package `given`.

`given-core` depends on no test framework. `given-junit` depends on Core, `junit-jupiter-api` and
`junit-platform-launcher`, and holds both the extension and the listener, since they share the
recorders. `given-kotlin` depends on Core and the Kotlin standard library. `given-javac` is a
compile-time dependency only. The build plugins add all of them, so a project applies one plugin.

## Authoring in Java

### A first example

```java
package shop;

import static given.Steps.*;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.params.provider.Arguments.argumentSet;
import static org.junit.jupiter.params.provider.Arguments.arguments;

import given.Scenario;
import java.util.stream.Stream;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;

class CoffeeTest {
    private final CoffeeMachine machine;

    CoffeeTest() {
        try (var _ = given("a coffee machine with 10 coffees")) {
            machine = new CoffeeMachine(10, 2);
        }
    }

    @Test
    @Tag("checkout")
    @Scenario("Buying a coffee takes one from the machine")
    void buyingACoffee() {
        try (var _ = when("I buy a coffee")) {
            machine.buy();
        }
        try (var _ = then("the machine has 9 coffees left")) {
            assertEquals(9, machine.coffees());
            attach("Machine state", machine.state());
        }
    }

    @ParameterizedTest
    @Tag("pricing")
    @Scenario("Paying for a coffee")
    @MethodSource
    void paying(int euros, boolean served) {
        boolean paid;
        try (var _ = when("I pay {euros} €", euros)) {
            paid = machine.pay(euros);
        }
        try (var _ = then("the coffee {served:is served|is refused}", served)) {
            assertEquals(served, paid);
        }
    }

    static Stream<Arguments> paying() {
        return Stream.of(
            argumentSet("a-euro-short", 1, false),
            arguments(2, true),
            arguments(3, true));
    }
}
```

`paying` reports as one scenario with a parameter table of three rows, `euros` and `served` as
columns, and `a-euro-short` as a custom case ID. The constructor's `given` leads every scenario in
the class, because Jupiter builds a new instance for each test by default.

The unnamed variable `_` needs Java 22. On Java 17 to 21 the block reads
`try (var step = when(...))`, and `-Xlint:try` warns that `step` is never referenced, which
`@SuppressWarnings("try")` on the class silences.

### pytest-given to Java and Kotlin, at a glance

| pytest-given | Java | Kotlin |
|---|---|---|
| `@scenario('Title', tags=[…])` | `@Test @Tag("…") @Scenario("Title")` | the same annotations |
| `@scenario(..., group_parametrized=False)` | `@Scenario(value = "…", groupCases = false)` | `@Scenario("…", groupCases = false)` |
| `with given(t'… {x} …'):` | `try (var _ = given("… {x} …", x)) { … }` | `Given("… $x …") { … }` |
| a step whose result a later step needs | `var r = given("…").run(() -> …);` | `val r = Given("…") { … }` |
| `when_then(w, t)` + `pytest.raises` | `whenThen("…").then("…").run(() -> assertThrows(…))` | `WhenThen("…", "…") { assertThrows<E> { … } }` |
| `attach(label, content)` | `attach(label, content)` | `attach(label, content)` |
| `@pytest.fixture` + `@given('label')` | `@GivenFixture("label")` on a `@BeforeAll` method or a static `@RegisterExtension` field | the same |
| `Annotated[str, given(Template('{x}'))]` | `@Given("… {x} …") String x` on a parameter | `@Given("… {x} …") x: String` |
| `g['Guest']`, `.l`, `.s`, `g['x']('other')` | `Pg.GUEST`, `.l()`, `.s()`, `Pg.X.as("other")`, `Pg.term("Guest")` | `Pg.Guest`, `.l`, `.s`, `Pg.X("other")`, `Pg["Guest"]` |
| `story(title, [sentence(…)])` | a class extending `Story` | an `object` extending `Story` |
| `pins=[story['name']]` | `@Pin(story = CheckoutStory.class, sentence = "place")`, `.pin(CheckoutStory.PLACE)` | `@Pin(story = CheckoutStory::class, sentence = "place")`, `.pin(CheckoutStory.place)` |
| `-m pytest_given` | `includeTags("given")` in Gradle, `-Dgroups=given` in Surefire | the same |

### Scenarios

`@Scenario` marks a test for the report. It sits next to Jupiter's own `@Test` or
`@ParameterizedTest` rather than replacing it, so every Jupiter feature (`@Disabled`, `@Timeout`,
conditions, argument sources) keeps working. It is meta-annotated with
`@ExtendWith(GivenExtension.class)`, so the annotation alone registers the extension, and with
`@Tag("given")`, so a tag expression selects the scenarios as `-m pytest_given` does.

Its elements: `value` (the title), `stories` (`Class<? extends Story>[]`) and `groupCases`
(`boolean`, default `true`). Pins take their own repeatable annotation,
`@Pin(story = CheckoutStory.class, sentence = "place")` or `@Pin(story = …, index = 3)`, because an
annotation element cannot hold a sentence object. `@NoPins` states the scenario's own pins as
empty, as `pins=[]` does.

**Tags are JUnit's `@Tag`s**, on the method and on its enclosing classes, minus the `given` tag
`@Scenario` adds. JUnit already uses them to select tests, so one annotation both selects and shows
in the report. JUnit forbids whitespace and the characters `, ( ) & | !` in a tag, which leaves
pytest-given's tag forms such as `spec/language-neutral-schema` intact.

**The title** may be left out. It then comes from the method's `@DisplayName`, or from a Kotlin
function name written in backticks that contains a space, such as
``fun `buying a coffee takes one from the machine`()``. A scenario with neither is an error
(`GIVEN005`). So is a method with both a `@Scenario` title and a `@DisplayName` (`GIVEN006`),
since the IDE would show one title and the report another.

**The IDE shows scenario titles.** `GivenDisplayNameGenerator` names a scenario method by its title
and leaves every other name to JUnit's standard generator, so the IDE's and Gradle's test trees read
like the report. Term refs show their display text. Parameter placeholders stay as written, since
the invocations of a parameterized test share their method's name. The build plugins set it as
`junit.jupiter.displayname.generator.default` unless the project sets its own generator there.

**Titles are template-shaped.** An annotation element must be a compile-time constant, so a title,
a `@GivenFixture` label and a `@Given` parameter label read the grammar of the .NET spec's attribute
strings: `{name}` and `{name:spec}` name a test parameter, `{name:true phrase|false phrase}` words a
Boolean, `{@Term}`, `{@Term.l}`, `{@Term.s}` and `{@Term:other form}` are term refs, and `{{` and
`}}` are literal braces. The spec after the colon is the one step text takes (below).

### Steps

`given`, `when` and `then` are static methods on `given.Steps`. Each opens a step and returns a
`StepScope`, an `AutoCloseable` whose `close()` throws nothing. The scope is used in one of two
ways.

**As a try-with-resources resource**, the primary shape:

```java
try (var _ = when("the guest cancels booking {id}", booking.id())) {
    response = api.cancel(booking.id());
}
```

Locals assigned inside stay definitely assigned after the block, and an exception passes straight
through. The step closes when the block exits, either way.

**Through `run`**, which takes the body as a lambda, closes the step and returns the body's result:

```java
var receipt = given("a printed receipt").run(() -> Receipt.of(order));
var total = when("the total line is read back").run(() -> reader.readTotal(receipt));
then("it shows the 2.00 total").run(() -> assertEquals(2.00, total));
```

It suits one-liners and values a later step needs. A body may throw checked exceptions, and `run`
rethrows the original exception unchanged without declaring it, so a test method needs no `throws`
clause. A lambda cannot assign a local the caller reads afterwards, so multi-statement bodies use
the block.

**A scope used neither way is an error.** `when("…");` on its own line opens a step that stays open
to the end of the test. The javac plugin reports it (`GIVEN001`), and the runtime catches what slips
through: the next step of another phase raises, and a step still open when the test method returns
fails the test.

**Nesting follows Python's rules.** A step may nest inside a step of the same phase, and a step of
another phase raises `GivenException`, which fails the test. A scope closed out of order raises
too. Closing a scope twice does nothing.

**`whenThen("…").then("…").run(body)`** records a `when` around the body and a sibling `then` once
the body returns normally, the Java shape of `when_then`. `whenThen` opens nothing until `run`.

**`attach(label, content)`** attaches to the innermost open step. A `String` is stored as text, and
a `byte[]` or a `Path` as an image, by the rules of the
[image attachments spec](../2026-11-27-image-attachments-design.md#writing).
`attachJson(label, value)` stores `json`, serialized with Jackson or Gson, whichever is on the test
class path, and raises naming both when neither is. Called with no step open, either raises.

**Pins** go on the scope before its body runs: `when("…").pin(CheckoutStory.PLACE)`, in a
try-with-resources header or before `run`.

### Step text: templates

Java has no string interpolation. String Templates were previewed in JDK 21 and 22 and withdrawn in
JDK 23. So a step takes a template and its arguments, `when(String template, Object... args)`, which
is Python's `Template` authoring form. Each placeholder takes the next argument in order.

- **`{name}`** records a `NarrationValue` with the argument's rendering and `name` as its
  `expression`. `name` must be a bare identifier. It is what grouping matches against parameter
  names, so the author names the column. When the argument is itself a bare identifier, the javac
  plugin requires the two to match (`GIVEN014`), which catches a placeholder that names the wrong
  argument.
- **`{name:%.2f}`** renders with a `java.util.Formatter` conversion. The spec goes into the capture
  as the part's capture-only `format_spec`, where it keys the case's `renderings`, and never reaches
  the report. A conversion with a width (`%10s`) is rejected (`GIVEN012`), since it pads for a
  monospaced console.
- **`{name:true phrase|false phrase}`** words a Boolean and records the part's `phrases`. A
  non-`Boolean` argument raises, as in Python.
- **A `Term` argument** records a `NarrationTermRef`, whatever its placeholder is called.
- **Values render with `Locale.ROOT`**, so a report reads the same on every machine. Without a
  spec, a value renders with `String.valueOf`, and `null` renders as `null`. The JUnit configuration
  parameter `given.locale` overrides the locale for a suite narrated in another language.
- **A placeholder count that differs from the argument count** raises at the call, and the javac
  plugin reports it at build when the template is a constant (`GIVEN010`).
- **A template that is not a compile-time constant** still works but is reported (`GIVEN013`),
  since text built by concatenation varies between cases and fails grouping.

### Parameterized tests and parameter tables

A `@ParameterizedTest` with `@Scenario` is grouped like a parametrized pytest test.

- **Arguments** come from `InvocationInterceptor.interceptTestTemplateMethod`, whose invocation
  context hands over the arguments after JUnit's conversion: the instances the method receives.
- **Columns** are the method's parameters that take an argument, in order. Parameters JUnit fills
  through a `ParameterResolver` (`TestInfo`, `@TempDir`) come after them and are not columns. An
  `ArgumentsAccessor` or `@AggregateWith` parameter is one column, printed like any other value.
- **Parameter names** come from the scenario index the javac plugin writes (see
  [Source locations, identities, suites and slugs](#source-locations-identities-suites-and-slugs)),
  so no `-parameters` flag is needed. Without the index, the names come from reflection, and a
  method compiled without `-parameters`, whose names read `arg0`, fails the run with the fix named.
- **Renderings** work as in the .NET spec: Python cannot render a `java.util.Formatter`
  conversion, so whenever a hole names a parameter, the recorder also renders that parameter's
  original argument with the hole's spec and records the pair in the case's `renderings`.
- **Case IDs** are the case's arguments printed with `Locale.ROOT` and joined with `, `: `2, true`.
  An argument set's name (`Arguments.argumentSet`, JUnit 5.11) is a custom ID and sets `custom_id`.
  A `Named` argument prints as its name, in the case ID and in its cell. Duplicates get numeric
  suffixes (`2, true (2)`). `@ParameterizedTest(name = …)` changes only JUnit's display name.
- **Parameter cells** are each argument printed with `Locale.ROOT` as a string, a `Boolean` as a
  JSON Boolean, and `null` as the string `"null"`.
- **`@Given("a {size} cup") String size`** on a parameter is the counterpart of
  `Annotated[str, given(Template(…))]`. Its placeholders must name that parameter (`GIVEN010`).

`@Scenario` on a `@RepeatedTest`, a `@TestFactory` or another `@TestTemplate` is an error
(`GIVEN004`): none of them has parameters to make a table from.

### Setup as `given` steps

- **Per-test setup** (the constructor, field initializers, `@BeforeEach` methods, an outer class's
  constructor for a `@Nested` test) runs inside the test's context, so ordinary `given` steps record
  directly. Only `given` steps are allowed there (`GIVEN002`, and a runtime check).
- **Shared setup** (`@BeforeAll` methods, static `@RegisterExtension` fields, a class under
  `@TestInstance(PER_CLASS)`, a Spring test context) runs outside any test. `@GivenFixture("label")`
  on the `@BeforeAll` method or the field gives every scenario of that class, nested classes
  included, that `given` step, as a cached pytest fixture does. A step called during shared setup
  records nothing and warns once.
- **Parameters** take `@Given(...)`, as above.

The order in a scenario follows JUnit's: `@GivenFixture` steps (outermost class first, then
declaration order), parameter labels in parameter order, constructor and field-initializer steps
(outermost class first), `@BeforeEach` steps (outermost class first), then the body. A step in an
`@AfterEach` method raises, as a step after a fixture's `yield` does.

### Helpers

A helper narrates itself by opening its own step, its template's placeholders naming its
parameters:

```java
private void insertCoins(int amount) {
    try (var _ = when("I insert {amount} coins", amount)) {
        machine.insert(amount);
    }
}
```

That replaces both Python helper decorators and their `Template`. Calling a helper of another phase
inside an open step raises, as in Python. A step that recurs across tests belongs in a helper, so
its text is written once.

## Authoring in Kotlin

### A first example

```kotlin
class CoffeeTest {
    private val machine = Given("a coffee machine with 10 coffees") { CoffeeMachine(coffees = 10, price = 2) }

    @Test
    @Tag("checkout")
    @Scenario
    fun `buying a coffee takes one from the machine`() {
        When("I buy a coffee") { machine.buy() }
        Then("the machine has 9 coffees left") {
            assertEquals(9, machine.coffees)
            attach("Machine state", machine.state)
        }
    }

    @ParameterizedTest
    @Tag("pricing")
    @Scenario("Paying for a coffee")
    @MethodSource("payments")
    fun paying(euros: Int, served: Boolean) {
        val paid = When("I pay $euros €") { machine.pay(euros) }
        Then("the coffee ${served.phrase("is served", "is refused")}") { assertEquals(served, paid) }
    }

    companion object {
        @JvmStatic
        fun payments() = listOf(argumentSet("a-euro-short", 1, false), arguments(2, true), arguments(3, true))
    }
}
```

### Steps

`Given`, `When` and `Then` are `inline` functions in `given.kotlin` taking the text and a trailing
lambda, with a `callsInPlace(block, EXACTLY_ONCE)` contract. One shape covers both Java shapes: a
step returns its block's value, a `val` declared before the step may be assigned inside it, and a
`suspend` test may suspend inside it. They are capitalized because `when` is a keyword. Inside a
Kotest `BehaviorSpec`, the spec's own `Given`, `When` and `Then` members would win over these, which
is one reason Kotest is out of scope.

`WhenThen(whenText, thenText) { … }` and `attach` mirror the Java API. `attach` takes any value and
stores a non-`String` as `json` through kotlinx.serialization when the value's class is
`@Serializable`, and through the Java fallback otherwise.

### Step text: string templates and the compiler plugin

Kotlin compiles a string template to concatenation, which would leave nothing for the recorder to
take apart. **The `given-kotlin` compiler plugin** rewrites a string template passed to a step
function into the parts a `StepText` records, with each
hole's source text as its `expression` and the call's file and line as its anchor, as Kotlin's
power-assert plugin does for `assert`.

- **`"I pay $euros €"`** records `euros` as a value with expression `euros`. `${order.total}`
  records the expression `order.total`.
- **Format specs and phrases** are calls the plugin recognizes inside a hole, since templates have
  no spec slot: `${euros.fmt("%.2f")}` and `${served.phrase("is served", "is refused")}`. Both are
  ordinary functions that return the formatted text, so the code reads the same without the plugin.
- **A `Term` in a hole** records a term ref. `Term.toString()` returns its display text, so the text
  reads right without the plugin too.
- **Without the plugin**, a step's text is a plain `String`, exactly Python's plain string. A suite
  still runs and reports. Text that varies between cases then fails grouping, with a message naming
  the plugin as the fix.

The compiler plugin API is not stable, so the plugin is released per Kotlin version, and the
Gradle plugin picks the build matching the project's Kotlin version. A Kotlin version with no
matching build gets a warning and the plain-`String` behavior.

### The rest

- **Annotations** are the Java ones. `@Scenario(stories = [CheckoutStory::class])`.
- **Glossary constants** are properties of a generated `object Pg`, PascalCase as Kotlin's style
  guide allows for references to objects: `Pg.Guest`. `operator fun get` and `operator fun invoke`
  give Python's spellings, `Pg["Guest"]` and `Pg.X("other")`.
- **Stories** are objects: `object CheckoutStory : Story("Checking out") { val place = sentence(Pg.Guest, Pg.Places, "an", Pg.Order).named("place") }`.
- **Coroutines.** A coroutine can resume on another thread, so `given-kotlin` ships `GivenContext`,
  a `ThreadContextElement` that carries the current test and its open step onto whichever thread
  the coroutine resumes on. `runScenarioTest { … }` wraps kotlinx-coroutines-test's `runTest` with
  it.

## Glossary and stories

**A Markdown glossary is the default, and the build plugins generate constants from it.**

```kotlin
given {
    glossary {
        file = rootProject.file("GLOSSARY.md")
        handle = "Pg"
        format = GlossaryFormat.TABLE   // or PARAGRAPHS
        termColumn = "Term"
        kindColumn = "Kind"
        avoidColumn = "Avoid"
    }
}
```

The options are the ones `TableGlossary` and `ParagraphGlossary` take. A generation task, wired
before test compilation, writes `Pg` into generated test sources: a Java class with one
`public static final Term` per term, named in UPPER_SNAKE_CASE (`Pg.MARKDOWN_GLOSSARY`) with the
definition as its Javadoc, or the Kotlin object above when the Kotlin plugin is applied. A
misspelled term is a compile error, and the definition shows on hover. Two terms that generate the
same name report `GIVEN020` and stay reachable through `Pg.term("…")`, which the javac plugin
checks against the glossary (`GIVEN011`). The Maven plugin's `generate-glossary` goal does the same
in `generate-test-sources`.

The task also writes the glossary's path, format and column options into a class path resource,
and the capture file carries them, so `ingest` loads the same file with Python's `TableGlossary` or
`ParagraphGlossary`. That file is the authority, as in the .NET spec: when the two parsers disagree
on a name, `ingest` fails with the unresolved term refs listed.

**A code glossary** builds terms in a class:

```java
public final class Language {
    public static final Glossary PG = new Glossary();
    public static final Term GUEST = PG.actor("Guest", "Person booking accommodation.");
    public static final Term BOOK = PG.activity("book", "Reserve a room for a stay.");
}
```

`actor`, `workObject`, `activity` and `section` mirror Python's. The JUnit configuration parameter
`given.glossary=shop.Language` registers it, the counterpart of binding a glossary in
`conftest.py`. The capture file carries each term with its source location, and `ingest` builds the
glossary from them. One glossary per suite, as in Python.

**Stories** are classes:

```java
public final class CheckoutStory extends Story {
    public static final Sentence PLACE = sentence(GUEST, PLACES, "an", ORDER).named("place");
    public static final Sentence BREW = sentence(clause(BARISTA, BREWS, COFFEE), clause(BARISTA, SERVES, GUEST));

    public CheckoutStory() {
        super("Checking out", PLACE, BREW);
    }
}
```

They are found through the `stories` and `@Pin` elements of the suite's scenarios, and through the
configuration parameter `given.stories` for stories no scenario names yet. An unknown sentence in
`@Pin` is reported at build (`GIVEN021`). The capture file carries each story with its sentences'
parts as term names, and Python's kind inference runs over them unchanged.

## Runtime capture

### Finding the current test

JUnit has no static "current test", so `GivenExtension` keeps one in a thread-local, set as early
as JUnit allows and cleared after the test:

- `TestInstancePreConstructCallback`, with `getTestInstantiationExtensionContextScope` returning
  `TEST_METHOD` (JUnit 5.12), sets it before the constructor runs, so constructor and
  field-initializer steps know their test. With `@TestInstance(PER_CLASS)` there is no per-test
  construction, which is why a constructor then counts as shared setup.
- `BeforeEachCallback` sets it again, covering a thread switch between construction and the test.
- `InvocationInterceptor` records a parameterized case's arguments and the argument set's name.
- `LifecycleMethodExecutionExceptionHandler` records that an exception came from a `@BeforeEach` or
  `@AfterEach` method, which decides the `error` status below.
- `AfterEachCallback` checks that no step is left open and clears the thread-local.

The current test is a `TestIdentity`: the `ExtensionContext`'s unique ID, the method, the
arguments and the argument set's name. The unique ID is the same string the platform listener
receives for that test, so the two meet without any matching heuristics.

### Recorders

One recorder per running test lives in a `ConcurrentHashMap` keyed by unique ID, created lazily by
the first step call and emptied whenever its test starts (`TestInstancePreConstructCallback`, or
`BeforeEachCallback` under `@TestInstance(PER_CLASS)`), so a retry records afresh. The open steps live in a thread-local of immutable nodes, each pointing at its
parent, as the .NET design keeps them in an `AsyncLocal`. JUnit's parallel execution runs each test
on one thread, so concurrent tests do not see each other's steps.

A step on a thread with no current test records nothing and warns once, as a stray step does.
`Steps.propagate(task)` wraps a `Runnable`, `Callable` or `Supplier` so that it carries the current
test and its open step onto the thread that runs it, for tests that fan out to an executor. Their
steps append to the shared parent in the order they open, under a lock.

A step call from a test without `@Scenario` records nothing and warns once per test.

### Outcomes, from the platform listener

`GivenListener` implements the JUnit Platform's `TestExecutionListener` and registers itself
through `ServiceLoader`, so Gradle, Surefire and IDE runners all load it without configuration. It
records the start time in `executionStarted` and takes the rest from `executionFinished` and
`executionSkipped`:

| JUnit outcome | Status |
|---|---|
| `SUCCESSFUL` | `passed` |
| `FAILED` | `failed`, or `error` when the exception came from the constructor, a field initializer or a `@BeforeEach` method, or from an `@AfterEach` method after a passing body |
| `ABORTED` (a failed assumption) | `skipped`, the exception's message as `reason` |
| `executionSkipped` (`@Disabled`, a condition) | `skipped`, JUnit's reason as `reason` |
| a container that failed before its tests ran (`@BeforeAll`) | `error` for each scenario under it that never started, with the container's exception |

Nothing in Jupiter maps to `xfailed`. The duration is measured from `executionStarted` to
`executionFinished`. The exception is the `Throwable` JUnit hands over, never parsed text.

A result is a scenario when its `MethodSource` names a method carrying `@Scenario`. At
`testPlanExecutionFinished` the listener turns every scenario result into a case, with the recorder
for its unique ID if one exists and an empty step list otherwise, so a scenario that narrates
nothing still appears. Then it writes the capture file.

**Retries** record their last attempt, by the schema spec's rule for
[retries](../2026-11-22-language-neutral-schema-design.md#statuses). Surefire's
`rerunFailingTestsCount` reruns a failed test as a second test plan in the same JVM, under the same
unique ID. So the listener keeps its results across test plans, a later result replacing an earlier
one, and rewrites the JVM's capture file at the end of each plan. Gradle's test-retry plugin reruns
a failed test in a later round, usually in another fork, so the retry lands in another capture file
under the same node ID. `ingest` keeps, for each node ID, the case from the latest capture, by the
.NET spec's [`pytest-given ingest`](https://github.com/nwilbert/pytest-given/blob/f25ed3b6/docs/specs/proposed/2026-11-10-dotnet-integration-design.md#pytest-given-ingest).

### Tracebacks

The recorder builds `ErrorInfo` from the `Throwable`:

- **Frames** come from `getStackTrace()`, one `TracebackFrame` per element with a line number.
  `StackTraceElement` holds the class, method, file name and line, so no text is parsed. The path
  comes from the scenario index's class-to-file map, and `code` is that file's line.
- **`is_internal`** is true for frames in the `given`, `org.junit`, `org.opentest4j`, `java`,
  `jdk`, `sun`, `kotlin` and `kotlinx.coroutines` packages, and for frames whose class the index
  does not know.
- **`message`** is `getMessage()`, empty where it is `null`.
- **`error_tail`** is `ExceptionClass: message`, with the fully qualified class name, as the JVM
  prints it.
- **Causes** come from `getCause()`, root first. `InvocationTargetException`, `ExecutionException`
  and `CompletionException` are unwrapped first, since they only record how the exception
  traveled. Suppressed exceptions are left out.

### Source locations, identities, suites and slugs

Java has no counterpart of C#'s `[CallerFilePath]`. **The javac plugin writes a scenario index**
instead: a class path resource per compiled class, giving its source file's path relative to the
source root (POSIX-separated), each scenario method's declaration line and its parameter names. The
build plugins pass the source root, defaulting to the directory holding `.git`, and apply the javac
plugin to main sources too, where it only writes the class-to-file map that traceback frames need.

Step anchors (`CapturedStep.source`) come from a `StackWalker` at the step call: the caller's class
and line, with the path from the index. In Kotlin the compiler plugin passes file and line at the
call instead, since an `inline` function's line numbers are remapped.

The identity fields take what a JVM developer already sees:

| Field | Value | Example |
|---|---|---|
| `id` | The method as JUnit's method selector writes it: the binary class name, `#` and the method name, with the parameter types only when the class overloads that name. A nested class reads `Outer$Inner`. | `shop.CoffeeTest#paying` |
| `case_identity.id` | The case ID (see [Parameterized tests and parameter tables](#parameterized-tests-and-parameter-tables)). | `2, true` |
| `case_identity.node_id` | Built from `id` and the case ID. The invocation's JUnit unique ID ends in its position (`[test-template-invocation:#2]`), which would pair the wrong cases once rows are reordered. | `shop.CoffeeTest#paying[2, true]` |
| `suite` | The package's segments, then the class, then each nested class. | `["shop", "CoffeeTest"]` |
| `slug` | The class and method, as the .NET spec makes slugs. | `CoffeeTest/paying` |

Slugs are made unique in `ingest` across the merged captures, by the rule the .NET spec gives.

## The capture file

The capture file is the .NET spec's, unchanged in shape. The JVM writes one per test JVM, since
Gradle's `maxParallelForks` and Surefire's `forkCount` run several, named
`<project>-<random suffix>.capture.json` in the capture directory. `ingest` merges them as it
merges a .NET solution's assemblies.

`metadata.tools` names a language for each language the scenarios are written in (`Java` with the
JDK's feature version, `Kotlin` with `KotlinVersion.CURRENT`), the runtime (the JDK's vendor and
full version), the runner (`junit-jupiter` and its version) and the recorder (the library and its
version).

One addition, which the .NET recorder can use too: an optional `lint` object carrying the runtime
lint settings (`given_lint_*` keys and values). A JVM project has no `pyproject.toml` for `ingest
--lint` to read, so the build plugins write their DSL's lint settings into the capture, and `ingest`
reads them there before falling back to a `pyproject.toml`. It bumps the capture's
`schema_version` if the .NET integration has shipped version 1 by then.

## Python-side changes

The capture file, `pytest-given ingest`, the rendering seam in grouping and the `Dialect` table are
specified in the .NET spec. Whichever integration lands first builds them. This design adds:

- **Java and Kotlin spellings** in the `Dialect` table: "use a template placeholder" or "use a
  string template and the given-kotlin compiler plugin", and `@Scenario(groupCases = false)`. A
  message takes its dialect from the source file extension of the scenario it is about (`.java`,
  `.kt`), so a suite mixing both languages gets each message in the right one.
- **The capture's `lint` object**, read by `ingest --lint`.

Nothing else changes. A report built from a JVM capture is an ordinary report: `pytest-given
report` re-renders it, and `delta`, `coverage` and `citations` read it.

## Static analysis

The runtime lint rules read the recorded tree and run in `ingest` unchanged. The rules that read a
step body's syntax become checks in `given-javac`, a javac plugin (`com.sun.source.util.Plugin`)
that runs after attribution, as Error Prone does, so it sees resolved types. The build plugins pass
`-Xplugin:Given`. Findings appear at build and in IDEs that build through Gradle or Maven.

Severities are set in the build plugins' DSL, and `@SuppressWarnings("GIVEN103")` on a method or
class silences a rule there, replacing `given_lint_ignore` for these rules.

| Id | Severity | Rule |
|---|---|---|
| `GIVEN001` | error | A `StepScope` used neither as a try-with-resources resource nor as the receiver of `run`. |
| `GIVEN002` | error | A `when` or `then` step in a constructor, a field initializer or a `@BeforeEach` method. |
| `GIVEN003` | error | A step of one phase nested lexically inside a step of another. |
| `GIVEN004` | error | `@Scenario` on a method that is not a `@Test` or a `@ParameterizedTest`. |
| `GIVEN005` | error | A scenario with no title, no `@DisplayName` and no backticked Kotlin name. |
| `GIVEN006` | error | A scenario with both a `@Scenario` title and a `@DisplayName`. |
| `GIVEN010` | error | A constant template whose placeholder count differs from its argument count, a placeholder that is not a bare identifier, a malformed spec, or an annotation placeholder naming no parameter. |
| `GIVEN011` | error | A `{@Term}` token or `Pg.term("…")` naming no glossary term. |
| `GIVEN012` | error | A `java.util.Formatter` conversion with a width. |
| `GIVEN013` | warn | A step template that is not a compile-time constant. |
| `GIVEN014` | error | A placeholder whose name differs from its argument, where the argument is a bare identifier. |
| `GIVEN020` | warn | Two glossary terms that generate the same constant name. |
| `GIVEN021` | error | A `@Pin` naming no sentence of its story. |
| `GIVEN101` | error | `empty-step`: a step body with no statement that does anything, or, for `when` and `then`, only an `attach` call. |
| `GIVEN102` | error | `then-without-check`: a `then` with no checking call. |
| `GIVEN103` | warn | `conditional-check`: a `then` whose checks all sit under an `if`, a loop, a `switch` or a `catch`. |
| `GIVEN104` | warn | `check-outside-then`: a checking call inside a `given` or `when`, the `whenThen` body excepted. |
| `GIVEN105` | warn | `action-in-then`: no `when` performs an action, and a `then` folds it into its check. |
| `GIVEN106` | warn | `unused-interpolation`: a placeholder whose argument names a local or parameter the step's body never uses. |

The ids match the .NET spec's where the rule is the same. A *checking call* is a call on JUnit's
`Assertions` or `Assumptions`, a call whose name starts with `assert`, `verify` or `fail` (AssertJ,
Hamcrest, Truth, Mockito), or an `assertThrows` passed as a `whenThen` body. A DSL setting extends
the list.

Kotlin gets the same rules later, as checkers in the compiler plugin.

## Running it

```kotlin
plugins {
    id("io.github.nwilbert.given") version "0.1.0"
}
```

```
./gradlew givenReport
```

`givenReport` runs the test task with capture switched on, then runs `ingest` over the captures
through the command in `GIVEN_INGEST_COMMAND`, defaulting to
`uvx pytest-given==<lowest compatible version> ingest`, writing
`build/reports/given/index.html`. A missing `uvx` is a warning with the manual command printed,
never a failed build. Maven gets `mvn test -Dgiven.capture` and the `given:report` goal.

Captures stay in the capture directory after a run, so the test task clears it before it starts.
Gradle's test-retry plugin runs its retry rounds inside the same task, after the clearing. With
`given.capture` set, the Maven plugin clears it in `process-test-classes`, before Surefire starts.
Surefire's reruns and forks all come after that, and the plugin never clears before
`integration-test`, where it would delete the captures Surefire wrote earlier in `mvn verify`.

Outputs are opt-in, as with pytest-given: a bare `./gradlew test` writes nothing. Without a build
plugin, the JUnit configuration parameter `given.capture.dir` switches capture on, in
`junit-platform.properties` or as a system property.

## Option: importing JGiven reports

Not part of the phases. This section designs it so it can be picked up independently, since it is
Python-only and needs none of the JVM code.

`pytest-given ingest --from jgiven DIR` reads every `*.json` in a JGiven report directory
(`target/jgiven-reports/json`, `build/jgiven-results/test`), one JGiven `ReportModel` per test
class, and builds the scenarios itself. JGiven has already decided the grouping, and its step
arguments carry the step method's parameter names, not the test's, so `group_parametrized` cannot
redo it. Everything after grouping runs as for a capture.

| JGiven | pytest-given |
|---|---|
| `ReportModel.className` | `suite`: package segments and class, a `$` splitting nested classes |
| `ScenarioModel.className` + `testMethodName` | `id`, as `class#method` |
| `ScenarioModel.description` | the title |
| tags (`tagMap`, `tagIds`) | tags, each as JGiven shows it: its name, then its value when it has one |
| a step's words | the step's narration. The first word, when it is an intro word, gives the phase: `given`, `when` or `then` as named, and `and`, `but` and any custom intro word continue the previous phase. A scenario whose first step has none starts in `given`. Words join with spaces, as JGiven joins them. |
| an argument word (`ArgumentInfo`) | a `NarrationValue`: `formattedValue` rendered, `argumentName` as the expression |
| `nestedSteps` | child steps of the same phase |
| `casesAsTable` with `derivedParameters` | one scenario, its narration from the first case with each argument word that has a `parameterName` as a placeholder, a parameter column per derived parameter, and each case's `derivedArguments` as its cells |
| several cases without `casesAsTable` | a per-case scenario per case, its case ID the case's `description` when set, else its `explicitArguments` joined with `, `, and its node ID `class#method[<case ID>]` |
| `SUCCESS`, `FAILED`, `ABORTED` | `passed`, `failed`, `skipped` |
| `SCENARIO_PENDING`, `SOME_STEPS_PENDING` | `skipped`, with the reason `pending` |
| `errorMessage` + `stackTrace` | `ErrorInfo`: `errorMessage` as `message`, the stack trace's lines before its first `at` line, which name the exception, as `error_tail` (`null` where there are none), frames parsed from the `at pkg.Class.method(File.java:12)` lines. An importer is a recorder, so it may parse what its runner wrote. |
| `durationInNanos` | `duration_ms` |
| text and JSON attachments | attachments |
| PNG, JPEG, GIF, WebP and SVG attachments | image attachments, decoded from base64 into the report's folder |
| other binary attachments, `@Table` arguments, section titles, step comments | dropped, each kind counted in one warning |

What the import cannot give: source locations and links (JGiven records none), term refs and
stories (a `--glossary` option loads a Markdown glossary, but no step refers to it), the static
lint, and `error` statuses. `metadata.tools` names JGiven as the runner with a `null` version,
since its JSON carries none, and pytest-given as recorder and builder.

The reader validates only the fields it uses, ignoring the rest, and is tested against committed
JSON from JGiven 2.0 and 3.0. It is a new package, `jgiven/`, depending on `model/` only, like
`delta/`.

Whether to build it: it makes pytest-given's HTML report, delta and citations available to an
existing JGiven suite in days, and it gives a JGiven team a reason to try the report before
rewriting any test. It also adds a second input contract that JGiven controls and may change
without notice.

## Option: forwarding steps to Allure

Not part of the phases. A team already on Allure keeps its Allure report and dashboards while
adopting this design, with no second set of steps.

`given-allure` forwards every step to Allure's public lifecycle API in `allure-java-commons`,
alongside the team's `allure-junit5`. `given-core` gains a step listener interface, loaded through
`ServiceLoader`, and `given-allure` is its one implementation, so the module is picked up by being
on the test class path.

| This design | Allure |
|---|---|
| a step opens | `AllureLifecycle.startStep`, named by the phase and the rendered text (`When I pay 2 €`), under the innermost open step or the test |
| a value hole | a step parameter, the hole's name with its rendering |
| a term ref | its display text in the name |
| a step closes | `updateStep` with `passed`, `failed` for an `AssertionError` or `broken` for any other exception, as Allure's own steps record them, then `stopStep` |
| `attach`, `attachJson` | an Allure attachment on the open step |

Allure keeps reporting each parameterized invocation as its own result, and its labels stay its
own: `@Scenario` titles, tags, term refs and stories reach only the pytest-given report.

Whether to build it: it takes one small module and removes the most likely reason a JVM team would
not try this design. It also ties a module to Allure's lifecycle API. A spike checks that a step in
a constructor or a `@BeforeEach` method reaches the Allure test result, which `allure-junit5`
starts from the platform listener.

## Repository layout and testing

The JVM code lives in this repository under `jvm/`, a Gradle multi-project build, so a change to
the capture contract lands with both recorders in one commit. A `jvm` nox session builds and tests
it with a JDK 21, and a CI job runs that session.

- **Golden captures.** The coffee shop and hotel booking examples, ported to Java and Kotlin, write
  their captures into `examples/jvm/`. `uv run nox -s jvm_examples` regenerates them and their
  reports, and `reports_current` covers them. Python's `ingest` tests read the committed captures,
  so the Python suite tests the contract without a JDK.
- **Unit tests** cover the template parser, the recorder and the capture writer without JUnit
  running a suite. The javac plugin is tested with Google's compile-testing, the Kotlin compiler
  plugin with Kotlin's compiler test harness, and the build plugins with Gradle TestKit and the
  Maven invoker.
- **End-to-end tests** run the example suites through Gradle and Maven and compare the captures
  with the committed ones.
- **Self-report.** The JVM libraries' own tests are narrated with them.

The authoring skill gains a JVM companion, shipped in the `given-core` jar and installed by
`pytest-given skills install --jvm`, restating the narration rules with the Java and Kotlin
spellings.

## Phases

1. **Spikes** (below).
2. **Java MVP.** Core, the extension and the listener, steps in both shapes, templates with values
   and phrases, `attach`, `@Scenario` with JUnit tags, parameterized tests with case IDs and
   renderings, retries, the capture writer, the javac plugin's index, the Gradle plugin with
   `givenReport`. On the Python side, `ingest` and the rendering seam if the .NET work has not built
   them, and the Java dialect. Term refs through `Pg.term("Guest")` against a Markdown glossary.
3. **Domain model.** Generated glossary constants, code glossaries, stories and pins,
   `@GivenFixture`, `@Given` parameters, the `GIVEN0xx` checks.
4. **Kotlin.** The step functions, the compiler plugin, the Kotlin glossary and story spellings,
   `GivenContext`.
5. **Lint and polish.** The `GIVEN1xx` checks, the capture's `lint` object, the display name
   generator, the Maven plugin, the skill.

## Spikes

1. **The current test before construction.** Does `TestInstancePreConstructCallback` with the
   `TEST_METHOD` scope receive a context whose unique ID equals the listener's, for plain tests,
   parameterized invocations and `@Nested` classes, on JUnit 5.12 and 6?
2. **Setup failures.** Which hooks see an exception from a constructor, a field initializer and a
   `@BeforeEach` method, so the recorder can tell `error` from `failed`? Does a failed `@BeforeAll`
   leave its tests unreported, as the outcome table assumes?
3. **Argument sets.** Can an extension read an argument set's name, or only the display name built
   from it?
4. **StackWalker.** The cost per step call, and finding the right caller frame through lambdas and
   `run`.
5. **The javac plugin.** Writing class path resources under Gradle's incremental compilation and
   Maven, and running inside IntelliJ's Gradle-delegated build.
6. **The Kotlin compiler plugin.** Rewriting template arguments in K2's IR, the range of Kotlin
   versions one build supports, and IntelliJ in K2 mode showing no false errors.
7. **Listener registration** through `ServiceLoader` under Gradle, Surefire and IntelliJ's runner,
   and one capture per fork.
8. **Coroutines.** `GivenContext` under `runTest` with `withContext(Dispatchers.IO)` inside a step.
9. **Retries.** Does Surefire's rerun keep the unique IDs of the first run and call
   `testPlanExecutionFinished` once per plan? Where does Gradle's test-retry plugin run a retry?
10. **The display name generator.** Does IntelliJ's runner show the names it gives, and does it
    compose with a project's own `@DisplayNameGeneration`?

## Risks

- **Kotlin compiler plugin churn.** A plugin build per Kotlin version is a standing release cost.
  Without a matching build, Kotlin falls back to plain strings, which still report but cannot group
  varying text.
- **javac only.** The javac plugin does not run under Eclipse's compiler. There, scenarios have no
  index: no source locations (the report's `source` is optional), parameter names only with
  `-parameters`, and no static lint.
- **Two glossary parsers.** The build plugins and Python both read `GLOSSARY.md`. `ingest`
  resolving every term ref against Python's parse keeps a disagreement from going unseen.
- **Version skew** between a Maven Central release and a PyPI release, handled as in the .NET spec:
  `givenReport` pins the `pytest-given` version it runs, and `ingest` refuses an unknown capture
  version.
- **A young JUnit API.** The extension-context scope for pre-construct callbacks arrived in JUnit
  5.12, which sets the floor.

## Open questions

- **The name.** Artifact ids and the package need a name that says "the JVM side of pytest-given"
  and cannot be confused with JGiven. `given` and `io.github.nwilbert` are placeholders.
- **Kotlin step names.** Capitalized `Given`, `When`, `Then` match C# and Kotest but collide with
  Kotest's members. Lowercase `given`, `whenever`, `then` avoid that and read less evenly.
- **Tags.** Reading JUnit's `@Tag` keeps one source of truth, but every class-level `@Tag` then
  shows in the report. A `tags` element on `@Scenario` would keep the two apart.
- **A literal hole**, shared with the .NET spec: Java and Kotlin have no `!r` either.
- **The JGiven import**: whether, and when.
- **The Allure bridge**: whether, and when.

## Left to the builder

- Whether `Steps` and the Kotlin functions share one recorder entry point or two.
- The scenario index's resource format and location.
- The `<random suffix>` of capture file names.
- How the Gradle plugin picks the Kotlin compiler plugin build for a Kotlin version.
