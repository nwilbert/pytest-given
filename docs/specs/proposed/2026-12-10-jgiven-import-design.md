# JGiven Import — Design Spec

## Goal

A team with a JGiven suite gets the pytest-given report, delta and citations from it without changing a test. `jgiven-to-given`, a command of the pytest-given package, reads the JSON files JGiven writes. It writes the HTML report, and one JSON report, which `pytest-given report`, `delta` and `citations` then read like any other.

## Intent

The converter lets a JVM team try the report before it rewrites anything. It is also the first writer of the format besides the pytest plugin, so it tests the [language-neutral schema](../2026-11-22-language-neutral-schema-design.md) on real data from another language. It takes days, where the native recorder of the [JVM integration](2026-11-22-jvm-integration-design.md) takes months.

It does not replace that recorder. The glossary and the stories are what pytest-given has and JGiven does not, and JGiven's JSON holds neither.

## Goals, non-goals, anti-goals

**Goals**

- Read the JSON of JGiven 2.0 and later, from any of its test framework modules.
- Keep everything the report has a place for, and say what was left out.
- Scenario identities that stay the same from run to run, so deltas and citations work.
- Source links, from the test sources on disk.

**Non-goals**

- Term refs, stories, pins and the narration lint. Finding glossary terms by searching JGiven's step text would be guesswork.
- Running JGiven, or a Gradle or Maven plugin.
- Reading the files of JGiven's HTML report. It replaces each attachment by a file path, and drops the steps of every case after the first in a table.

**Anti-goals**

- A change to the report schema for JGiven's sake.
- Dropping content silently.

## Evidence

A throwaway converter of about 250 lines, standard library only, was run before this spec was written. `pytest-given report` accepted every report it wrote, with no change to pytest-given.

| Input | What it is | What it showed |
|---|---|---|
| JGiven's [published report](https://jgiven.org/jgiven-report/html5/) | The report of JGiven 2.0.3's own tests, split back into 32 files with 97 scenarios | Grouping, per-case scenarios, German and Spanish intro words, failures, tags, a data table. The converted report has 98 scenarios, as one with two differing cases becomes two. With JGiven 2.0.3's sources, 92 got a source location. The other 6 are in `src/main/java`, which was not searched. |
| Six JSON files from public GitHub repositories | Files as JGiven wrote them, some by older versions | Nested steps, section titles, a table whose later cases have their steps |
| A hand-written file | Written from JGiven 3.0.0's source, not by a run | Pending and aborted scenarios, an attachment that varies by case, repeated case IDs |

The HTML report, a delta between two converted reports and `citations check` all worked on the result.

**Not covered:** a file written by a JGiven 3.0.0 run. The classes JGiven serializes have the same fields in 2.0.3 and 3.0.0, by a comparison of their source. The implementation starts with generating such files (see [Samples](#samples)).

## Approaches

- **A command of its own in the pytest-given package** (chosen). Anyone who converts a report also renders it, so they need pytest-given anyway. Sharing the package means one install, one version, and a reader and writer of the format that are always released together. The converter uses the schema's types, the slug rules and the report writing that are already there.
- **A `pytest-given` subcommand.** The same code, but `pytest-given --help` is about pytest suites, and a JVM user looks for JGiven. A command of its own also keeps its name if it ever moves to another package.
- **A package of its own**, in this repository or another. Its releases would not wait for pytest-given's. But a user would have two versions to match, and as the first writer outside the package it would end the freedom to change the schema with each version.
- **A converter in Java**, run by the Gradle or Maven build. Rendering would still need pytest-given. It is the better home once the native JVM recorder exists and has the report-writing code to share.
- **A live adapter**, hooked into JGiven while the tests run. It could add term refs and stories. JGiven's only hook is `ScenarioListener` in its `impl.intercept` package, an internal interface, so each JGiven release could break it. Worth revisiting if JGiven publishes a listener API.

The language-neutral schema spec rules out an `ingest` command. That is about a second, intermediate format for recorders to write. This command reads a file JGiven already writes, and adds no format.

## Command

```
jgiven-to-given PATH [PATH …] [--json PATH] [--html PATH]
    [--sources DIR …] [--root DIR] [--project NAME] [--title TITLE]
    [--commit SHA] [--report-url URL] [--source-link SOURCE_LINK] [--theme THEME]
```

| Argument | Meaning |
|---|---|
| `PATH` | A JGiven JSON file, or a directory searched for `*.json` (`target/jgiven-reports/json`, `build/jgiven-results/test`) |
| `--json`, `--html` | The reports to write. With neither, both go where `pytest-given` looks for them: `given-report/report-data.json` and `given-report/report.html`. |
| `--sources` | Source roots such as `src/test/java`. Without it the report has no source locations. |
| `--root` | The project root that source paths are relative to. Default: the current directory. |
| `--project` | Default: the root's directory name. |
| `--commit` | Default: the commit of the root, found as the pytest plugin finds it. |
| `--title`, `--report-url`, `--source-link`, `--theme` | As for a pytest run or `pytest-given report`. |

Markdown comes from `pytest-given report --format md`, on the JSON.

It exits 0 when it wrote the reports and 2 when it could not, like pytest-given's own subcommands. It prints one warning that counts each kind of content it left out.

A JSON file that holds no JGiven report is an error naming the file, and so is a status it does not know.

**Running it without installing** needs the package named, as `uvx` looks for a package called like the command. The command pins the version and leaves out dependency releases from the last week, as on the [standalone CLI page](../../site/cli.md):

```
uvx --exclude-newer 7days --exclude-newer-package pytest-given=false \
    --from pytest-given==<version> jgiven-to-given target/jgiven-reports/json --sources src/test/java
```

## Mapping

### Scenario

| JGiven | pytest-given |
|---|---|
| `className` + `testMethodName` | `id`, as `class#method` |
| `className` | `suite`: the package segments and the class, with `$` splitting nested classes. The HTML report leaves out the segments all scenarios share. |
| `description` | the title |
| `tagIds`, looked up in `tagMap` | `tags`, each as JGiven shows it: the value when it has one, after the name and a `-` when `prependType` is set, else the name, else the type |
| `durationInNanos` | `duration_ms` |
| class and method, looked up under `--sources` | `source` |
| `extendedDescription` | left out, counted |

**Two scenarios with one `id` are an error** when they come from two files, which happens when two modules have a class of the same name. The message names both files and asks for one report per module. Within one file they are overloads, and each `id` gets its parameter names: `class#method(size, price)`. *My call.*

**Slugs** are `<Class>/<method>`, with `[<case ID>]` on a per-case scenario. Where two collide, both take package segments, innermost first.

**Source locations** come from the file named after the top-level class, with the extension `.java`, `.kt` or `.groovy`, under each source root in turn. The line is the first that holds the method's name followed by `(` and does not end in `;`. A root whose file lacks the method does not end the search, since two modules can have a class of the same name. A method inherited from a base class is not found, and its scenario has no `source`. *My call.*

### Steps

| JGiven | pytest-given |
|---|---|
| a leading intro word | the phase, see below |
| a plain word | literal text |
| an argument word | a `NarrationValue` holding `formattedValue` |
| an argument word whose `parameterName` is a column | a placeholder |
| an argument with a `dataTable` | a JSON attachment on the step, labelled with `argumentName` |
| `nestedSteps` | child steps, starting in the parent's phase |
| `isSectionTitle`, `comment`, `extendedDescription` | left out, counted |

Words join with one space. An empty word is skipped, since it would leave two.

**Intro words.** `given`, `when` and `then` set the phase, in any letter case, and so do the German and Spanish words in JGiven's own tests (`gegeben`, `wenn`, `dann`, `dado`, `cuando`, `entonces`). `and`, `but` and their translations are dropped and the phase continues, as the report groups a phase's steps itself. **Any other intro word stays as the step's first word.** JGiven's own `with` is one, and `with header type set to VERTICAL` loses its meaning without it. A scenario whose first step names no phase starts in `given`.

**Markdown.** Step text and titles are read for `*` and `` ` `` markers, which JGiven's authors did not mean as formatting. The report has no escape for them. No span reaches across two parts, so the converter ends a literal part before and after each run of markers, and the text shows as written.

**Data tables.** A table whose header type is `HORIZONTAL` or `BOTH` becomes a list of objects keyed by its first row, a `VERTICAL` one the same after swapping rows and columns. A table with no header, or with a repeated header, becomes a list of lists.

**Steps after a failure.** JGiven lists the steps a failure kept from running, with the status `SKIPPED`. They are left out, so a failed scenario ends at the step that failed, as it does for pytest. In a grouped scenario such a step stays when any case ran it.

### Cases

JGiven has already compared the cases. `casesAsTable` says they share one structure, and each argument that varies names its column in `parameterName`.

| JGiven | pytest-given |
|---|---|
| `casesAsTable` | one grouped scenario |
| one case with `explicitParameters` | one grouped scenario with one row, so a second case added later does not change its `id` or its kind |
| several cases without `casesAsTable` | one per-case scenario per case |

**Columns.** Every explicit parameter of the test is a `param` column, including one no step mentions, as for pytest. JGiven's own table leaves those out. A derived parameter with the same name and the same value in every case is that column. Any other is a `derived` column, and takes a ` #2` suffix when its name is taken.

**Case IDs** are the case's `description` when `@CaseAs` set one, which sets `custom_id`, else the explicit arguments joined with `, `, as the JVM recorder writes them. Line breaks fold to spaces. Repeated IDs get numeric suffixes. `node_id` is `class#method[<case ID>]`.

**The narrated tree** comes from the first case that passed, else the first that has steps.

**Attachments that vary by case** become an `attachment` column with a badge on the step. Attachments pair by label and by their order among those with the same label.

### Outcomes

| JGiven case `status` | pytest-given |
|---|---|
| `SUCCESS` | `passed` |
| `FAILED` | `failed` |
| `ABORTED` | `skipped`, the reason from `errorMessage` without the exception type |
| `SCENARIO_PENDING` | `skipped`, reason `pending` |
| `SOME_STEPS_PENDING` | `skipped`, reason `some steps are pending` |

JGiven does not tell a broken setup from a failed check, so no scenario is `error`.

**Errors.** `errorMessage` is always the exception's class name, `: ` and its message. All of it is `error_tail`, and the part after the first `: ` is `message`, empty when JGiven wrote `null`.

`stackTrace` holds one `StackTraceElement` per line, such as `java.base/java.lang.Thread.run(Thread.java:1583)`, with no `at` and innermost first. The order is reversed, since the report shows the innermost frame last. The path is the package as directories and the file name. A frame with no line number is dropped, as `line` is required: these are native methods and the classes JGiven generates at run time.

Frames of the JDK, JUnit, TestNG, Gradle (`org.gradle`, `worker.org.gradle`), Maven, ByteBuddy and JGiven's own runtime are `is_internal`. `code` is the source line when `--sources` finds the file, else empty. JGiven records no cause, so `causes` is empty.

### Attachments

| JGiven `mediaType` | pytest-given |
|---|---|
| `application/json` | a `json` attachment |
| any other with `binary` false, SVG excepted | a `text` attachment |
| PNG, JPEG, GIF, WebP and SVG | left out and counted until [image attachments](2026-11-27-image-attachments-design.md) land, then image files written beside the report |
| any other with `binary` true | left out, counted |

### Metadata

- `timestamp`: the newest modification time among the input files, as JGiven's JSON holds no time.
- `tools`: the language by the extension of the source files found, `Java` when there are none. The runner and the recorder are both JGiven, as its JSON does not say whether JUnit, TestNG or Spock ran the tests. All three have a `null` version, which is not in the JSON either. The builder is pytest-given, with its version. *My call.*

## Where the code lives

| Part | What it holds |
|---|---|
| `jgiven/` | A library package on `model/`, `report/` and `git/`. It reads JGiven's files and returns a `ReportData` and what was left out. It knows nothing of arguments, exit codes or stderr. |
| `jgiven_cli/` | A third entry point beside `plugin/` and `cli/`: the arguments, the warning and the exit code. It writes through `report.emit_sinks`, so a failure leaves no half-written report. |
| `pyproject.toml` | `jgiven-to-given = "pytest_given.jgiven_cli:main"` under `[project.scripts]` |

`tests/unit/test_architecture.py` gets both packages, and `tests/integration/test_lazy_imports.py` the entry point. Neither the plugin nor `pytest-given` imports `jgiven/`. `uv run nox -s build` runs the command from the built wheel.

The documentation gets a page on reports from JGiven, which the [standalone CLI page](../../site/cli.md) links. The architecture section of AGENTS.md gets the two packages.

## Versioning

The converter is released with the reader of its reports, so the rule for changing the format stays as it is: any change to the shape is a new schema version. A change to the schema's types fails the converter's type check or its tests in the same commit.

A user who upgrades pytest-given across a schema version converts again. JGiven's own files are the input, so nothing is lost.

## Testing

### Samples

`examples/jgiven/` holds a small JGiven project and the JSON files its runs wrote.

- **A coffee shop suite**, for readers. `uv run nox -s examples` converts its JSON into an example report for the documentation site, so `reports_current` covers it.
- **A suite with one test for each row of the tables above**, for the tests.

`uv run nox -s jgiven_samples` runs the project against JGiven 2.0.3 and the current release and rewrites the JSON. It needs a JDK, so it runs on demand and not in the default gate. Everything else reads the committed JSON and needs none.

### Tests

- Unit tests cover each rule under [Mapping](#mapping), on the committed files and on small hand-written ones.
- Every sample's report is read back by `report_from_dict`, which refuses a repeated slug, identity or case ID.
- Converting the same input twice gives the same report. Reordering cases changes no identity, except between cases with equal arguments.
- Self-report scenarios state the rules a user relies on: how phases are found, when cases share a table, what happens to steps after a failure, and that content left out is counted.

## Risks

- **JGiven can change its JSON without notice.** It is an internal format shared by its own modules. The converter reads only the fields named here and ignores the rest. A fix needs a pytest-given release. `jgiven_samples` run against a new JGiven release shows a change.
- **The package brings pytest along.** A JVM user installs a pytest plugin they never load. `uvx` keeps it out of their way.
- **Step text reads less well than narration written for the report.** JGiven appends an argument with no `$` in the method name to the end of the step: `all counts should be correct for test 7 2 2 3`. The converter cannot repair that.

## Open questions

- **The command's name.** `jgiven-to-given` is a stand-in.

## Left to the builder

- The warning's wording.
- Whether the sample project builds with Gradle or Maven.
