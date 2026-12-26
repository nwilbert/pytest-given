# Standalone CLI

## Report

`pytest-given report` renders the HTML or Markdown report from a saved JSON file at any time:

```bash
pytest-given report path/to/report.json -o path/to/report.html \
    --source-link=vscode
```

The CLI takes its settings from flags only, never from your pytest config, and imports none of your code. So it also runs without installing. Pin a version that reads the JSON file's [schema version](json-schemas.md#versions), such as the one that wrote it:

```bash
uvx --exclude-newer 7days --exclude-newer-package pytest-given=false \
    pytest-given@<version> report path/to/report.json
```

`--exclude-newer 7days` leaves out releases of pytest-given's dependencies from the last week, since a malicious one is often found and pulled within days. `--exclude-newer-package pytest-given=false` exempts pytest-given itself, whose version you name. The command needs uv 0.9.25 or newer. With an older uv, leave both options out.

| Option | Default | Description |
|--------|---------|-------------|
| `JSON_FILE` | `given-report/report.json` | The JSON report to render. The default is where a bare `--given-json` writes it. |
| `-o PATH` | `given-report/report.html`, stdout for Markdown | The output file. A `.md` or `.markdown` name implies `--format md`. |
| `--format html\|md` | `html` | The output format. Markdown printed to stdout has no `<!-- pytest-given:md:start -->` markers. The plugin adds them only to separate the report from pytest's own output. |
| `--source-link=PRESET` | `none` | The same presets and URL templates as `--given-source-link` (see [Source links](configuration/source-links.md)). With `none`, file:line is shown as plain text. With `--format md`, the option is checked but has no effect. |
| `--theme=light\|dark\|auto` | `auto` | The theme the report opens in, like `--given-theme`. |
| `--report-url=URL` | the URL in the JSON file | The URL the citations copied from the report link to, like `--given-report-url`. Render a report this way for each place it is served from. |
| `--embed-attachments` | off | Put attached [images](guide/attachments.md#images) into the HTML instead of a folder beside it, like `--given-embed-attachments`. |
| `--no-lines` | off | Leave the line out of each Markdown scenario anchor, like `--no-given-md-lines`. Render both sides of a diff this way. |
| `--glossary-only` | off | Render an HTML report with only the Glossary tab, for readers who need the vocabulary and not the tests. Scenarios, stories, each term's *Other forms* list and the citation copy menus are left out. The JSON file is not changed. |

The command copies the report's images from beside the JSON file into a folder beside the document it writes. If the JSON file is a symlink, it also looks beside the real file. A missing image is a `Warning: …` line on stderr, and the report shows its label instead.

`pytest-given report` exits 2 when:

- it cannot read the JSON file, or cannot render or write the report.
- an image doesn't match the hash the report records for it, so the report would show the wrong one.
- the output's file name holds a backslash or starts like a Windows drive (`a:b.html`), which no image path can hold.
- an option value is invalid, such as an unknown `--theme` or `--source-link` preset, or a `--report-url` that is not an absolute http(s) URL.
- `--glossary-only` comes with Markdown output or a `--report-url`, or the report has no glossary terms.
- the report is malformed. The message names the path and reason of each problem.
- the report is of another schema version. One line says to regenerate it. That includes every report written by pytest-given 0.6.0 or earlier.

## Citations

`pytest-given citations check` verifies every link into the report in a set of Markdown files against a JSON report, and `citations update` rewrites the [citations](guide/citations.md) among them to match it:

```bash
pytest-given citations check docs/specs/ README.md
pytest-given citations update docs/specs/ README.md
```

Neither command runs tests. Both read the JSON report of an earlier run, which must hold every scenario a document may cite (`pytest -m pytest_given --given-json`).

| Option | Default | Description |
|--------|---------|-------------|
| `DOCUMENT …` | | The Markdown files to read. A directory is searched recursively for `*.md`. |
| `--report PATH` | `given-report/report.json` | The JSON report. The default is where a bare `--given-json` writes it. |
| `--report-url URL` | the URL in the JSON report | The URL the HTML report is served from, like `--given-report-url`. |
| `--report-path PATH` | none | Where the HTML report sits in the repository once your docs build has placed it, so relative links to it are read too. |
| `--list` | off | `check` only. Print every report link on a line of its own, `path:line: glyph kind key` (`link` in place of the glyph for a plain report link), with its citation findings indented under it. The summary and exit code stay as they are. |
| `--covering NODE_ID` | none | `check` only. Narrow that list to the links that [may cite the scenario](guide/citations.md#finding-the-citations-of-a-scenario), and imply `--list`. Repeat it for several scenarios. A test function's node ID covers each of its scenarios, one per case under `group_parametrized=False`. |

`check` writes nothing and exits 1 on any citation finding. `update` exits 1 when a citation finding remains that it cannot fix, such as a target no longer in the report. Both exit 2, writing nothing, when:

- the report or a document cannot be read. A malformed report and a report of another schema version count as unreadable.
- neither a report URL nor a report path is known.
- no document links the report, as a mistyped URL or path would otherwise pass every document.
- `--covering` names a node ID of no scenario in the report.

## Delta

`pytest-given delta` builds a [delta report](delta-report.md) from two JSON reports, or re-renders the HTML of a delta JSON:

```bash
pytest-given delta before.json after.json
pytest-given delta given-report/delta.json
```

Run it from your current checkout, so it reads the current rename log.

| Option | Default | Description |
|--------|---------|-------------|
| `BEFORE AFTER` | | The two JSON reports to compare. Given one delta JSON instead, the command re-renders its HTML. |
| `--json PATH` | `given-report/delta.json` | The delta JSON to write. Two inputs only. |
| `--html PATH` | `given-report/delta.html` | The delta HTML to write. |
| `--renames PATH` | `given-renames.toml`, when it exists | The [rename log](delta-report.md#the-rename-log). Two inputs only. |
| `--before-label LABEL` | the git tag on the before commit | The before side's version label. Two inputs only. |
| `--after-label LABEL` | the git tag on the after commit | The after side's version label. Two inputs only. |
| `--title TITLE` | the after report's title | The delta's title, kept in its JSON. Two inputs only. |
| `--embed-attachments` | off | As for `report`. |
| `--source-link=PRESET` | `none` | As for `report`. |
| `--theme=light\|dark\|auto` | `auto` | As for `report`. |

With only one of `--json` and `--html`, only that file is written. An option marked *two inputs only* is refused with one input.

It prints a summary of the counts and exits 0 whether or not anything changed. It exits 2 when it cannot build the delta:

- a report is not of the schema version of the pytest-given that compares it. That includes a report from a pytest-given that predates the schema version, so regenerate it.
- a delta JSON is of another delta schema version.
- a report is given where a delta JSON is expected, or the reverse.
- a report or delta JSON is malformed. The message names the path and reason of each problem.
- the rename log is malformed.
- an image doesn't match the hash its report records for it. A missing image only warns, and the two sides still compare.

## Coverage

`pytest-given coverage` prints the [story coverage](guide/domain-storytelling.md#coverage-in-the-report) of a JSON report, as the Stories tab shows it:

```bash
pytest-given coverage
```

| Option | Default | Description |
|--------|---------|-------------|
| `JSON_FILE` | `given-report/report.json` | The JSON report. The default is where a bare `--given-json` writes it. |

It prints a JSON array to stdout, one record per sentence in story then sentence order: `story_id`, `sentence_id`, `tracked` (false for a sentence with fewer than two glossary terms, which only a [pin](guide/domain-storytelling.md#pins) can cover) and `scenario_ids`.

It exits 1 when a tracked sentence has no scenario, and says on stderr how many. It exits 2 when it cannot read the report, under the same rules as `report`.

## Skills

`pytest-given skills install` copies the bundled [agent skills](ai-agents.md#agent-skills) into your repository. Reinstalling after an upgrade overwrites them.

```bash
pytest-given skills install
```

| Option | Default | Description |
|--------|---------|-------------|
| `--dest PATH` | `.claude/skills` | The skills directory to install into. |
| `--check` | off | Compare the installed skills with the bundled ones instead of writing, and exit 1 when they differ, for a CI guard. |

It exits 2 when it cannot read or write the skills directory.

## Exit status

Every subcommand uses the same codes, so a script can branch on the code alone:

- `0` means there is nothing to act on. The command succeeded, and every citation or skill is current.
- `1` means something to act on. A citation finding remains, a tracked sentence has no scenario, or `skills install --check` finds drift. Fix it and run again.
- `2` means the command could not do its job. A file could not be read or written, or a flag value was refused. The message goes to stderr.

`report`, `delta` and a plain `skills install` never exit 1, since none reports findings.

When `report` or `delta` exits 2, it leaves no output behind that could pass for current.
