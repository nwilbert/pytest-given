# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The release workflow reads the section matching the version in `pyproject.toml`
and uses it as the GitHub Release body, so each version needs a heading of the
form `## [x.y.z] - YYYY-MM-DD`.

<!-- --8<-- [start:site] -->

## [Unreleased]

### Fixed

- The parameter table shows the values and attachments of a parametrized case that did not pass, where it left them out or showed another case's.

## [0.9.0] - 2026-12-28

The [self-report delta](https://nwilbert.github.io/pytest-given/latest/deltas/0.9.0.html) lists the scenarios and glossary terms this release added, removed or changed.

### Added

- A term's card on a delta report lists its avoided words, marking the ones only one side has.
- `@scenario(tags=...)` takes a single string as well as a list.
- `@given` works above `@pytest.fixture` as well as below it.
- A scenario title can show a parametrize argument and a glossary term together: `@scenario(t'{g["Barista"]} brews {case.size} ml')`.
- A helper's step text can use expressions over the helper's arguments: `@when(lambda room: t'I book room {room.number}')`.
- A given annotation can show fixture values too, and expressions over the test's arguments.

### Changed

- **Breaking.** A term looked up by name appears in the report with the capitalization you write, not the glossary's: `g['guest']` now shows *guest* where it showed *Guest*, so write `g['Guest']` to keep the capital.
- **Breaking.** `g.term('foo')` declares a term without a kind, on a glossary or a section, in place of `g('foo')`; on a Markdown glossary, replace `g('foo')` with `g['foo']`.
- **Breaking.** `@scenario` takes `tags` by keyword only: write `tags=['checkout']`.
- **Breaking.** `--given-report PATH` replaces `--given-json`, `--given-html` and `--given-md`, and can be repeated: write `--given-report report.html` for `--given-html=report.html`. For the bare flags, write `given-report/report.json`, `given-report/report.html` or `-` (prints the Markdown) as the path.
- **Breaking.** `Template` is removed. In a scenario title, write `@scenario(t'Brew {case.size} ml')` for `@scenario(Template('Brew {size} ml'))`. On a helper or in a given annotation, write `@when(lambda size: t'I brew {size} ml')` for `@when(Template('I brew {size} ml'))`.
- **Breaking.** A given annotation that shows a different glossary term in each case now fails the run, as a test-body step does: parametrize the term's name as a string, or add `group_parametrized=False`.
- `pytest-given delta` lists a glossary term as changed when only its avoided words differ.
- On a delta report, a term's card links the added, removed and changed scenarios that use the term, and only counts the unchanged ones.
- The HTML and delta reports are visually tidied, and most labels that can't be clicked no longer look clickable.

### Fixed

- A step written without its `with`, as a bare `given('…')` line, raises `PytestGivenError` instead of missing from the report.
- A given annotation no longer goes missing from the report when a type in the test's signature cannot be resolved, such as one imported under `TYPE_CHECKING`.
- A given annotation whose t-string names its own parameter, or whose `given` is imported only under `TYPE_CHECKING`, raises `PytestGivenError` instead of missing from the report.
- A parametrized case that fails or skips in setup, before all its step fixtures have run, can no longer keep the report from being written.
- A test that changes a parametrize value, such as by appending to a list in a dict, no longer keeps the report from being written, and the parameter table shows the original value.
- A parametrize value or parametrized fixture that closes a resource when deleted, such as a connection, is no longer closed before the test uses it.
- With `group_parametrized=False`, a title whose format doesn't fit a value, such as `:.2f` for a string, shows the value unformatted instead of crashing the run.
- A step text, scenario title or `tags=` of the wrong type raises `PytestGivenError` where it is written, instead of an error at the end of the run that names no test.
- In a narrow window, the source link on an open Glossary card no longer covers the *Show N scenarios using this term* button.
- The Glossary search on a delta report also finds a term by its avoided words, as the HTML report's does.
- A scenario whose setup gets a custom outcome from a `pytest_runtest_makereport` hook appears in the report as skipped instead of missing.
- A delta report no longer lists a scenario as changed when only a renamed term's capitalization or spelling differs from its glossary name.

## [0.8.0] - 2026-12-26

The [self-report delta](https://nwilbert.github.io/pytest-given/latest/deltas/0.8.0.html) lists the scenarios and glossary terms this release added, removed or changed.

### Added

- `attach` takes an image, as `bytes`, an `io.BytesIO`, a `pathlib.Path` or an SVG with `content_type='image/svg+xml'`: the HTML report shows it and enlarges it on a click, the Markdown report links it, and a delta marks it changed when its bytes differ.
- `--given-embed-attachments`, and `--embed-attachments` on `pytest-given report` and `pytest-given delta`, put every image into the HTML, for a page that travels as one file.

### Changed

- The HTML and delta reports show a chevron on an attachment's badge, pointing down while the attachment is open.
- The `pytest-given-authoring` and `pytest-given-reviewing` skills say when to attach an image, and ask for one that is the same on every run.
- A report path whose file name holds a backslash or starts like a Windows drive (`a:b.json`) is refused.
- **Breaking.** `attach` reads `bytes`, `bytearray`, `memoryview`, an `io.BytesIO` and a `pathlib.Path` as an image instead of storing their text: pass `attach(label, str(content))` to keep the old text.
- **Breaking.** A bare `--given-json` writes `given-report/report.json` and `pytest-given delta` writes `given-report/delta.json`, instead of `report-data.json` and `delta-data.json`, and the CLI reads `given-report/report.json` by default: update scripts that name the old paths, and delete the old files, which no run updates anymore.

## [0.7.2] - 2026-12-12

The [self-report delta](https://nwilbert.github.io/pytest-given/latest/deltas/0.7.2.html) lists the scenarios and glossary terms this release added, removed or changed.

### Changed

- **Breaking.** A test that raises `PytestGivenError` fails the run and no report is written, also when pytest counts the test as an expected failure or a rerun passes. The terminal summary lists each such test with its message: fix what the message names.
- The navigating, citing and delta skills are shorter, leaving out what the JSON Schema, a command's output or another skill says.

### Fixed

- `pytest-given skills install` removes a symlink or junction among the bundled skills' directories as stale, instead of deleting or overwriting the files it points at.
- `pytest-given delta` renders a report whose timestamp Python cannot read, as `pytest-given report` does, instead of stopping with a traceback.
- The navigating skill says that `pytest-given report` refuses a report of another schema version, not of another pytest-given version.
- `pytest-given citations check` no longer reports the `⚠️` of a citation of an errored scenario, or of a summary counting one, as stale right after `citations update` wrote it.
- A scenario run under pytest-rerunfailures is in the report again, as its last attempt ran.

## [0.7.1] - 2026-12-05

The [self-report delta](https://nwilbert.github.io/pytest-given/latest/deltas/0.7.1.html) lists the scenarios and glossary terms this release added, removed or changed.

### Changed

- The published report and delta JSON Schemas state the suite-segment and `report_url` rules the reader enforces, drop the default values beside required fields, and wrap a `$ref` with a description in `allOf`.
- Reading a JSON report, delta or session capture refuses a value of the wrong JSON type, such as a number written as a string, as the published schema does.
- `pytest-given delta` refuses to re-render a delta whose scenarios have a slug, suite or parameter table that reading a report refuses.

## [0.7.0] - 2026-11-29

The [self-report delta](https://nwilbert.github.io/pytest-given/latest/deltas/0.7.0.html) lists the scenarios and glossary terms this release added, removed or changed.

### Added

- `pytest-given delta BEFORE.json AFTER.json` writes a delta report — the added, removed and changed scenarios and glossary terms between two JSON reports — with a `given-renames.toml` rename log for renamed tests and terms.
- The `pytest-given-delta` agent skill: building a delta between two commits or for a pull request, reading it, and recording renames in `given-renames.toml`.
- `pytest-given coverage` prints which scenarios cover each story sentence of a JSON report, and exits 1 when a tracked sentence has none.
- JSON Schemas for the report and the delta are published on the documentation site, and every written report and delta names its schema under a top-level `$schema` key.
- A parameter table shows a skipped or expected-to-fail case's reason beside its status, in both the HTML and the Markdown report.

### Changed

- **Breaking.** `pytest-given report` and `pytest-given citations` refuse a JSON report of another schema version, which includes every report written by 0.6.0 or earlier, and name the path and reason of each problem in a malformed one. Regenerate the report under the current pytest-given.
- **Breaking.** A grouped parametrized scenario's narration lint findings name its test without a case, so a `given_lint_ignore` entry for it with a bracket, such as `tests/test_x.py::test_y[*]`, now fails the run as a `stale-ignore`. Drop the bracket: `tests/test_x.py::test_y`.
- **Breaking.** A grouped parametrize with both a `pytest.HIDDEN_PARAM` case and an `id=''` case now fails the run, since both have the case ID `''`. Give one of them an `id`, or use `group_parametrized=False`.
- **Breaking.** A scenario whose setup or teardown raised gets the new status `error` (⚠) instead of `failed`, with its own sidebar filter and the citation glyph ⚠️, and `pytest-given citations check` reports a cited one as it does a failure. Run `pytest-given citations update` to rewrite the glyphs of cited ones.
- **Breaking.** The HTML report browses modules as Suites, and a `#module=` link is now `#suite=` with the segments joined by ` › `, so a `#module=a.b` link becomes `#suite=a › b`.
- **Breaking.** A grouped scenario's `#scenario=` slug beside a plain scenario of the same file and test name now gains its directories (`a/x/y` and `b/x/y` instead of `x/y[1]` and `x/y`). Update links to such scenarios.
- Parameter tables print a Boolean as `true` or `false`.
- The HTML report's browser tab and the Markdown report's heading show only the report's title, without "pytest-given".
- The HTML report's header shows the run's project, commit, tools by role and published URL on hover over its run time, as a delta's sides now do too.
- The HTML report's Glossary tab labels a term without a kind Uncategorized instead of Kindless.
- `pytest-given report` now removes the previous output when its input can't be read, as it already did when rendering failed.
- The `pytest-given-authoring` and `pytest-given-reviewing` skills ask for attachment content that is the same on every run and for every step of a parameter table to hold for every row, and the reviewing skill asks for a rename-log entry for each renamed scenario.
- The HTML report's parameter tables are visually tidied.
- pytest-given's development status is now Beta.
- pytest-given now depends on Pydantic 2.12 or later.

### Fixed

- A `str` or `int` enum parametrize value shows in the parameter table and a re-rendered report as the narration renders it, not as its plain value.
- A test session writing a report no longer crashes on a git remote URL that the system's locale encoding can't decode.
- `pytest-given report` refuses an `-o` path that is its input file, which a failed render could delete.
- A `#scenario=` link to one of the HTML report's last scenarios now scrolls it to the top instead of stopping short.

## [0.6.0] - 2026-11-21

The [self-report delta](https://nwilbert.github.io/pytest-given/latest/deltas/0.6.0.html) lists the scenarios and glossary terms this release added, removed or changed.

### Added

- A format spec `{flag:true phrase|false phrase}` words a Boolean in a step while the parameter table keeps the Boolean.
- Glossary sections: `Glossary.section(name)` and a Markdown glossary's headings group terms, and the Glossary tab groups and filters by them.
- `ParagraphGlossary` loads a `GLOSSARY.md` written as `**Term**:` paragraphs with optional `_Avoid_:` lines.
- Avoided words: `avoid=` on a term declaration, a `TableGlossary`'s `avoid_column` and a `ParagraphGlossary`'s `_Avoid_:` line list a term's rejected synonyms, which the term's card shows and the `avoided-word` lint rule, `warn` by default, flags in a step, a scenario title or a story sentence.
- Term citations: `citations check` and `update` read `#view=glossary&term=<id>` or `#term=<id>` as a citation of a term, with a tag's glyph and summary, a `<details markdown="1">` one carrying the term's definition, and a Glossary term row in the HTML report gets the copy button with **Copy citation** and **Copy defining citation**.
- A bold term name in a glossary definition is a definition ref, which the HTML report's Glossary tab renders as a term ref that opens the named term, and the `unresolved-definition-ref` lint rule, `warn` by default, flags a bold span that names no term.
- `pytest-given report --glossary-only` renders an HTML report with only the Glossary tab.
- A pytest-xdist run (`-n`) writes reports and runs the narration lint, choosing `--dist loadfile` when no `--dist` is given; any other `--dist` still stops with a usage error.

### Changed

- **Breaking.** A format spec with one `|` and text on both sides now only accepts a `bool`, so `{when:%H|%M}` on a `datetime` raises `PytestGivenError`. Assign the text to a local variable and interpolate that instead.
- **Breaking.** `FileGlossary` is renamed `TableGlossary`, and a term repeated under two headings of a Markdown glossary now raises, identical rows included. Rename the import and the constructor call, and keep one row of a repeated term.
- **Breaking.** `pytest-given report` and `pytest-given skills install` now exit 2, not 1, when they cannot do their job, such as an unreadable JSON file or an unwritable destination. A script that tests for exit code 1 on such a failure must test for 2.
- **Breaking.** A glossary term's `definition` in the JSON report is now an object, which holds the string it used to be in `text` and its definition refs in `parts`. A script reading `.definition` must read `.definition.text`.
- A plain report link to a glossary term is now checked, so a dead one fails `citations check`.
- The report lists scenarios by file and then by line, whatever order the tests ran in.
- The HTML report leaves out the Scenarios tab when the report has no scenarios, and opens on its first remaining view.
- **Breaking.** pytest-given finds a glossary wherever the suite's modules construct it, not only through a story or a `conftest.py`, and raises `PytestGivenError` when they construct two. Construct the glossary once and import it wherever it is used.

### Fixed

- Following a term ref to the HTML report's Glossary tab scrolls to the term, clearing the tab's search and filters when they hide it.
- A report link whose `#status=` names only statuses the report doesn't know now shows every scenario instead of none.
- A failure raised while rendering a step's interpolation, such as a bad format spec, no longer shows a pytest-given frame in the report's traceback.
- A narrated citation of a scenario with no steps now has an empty body instead of blank lines, which `citations update` rewrites.

## [0.5.2] - 2026-11-07

### Changed

- The HTML report is visually tidied: scrolled content now stops short of the tab rule, a step's attachments no longer crowd the step below, and a scenario's source link shares its last step's line when there is room.
- An HTML report's parameter table keeps the whitespace in its values, and shows a column narrated with `!r` or `!a` in a monospace font, in its cells and when a hovered row fills in its steps.
- The bundled `pytest-given-authoring` and `pytest-given-reviewing` skills hold glossary terms and definitions to concepts instead of implementation details.
- The bundled `pytest-given-authoring` and `pytest-given-reviewing` skills move a trivial control row out of a parameter table when it complicates the narration.

### Fixed

- A parameter table no longer shows an id column for a long value that pytest 9.2's `parametrize_long_str_id_strategy = sha256` names by its digest.
- An HTML report Glossary entry now says when no scenario uses its term, so one without stories or forms no longer opens to an empty panel.

## [0.5.1] - 2026-10-24

### Added

- The documentation site has new [BDD](https://nwilbert.github.io/pytest-given/0.5/bdd/), [HTML report](https://nwilbert.github.io/pytest-given/0.5/html-report/) and [Markdown report](https://nwilbert.github.io/pytest-given/0.5/markdown-report/) pages.
- `pytest-given citations check` / `update` and `pytest-given report` read `given-report/report-data.json`, where a bare `--given-json` writes it, when no JSON report is passed.

### Changed

- **Breaking.** A pytest-xdist run (`-n`) that writes a report or runs the narration lint now stops with a usage error instead of writing an empty or partial report: run it without `-n`, or pass `--no-given-lint` to a `-n` run in a project that sets `given_lint = true`.
- **Breaking.** Brackets after the `::` in a `given_lint_ignore` entry now match a parametrize case literally instead of acting as a glob character class: replace a hand-escaped `[[]` with a plain `[`.
- **Breaking.** A failed parametrize case that narrates a step it shares with the baseline case differently now fails the run, instead of its row showing under wording it never narrated: narrate the shared steps the way the baseline does.
- The HTML report's Tags sidebar copy button is visually tidied.
- The bundled `pytest-given-reviewing` skill flags an assertion that would still pass with its claim false and a parameter-table column of Python reprs, accepts a contrast row under a conditional claim, and asks for a scenario per new rule.
- The bundled skills are tightened, `pytest-given-navigating` warns that a saved report may cover only a selection and points to where an area has no scenario, and `pytest-given-citing` leaves a claim no test can show uncited.

### Fixed

- A run that executes no test — `--collect-only`, `--setup-only`, `--setup-plan`, or a selection that matches nothing — no longer overwrites the previous report.
- An interrupted report write no longer leaves a half-written sink: each file is written to a temporary and moved into place once all of them are written.
- A chained exception's report now gives the error its own frames, with each cause shown above them as a separate block.
- A grouped scenario whose cases skipped for different reasons no longer shows one case's reason for all of them.
- Two scenarios no longer share a `#scenario=` slug when one falls back to its node ID.
- `pytest-given report --format md`, `citations check --list` and a bare `--given-md` now write UTF-8 to a Windows console whose code page lacks the status glyphs, instead of crashing or printing `\u` escapes.
- The `conditional-check` lint no longer flags a `then` that checks on every `if`/`else` branch, and `unused-interpolation` no longer flags a step that updates the interpolated name with an augmented assignment such as `total += 1`.
- `pytest-given citations update` now writes no document that changed on disk while it ran, replaces each document it writes in one atomic rename, and no longer splits a CRLF line break when an edit ends at a line end.
- `attach()` with content JSON cannot carry, such as non-string dict keys or a cycle, and `Template` with an unclosed brace now raise `PytestGivenError`.
- A `given_source_link` template with a bad format spec, conversion or brace is now rejected when the option is read, before the tests run, instead of failing the report at render time.
- A failure raised inside the Markdown-glossary reader now shows its pytest-given frame as internal.
- A pytest-given registered from a conftest under `PYTEST_DISABLE_PLUGIN_AUTOLOAD` now warns that it loaded too late, instead of silently losing the source links of import-time `Story` and `GlossaryTerm` declarations.
- `pytest-given skills install` now removes directories no bundled file lives in, and `--check` reports them as drift.

## [0.5.0] - 2026-10-18

### Added

- Markdown documents, such as design specs, can [cite](https://nwilbert.github.io/pytest-given/0.5/guide/citations/) scenarios, tags and stories as links into the published HTML report: `--given-report-url` or the `given_report_url` setting sets the report's URL and gives it buttons that copy a citation, `pytest-given citations check` and `pytest-given citations update` keep a document's citations in line with a JSON report, a scenario's narration in a `<details markdown="1">` block included, `citations check --list` prints every report link with its findings, narrowed by `--covering` to the links that [cite a scenario](https://nwilbert.github.io/pytest-given/0.5/guide/citations/#finding-the-citations-of-a-scenario), and the bundled `pytest-given-citing` skill writes citations and repairs the ones `citations update` cannot.
- When a link into the HTML report points at a scenario, tag or other filter the report no longer has, the report warns that the link is out of date, names what is missing, and ignores it.
- A [term ref](https://nwilbert.github.io/pytest-given/0.5/guide/glossary/#term-refs) can show a noun's plural or a verb's -s form with `.s`: `room.s` reads *Rooms*, `room.l.s` reads *rooms*, and `room('suite').s` reads *suites*.
- Every `@scenario` test carries the registered `pytest_given` marker, so `pytest -m pytest_given` [runs the scenarios alone](https://nwilbert.github.io/pytest-given/0.5/configuration/pytest-options/#selecting-scenarios), for example to measure their code coverage.
- `pytest-given report --report-url` re-renders a saved report for a URL other than the one stored in it.
- The `given_md_lines = false` setting, or `--no-given-md-lines` (`--no-lines` on `pytest-given report`), leaves the line number out of each Markdown scenario anchor.
- `--given-md-source` ends each scenario in the Markdown report with its test function, under its line numbers.
- The [narration lint](https://nwilbert.github.io/pytest-given/0.5/configuration/narration-lint/#rules)'s `conditional-check` rule (default `warn`) flags a `then` whose checks all sit under an `if`, a loop, a `match` or an `except`.
- Scenario titles and step text render `**bold**`, `*italic*` and `` `code` `` in the HTML report.
- A [parameter table](https://nwilbert.github.io/pytest-given/0.5/guide/parametrized/#grouping) starts with a `case ID` column when any case ID is custom, and each case in the JSON report's `parameters.cases[]` carries its node ID as `id` and a `custom_id` flag.
- A Tags sidebar row in the HTML report has a copy button for the tag's link and citation.

### Changed

- The Markdown report indents nested steps and attachments by four spaces.
- **Breaking.** `@scenario`'s first parameter is now `title`: replace `@scenario(name=...)` with `@scenario(title=...)`; a positional title is unaffected.
- **Breaking.** `FileGlossary`'s `description_column` is now `definition_column`, the word the rest of the glossary API uses: rename the keyword.
- **Breaking.** A handle's `.low` form is now `.l`, and lowercases only capitalized words, so an acronym keeps its case (`LLM Call` reads *LLM call*): replace `.low` with `.l`.
- **Breaking.** Glossary definitions render emphasis as CommonMark does, so `__bold__` no longer renders and `FileGlossary` no longer unwraps it in term and kind cells: write `**bold**`.
- **Breaking.** A title or step whose code span, bold or italics holds a value, placeholder or term ref raises `PytestGivenError`, and so do asterisks meant literally around one, as in `t'**/{d}/**'`: keep the span within the text beside it, and put a literal `*` in a code span of its own.
- The Glossary tab lists a term's instances and other wordings under one "Other forms" label, leaving out a term ref that reads as its S-form.
- The Markdown report and citations escape Markdown in all text except a title's or step's own formatting, and show a newline in a title or step as a space.
- A per-case scenario title highlights its case ID as a value, and the JSON report records it as a value part.
- The HTML report's top bar, term ref underlines, copy buttons and sidebar are visually tidied.
- The bundled skills are reworded in plainer language and load their lint catalog, parameter-table guidance and audits from reference files only when a task needs them.
- The bundled `pytest-given-authoring` skill covers scenario titles, parameter-table outcomes, custom case IDs and glossary definitions, and `pytest-given-reviewing` checks for each of them and starts its completeness audit from what the project promises.
- A `--given-lint` run that finds nothing prints `pytest-given: narration lint (no findings)`.
- pytest-given now depends on markdown-it-py.
- `FileGlossary` reads the tables a GFM renderer shows, so it reads a table in a blockquote or list, skips one in an indented code or HTML block, and reads a cell missing from a row as empty instead of raising.

### Fixed

- Notes below a parameter table in the Markdown report that would share a key add their row number.
- The narration lint checks a test file with an encoding declaration, such as `# -*- coding: latin-1 -*-`, instead of skipping it.

## [0.4.1] - 2026-10-04

### Fixed

- The HTML report's phase hover outline in a parameter table now follows an attachment payload opened or closed under the pointer.

## [0.4.0] - 2026-10-04

### Added

- Python 3.15 is supported.
- Hovering a phase in the HTML report's narration, or a column of its parameter table, highlights that phase in both.
- Scenarios that fail as expected (`xfail`) get their own `xfailed` status, with their reason, steps and error, in every report format.

### Changed

- The parameter table orders its columns the way the narration first shows them, and shows its status column only when the cases differ in status.
- The HTML report's Stories view shows each scenario as a full card that expands in place, and a tag clicked there opens the Scenarios view filtered by it.
- The HTML report is visually tidied: term refs, the Glossary view, story coverage, narration spacing, hover states and the header row are restyled, and a parametrized scenario is marked by a second status bar.
- The bundled `pytest-given-authoring` skill asks for one scenario per rule and covers parametrized scenarios as decision tables, and the `pytest-given-reviewing` skill catches more ways scenarios, glossary rows, pins, tags and parameter tables can disagree.

### Fixed

- A `@given` fixture parametrized with an unhashable value, such as a list, no longer errors every test that requests it.
- Editor source links build `{path}` from pytest's rootdir instead of the working directory, so they no longer point at a doubled path when pytest runs from a subdirectory.
- A scenario deep link stays working when the test's file or directory name contains `+`, `&`, `=` or `#`.
- A parametrize value of infinity or NaN reaches the JSON report as a string (`"inf"`, `"nan"`), so the report stays valid JSON.
- A `@given` generator fixture that yields twice errors with pytest's own "more than one 'yield'" message, as it does without pytest-given, instead of passing silently.
- An `Annotated[..., given(Template(...))]` label whose placeholder is not a bare parametrize column name now fails its scenario with the fix, instead of crashing the HTML report or silently dropping the step.
- A scenario failing on a pytest-given refusal raised from its test body points at the test's own line, not at pytest-given's.
- Error messages are clearer: a `FileGlossary` table error names the file, so does a glossary file that is a directory or not UTF-8, and a step nested across phases gets a concrete fix suggested.
- The Markdown report's note below a parameter table names the row by its short parametrize values or its row number, instead of repeating multiline values.
- A failure inside the narration lint is summarized under `pytest-given: narration lint failed`, no longer as `report not written` beside a report that was kept.
- The `tag-shadows-term` lint finding counts a scenario once when it carries two spellings of the tag, such as `Guest` and `guest`.
- `pytest-given report -o report.markdown` writes Markdown, as `-o report.md` does, instead of refusing the path as an HTML one.
- `pytest-given report --help` mentions Markdown output and says where each format goes without `-o`.
- The HTML report's links keep a tag filter whose tag contains a comma, by repeating the parameter per tag or term (`#tag=a&tag=b`), and copying a link no longer replaces the current page's entry in the browser history.
- The HTML report no longer says "All Scenarios" when every status is filtered out, disables a status filter no scenario has, and the Glossary view says no terms match when every kind is unchecked.
- The HTML report's view tabs and search boxes show a visible keyboard focus ring, and a turned-off status filter keeps readable contrast.
- The HTML report's status filters wrap onto a second row instead of being cut off in a narrow sidebar.
- A parametrized scenario shows a skip reason only when every case was skipped, no longer its first case's reason beside cases that ran.

## [0.3.0] - 2026-09-27

### Added

- A documentation site at <https://nwilbert.github.io/pytest-given/> has a user guide, configuration and CLI reference, and the example reports. The bundled skills link to it, and the CLI help names the page on source-link templates.
- The HTML report has a dark theme, with a Light / Dark / System control in its header that each browser remembers.
- `--given-theme` / `given_theme` (and `--theme` on `pytest-given report`) set whether the HTML report opens light, dark, or following the viewer's system.
- Tags can be organized hierarchically: a `/` in a tag nests it in the HTML report's Tags sidebar (`ticket/ABC-123` goes under a `ticket` heading), and selecting the heading filters to every tag beneath it.
- Projects can also install the bundled skills with [library-skills](https://library-skills.io) (`uvx library-skills install --claude`), alongside the skills of their other dependencies.
- One scenario can document a flow that spans several stories: `@scenario(stories=[a, b])` lists it under each story in the Stories tab, and the Scenarios view's sentence filter names the story when a report has several.
- A sentence can be named (`sentence(..., name='checkout')`), so a pin can refer to it by name and survives reordering the story. The Stories timeline shows the name beside the sentence's coverage.

### Changed

- **Breaking.** Story vocabulary follows Domain Storytelling: a story is made of *sentences*, and *activity* is the verb kind. `activity()` is now `sentence()`, `path()` is now `clause()`, and `Glossary.verb()` is now `Glossary.activity()`. A file glossary's kind column says `activity` instead of `verb`, the report's `#activity-filter=` link parameter is now `#sentence-filter=`, and the HTML report says *Sentence* and *Activities* where it said *Activity* and *Verbs*.
- **Breaking.** `@scenario(story=)` is now `stories=`.
- **Breaking.** Pins refer to sentences by handle under `pins=` instead of by number: `given(..., activity=3)` becomes `given(..., pins=the_story[3])`, and `@scenario(activities=[2, 3])` becomes `pins=[the_story[2], the_story[3]]`. `activity_id=` is gone, because sentences are numbered by position; to pin a sentence independently of its position, name it and pin `the_story['name']`. A pin no longer requires the scenario to bind the pinned sentence's story.
- **Breaking.** A scenario's `pins=` now sets its coverage outright: it covers exactly those sentences plus its steps' pins, with no narration matching. `activities=` only narrowed which sentences narration could cover. Pass `pins=[]` to a step or scenario to turn off narration matching without pinning anything.
- The HTML report is restyled. It embeds Source Sans 3 and Source Code Pro, so it looks the same on every machine and offline. Lists share one surface instead of a card per row, Given/When/Then sit in a gutter beside the steps, and sidebar labels and counts use sentence case. Step narration and story sentences are set larger and darker than the surrounding labels and counts, at the same line spacing, so a scenario takes no more room.
- The HTML report strips source comments from its inlined stylesheet and script, which saves about 29 KB per report and offsets part of the size the embedded fonts add.
- Grouping errors for varying attachment labels and varying `str` narration name the parametrize case that differs. The varying-`str` error also suggests `group_parametrized=False` as a way out.
- A story that no scenario covers now shows up in the report as uncovered, where before it was missing. The one exception is a story declared before the session started, such as one in a module still imported from an earlier `pytest.main()` in the same process: it is left out with a warning.
- Story coverage ignores instances: a step narrating `guest`, or any guest instance, now covers a sentence naming `guest('Alice')`. Sentences that differ only by instance can be told apart only with a pin.
- The authoring skill advises writing generic verbs (*searches for*, *adds*) as plain strings in sentences rather than glossary terms, keeping the glossary to domain vocabulary. The hotel-booking example follows it.
- The authoring skill explains how coverage matching works (instances are ignored, and two sentences whose terms nest always cover together) and how to check coverage in the JSON report. The reviewing skill checks coverage from the report instead of re-deriving it.
- The reviewing skill can list each scenario's narration beside its test's source for side-by-side review, and checks that a scenario demonstrates every rule the project's changelog announces. Both skills flag `match=` pins that use alternation, and a `when` that narrates setup while its body acts.
- The authoring, reviewing and navigating skills cover sentence handles, `pins=` and `stories=`. The reviewing skill also checks that the test body exercises each sentence its scenario pins.

### Fixed

- When rendering a report fails unexpectedly, the previous run's report is still discarded instead of staying on disk looking current.
- A `#scenario=` deep link now opens the right scenario when two node ids differ only in a character the slug folds, and no longer breaks the URL.
- `pytest-given report` reports a non-UTF-8 input file as an error instead of crashing with a traceback.
- An unknown `--given-source-link` preset is reported under the flag the user typed, not under the `given_source_link` ini name.
- A refused scenario on a run with no `--given-*` sink no longer reports itself under a "report not written" heading.
- `when_then(...)` rejects a `Template` narration in a test body, as `given`/`when`/`then` already do.
- The Glossary view no longer lists a term's own name in another case (`guest.low`) under Instances.
- On native Windows, stories and glossary terms now record where they are declared, so the lint rules that depend on it run there too.
- `tag-shadows-term` now catches a tag that collides with a term id through a non-ASCII character that lowercases into ASCII.
- A `dead-term` finding's message states the rule's actual criterion, including that a term ref in a `@scenario` name keeps a term alive.
- The navigating skill shows the failure messages of a parametrized scenario's cases, where it printed an empty message. It also starts from a committed or CI-published report when one exists, instead of always rerunning the suite.
- The reviewing skill lints the whole suite, where a selection failed on the project's ignore entries as stale, keeps the project's own `given_lint_rules` when enabling `dead-term`, and ranks findings in one explicit order.
- A pin on an `Annotated` `given(...)` label now takes effect instead of being silently dropped, replacing the pins of the fixture step it relabels (`pins=[]` clears them). A pin on a step fixture's own `@given(...)` label also takes effect now.
- A pin on a `@given` fixture scoped wider than `function` now counts in every scenario the fixture reaches, even when a test without `@scenario` set it up first. The run used to fail with a bare `AssertionError`.

## [0.2.0] - 2026-09-04

### Added

- `pytest_given.PytestGivenWarning` is a top-level export, and a step or
  `attach()` recorded in a test without `@scenario` now warns with it instead of
  `pytest.PytestWarning`.
- `--given-title=TEXT` (or the `given_title` ini) names the report, replacing the
  rootdir name.
- A parametrized scenario's parameter table now carries a typed column per varying
  value — `param`, `derived`, or `attachment` for a varying attachment payload —
  rather than one column per parametrize name.
- `@scenario(group_parametrized=False)` declines the grouping and emits each case
  as its own scenario, titled by its parametrize id.
- The HTML report's sidebar gains **Terms** as a third browse axis, and all three
  axes — Tags, Terms, Modules — now filter the Scenarios view the same way, with
  each active filter carried in the URL.
- The sidebar can be ordered by group size as well as by name, and resized by
  dragging its seam or with the arrow keys.
- A selected activity in the Stories view offers **Open in Scenarios**, filtering
  the Scenarios view down to the scenarios covering it.

### Changed

#### CLI

- **Breaking.** `--given-lint` is a plain boolean flag: write `--given-lint` and
  `--no-given-lint` instead of `--given-lint=true` / `--given-lint=false`. Either
  form still overrides the `given_lint` ini for one run.

#### Authoring API

- **Breaking.** Step narration must now be uniform across parametrize cases;
  these fail the run with `PytestGivenError`, writing no report, instead of
  quietly reporting case 1:

  - a plain `str` (usually an f-string) that renders differently per case;
  - a varying interpolation that is not a bare name (`t"{cup_size * 0.01}"`,
    `t"{m.balance}"`);
  - a t-string narrating a parametrize name that no longer holds the case's
    value — either a local rebound it, or the body mutated it in place;
  - a step whose set of `attach` labels differs between cases;
  - a glossary term ref that names a different term or reads differently between
    cases, including one bound to a parametrize column;
  - passed cases that narrate different templates altogether.

  Every one but the last is fixed by binding the varying part to a local and
  narrating it with a t-string, keeping labels and term refs constant; varying
  content belongs in the new `attachment` column. The last needs
  `@scenario(..., group_parametrized=False)`, giving each case its own scenario.
- **Breaking.** `attach()` now takes a plain `str` label; a t-string label raises
  `PytestGivenError` — use an f-string.
- **Breaking.** `attach()` called with no step open now raises `PytestGivenError`
  instead of silently discarding the payload; move the call inside the step it
  belongs to.
- **Breaking.** `activity(..., id=N)` is now `activity(..., activity_id=N)`; the
  `Activity.id` field itself is unchanged.
- **Breaking.** `FileGlossary` is now a `Glossary` subclass rather than a wrapper
  around one, so its `.glossary` attribute is gone — use the `FileGlossary`
  itself wherever that attribute was passed.
- A glossary term placed in an activity slot its declared kind forbids now raises
  `PytestGivenError` when `activity(...)` is built rather than at session finish.
- A glossary file whose table has a header and separator but no data rows now
  says so, instead of reporting that no table was found.
- A `FileGlossary` whose columns are all named now skips a Markdown table that
  carries none of those names, so a glossary file may hold prose tables beside
  the glossary; a table carrying some of them still raises, as does any table
  under an index-based column spec.
- `@scenario(activities=...)` now rejects a `str` and non-`int` members with a
  `TypeError`.
- `@scenario` now returns the test function itself rather than a wrapper, so the
  test keeps its own signature.

#### Plugin and run behavior

- An unknown `given_source_link` preset is now a `UsageError` raised before the
  suite runs.
- The collection-time `@scenario` checks now report as a `UsageError` instead of
  an `INTERNALERROR` traceback.
- The narration lint summary prints each finding's location in its own column
  rather than appended to the message.
- `pytest-given` with no subcommand, and `pytest-given skills` with no
  subcommand, now print that parser's usage and exit 2 instead of the root help
  and exit 1.

#### Report content (all formats)

- **Breaking (JSON report).** `parameters.names` becomes `parameters.columns`
  (`{id, name, kind}`), cells may hold an attachment object, placeholder parts
  gain `column_id`, term-ref parts lose `param_column`, and a grouped step's
  `narration.text` is the template rather than case 1's rendering.
- **Breaking (JSON report).** A step no longer carries `status` or `error`;
  failure lives on the scenario and on the parameter table's cases. A consumer
  reading `step.status` should read `scenario.status` instead.
- The Markdown report now shows a scenario's failure reason — the message and the
  failing frame — under the scenario, and under the parameter table for each
  failed case.

#### HTML report

- The browse sidebar leads with **Modules** and renders them as a collapsible
  package tree whose nodes filter by path prefix; it no longer lists individual
  scenarios under each group.
- The report's colors are retuned into one system — a term ref in a step or a
  scenario title reads as a word under a light wash rather than a bordered pill
  (the Glossary view keeps its pills), and column colors are generated per
  column — and the sidebar, its filter chips and the attachment badges are
  tidied along with it.
- The report opens and filters substantially faster on large suites, and its file
  is smaller — a term reference now points at its glossary entry instead of
  repeating the entry's definition, which takes about 18% off a term-heavy
  report.
- A glossary term referenced only in a `@scenario` title now contributes an
  instance to the Glossary view, where it previously counted toward the term's
  scenario tally while showing no instance.

#### Bundled skills

- The authoring and reviewing skills gain the report mechanics their rules depend
  on, a symptom index, a completeness audit, the full lint rule catalog, and
  guidance for sparser tagging.

### Removed

- **Breaking.** The `divergent-case-structure` lint rule; delete any
  `given_lint_rules` or `given_lint_ignore` entry naming it, which would
  otherwise fail config parsing.

### Fixed

#### Authoring API

- Parametrize cases that claim different step activities now say so, instead of
  reporting the more drastic "a different step structure".

- A `@given` fixture scoped wider than `function` no longer loses its step when
  the first test to use it has no `@scenario`.
- `@given`/`@when`/`@then` are signature-preserving, so a decorated helper stays
  callable to a type checker (was: `"StepDecorated" not callable`).
- `@given(...)` above `@pytest.fixture` now raises and names the fix, instead of
  surfacing as `fixture '<name>' not found`.
- `@scenario(activities=...)` is now typed `int | Sequence[int] | None`, so a
  bare `activities=2` type-checks.
- `@scenario(activities=...)` with an unknown id, or without `story=`, is
  rejected at the decorator rather than at collection.
- A `-k`- or `--deselect`-narrowed run no longer fails on an authoring error in
  a scenario it did not select.
- Glossary term handles are now hashable, and equal for the same term whichever
  accessor produced them.
- A `when_then` step in a test without `@scenario` now points its warning at the
  test rather than at pytest-given's own module.

#### Narration lint

- A `given_lint_ignore` entry beginning with a Windows drive letter
  (`c:/repo/tests/t.py::test_x`) is no longer rejected as an unknown rule prefix.

- A rule configured `off` no longer runs; levels were applied only after every
  rule had already produced its findings.
- A scenario tag with no ASCII alphanumerics (`tags=['日本語']`) no longer takes
  the run down with a traceback from `tag-shadows-term`.

#### Report

- `pytest-given report` reports an unreadable input as an error instead of a
  traceback (a directory raised `IsADirectoryError` through the console script).
- A JSON report with an out-of-range scenario `status` or term `kind` is
  rejected by name, instead of crashing a renderer with a bare `KeyError`.
- A `<br>` inside an inline code span in a glossary definition renders as text
  rather than as a line break.
- The Terms browse axis no longer lists a term the selected glossary does not
  hold.

#### Plugin and run behavior

- A `--given-json`/`--given-html`/`--given-md` path that could not be a report
  file is now refused before the suite runs, instead of a bare flag swallowing a
  following test path and overwriting — or, on a failed run, deleting — it.
- `pytest-given report` now discards a stale report when the *render* fails, not
  only when the write does.
- `pytest-given report --source-link` is now validated on a `--format md` run
  instead of being accepted and ignored, and an unknown preset is reported under
  the name the user typed.
- A `git` on PATH that cannot be executed no longer fails the run.
- A nested in-process pytest run that dies while parsing its arguments no longer
  strands the outer session's captured rootdir, which silently dropped every
  later step's source anchor.
- `@given`/`@when`/`@then` on an `async def` helper now records around the
  awaited body, and async generator fixtures are handled too.
- The narration lint now inspects `async def` step helpers, whose bodies were
  invisible to every AST rule.
- An explicit `--given-source-link=` now disables source links instead of falling
  through to the `given_source_link` ini.
- A finished scenario no longer leaves its collector — and every scenario and
  step it recorded — reachable from a process-global for the rest of the process.
- An error-level lint finding no longer overwrites a more specific exit code, so
  an interrupted or nothing-collected run keeps reporting as one.
- A report that cannot be written into an unwritable directory now reports
  through the terminal summary instead of escaping as a bare traceback.
- `pytest-given report` and `pytest-given skills install` now report a failed
  write as a CLI error, and a failed `report` write discards the previous run's
  report rather than leaving it to read as current.
- `pytest-given report` now reports a bad input file — missing, unparsable, or
  JSON that is not a pytest-given report — as a CLI error instead of a traceback,
  as does an unknown `--source-link` preset.
- A fixture that raises after its `yield` now fails the scenario it tore down,
  instead of leaving it green in a report pytest counted as an error.
- An error-level narration-lint finding now counts as an error in the run's
  summary line.
- Every failure building or writing a report — a suite reaching two glossaries, a
  term used in incompatible slots, an unusable source-link template, an
  unwritable output path — now surfaces as a terminal summary and a failing exit
  code, where only grouping errors did.
- The sinks are now rendered in full before any is written, and a failure on
  either side discards all of them.

#### Report content (all formats)

- A parametrized scenario whose cases all skipped now keeps its skip reason
  instead of reporting `skipped` with none.
- A parameter row whose cell count disagreed with the table's columns silently
  truncated in the HTML report; it now fails the same way it already did in
  Markdown.

- A parametrized scenario now keeps its place in source order instead of moving
  below every unparametrized one.
- A glossary term written as a code span keeps the markup inside it, so
  `` `a*b*c` `` canonicalizes to `a*b*c`.
- A parameter-table cell now reads the way the step pointing at it read, carrying
  the interpolation's own format spec and, under `indirect=True`, the bound test
  argument.
- A `Template` narration's `text` is now what its parts render, so the report's
  search box and `jq` queries match what the page displays.
- The grouped step tree now comes from the first case that *passed*, where a
  skipped case 1 used to render an empty tree.
- A parametrize value that is a glossary term instance now narrates as its
  display rather than the whole `Glossary` dataclass repr — in a step's
  `Template` slot, in a scenario name, and in an
  `Annotated[..., given(Template(...))]` parameter label.

#### HTML report

- Two test files sharing a basename across directories no longer abort the HTML
  report; the scenarios' `#scenario=` slugs gain directory components instead.
- A `#view=stories`, `#view=glossary` or `#term=` link opened against a report
  that has no such tab now falls back to the Scenarios view.
- The Glossary view's kind headings and their term counts now follow the search
  and definition filters, and a filter matching nothing says so.
- Content reaching past a scenario card's right edge is no longer clipped: a wide
  parameter table and an attachment payload scroll, a source path and a
  traceback's frame location wrap, and the source link no longer overlaps the
  card's last element.
- Jumping to a scenario from a story activity, or to a term's scenarios from the
  Glossary tab, now clears filters that would hide the target; the filters in a
  `#scenario=` deep link still win.
- Accent-colored text and the parametrize column colors now meet WCAG AA, and
  term kinds stay distinguishable for red-green color blindness.
- The report is operable from the keyboard: status pills, browse-axis and
  browse-tree rows, tag pills, story sidebar entries, activity and attachment
  badges, and every expand/collapse chevron are now real buttons, and the view
  tabs report which one is selected.
- A step pinned with `given(..., activity=N)` now covers an activity regardless
  of its term count; an under-anchored activity previously still rendered as
  "not coverage-tracked".

#### Bundled skills

- The bundled skills are corrected against the shipped behavior.

## [0.1.0] - 2026-08-08

First public release.

### Added

- `@scenario` decorator plus `given` / `when` / `then` step blocks, usable as
  both context managers and decorators, including on fixtures.
- Self-contained interactive HTML report (`--given-html`), Markdown report
  (`--given-md`), and JSON report (`--given-json`). The HTML bundles Alpine.js
  and needs no server or external assets.
- Structured step text: plain strings, `Template` objects, and t-strings
  ([PEP 750](https://peps.python.org/pep-0750/)), with parameter interpolation
  rendered as highlighted values.
- `attach()` for text and JSON attachments on a step.
- Domain Storytelling support: ubiquitous-language glossaries (inline or
  Markdown-backed via `FileGlossary`), Domain Stories, and story coverage.
- Narration lint (`--given-lint`) with a configurable rule catalog via
  `given_lint_rules` and `given_lint_ignore`.
- `--given-source-link` with `vscode`, `cursor`, `zed`, `pycharm`, and `github`
  presets for jumping from a report step to its source.
- `pytest-given` console script: `report` to re-render a saved JSON report, and
  `skills install` to mirror the bundled agent skills into a project's
  `.claude/skills/`.
- Bundled authoring, navigating, and reviewing skills for AI agents, shipped in
  the wheel and version-matched to the plugin.

[Unreleased]: https://github.com/nwilbert/pytest-given/compare/v0.9.0...HEAD
[0.9.0]: https://github.com/nwilbert/pytest-given/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/nwilbert/pytest-given/compare/v0.7.2...v0.8.0
[0.7.2]: https://github.com/nwilbert/pytest-given/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/nwilbert/pytest-given/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/nwilbert/pytest-given/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/nwilbert/pytest-given/compare/v0.5.2...v0.6.0
[0.5.2]: https://github.com/nwilbert/pytest-given/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/nwilbert/pytest-given/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/nwilbert/pytest-given/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/nwilbert/pytest-given/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/nwilbert/pytest-given/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/nwilbert/pytest-given/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/nwilbert/pytest-given/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/nwilbert/pytest-given/releases/tag/v0.1.0

<!-- --8<-- [end:site] -->
