# Language-Neutral Report Schema — Design Spec

## Goal

A recorder for another language or test runner (Jest, JUnit, Go) can write a v1 report that pytest-given renders, cites and compares in a delta, without imitating pytest or Python. The pytest plugin stays one recorder among possible others.

The report and delta schemas are both still at version 1 and unreleased, so every change here lands in v1 without a version bump. Each change to the JSON's shape is a **Breaking.** entry in the CHANGELOG with the migration a script needs.

The rule this design enforces: **no reader of the JSON parses pytest or Python syntax.** A reader is anything that takes a report or delta dict: the HTML and Markdown renderers, `app.js`, `pytest-given delta`, `pytest-given citations`, `pytest-given coverage`. The pytest recorder may parse its own node IDs, as it knows what they mean.

## Non-goals

- **An extension point** for fields or enum values a recorder adds on its own (`x-` keys, an `extensions` object, open enums). Every object stays `additionalProperties: false` and every enum closed. A later design may add one.
- **Open attachment content types.** Text, JSON and the image types under [Image attachments](#image-attachments) are all a report holds. Video, PDFs and other MIME types belong to the extension question. Playwright's videos and traces are the first runner artifacts this leaves out ([TypeScript integration](2026-11-22-typescript-integration-design.md)).
- **An `xpassed` status.** A non-strict XPASS stays `passed`, a strict one `failed`, as today.
- **A recorder for any other language.** This design makes one possible. Writing it is separate work.
- **Reading reports of other schema versions.** As AGENTS.md says, a report of another version is a one-line error.

## Anti-goals

- A reader that splits, strips or pattern-matches an ID, a suite or a format spec. Every structure a reader needs is a field.
- A display that depends on the language that wrote the report, except where the recorder wrote the text itself.
- Existing `#scenario=` links and citations in users' documents breaking for pytest users. Slugs and identities for pytest stay what they are today, with one exception named under [Slugs](#slugs).

## Approaches

**One spec, one commit per point** (chosen). All points change the same contract in `model/schema.py`, `delta/schema.py` and the two committed JSON Schema files, so one document covers them. Each commit is one point with its schema change, regenerated reports, glossary rows and CHANGELOG entry, so each report `.md` diff shows one behaviour.

**A spec per point** (rejected). This scatters one contract change across documents that edit the same files and the same glossary rows.

**One commit for everything** (rejected). It buries eight reviewable changes, and the regenerated reports' diffs no longer show which point caused what.

## Identity

### Fields

| Field | Holds | pytest value |
|---|---|---|
| `Scenario.id` | The test's identity: what a citation, the rename log and the delta key a scenario on. For a grouped scenario, the identity all its cases share. | The node ID without its parametrize tail: `tests/test_x.py::test_y`. |
| `Scenario.case_identity` | Only on a per-case scenario: its one case, a `CaseIdentity`. `null` otherwise. | `{"id": "touching-edges", "node_id": "tests/test_x.py::test_y[touching-edges]"}` |
| `CaseIdentity.id` | The case's ID. | `touching-edges` |
| `CaseIdentity.node_id` | The runner's own ID of the case, the exact string the runner accepts and prints. It names the case by its case ID, never by its position. Where the runner has no such ID, or its ID counts positions or can repeat, the recorder builds one from the scenario's `id` and the case ID. | `tests/test_x.py::test_y[touching-edges]` |
| `ParameterCase.id` | The case's ID, as the runner shows it, unique within its table. | `touching-edges` |
| `ParameterCase.node_id` | The runner's own ID of that case, or one the recorder builds, as for `CaseIdentity.node_id`. | `tests/test_x.py::test_y[touching-edges]` |

A plain (unparametrized) scenario's `id` already is its runner ID, so it has no `case_identity`.

**The case ID and node ID share one object** because they are set together. The schema then rules out a scenario with one and not the other, and a per-case scenario's `case_identity` has the identity fields a `ParameterCase` has. *My call.*

**Case IDs are unique within a table, and a `node_id` names its case by its case ID**, because the delta pairs cases on them and a per-case scenario's identity is its `case_identity.node_id`. A runner's own ID that counts positions would pair the wrong cases once the rows are reordered: JUnit's unique ID ends in `[test-template-invocation:#2]`. One that repeats would make two scenarios one identity: xUnit gives two rows with equal values the same display name. The [JVM](2026-11-22-jvm-integration-design.md) and [.NET](2026-11-10-dotnet-integration-design.md) recorders therefore build their `node_id`s. A recorder makes repeated case IDs unique with a numeric suffix, as pytest does, and reading a report refuses a table whose case IDs repeat. *My call.*

The delta's `CasePair.before` and `after` name a case by its case ID (`ParameterCase.id`), in a new `CaseId` type in place of `NodeId`. Today they hold the full node ID, which `ParameterCase.id` no longer is.

A grouped scenario's `id` no longer comes from its first case. For pytest it changes from `tests/test_x.py::test_y[1-False]` to `tests/test_x.py::test_y`. This is a **Breaking.** entry: a script that matched on a prefix of `.id` can now match on equality.

`ScenarioIdentity` stays a string. A per-case scenario's identity is its `case_identity.node_id`, and any other scenario's is its `id`. Reading a report refuses two scenarios with the same identity, as it refuses two with the same slug, so every reader that keys on it can rely on it being unique. The delta's tolerance of a repeated identity, and its tests, go. *My call*, from the builder check. The delta pairs and lists identities exactly as today, and no reader builds one by formatting. Inside `pytest-given delta`, where the rename log rewrites a per-case scenario's case, the identity is handled as the pair `(id, case_identity.id)` and never formatted back into a node ID.

### The per-case title

A per-case scenario's `narration` is its title as authored, without the case ID. One shared helper gives a scenario's *shown title*: the narration, with ` [case_identity.id]` appended on a per-case scenario. Every place that shows or matches a title today goes through it, so each behaves as it does now:

- the HTML and Markdown renderers, the HTML's search text (`app_data.py`) and its copy-citation buttons;
- `report/citation_index.py`, whose title becomes a citation's link text in users' documents, and title matching in `citations/targets.py`, so no existing citation is flagged;
- the delta page (`report/delta/`);
- the delta's pairing by title (`delta/build.py`), which keeps the case ID on purpose: an argname added, or grouping turned on, still shows as removed and added unless the rename log maps it.

Where the delta compares the titles of two already paired scenarios, it compares the narrations, so `without_case_id` goes away. *My call*, from the builder check.

### Readers that parse today

Each of these reads the new fields instead:

- `delta/build.py`, `delta/table.py` and `delta/suggestions.py`: `node_base`, `case_suffix`, `case_id`, `case_node_id` give way to `id`, `case_identity.id` and the parameter case's `id`. `is_per_case` reads `case_identity is not None`.
- `grouping/`: cases group on `(id, narration.text)` instead of `(node_base(id), narration.text)`, as the glossary's *Group* row says. Its messages name a case by its `case_identity.id` and the test by its `id`, instead of by `case_suffix` and a function name cut from the node ID. Grouping also runs in `ingest`, on the capture files of the [.NET](2026-11-10-dotnet-integration-design.md), [JVM](2026-11-22-jvm-integration-design.md) and [TypeScript](2026-11-22-typescript-integration-design.md) integrations, so it reads only fields.
- `citations/targets.py` and `citations/check.py`: a citation naming a case's node ID resolves to its scenario through an index of every `node_id` in the report, not by cutting the tail.
- `app.js`: `#scenario=<value>` resolves a case's node ID through the same index, written into the page data, and `nodeBase` goes away.
- `report/md_renderer.py`: the case column and the heading read `case.id` and `scenario.id`.
- `delta/renames.py`: the check that refuses a case's node ID as a scenario rename compares the value against the reports' `node_id`s instead of looking for `[`.

The capture model carries `id` and `case_identity` from the start: the pytest recorder sets them when it captures a test, from the item's node ID. Grouping gives a grouped scenario the `id` its cases share and no `case_identity`, gives each `ParameterCase` its case's `case_identity` fields, and leaves a per-case scenario's `case_identity` as captured.

`node_base`, `case_suffix`, `case_id` and `case_node_id` move out of `model/` into the pytest recorder (`plugin/`), the only code left that takes a node ID apart. `tests/unit/test_architecture.py` or a test of its own holds that no other package imports them.

### Rename suggestions

The delta's `suggestions` list the removed and added pairs that look like one rename. Today a suggestion names each side by its scenario identity. For a per-case scenario that is now its `case_identity.node_id`, which the rename log refuses in `old` and `new`, so turning the suggestion into an entry would mean cutting the node ID apart. A suggestion therefore takes the shape of a rename-log entry, and an agent or a person copies it into `given-renames.toml` as it is:

| Field | Type | Meaning |
|---|---|---|
| `table` | `scenario` or `term` | The rename log's table the entry goes in. |
| `old` | string | The before side's scenario `id` or term ID. |
| `new` | string or `null` | The after side's, `null` where only case IDs changed. |
| `cases` | object of strings, default empty | A scenario entry's changed case IDs, old to new. Empty for a term. |

A case suggestion is a scenario entry with the before scenario's `id` as `old`, `new` `null` and one `cases` pair, even where the scenario was renamed and paired by title: a case map on the before `id` reaches the scenario it paired with either way, and a second entry renaming the same `old` would end the chain before its case map applies. A suggestion between two per-case scenarios is a scenario entry with their case IDs in `cases` where they differ. `of`, `before`, `after` and `scenario` go away. A per-case scenario and a scenario that is not one are never a candidate pair, since no rename-log entry pairs them. Each suggestion stays one entry, so two case suggestions of one scenario are two entries, each confirmed or left alone on its own. A suggestion has no `rev`, which the agent finds in git. *My call.*

## Slugs

`Scenario.slug` is a required string: the value `#scenario=<slug>` addresses the scenario by. The schema requires it to be non-empty and free of the characters a fragment value cannot hold (`&`, `=`, `+`, `#`, whitespace). Reading a report checks that no two scenarios share a slug and refuses one where they do.

The pytest recorder computes slugs as `report/slugs.py` does today, at session finish, after grouping and before writing. The algorithm splits in two. Deriving a slug from a node ID moves into the pytest recorder (`plugin/`), since it parses node IDs. Making slugs unique, by taking more of a scenario's path where two collide, is shared with `ingest`, which makes the slugs of merged captures unique by the same escalation ([.NET integration](2026-11-10-dotnet-integration-design.md)). It lives in a package both entry points import.

It runs on each scenario's identity: a per-case scenario's `case_identity.node_id`, so its tail still separates it from its siblings, and any other scenario's new `id`, which for a grouped scenario no longer ends in its first case. That changes no slug except where a grouped scenario's short slug collides with another's. A grouped `tests/a/test_x.py::test_y[1]` beside a plain `tests/b/test_x.py::test_y` gets `x/y[1]` and `x/y` today, and `a/x/y` and `b/x/y` from now on. Every other slug a pytest user's documents hold stays valid. The CHANGELOG's **Breaking.** entry for identity names the collision case.

Readers take `scenario.slug` as given: the HTML report, the delta page and `pytest-given citations`.

The delta page slugs its listed scenarios itself today, and addresses a removed one as `#scenario=removed:<slug>`. That is safe only because a pytest slug never starts with `removed:`, and nothing keeps another recorder's slug from doing so. The page addresses a removed scenario as `#removed=<slug>`, by its before slug, and any other as `#scenario=<slug>`, by its after slug, and keys its entries by side and slug. A delta page's scenario links then name the same slugs as the reports'. *My call.*

`#scenario=` and a citation also accept a scenario's `id` or a case's `node_id`, which only the slug is constrained for. A Jest or Vitest ID holds titles, with spaces, `&` or `#`. So whatever writes an `id` or `node_id` into a fragment percent-encodes it (the copy buttons, `citations update`), and every reader decodes the value before matching it, as `parse_qsl` and `URLSearchParams` already do. A pytest node ID holds none of these characters, so its links stay as they are.

Scenario order works the same way. `in_report_order` sorts by node ID and collection index, so it moves into the pytest recorder (`plugin/`). Readers keep the order the JSON lists.

## Placeholders and values

`NarrationPlaceholder` carries what a reader needs from a format spec, and no format spec:

| Field | Type | Meaning |
|---|---|---|
| `name` | string | As today: the `{name}` token and the colour palette key. |
| `column_id` | string | As today. |
| `literal` | boolean, default `false` | The value shows exactly as it is: in monospace, with its whitespace kept. pytest sets it for `!r` and `!a`. |
| `phrases` | `{true: string, false: string}` or `null` | A Boolean worded by phrases. The token reads `{true / false}`, and a case shows the phrase its Boolean picks. pytest sets it from a phrase spec (`{flag:iced\|hot}`). |

`format_spec`, `conversion` and `expression` leave the JSON, on `NarrationPlaceholder`, `NarrationValue` and `NarrationTermRef`. `NarrationValue` keeps only `rendered`. *My call.*

Readers switch: `shows_repr` reads `literal`, and `boolean_phrases` on the JSON path reads `phrases` (`report/html_narration.py`, `report/md_narration.py`, `report/step_layout.py`, `report/link_text.py`, `delta/narration.py`, `_macros.html.j2`). No reader of the report reads `expression`. The one place that depends on it is the delta's merge of neighbouring value pieces (`delta/narration.py`), which tells pieces of one value from two values written back to back by comparing everything but `rendered`. Each token records the part it came from instead, and the merge compares that.

Capture, grouping and the lint still need the raw `conversion`, `format_spec` and `expression`: to render a case, to match a hole to a parameter, to check grouping rules 2 and 3, and for the `unused-interpolation` rule. The capture model keeps them, and the written report leaves them out, as `CapturedStep.source` is left out today.

In the capture model, `expression` is `string | null`: the interpolation's source text where the recorder knows it, `null` where it does not. A JavaScript tagged template hands its tag the values without their source text, and the [TypeScript integration](2026-11-22-typescript-integration-design.md) reads it from the call site, which can fail. Grouping treats `null` as an expression that is not a bare name, so a value with no expression that varies between cases is refused under rule 2, and the refusal says the expression is unknown. The [.NET integration](2026-11-10-dotnet-integration-design.md)'s capture file serializes the capture model, so whatever keeps them has to serialize too. *Builder's call:* how the capture model keeps them, whether as capture-only part types or capture-only fields.

## Parameter cells

A cell in `ParameterCase.values` holds:

| Column kind | Cell |
|---|---|
| `param` | The value as the recorder's language prints it, as a string. A Boolean stays a JSON Boolean. |
| `derived` | As today: the rendered string, or the JSON Boolean behind a phrase. |
| `attachment` | As today: the `Attachment` object. |

`null` in any column means the case recorded no value. A real `None` parametrize value is the string `"None"` from the pytest recorder. The column's kind no longer tells the two apart, so the description in `ParameterCase.values` and the `substitutes` rule in `value_cell` simplify to "not null".

A Boolean prints by its phrase where the step's placeholder has `phrases`, and as `true` or `false` everywhere else: in the table, in the hover preview, and in the Markdown report. This is the same for every language. A pytest report's tables change from `True` to `true`. A per-case title keeps `True`, because the recorder rendered it at capture as the author wrote it.

The pytest recorder prints a non-Boolean value with `str()` once it is coerced as `_param_value` does today, so a pytest report's tables show what they show today except for Booleans and `None`. Numbers become strings, which is a **Breaking.** entry: a `jq` filter comparing a cell to a number compares to a string.

The delta compares cells as written, so it reports what the reader sees. A cell is a string, a Boolean or `null`, so two cells are the same exactly when their JSON is. `delta/table.py`'s cell key, which pairs a value with its type name so `1`, `1.0` and `True` differ, goes away, and so does its case for NaN, which the pytest recorder writes as the string `nan`.

## Statuses

`Status` is `passed | failed | error | skipped | xfailed`.

`error` means the test could not reach a verdict on the behaviour it checks. Each recorder maps its runner's notion onto it.

The pytest recorder records `error` where it records `failed` today for an exception outside the test body. The first error still wins, as `collector.fail` keeps it today:

| Outcome | Today | With `error` |
|---|---|---|
| Setup raises | `failed` | `error` |
| Setup raises under an `xfail` mark | `xfailed` | `xfailed`, as pytest counts it |
| Call passes, teardown raises | `failed` | `error`, with the teardown's traceback |
| Call skipped or xfailed, teardown raises | `failed` | `error`, with the teardown's traceback. The reason goes, as it does for `failed` today. |
| Call fails, teardown raises | `failed`, the call's traceback | unchanged |

A strict XPASS stays `failed`. A non-strict XPASS stays `passed`. *My call* for the rows, from the builder check.

Other runners map like this, which the schema description of `Status` and the docs state:

| Runner outcome | Status |
|---|---|
| Jest `todo`, Mocha `pending`, Playwright `fixme`, JUnit `@Disabled`, JUnit aborted (failed assumption) | `skipped`, with the reason |
| A timeout: Playwright `timedOut`, MTP's timeout state | `failed` |
| JUnit XML `<error>`, NUnit `Error`, Playwright `interrupted`, a failure in a `beforeAll`/`beforeEach` hook where the runner separates it | `error` |
| Jest `test.failing`, Vitest `test.fails` or Playwright `test.fail()` that fails, RSpec `pending` that fails | `xfailed` |

What `error` needs wherever a status is listed:

- **Roll-up** (`rolled_up_status`): `failed`, then `error`, then `xfailed`, then `passed`, and `skipped` when all are skipped. *My call:* a regression in behaviour outranks a broken fixture.
- **Glyphs:** `⚠` in `STATUS_GLYPH`, `⚠️` in `CITATION_GLYPH`, and the label `error`. *My call.* A citation's glyph is written into users' documents, so it is part of the contract `pytest-given citations` reads.
- **HTML:** a colour token of its own in both themes, a sidebar filter chip, and the summary counts. *Builder's call:* the colour, within the existing token scheme.
- **Markdown report, delta page, story view, coverage:** every place that lists the four statuses today (`grep "'xfailed'"` finds them).
- **`pytest-given coverage`:** a sentence covered only by `error` scenarios counts as covered by a failing scenario, the same as `failed`.

**Retries.** A test the runner retried (Playwright's `retries`, Vitest's `retry`, Jest's `retryTimes`, pytest-rerunfailures) records its last attempt: its status, error and steps. The report documents behaviour, and how often one run had to retry a test belongs to the runner's own report and the CI. *My call.*

## Further errors

Several runners record more than one error for one test: `expect.soft` in Playwright and Vitest, JUnit's `assertAll`, xUnit's `Assert.Multiple`.

**`ErrorInfo.further`** is a list of `ErrorInfo`, default empty: the errors the same test recorded after this one, in order, each with an empty `further`. `Scenario.error` and `ParameterCase.error` stay the first error, so a reader that shows one error keeps working. The renderers show the further errors below the first. A recorder may unpack an exception that only carries several failures, such as JUnit's `MultipleFailuresError`. The pytest recorder writes none.

## Suite

`Scenario.module` becomes `Scenario.suite`: a non-empty list of strings, outermost first. The sidebar's tree uses the segments as they are, without splitting.

Each recorder chooses its own levels. The pytest recorder writes the dotted module name's parts: `tests.unit.test_billing` becomes `["tests", "unit", "test_billing"]`, so the sidebar tree stays what it is today. A Jest recorder might write `["cart", "cart.test.ts", "Cart", "adding items"]`, with its `describe` blocks as the inner levels.

Where a suite shows flat, the renderers join its segments with ` › `: a sidebar filter chip, the delta page's list of added and removed suites. A pytest user sees `tests › unit › test_billing` there instead of `tests.unit.test_billing`.

`DeltaSide.modules` becomes `DeltaSide.suites`, a list of suites in first-seen order. The delta page's suite changes compare whole suites.

`app.js` drops `MODULE_SEP` for the suite axis and builds the tree from the segments. `commonDepth` works on the segment lists as it does on split strings today.

The browse axis and its deep link follow the rename. The sidebar's "Modules" view becomes "Suites", and the delta page groups by suite. A suite filter is written `#suite=<segments joined by " › ">`, the same text a chip shows, so the schema forbids ` › ` inside a segment. `#module=` links stop working, and the CHANGELOG entry says so. *My call*, from the builder check.

## Image attachments

A screenshot is the attachment a UI test most wants, and other runners' tools record them (JGiven, Playwright, Selenium). A report holds images **by reference**: the bytes live in files beside the report, and the JSON names them.

Embedding them is rejected. JGiven stores every image as base64 inside its JSON, a third larger than the file, with no size limit, and only its HTML generator moves them out into files. For pytest-given that would bloat the JSON every reader loads (`jq`, `delta`, `citations`, `coverage`) and the page data the HTML decodes at load. A few hundred 200 KB screenshots make tens of megabytes.

### The schema

A new attachment type, `FileAttachment`, sits beside `Attachment` and `AttachmentRef` wherever a step attachment or an attachment cell may:

| Field | Type | Meaning |
|---|---|---|
| `label` | string | As on `Attachment`. |
| `content_type` | `image/png`, `image/jpeg`, `image/gif`, `image/webp` or `image/svg+xml` | The file's format. |
| `path` | string | The file, relative to the document's directory, POSIX-separated. The schema forbids an absolute path and a `..` segment. |
| `sha256` | string | The file's SHA-256, 64 hex digits. |

`AttachmentRef.content_type` takes the image types too. The shape admits other file types later without a new type. No reader needs a file's size, so the schema holds none. *My call.*

**Files are content-addressed**: pytest-given writes them as `<document stem>.attachments/<sha256>.<extension>`, beside the document. `coffeeshop.json` and `coffeeshop.html` in one directory share `coffeeshop.attachments/`. The same screenshot attached in several cases is stored once, and pytest-xdist workers cannot collide. That layout is how pytest-given writes the files, not part of the schema: a reader follows `path` and never builds one.

### Writing

**`attach(label, content)`** takes images:

- `bytes` are an image whose format the signature tells (PNG, JPEG, GIF, WebP). Bytes of no known format raise, naming the `content_type` keyword.
- A `pathlib.Path` is read and stored the same way, and a `.svg` path as `image/svg+xml`. Today a `Path` is stored as a JSON string of the path, so this is a **Breaking.** entry: `attach(label, str(path))` keeps the old behavior.
- `content_type='image/svg+xml'` (or any image type) on a `str` or `bytes` states the format outright.

During a run, the pytest recorder writes each payload once into a staging directory the controller creates and hands to pytest-xdist workers, so a capture carries only references. `emit_sinks` copies the files its documents reference into each document's folder, and discards them with the documents on failure. *Builder's call:* where the staging directory lives.

The capture file of the [.NET](2026-11-10-dotnet-integration-design.md), [JVM](2026-11-22-jvm-integration-design.md) and [TypeScript](2026-11-22-typescript-integration-design.md) integrations carries `FileAttachment`s whose paths are relative to the capture file, and `ingest` copies them as `emit_sinks` does.

### Reading

- **HTML.** An image attachment's badge expands to `<img loading="lazy">` with the relative path, scaled down by CSS to the content width. An SVG goes through `<img>` too, never inlined into the page, so no script in it runs. No thumbnails are generated. `--given-embed-attachments`, and `--embed-attachments` on `pytest-given report`, inline every image as a data URI and write no folder, for a report that has to travel as one file.
- **Markdown.** `![label](path)`, relative to the Markdown file.
- **`pytest-given report`** resolves each path against the input JSON's directory and copies the files into the new document's folder. A missing file is a warning naming it, and the image then shows as its label.
- **The delta** pairs image attachments by label, as it pairs text. Two with equal `sha256` are unchanged, and two with different ones are `modified`, without a line diff. So is a label whose attachment changed between text and an image. An attachment cell of a parameter table compares the same way: two image cells with different `sha256`s give a `CellDelta` with no `lines`. The delta page shows the before and after images side by side, and the delta writer copies both sides' referenced files into its own folder, rewriting the paths. Content addressing lets both sides share it.
- **Citations and coverage** read no attachments.

## Smaller changes

- **`ParameterCase.custom_id`** keeps its name. Its description becomes: "whether the case's ID was written by hand, not generated by the runner from the case's values", with pytest's `ids=`, a named Jest `test.each` and JUnit's `@ParameterizedTest(name=…)` as examples in the docs.
- **Column IDs** are unique within a parameter table, and reading a report refuses a table where they are not. The `derived:` and `attachment:` prefixes are reserved for generated columns, and a `param` column's ID must not start with them. The schema's description of `ParameterColumn.id` says so, in place of "a parametrize name is always a Python identifier".
- **`Metadata.tools`** lists a `language` tool for each language the suite's tests are written in, in the order the recorder first met them, so a suite mixing Java and Kotlin names both. The runner and the recorder appear once each, the builder at most once. Its description says so, and every place that shows the tools shows each language.
- **`ToolRole`** gains `runtime`: the platform the tests ran on, where the language does not name it: Node.js or Bun under TypeScript, .NET under C#, the JDK under Java and Kotlin. At most one. The pytest recorder writes none, as the Python language tool names the interpreter. The delta's version warnings compare it as they compare the runner.
- **`Tool.version`** becomes `string | null`. `null` is for a tool whose version the recorder cannot know, such as JGiven's in a report imported from JGiven's JSON. Where a version shows, the name shows alone. The delta's tool warnings, which compare the runner, the recorder and the builder, still warn when a tool's name differs, and skip only the version comparison where a version is `null` on either side.
- **`TracebackFrame.lineno`** becomes `line`, as in `SourceLocation`.
- **`ScenarioPairing`'s `node-id`** becomes `identity`, the glossary's *scenario identity*: a per-case scenario's `case_identity.node_id` and any other scenario's `id`, which is not always a test ID.
- **`AttachmentChange`'s `changed`** becomes `modified`, as in `StepChange` and `LineChange`. `changed` stays the word for a listed scenario or term (`Change`).
- **`ParameterCase.reason`**, `string | null`: a skipped or xfailed case's skip or xfail reason, as `Scenario.reason` holds a scenario's, and `null` on a case of any other status. The pytest recorder takes it from the case's own `skip` or `xfail` mark, or from the `pytest.skip()` or `pytest.xfail()` call in its body. The HTML shows it beside the case's status in the parameter table, and the Markdown report after the status.
- **A grouped scenario's `reason`** becomes `null`, as its `error` is, since its cases each hold their own. Today it holds the reason its cases of the rolled-up status share. The renderers show a reason that every case shares beside the scenario's status, read from the cases. This is a **Breaking.** entry: a script reads a grouped scenario's reasons from `.parameters.cases[].reason`.
- **`CasePair.status_changed`** is true where the two cases' status or reason differs, as the `status` changed part covers a scenario's reason. The delta adds no `reason_changed` to `CasePair`, and with a grouped scenario's `reason` `null`, a case's changed reason counts under the `parameters` part alone, never under `status` as well. *My call.*
- **Descriptions** in the schema and the docstrings that become schema text say "the runner's test ID" instead of "the pytest node ID", and "the project root" instead of "pytest's rootdir" (`SourceLocation`). `Metadata.project` is described as the project's name, which the pytest recorder takes from the rootdir. `TracebackFrame` is "one frame of the error's traceback" rather than "a parsed pytest short-style traceback", and `is_internal` marks "frames of the runner, the recorder and the language's own libraries, which the UI hides by default" rather than pluggy and `_pytest` frames. `ErrorCause.connector` is "the sentence that joins this exception to the next one of the chain, as the recorder's language words it".
- **`ErrorInfo.message` and `error_tail`** get descriptions that say which text goes where, since a recorder could put the same text in either. `message` is "the error's own message, without its type: the headline a reader sees first, and empty where the error has none". `error_tail`, on `ErrorInfo` and `ErrorCause`, is "what the language or runner prints below the frames: the exception's type and message, then any detail such as an assertion diff". The HTML shows `message` above the frames and `error_tail` below them, and the Markdown report shows the first line of `message`, so a diff in `message` would become the headline. The pytest recorder already fills both this way: `str()` of the exception, and pytest's `E` lines.
- **`Step.fixture_name`** stays. A fixture is general xUnit vocabulary.

## Glossary

In the same commit as the point that changes each:

| Row | Change |
|---|---|
| Node ID | The runner's own ID of a test or case, or one the recorder builds where the runner has none, or where the runner's own ID counts positions or can repeat. A case's node ID names it by its case ID. The pytest example stays. |
| Case ID | A case's ID as its runner shows it, unique within its table, without the pytest-specific wording. The *custom* sentence follows `custom_id`'s new description. |
| Scenario identity | A per-case scenario's `case_identity.node_id`, any other scenario's `id`. |
| Per-case scenario | Carries a case ID and node ID and no parameter table, instead of "has a parametrize tail". |
| Group | Cases group when they share a scenario `id`. |
| Suite (new) | Where a scenario sits in its suite, as segments, outermost first. |
| Slug (new) | What `#scenario=` addresses a scenario by, written by the recorder. |
| Attachment | A labeled piece of text, JSON or an image bound to the step being narrated. An image lives in a file beside the report, which names it. |
| Suggested match | Recorded in the delta JSON as a rename-log entry, which an agent or a person confirms into the rename log as it is. |

## Documentation and skills

The site and the skills say what the JSON holds in several places. Each commit updates the ones its point touches:

- `src/pytest_given/.agents/skills/pytest-given-navigating/references/report-json.md`: the `id` caveat, the per-case title, the placeholder and value shapes, the cell rules, and the `jq` recipes that cut `.id` at `[`. Regenerate the `.claude/skills/` mirror.
- `docs/site/guide/parametrized.md` and `docs/site/guide/step-text.md` where they mention what the JSON records.
- `docs/site/delta-report.md` where it names pairing values, how an image attachment shows as changed, the shape of `suggestions`, and the rename log's `old` and `new`, which hold scenario `id`s rather than "node IDs without the `[…]` tail".
- `src/pytest_given/.agents/skills/pytest-given-delta/SKILL.md`: the rename log's `old` and `new` as scenario `id`s, suggestions copied as entries, rename candidates "in the same suite" rather than module, and "one runner version for both" rather than pytest's. Regenerate the `.claude/skills/` mirror.
- `docs/site/guide/attachments.md` and the authoring skill's `references/api.md` for images through `attach`, and the deployment pages for the `.attachments/` folder a report now brings along. The docs site publishes the example reports' folders with them.
- `docs/site/schemas/report-v1.schema.json` and `delta-v1.schema.json` are rewritten in each commit with `uv run nox -s schemas -- --same-contract`. The flag's name says the contract is unchanged, which is not true here, but it is the only way the session overwrites a version's file, and the earlier unreleased v1 changes used it too.

## Commits

On branch `language-neutral-schema`, one commit per point, in this order. Each runs the default gate, regenerates `examples` and `self_report`, and commits only reports whose content changed:

1. Identity and slugs.
2. Placeholders and values.
3. Parameter cells.
4. The `error` status.
5. Further errors.
6. Suite.
7. The smaller changes.
8. Image attachments, with an example test that attaches one, so the example reports show it.

**The kept release delta.** `docs/deltas/0.6.0.json` is a v1 delta, so a commit that changes a shape it holds leaves it unreadable, and `self_report` would quietly keep its last HTML. That commit converts the JSON with a scratch script that applies the commit's **Breaking.** entries, as [docs/releasing.md](../../releasing.md) converts an older report, and commits the converted JSON with the HTML `self_report` re-renders from it. The script is not committed. Where the old JSON cannot tell a new value, the converted one keeps what the JSON says: a `failed` stays `failed` even if its setup raised. After each such commit, `self_report` re-renders the delta without printing that it is unreadable.

The scenarios this design adds or changes carry the tag `spec/language-neutral-schema`, and this spec cites it once they exist. Rules worth a scenario of their own: a grouped scenario's `id` has no case, a per-case scenario's title gets its case ID from the renderer, a Boolean cell prints `true`/`false` without a phrase, a teardown failure records `error`, a skipped case shows its reason in the parameter table, a suite renders as a tree without splitting, a suggested match reads as a rename-log entry.

## Left to the builder

- How the capture model keeps the raw format spec (see [Placeholders and values](#placeholders-and-values)).
- The `error` colour.
- Where the staging directory for image attachments lives during a run.
- Where in `plugin/` the node-ID helpers, the node-ID part of the slug algorithm and `in_report_order` land, and which package both entry points import holds the step that makes slugs unique.
- Whether the uniqueness checks for slugs and column IDs run as `AfterValidator`s on the document types, as the delta's cross-reference checks do.
