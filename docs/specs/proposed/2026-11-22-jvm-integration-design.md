# JVM Integration — Design Spec

## Goal

Let Java and Kotlin test suites narrate scenarios the way pytest-given suites do: given/when/then
blocks inline in ordinary JUnit test methods, step text with typed values and term refs,
parameterized tests merged into one scenario with a parameter table, a glossary and stories.

The JVM side is a recorder of its own, in its own repository. It builds the report itself, including
grouping, the glossary and slugs, and writes the report JSON that the
[language-neutral report schema](../2026-11-22-language-neutral-schema-design.md) defines. That JSON
is the whole interface to pytest-given
([Other languages](../2026-11-22-language-neutral-schema-design.md#other-languages)):
`pytest-given report` renders it as HTML or Markdown, and `delta`, `citations` and `coverage` read
it as they read a pytest report.

[Given.js](https://github.com/nwilbert/given-js/blob/main/docs/specs/2026-11-22-typescript-integration-design.md)
is the first recorder built this way, and the [.NET
integration](2026-11-10-dotnet-integration-design.md) is designed the same. Where they settled a
question that the JVM shares, this spec takes their answer.

## Intent

The JVM's established code-first BDD tool is JGiven. It narrates tests too, but through stage
classes whose method names become the step text, and it carries no glossary, stories, citations,
delta or lint (see [JGiven](#jgiven)). Allure, the JVM's most widely used test report, records
steps inside plain test bodies, but as finished strings with no phases (see [Allure](#allure)).
Cucumber covers Gherkin. None of them narrates a plain test body inline with phases.

The price is another implementation of grouping and the glossary, in Java. It buys a build that needs
no Python and one versioned contract. The rules themselves stay pytest-given's: this spec names where
each is defined, and the Java tests follow those definitions case by case.

## Goals, non-goals, anti-goals

**Goals**

- A Java authoring surface that feels native: an annotation for scenario metadata,
  try-with-resources blocks for steps, template step text, generated glossary constants.
- A Kotlin authoring surface that feels native: inline step functions with trailing lambdas and
  ordinary string templates.
- JUnit Jupiter as the test framework, on JUnit 5.14 or later, JUnit 6 included. 5.14 is the last
  minor release before 6 and the first with the public `ParameterInfo` that hands an extension a
  case's arguments. *My call:* 5.12 would do with a second way to read them.
- Parameterized tests (`@ParameterizedTest` with any argument source) merged into one scenario with
  a parameter table, under the same rules pytest-given applies.
- The static half of the narration lint as a javac plugin, reported at build.
- Gradle and Maven plugins that wire everything up and build the report.
- A valid v1 report JSON from a build with no Python installed.

**Non-goals**

- Authoring on other JUnit Platform engines: Kotest, Spock, TestNG, JUnit 4 through Vintage. The
  platform listener sees their results, but `@Scenario` and the recorder rely on Jupiter's extension
  model. A Kotest adapter would be one class later.
- Scenarios in a `@ParameterizedClass`, which runs each test method once per row of the class. Its
  rows would be leading columns of every scenario's table. A later addition, refused until then
  (`GIVEN004`).
- One report for several modules or test tasks (see [One report per test
  task](#one-report-per-test-task)).
- Scala, Groovy and Clojure.
- Android instrumented tests, which do not run on the JUnit Platform.
- JGiven's stage classes as an authoring form.
- Java below 17. JUnit 6 requires it, and the libraries target Java 17 bytecode.

**Anti-goals**

- Re-implementing the HTML and Markdown renderers, the delta, citations or coverage in Java. They
  read report JSON, so `pytest-given` serves every recorder.
- A build that needs Python. Only rendering and the commands above need `pytest-given`.
- A second published format. What a test JVM hands the build plugin is internal to a release (see
  [From test JVM to report](#from-test-jvm-to-report)).
- Bytecode weaving or a Java agent. Everything goes through JUnit's extension API, javac's plugin
  API and Kotlin's compiler plugin API.
- Depending on JGiven internals.

## Approaches

**How to bring pytest-given to the JVM**, given that JGiven and Allure are already there.

- **An own JVM recorder** (chosen). Java and Kotlin libraries on JUnit Jupiter record inline
  narration and build the report. This is the only approach that brings inline narration, term refs,
  stories and the static lint to the JVM. It is also the most work.
- **A JGiven extension** (rejected). A JGiven module would add term refs, stories and source
  locations while tests run. The only hook for that is `ScenarioListener`
  in JGiven's `com.tngtech.jgiven.impl.intercept` package: an internal interface with 16 methods
  and one slot, which JGiven's own `ScenarioModelBuilder` fills. Wrapping it ties every release to
  JGiven internals, and it keeps JGiven's stage authoring, which inline narration exists to
  replace. Worth revisiting if JGiven publishes a listener API. Its issue #468 asks for a defined
  public API.
- **Reading Allure's steps** (rejected). Allure has a public listener API
  (`io.qameta.allure.listener.StepLifecycleListener`, loaded through `ServiceLoader`), so a module
  could build a report from the steps a suite already records with `Allure.step` and `@Step`.
  But an Allure step is a finished string with no phase, and a `@Step`'s parameters are listed
  beside its name rather than placed in it. The report would have no phases, no holes for grouping
  to match and no term refs.
- **Converting JGiven's JSON** (a design of its own, not yet decided). A converter reads the JSON
  JGiven writes and builds a report from it. It asks nothing of a JGiven user, but brings over none
  of what JGiven lacks. The [JGiven import
  spec](https://github.com/nwilbert/pytest-given/blob/0f0af194/docs/specs/proposed/2026-12-10-jgiven-import-design.md)
  on the `jgiven-import` branch designs it.

**Where the report is built.**

- **In the build plugin, after the test task** (chosen). A test task may run several JVMs and a retry
  may use another one, so no test JVM sees every case. The plugin does. It can also fail the build,
  which a JUnit listener cannot, and it keeps the Markdown and JSON libraries that building a report
  needs off the test class path, where they could conflict with the tested code's.
- **In each test JVM** (rejected as the default). It works for one JVM alone. It stays as the way to
  use the libraries [without a build plugin](#without-a-build-plugin).
- **In Python, from a capture file** (rejected, and the first version of this spec). A new
  `pytest-given ingest` would have needed Python on every build, a second versioned contract, a seam
  in grouping for values that Python cannot format, and Java and Kotlin spellings in Python's
  messages.

## JGiven

JVM teams will compare against JGiven (3.0.0, October 2026, Java 21, a `jgiven-junit6` module).

| | JGiven | This design |
|---|---|---|
| Authoring | Stage classes (`Stage<SELF>`). A step is a method whose snake_case name becomes its text, `$` marks where an argument goes, and `@As` overrides the text. Fields annotated `@ProvidedScenarioState` and `@ExpectedScenarioState` carry state between stages. | Steps are blocks inside ordinary test methods. Text is a template string or a Kotlin string template. |
| Parameter tables | `CaseArgumentAnalyser` runs on the report: when every case has the same step structure, the step arguments whose printed values differ become columns, named after a test parameter with equal values or else after the step method's parameter. Structurally different cases are listed one by one, without a message. | Holes are matched to parameters by name, a cell must read the way its hole rendered, and a tree that would mislead fails the run. |
| Domain vocabulary | Tags: annotations meta-annotated with `@IsTag`, with values, descriptions and hierarchies. | Glossary, term refs, stories and pins, and JUnit's own `@Tag`s as tags. |
| Report | One JSON file per test class (`jgiven-reports/json/<class>.json`), with no source locations and the stack trace as lines of text. An HTML5 app, AsciiDoc and plain text. | The pytest-given report, with source links, the delta, citations and story coverage. |
| Lint | None. | Static rules in a javac plugin, runtime rules when the report is built. |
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
| Lint | None. | Static rules in a javac plugin, runtime rules when the report is built. |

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
 JVM test project                                            optional, needs Python
┌────────────────────────────────────────────────────┐
│ in the test JVMs                                   │
│   given-core    steps, StepText, recorder          │
│   given-junit   Jupiter extension, platform        │
│                 listener                           │
│   given-kotlin  step functions                     │
│        │ recorded cases                            │     pytest-given report  → HTML / MD
│        ▼                                           │────▶ pytest-given delta
│ in the build, after the tests                      │ JSON pytest-given citations
│   given-report  grouping, glossary, slugs,         │     pytest-given coverage
│                 runtime lint rules, report writer  │
│   Gradle plugin, Maven plugin: wiring, glossary    │
│                 constants, pytest-given's commands │
│ in the compiler                                    │
│   given-javac   scenario index, lint rules         │
│   given-kotlin-compiler   string templates, index  │
└────────────────────────────────────────────────────┘
```

Artifact and package names are working names (see [Open questions](#open-questions)). Code
samples use the package `given`.

`given-core` depends on no test framework and on no library. `given-junit` depends on Core,
`junit-jupiter-params` and `junit-platform-launcher`, and holds both the extension and the listener,
since they share the recorders. `given-kotlin` depends on Core and the Kotlin standard library.
`given-javac` and `given-kotlin-compiler` are compile-time dependencies only. `given-report` reads
recorded cases and never a JUnit type, so it is unit-testable without a suite. The build plugins add
all of them, so a project applies one plugin. All artifacts are released together under one version.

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
| `Annotated[str, given(lambda x: t'… {x} …')]` | `@Given("… {x} …") String x` on a parameter | `@Given("… {x} …") x: String` |
| `@when(lambda amount: t'I insert {amount}')` on a helper | a helper that opens its own step | the same |
| `t'… {name!r} …'` | `given("… {name} …", literal(name))` | `Given("… ${name.literal()} …") { … }` |
| `g['Guest']`, `g['guest']` | `Pg.GUEST` or `Pg.get("Guest")`, `Pg.GUEST.l()` or `Pg.get("guest")` | `Pg.Guest` or `Pg["Guest"]`, `Pg.Guest.l` or `Pg["guest"]` |
| `g['guest'].s`, `g['x']('other')` | `Pg.get("guest").s()`, `Pg.X.as("other")` | `Pg["guest"].s`, `Pg.X("other")` |
| `g.term('foo')` | `PG.term("foo")` on a code glossary | the same |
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

**Annotation strings.** An annotation element must be a compile-time constant, so a title can hold
neither a `Term` nor a value. Titles, `@GivenFixture` labels and `@Given` parameter labels therefore
have a small grammar of their own:

- `{name}` and `{name:spec}` name a test parameter, filled per case. The spec is the one step text
  takes ([below](#step-text-templates)).
- `{name:true phrase|false phrase}` words a Boolean.
- `{@Guest}` is a term ref. The lookup ignores case and the ref reads as spelled, so `{@guest}` shows
  *guest*, as `g['guest']` does in Python. `{@Guest.l}`, `{@Guest.s}` and `{@Guest:other form}` are
  the other handle forms.
- `{{` and `}}` are literal braces.

Placeholders and term refs combine freely in one title. A `@GivenFixture` label takes term refs and
no placeholder, since shared setup has no case.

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
fails the test. Both are [authoring errors](#authoring-errors).

**Nesting follows Python's rules.** A step may nest inside a step of the same phase, and a step of
another phase raises `GivenException`, which fails the test. A scope closed out of order raises
too. Closing a scope twice does nothing.

**`whenThen("…").then("…").run(body)`** records a `when` around the body and a sibling `then` once
the body returns normally, the Java shape of `when_then`. `whenThen` opens nothing until `run`.

**`attach(label, content)`** attaches to the innermost open step. Called with no step open, it
raises.

- A `String` is stored as text.
- A `byte[]` or a `Path` is an image, such as Playwright's `page.screenshot()`. Its bytes tell a
  PNG, JPEG, GIF or WebP, a `.svg` file name or a third argument, `"image/svg+xml"`, an SVG, and
  anything else raises, by the [rules pytest-given
  applies](../2026-11-27-image-attachments-design.md#writing).
- `attachJson(label, value)` stores `json`, serialized with Jackson or Gson, whichever is on the test
  class path, and raises naming both when neither is.

**Pins** go on the scope before its body runs: `when("…").pin(CheckoutStory.PLACE)`, in a
try-with-resources header or before `run`.

#### Authoring errors

A `GivenException` marks a mistake in using the library, such as a `then` inside a `when`. It fails
its test where it is thrown, and the recorder keeps it as well, so a test that catches it (an
`assertThrows(Exception.class, …)` around the wrong code) or passes on a retry still fails the build.
As in pytest-given, no report is written then. The build prints each message instead.

### Step text: templates

Java has no string interpolation. String Templates were previewed in JDK 21 and 22 and withdrawn in
JDK 23. So a step takes a template and its arguments, `when(String template, Object... args)`, as
logging and formatting methods do. Each placeholder takes the next argument in order.

- **`{name}`** records a `NarrationValue` with the argument's rendering. The recorder keeps `name`
  as its expression, which the report does not carry. `name` must be a bare identifier. It is what
  grouping matches against parameter names, so the author names the column. When the argument is
  itself a bare identifier, the javac plugin requires the two to match (`GIVEN014`), which catches a
  placeholder that names the wrong argument.
- **`{name:%.2f}`** renders with a `java.util.Formatter` conversion. The recorder keeps the spec for
  [grouping](#grouping). A conversion with a width (`%10s`) is rejected (`GIVEN012`), since it pads
  for a monospaced console.
- **`{name:true phrase|false phrase}`** words a Boolean. A grouped scenario's placeholder keeps both
  phrases. A non-`Boolean` argument raises, as in Python.
- **A `literal(x)` argument** is a value whose exact characters matter, such as a padded string, as
  with Python's `!r`. Its placeholder in a grouped scenario sets `literal`. `GIVEN014` compares the
  placeholder's name with the argument inside. *My call*, following Given.js's `literal(…)`.
- **A `Term` argument** records a `NarrationTermRef`, whatever its placeholder is called.
- **Values render with `Locale.ROOT`**, so a report reads the same on every machine. Without a
  spec, a value renders with `String.valueOf`, and `null` renders as `null`. The JUnit configuration
  parameter `given.locale` overrides the locale for a suite narrated in another language.
- **Markdown is read within each literal part alone**, as pytest-given reads it. A span whose markers
  sit on either side of a hole (`"I buy **{n}** coffees"`) would show its markers, so it raises.
- **A placeholder count that differs from the argument count** raises at the call, and the javac
  plugin reports it at build when the template is a constant (`GIVEN010`).
- **A template that is not a compile-time constant** still works but is reported (`GIVEN013`),
  since text built by concatenation varies between cases and fails grouping.

### Parameterized tests and parameter tables

A `@ParameterizedTest` with `@Scenario` is grouped like a parametrized pytest test.

- **Arguments** come from `ParameterInfo.get(ExtensionContext)`, which the extension reads before the
  test's setup runs, so a case that fails in setup still has its cells. [Spike 3](#spikes) checks how
  early it answers and whether the arguments are the instances the method receives.
- **Columns** are the method's parameters that take an argument, in order. Parameters JUnit fills
  through a `ParameterResolver` (`TestInfo`, `@TempDir`) come after them and are not columns. An
  `ArgumentsAccessor` or `@AggregateWith` parameter is one column, printed like any other value.
- **Parameter names** come from the scenario index the javac plugin writes (see
  [Source locations, identities, suites and slugs](#source-locations-identities-suites-and-slugs)),
  so no `-parameters` flag is needed. Without the index, the names come from reflection, and a
  method compiled without `-parameters`, whose names read `arg0`, fails the build with the fix named.
- **Parameter cells** are each argument printed as a hole without a spec renders it, in the same
  locale, a `Boolean` as a JSON Boolean, and `null` as the string `"null"`. The recorder prints them
  before the test runs, so a test that changes an argument does not change the table.
- **Case IDs** are the case's arguments printed with `Locale.ROOT` and joined with `, `: `2, true`.
  An argument set's name (`Arguments.argumentSet`) is a custom ID and sets `custom_id`.
  A `Named` argument prints as its name, in the case ID and in its cell. Duplicates get numeric
  suffixes (`2, true (2)`). `@ParameterizedTest(name = …)` changes only JUnit's display name.
- **`@Given("a {size} cup") String size`** on a parameter is the counterpart of
  `Annotated[str, given(lambda size: t'…')]`. Its placeholders name the method's parameters
  (`GIVEN010`).

`@Scenario` on a `@RepeatedTest`, a `@TestFactory` or another `@TestTemplate` is an error
(`GIVEN004`): none of them has parameters to make a table from. The build plugin refuses such a
scenario too, since Kotlin and Eclipse's compiler run no javac plugin.

### Grouping

`given-report` groups a parameterized test's cases into one scenario by pytest-given's rules, which
stay the authority for every recorder: the
[per-case columns spec](../2026-08-14-parametrized-case-columns-design.md) for what becomes a column,
and the eight refusals in `grouping/checks.py`, which has gained three since that spec. The grouped
step tree shows only what every case shares, and anything that varies becomes a column:

- A hole that names a test parameter becomes a placeholder for its `param` column, whether or not it
  varies.
- A varying hole of another name becomes a `derived` column of that name.
- An attachment whose content varies under one label becomes an `attachment` column.

The refusals, each with its fix:

| Rule | Refused | Fix the message names |
|---|---|---|
| 1 | Step text that varies but records no holes. | Java: a template placeholder. Kotlin: a string template and the compiler plugin. |
| 2 | A varying hole whose expression is not a bare name, such as Kotlin's `${order.total}`. | Bind it to a `val` and narrate that. A Java placeholder is always a bare name. |
| 3 | A hole that names a test parameter but renders another value than its column holds. | Rename the placeholder or the local. |
| 4 | A term ref that varies between cases. | Split the term ref from the value. |
| 5 | A step whose set of attachment labels differs between cases. | Use a constant label. |
| 6 | Cases that narrate different steps, wording, specs or pins. | `groupCases = false`. |
| 7 | A title's phrase spec over a value that is no Boolean. | Drop the phrase spec. `GIVEN010` finds it at compile time, from the parameter's type. |
| 8 | Two cases with one case ID. | None needed: the recorder numbers duplicates. |

Which cases a rule compares, and against which baseline, is as in Python: the first passed case is
the baseline, and a case that failed is held only to the steps it shares with it. A message takes its
spelling, Java or Kotlin, from the source file of the scenario it is about.

**Rule 3 is settled in the test JVM**, when the hole renders, since the report is built in another
process and the argument is gone by then. When a hole names a test parameter, the recorder renders
the case's original argument the same way, with the hole's spec, and records whether the two texts
agree. A hole without a spec is compared with the printed cell instead, which also finds an argument
that the test changed in place. A changed argument behind a spec is a miss this design accepts.

**A refusal writes no report and fails the build**, as it fails the run under pytest. The build
plugin groups the cases whether or not a report was asked for, so a refusal fails a build that
writes nothing too. `@Scenario(value = "…", groupCases = false)` gives one per-case scenario per row
instead, with the case ID and node ID in `case_identity`.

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

That replaces Python's helper decorators and their lambdas. Calling a helper of another phase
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
stores a `ByteArray` or a `Path` as an image, and anything else that is no `String` as `json`,
through kotlinx.serialization when the value's class is `@Serializable` and as `attachJson` does
otherwise.

### Step text: string templates and the compiler plugin

Kotlin compiles a string template to concatenation, which would leave nothing for the recorder to
take apart. **The `given-kotlin-compiler` plugin** rewrites a string template passed to a step
function into the parts a `StepText` records, with each hole's source text as its expression, as
Kotlin's power-assert plugin does for `assert`.

- **`"I pay $euros €"`** records `euros` as a value with expression `euros`. `${order.total}`
  records the expression `order.total`.
- **Format specs, phrases and literal values** are calls the plugin recognizes inside a hole, since
  templates have no spec slot: `${euros.fmt("%.2f")}`, `${served.phrase("is served", "is refused")}`
  and `${name.literal()}`. All are ordinary functions that return the text, so the code reads the
  same without the plugin. The recorded expression is the receiver, `euros`.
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
- **Stories** are objects: `object CheckoutStory : Story("Checking out") { val place =
  sentence(Pg.Guest, Pg.Places, "an", Pg.Order).named("place") }`.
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
same name report `GIVEN020`. The Maven plugin's `generate-glossary` goal does the same in
`generate-test-sources`.

`Pg.get("markdown glossary")` looks a term up by name and reaches such a pair. The lookup ignores
case and reads as spelled, as `g['markdown glossary']` does, and the javac plugin checks a constant
name against the glossary (`GIVEN011`). A generated constant reads as the glossary spells the term.

**The build reads the glossary file once more for the report**, in `given-report`, with the parser
that generated the constants, so the handles and the report cannot disagree. Test compilation
depends on the generation task, so the constants cannot go stale either, and Given.js's `given
glossary` command has no counterpart here.

**The rules are pytest-given's.** `given-report` derives a term's ID as the schema's
`GlossaryTerm.id` describes, resolves definition refs, applies the avoided-word rules and infers
kinds from the stories. The ID matters beyond the report: a citation's `#view=glossary&term=<id>`
must name the same term in a pytest report and a JVM report of one glossary. *Builder's call:* the
Markdown parser. commonmark-java with its tables extension is the lead, and it runs in the build,
not in the tests.

**A code glossary** builds terms in a class:

```java
public final class Language {
    public static final Glossary PG = new Glossary();
    public static final Term GUEST = PG.actor("Guest", "Person booking accommodation.");
    public static final Term BOOK = PG.activity("book", "Reserve a room for a stay.");
}
```

`actor`, `workObject`, `activity` and `section` mirror Python's, and `PG.term("foo")` declares a term
without a kind. The JUnit configuration parameter `given.glossary=shop.Language` registers it, since
the JVM does not initialize a class nobody uses, where pytest-given finds a glossary wherever a test
module constructs one. Each test JVM hands the terms over with their source locations. One glossary
per test task: a Markdown and a code one together fail the build.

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
`@Pin` is reported at build (`GIVEN021`).

`given-report` numbers the sentences, writes each scenario's `story_ids` and `pins`, and infers kinds
from the clauses as pytest-given does: position 0 is an actor, odd positions are activities, and even
positions from 2 on are work objects, or actors where the term also appears at position 0. A declared
kind its position contradicts fails the build. Which sentences a scenario covers is no work of the
recorder's: `pytest-given` matches narration against stories when it reads the report.

## Runtime capture

### Finding the current test

JUnit has no static "current test", so `GivenExtension` keeps one in a thread-local, set as early
as JUnit allows and cleared after the test:

- `TestInstancePreConstructCallback`, with `getTestInstantiationExtensionContextScope` returning
  `TEST_METHOD` (JUnit 5.12), sets it before the constructor runs, so constructor and
  field-initializer steps know their test. With `@TestInstance(PER_CLASS)` there is no per-test
  construction, which is why a constructor then counts as shared setup.
- `BeforeEachCallback` sets it again, covering a thread switch between construction and the test.
- `ParameterInfo.get(context)` gives a parameterized case's arguments. Spike 3 finds where the
  argument set's name comes from.
- `LifecycleMethodExecutionExceptionHandler` records that an exception came from a `@BeforeEach` or
  `@AfterEach` method, which decides the `error` status below.
- `AfterEachCallback` checks that no step is left open and clears the thread-local.

The current test is a `TestIdentity`: the `ExtensionContext`'s unique ID, the method, the
arguments and the argument set's name. The unique ID is the same string the platform listener
receives for that test, so the two meet without any matching heuristics.

### Recorders

One recorder per running test lives in a `ConcurrentHashMap` keyed by unique ID, created lazily by
the first step call and emptied whenever its test starts (`TestInstancePreConstructCallback`, or
`BeforeEachCallback` under `@TestInstance(PER_CLASS)`), so a retry records afresh. The open steps
live in a thread-local of immutable nodes, each pointing at its parent. JUnit's parallel execution
runs each test on one thread, so concurrent tests do not see each other's steps.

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
nothing still appears. Then it writes the recorded cases for the build plugin.

### From test JVM to report

A test task may run several JVMs (Gradle's `maxParallelForks`, Surefire's `forkCount`), and no
listener can fail the build. So the report is built after the last test JVM has ended, by the build
plugin.

**Each test JVM writes its recorded cases** into a directory the build plugin names, one file per
JVM, images beside it. A recorded case is plain data: printed cells, rendered text, expressions and
the rule 3 verdicts, never an argument object. The file is internal to one release and carries no
version, as pytest-given's pytest-xdist hand-off carries none. Stories and code-glossary terms go
into it too. Several JVMs hand over the same ones, and identical copies count once.

**The build plugin then reads every file and hands the cases to `given-report`**, which groups them,
resolves the glossary, makes the slugs unique and writes the JSON. It fails the build on an
[authoring error](#authoring-errors), a refused grouping or a lint error. Each test task, and each
Surefire or Failsafe execution, has a directory of its own, cleared before it starts.

- **Gradle.** A task of the plugin's finalizes the test task, so it runs when tests failed too. The
  directory is an output of the test task, so a test task that is up to date or comes from the build
  cache still gets its report.
- **Maven** stops at a failed Surefire goal and has no finalizer. The plugin therefore runs as a
  build extension that acts after each Surefire and Failsafe execution, failed or not, through
  Maven's `MojoExecutionListener`. Maven calls that interface work in progress, so [spike
  11](#spikes) checks it. The fallback is a `given:report` goal the user runs after `mvn test`.

**Retries** record their last attempt, by the schema spec's rule for
[retries](../2026-11-22-language-neutral-schema-design.md#statuses). Surefire's
`rerunFailingTestsCount` reruns a failed test as a second test plan in the same JVM, under the same
unique ID. So the listener keeps its results across test plans, a later result replacing an earlier
one, and rewrites its file at the end of each plan. Gradle's test-retry plugin reruns
failed tests in a later round of the same task, usually in another JVM. So for a node ID in several
files, the case from the JVM that started last counts. An authoring error of an earlier attempt still
fails the build.

### One report per test task

Each test task of each module (`test`, `integrationTest`, Failsafe's run) writes a report of its
own. Nothing merges them, as Given.js writes one report per Vitest project. A build tool could: the
reports exist once all test tasks are done. But modules may each declare a glossary, and a document
cites one report at a time. *My call.* See [Open questions](#open-questions).

### Without a build plugin

With `given-report` on the test class path, the JUnit configuration parameter `given.output` makes
the listener build the report itself when the test plan ends, for Bazel, or an IDE that runs tests
without the build tool. It takes one JVM and no retry in another, and a refusal is printed but
cannot fail the run. Without the parameter, and with no build plugin that names a directory for the
recorded cases, the listener writes nothing.

### Tracebacks

The recorder builds `ErrorInfo` from the `Throwable`:

- **Frames** come from `getStackTrace()`, one `TracebackFrame` per element with a line number.
  `StackTraceElement` holds the class, method, file name and line, so no text is parsed. The path
  comes from the scenario index's class-to-file map, and `code` is that file's line.
- **`is_internal`** is true for frames in the `given`, `org.junit`, `org.opentest4j`, `java`,
  `jdk`, `sun`, `kotlin` and `kotlinx.coroutines` packages, and for frames whose class the index
  does not know.
- **`message`** is `getMessage()`, empty where it is `null`. Assertion libraries such as AssertJ put
  the expected and actual values into it over several lines, so for an `AssertionError` it is the
  first line that is not blank, the headline the schema asks for.
- **`error_tail`** is `ExceptionClass: message`, with the fully qualified class name, as the JVM
  prints it, and the whole message, so the values show below the frames.
- **Further errors.** `assertAll` and AssertJ's soft assertions throw one error carrying several
  failures (opentest4j's `MultipleFailuresError`). The first becomes the error and the rest its
  [`further`](../2026-11-22-language-neutral-schema-design.md#further-errors).
- **Causes** come from `getCause()`, root first. `InvocationTargetException`, `ExecutionException`
  and `CompletionException` are unwrapped first, since they only record how the exception
  traveled. Suppressed exceptions are left out.

### Source locations, identities, suites and slugs

Java has no counterpart of C#'s `[CallerFilePath]`. **The javac plugin writes a scenario index**
instead: a class path resource per compiled class, giving its source file's path relative to the
source root (POSIX-separated), each scenario method's declaration line and its parameter names. The
build plugins pass the source root, defaulting to the directory holding `.git`, and apply the javac
plugin to main sources too, where it only writes the class-to-file map that traceback frames need.

In Kotlin, `given-kotlin-compiler` writes the same index. A scenario's `source` is its method's
declaration line.

The identity fields take what a JVM developer already sees:

| Field | Value | Example |
|---|---|---|
| `id` | The method as JUnit's method selector writes it: the binary class name, `#` and the method name, with the parameter types only when the class overloads that name. A nested class reads `Outer$Inner`. | `shop.CoffeeTest#paying` |
| `case_identity.id` | The case ID (see [Parameterized tests and parameter tables](#parameterized-tests-and-parameter-tables)). | `2, true` |
| `case_identity.node_id` | Built from `id` and the case ID. The invocation's JUnit unique ID ends in its position (`[test-template-invocation:#2]`), which would pair the wrong cases once rows are reordered. | `shop.CoffeeTest#paying[2, true]` |
| `suite` | The package's segments, then the class, then each nested class. | `["shop", "CoffeeTest"]` |
| `slug` | The class and method: see below. | `CoffeeTest/paying` |

**An inherited test** runs once per subclass. Its `id` names the class that ran, and its `source` the
class that declares the method.

**Slugs** are `<Class>/<method>`, with every character a fragment cannot hold as written folded to
`-`, the spaces of a backticked Kotlin name included. Letters and digits of every script stay. A
nested class gives its innermost name. A per-case scenario appends `-<case ID>`, folded the same way.
`given-report` makes them unique after grouping, by the escalation the schema spec's
[Slugs](../2026-11-22-language-neutral-schema-design.md#slugs) describes: scenarios that share a slug
take the suite segments above their class as a prefix, innermost first, until they differ. An ordinal
over their sorted identities is the last resort.

**Order.** Readers keep the order the JSON lists, and JVMs finish in any order. Scenarios are listed
by source file and line, or by `id` without an index. A test's cases are listed by the position in
their JUnit unique ID, which is the row's. The order also decides which passed case is grouping's
baseline and how duplicate case IDs are numbered, so two builds of one suite write the same report.

## The report

`given-report` writes `report.json`, with the published schema's URL as `$schema`, and the images its
attachments name in `report.json.attachments/`, laid out as pytest-given's
[image attachments](../2026-11-27-image-attachments-design.md#writing) are.

`metadata.tools` names:

| Role | Name | Version |
|---|---|---|
| `language`, one for each the scenarios are written in | `Java`, `Kotlin` | The JDK's feature version, `KotlinVersion.CURRENT`. |
| `runtime` | The JDK's vendor, such as `Eclipse Temurin` | The JDK's full version. |
| `runner` | `junit-jupiter` | Jupiter's. |
| `recorder` | The library's name | The library's. |

It names no `builder`, since the recorder built the report. The delta's version warnings compare the
runtime, the runner and the recorder already.

The rest of `metadata` follows the pytest recorder's:

- **`project`** is the source root directory's name, as pytest-given takes the rootdir's. It fills
  `{project}` in a source-link template.
- **`title`** is the module's name, followed by the test task's where that is not `test`, which
  tells a build's reports apart.
- **`commit_sha`** comes from the CI variables pytest-given reads (`GITHUB_SHA`, `CI_COMMIT_SHA`,
  `BUILDKITE_COMMIT`), then `git rev-parse HEAD`, and is `null` outside a Git checkout.
- **`report_url`** comes from the build plugin's `reportUrl`. `project` and `title` can be set there
  too.

The libraries document the lowest `pytest-given` that reads the reports they write. A release that
writes a v1 addition raises it.

Nothing in pytest-given changes for this design.

## The narration lint

The lint has two halves, as in Given.js: the rules that need the built report run in `given-report`,
and the rules that read a step body's syntax are compiler checks.

### Runtime rules

`missing-phase`, `tag-shadows-term`, `avoided-word`, `unresolved-definition-ref` and the opt-in
`dead-term` run on the built report, with pytest-given's names and defaults and with messages in Java
or Kotlin spellings. An ignore entry that matches nothing is a `stale-ignore` error.

```kotlin
given {
    lint {
        enabled = true
        rules = mapOf("dead-term" to "warn")
        ignore = listOf("missing-phase: shop.KioskTest#*")
    }
}
```

They are off by default, as `given_lint` is, and `GIVEN_LINT` sets `enabled` for one build. An error
finding fails the build after the report is written, and the report is the same with the lint on or
off.

### Compiler checks

The rules that read a step body's syntax become checks in `given-javac`, a javac plugin
(`com.sun.source.util.Plugin`) that runs after attribution, as Error Prone does, so it sees resolved
types. The build plugins pass `-Xplugin:Given`. Findings appear at build and in IDEs that build
through Gradle or Maven.

Severities are set in the build plugins' DSL, and `@SuppressWarnings("GIVEN103")` on a method or
class silences a rule there, replacing `given_lint_ignore` for these rules.

| Id | Severity | Rule |
|---|---|---|
| `GIVEN001` | error | A `StepScope` used neither as a try-with-resources resource nor as the receiver of `run`. |
| `GIVEN002` | error | A `when` or `then` step in a constructor, a field initializer or a `@BeforeEach` method. |
| `GIVEN003` | error | A step of one phase nested lexically inside a step of another. |
| `GIVEN004` | error | `@Scenario` on a method that is not a `@Test` or a `@ParameterizedTest`, or in a `@ParameterizedClass`. |
| `GIVEN005` | error | A scenario with no title, no `@DisplayName` and no backticked Kotlin name. |
| `GIVEN006` | error | A scenario with both a `@Scenario` title and a `@DisplayName`. |
| `GIVEN010` | error | A constant template whose placeholder count differs from its argument count, a placeholder that is not a bare identifier, a malformed spec, an annotation placeholder naming no parameter, or one that words a parameter that is no Boolean by phrases. |
| `GIVEN011` | error | A `{@Term}` token or `Pg.get("…")` naming no glossary term. |
| `GIVEN012` | error | A `java.util.Formatter` conversion with a width. |
| `GIVEN013` | warn | A step template that is not a compile-time constant. |
| `GIVEN014` | error | A placeholder whose name differs from its argument, where the argument is a bare identifier or `literal(…)` of one. |
| `GIVEN020` | warn | Two glossary terms that generate the same constant name. |
| `GIVEN021` | error | A `@Pin` naming no sentence of its story. |
| `GIVEN101` | error | `empty-step`: a step body with no statement that does anything, or, for `when` and `then`, only an `attach` call. |
| `GIVEN102` | error | `then-without-check`: a `then` with no checking call. |
| `GIVEN103` | warn | `conditional-check`: a `then` whose checks all sit under an `if`, a loop, a `switch` or a `catch`. |
| `GIVEN104` | warn | `check-outside-then`: a checking call inside a `given` or `when`, the `whenThen` body excepted. |
| `GIVEN105` | warn | `action-in-then`: no `when` performs an action, and a `then` folds it into its check. |
| `GIVEN106` | warn | `unused-interpolation`: a placeholder whose argument names a local or parameter the step's body never uses. |

The ids match the .NET integration's where the rule is the same. A *checking call* is a call on
JUnit's `Assertions` or `Assumptions`, a call whose name starts with `assert`, `verify` or `fail`
(AssertJ, Hamcrest, Truth, Mockito), or an `assertThrows` passed as a `whenThen` body. A DSL setting
extends the list.

Kotlin gets the same rules later, as checkers in the compiler plugin.

## Running it

```kotlin
plugins {
    id("io.github.nwilbert.given") version "0.1.0"
}

given {
    output = layout.buildDirectory.dir("reports/given")
    formats = listOf("html")
}
```

```
./gradlew test
```

Outputs are opt-in, as with pytest-given. Without `output`, a build groups the cases and writes no
report. With it, each test task writes `<output>/<task>/report.json`, and `formats` (`html`, `md`)
also renders it beside the JSON, through pytest-given. `GIVEN_OUTPUT` and `GIVEN_FORMATS` set the
same for one build and win over the build file, so CI can write a report that a local build does
not.

The Maven plugin takes the same settings in its `<configuration>`, with `target/given` as the
suggested `output`.

### Running pytest-given

The pytest-given that renders a report is pinned by version and hash, as
[Given.js pins it](https://github.com/nwilbert/given-js/blob/main/docs/specs/2026-11-22-typescript-integration-design.md#running-it).
The build plugins ship [the same script](https://github.com/nwilbert/given-js/blob/main/packages/core/pytest-given/pytest-given.py)
with its uv lock, and run it with

```
uv run --frozen --no-build --script pytest-given.py report …
```

- **`uv run` checks every package against the lock's hashes.** `uvx` takes hashes without checking
  them, so it is no substitute. `--no-build` keeps uv from building a source distribution, whose
  build dependencies the lock does not hold.
- **The script pins one pytest-given**, the release the plugins were tested with. A user gets another
  only with a new plugin version.
- **`PYTEST_GIVEN_COMMAND` names another command**, split on spaces outside quotes. It serves an
  offline mirror, a container or a pytest-given that is already installed.
- **A command that cannot start is a warning**, never a failed build. It says to install uv and
  prints the command that renders the JSON by hand. The JSON is written either way.
- **Where the script lives.** It is a resource of `given-report`, and the plugins extract it with its
  lock into the build directory before they run it.

**The other commands** run through one Gradle task and one Maven goal, with the arguments as written,
so a user types no unpinned `uvx pytest-given`:

```
./gradlew given --args="citations check docs --report build/reports/given/test/report.json"
mvn given:run -Dgiven.args="delta …"
```

**Updating the lock.** The script holds back a dependency released in the last 7 days
(`exclude-newer`), pytest-given itself excepted, so a compromised release has time to be found. After
the pin moves, `uv lock --script <script>` rewrites the lock, `--upgrade` also moves pytest-given's
dependencies, and CI runs `uv lock --check`. A nightly workflow runs `uv audit` on the lock, and so
does the release workflow before it publishes. An advisory is fixed with
`uv lock --upgrade-package <name>` and a release, since users get a lock only with one.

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

## Repository and testing

The JVM code lives in a repository of its own, a Gradle multi-project build with one project per
artifact of the [Architecture](#architecture), and this spec moves there when it is created, as
Given.js's did. Its CI runs on JDK 17 and the current release, on Linux, Windows and macOS, against
JUnit 5.14 and the current JUnit 6.

- **Golden reports.** The coffee shop and hotel booking examples, ported to Java and Kotlin, write
  their reports into `examples/`. The committed JSON is compared without the fields every run
  rewrites (timestamps, durations, versions), and the Markdown that `pytest-given report` renders
  from it makes a change's effect readable in review.
- **The contract.** Every golden report is validated against the published `report-v1.schema.json`
  and then read by `pytest-given report` twice: the pinned release, and pytest-given's main branch.
  The second run shows a reader change before it is released.
- **Grouping and the glossary** have unit tests that follow pytest-given's, rule by rule, so the
  recorders can be compared case by case.
- **Unit tests** cover the template parser, the recorder and the report writer without JUnit
  running a suite. The javac plugin is tested with Google's compile-testing, the Kotlin compiler
  plugin with Kotlin's compiler test harness, and the build plugins with Gradle TestKit and the
  Maven invoker.
- **End-to-end tests** run the example suites through Gradle and Maven and compare the reports with
  the committed ones. One suite runs in several forks and once with a flaky test under each retry
  mechanism, and each report must equal that of a plain run.
- **Self-report.** The JVM libraries' own tests are narrated with them.

**Skills.** pytest-given's skills say `pytest` and Python spellings throughout, so the build plugins
ship their own, one for each of pytest-given's five, in Java and Kotlin spellings.
`./gradlew givenSkillsInstall` and `mvn given:skills-install` copy them into `.claude/skills`, and a
`check` setting reports drift, as `pytest-given skills install --check` does.

## Phases

1. **Spikes** (below).
2. **Java MVP.** Core, the extension and the listener, steps in both shapes, templates with values,
   phrases and `literal`, `attach` with images, `@Scenario` with JUnit tags, parameterized tests,
   grouping, unique slugs, forks and retries, the report writer, the javac plugin's index, and the
   Gradle plugin with `output`, `formats` and the locked pytest-given. Term refs through
   `Pg.get("guest")` against a Markdown glossary.
3. **The glossary and setup.** Generated glossary constants, code glossaries, `@GivenFixture`,
   `@Given` parameters, the `GIVEN0xx` checks.
4. **Kotlin.** The step functions, the compiler plugin, the Kotlin glossary spellings,
   `GivenContext`.
5. **Stories.** Stories, pins and kind inference in both languages, with `GIVEN021`.
6. **Lint and polish.** The runtime rules, the `GIVEN1xx` checks, the display name generator, the
   Maven plugin, the `given` task and the skills.

## Spikes

1. **The current test before construction.** Does `TestInstancePreConstructCallback` with the
   `TEST_METHOD` scope receive a context whose unique ID equals the listener's, for plain tests,
   parameterized invocations and `@Nested` classes, on JUnit 5.14 and 6?
2. **Setup failures.** Which hooks see an exception from a constructor, a field initializer and a
   `@BeforeEach` method, so the recorder can tell `error` from `failed`? Does a failed `@BeforeAll`
   leave its tests unreported, as the outcome table assumes?
3. **Arguments.** Does `ParameterInfo.get` answer in `TestInstancePreConstructCallback`, and does it
   hand over the instances the method receives, after conversion? Can an extension read an argument
   set's name, or only the display name built from it?
4. **The Gradle wiring.** Does a finalizer of the test task run after a failed run, after every round
   of the test-retry plugin and for a test task from the build cache, and does its failure fail the
   build?
5. **The javac plugin.** Writing class path resources under Gradle's incremental compilation and
   Maven, and running inside IntelliJ's Gradle-delegated build.
6. **The Kotlin compiler plugin.** Rewriting template arguments in K2's IR, the range of Kotlin
   versions one build supports, and IntelliJ in K2 mode showing no false errors.
7. **Listener registration** through `ServiceLoader` under Gradle, Surefire and IntelliJ's runner,
   and one file of recorded cases per fork.
8. **Coroutines.** `GivenContext` under `runTest` with `withContext(Dispatchers.IO)` inside a step.
9. **Retries.** Does Surefire's rerun keep the unique IDs of the first run and call
   `testPlanExecutionFinished` once per plan? Where does Gradle's test-retry plugin run a retry?
10. **The display name generator.** Does IntelliJ's runner show the names it gives, and does it
    compose with a project's own `@DisplayNameGeneration`?
11. **The Maven wiring.** Is a `MojoExecutionListener` of a plugin with
    `<extensions>true</extensions>` called after a failed Surefire goal, with the project's
    configuration at hand, and can it fail the build when the tests passed? Does it work on Maven
    3.9 and 4?

## Risks

- **Kotlin compiler plugin churn.** A plugin build per Kotlin version is a standing release cost.
  Without a matching build, Kotlin falls back to plain strings, which still report but cannot group
  varying text.
- **javac only.** The javac plugin does not run under Eclipse's compiler. There, scenarios have no
  index: no source locations (the report's `source` is optional), parameter names only with
  `-parameters`, and no static lint.
- **Two build tools.** The report depends on each one's way of running something after failed tests.
  Gradle's is documented. Maven's is not stable, which is why the Maven plugin comes last.
- **Another implementation of grouping and the glossary.** The Java rules can drift from
  pytest-given's: a table pytest-given would refuse, or a term ID derived differently. The tests
  follow pytest-given's rule by rule, and reading a report refuses what the schema can see, such as
  repeated column IDs or equal slugs. A table that misleads within a valid shape is what no reader
  catches.
- **Two glossary parsers.** A project whose Python and JVM suites share a `GLOSSARY.md` is where a
  disagreement between the readers would show, as one term with two IDs.
- **Version skew** between a Maven Central release and a PyPI release. A report that uses a v1
  addition needs a `pytest-given` that knows it. The pinned script keeps the two in step.
- **A young JUnit API.** `ParameterInfo` and the extension-context scope for pre-construct callbacks
  are recent, which sets the floor at 5.14.

## Open questions

- **The name.** Artifact ids and the package need a name that says "the JVM side of pytest-given"
  and cannot be confused with JGiven. `given` and `io.github.nwilbert` are placeholders. The
  repository's name follows from it.
- **Kotlin step names.** Capitalized `Given`, `When`, `Then` match C#, Given.js and Kotest but
  collide with Kotest's members. Lowercase `given`, `whenever`, `then` avoid that and read less
  evenly.
- **Tags.** Reading JUnit's `@Tag` keeps one source of truth, but every class-level `@Tag` then
  shows in the report. A `tags` element on `@Scenario` would keep the two apart.
- **One report for a build.** An aggregating task could join the reports of modules that share one
  glossary. Worth it only if users ask, and then for .NET solutions too.
- **The JGiven converter**: whether, and when. Its spec notes that Java is the better home for it
  once `given-report` exists.
- **The Allure bridge**: whether, and when.
- **A shared conformance corpus.** Given.js asks for one too: report JSON files that pytest-given's
  readers accept or refuse, and grouping cases with their expected tables.

## Left to the builder

- Whether `Steps` and the Kotlin functions share one recorder entry point or two.
- The scenario index's resource format and location.
- The format of the recorded-cases files.
- How grouping lays out its comparison.
- How the Gradle plugin picks the Kotlin compiler plugin build for a Kotlin version.
