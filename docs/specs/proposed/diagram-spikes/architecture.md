# Architecture

pytest-given's architecture in the [C4 model](https://c4model.com/), for contributors. It covers three of C4's four levels, plus one dynamic view:

1. [System context](#system-context): who uses pytest-given and which systems it talks to.
2. [Containers](#containers): the processes it runs in and the files it reads and writes.
3. [Components](#components): the library packages inside the two entry points.
4. [Dynamic view: a test session](#dynamic-view-a-test-session): how a narrated run becomes a report.

The code level is left out: the [Architecture](../../../../AGENTS.md#architecture) section of AGENTS.md and the package docstrings already describe it, and `tests/unit/test_architecture.py` holds the dependency direction. The deployment level is left out too: pytest-given is a library installed into the user's Python environment, with no servers or infrastructure of its own.

The diagrams are Mermaid flowcharts, since Mermaid's own C4 diagram types give no control over layout. They set no colors, so the renderer's light or dark theme applies: people are rounded, data stores are cylinders, and anything outside pytest-given has a dashed border.

## System context

```mermaid
flowchart TB
    author(["<b>Developer or AI agent</b><br/>[Person]<br/>Writes narrated tests, the glossary,<br/>stories and documents that cite them"])
    reader(["<b>Reader</b><br/>[Person]<br/>Domain expert or reviewer who<br/>follows behavior without the test code"])

    pg["<b>pytest-given</b><br/>[Software system]<br/>Records narrated pytest runs, renders reports,<br/>compares two runs, keeps citations true"]

    pytest["<b>pytest</b><br/>[External system]<br/>Test runner that hosts the plugin"]
    xdist["<b>pytest-xdist</b><br/>[External system, optional]<br/>Runs the tests in worker processes"]
    git["<b>git</b><br/>[External system]<br/>The repository the suite lives in"]
    ci["<b>CI</b><br/>[External system]<br/>Runs the suite and checks citations"]
    links["<b>Code host or editor</b><br/>[External system]<br/>GitHub, VS Code, PyCharm, ..."]

    author -- "writes tests with the authoring API,<br/>runs" --> pytest
    author -- "runs the pytest-given CLI,<br/>reads the Markdown report" --> pg
    pytest -- "loads the plugin through its<br/>pytest11 entry point, calls its hooks" --> pg
    xdist -. "distributes the tests of" .-> pytest
    ci -- "runs pytest and<br/>pytest-given citations check" --> pg
    pg -- "reads the commit SHA, GitHub<br/>remote, tags and commit ranges" --> git
    reader -- "opens the HTML and delta<br/>reports pytest-given wrote" --> pg
    pg -. "source links open" .-> links

    classDef system stroke-width:3px
    classDef external stroke-dasharray:6 4
    class pg system
    class pytest,xdist,git,ci,links external
```

- **pytest** is the host, not a dependency pytest-given calls: the plugin only reacts to the hooks pytest calls, and the tests import the authoring API (`scenario`, `given`, `when`, `then`, `attach`, glossaries and stories) as plain Python.
- **pytest-xdist** is optional and never imported. With it, each worker records its own tests and the main process merges what the workers send.
- **git** is the only process pytest-given starts: the commit SHA goes into the report, the GitHub remote resolves `github` source links, and for a delta report, tags label its two sides and commit ranges place the rename log's `rev` entries between them.
- **Readers** never talk to pytest-given itself: they open the files it wrote. The HTML report is one self-contained file, so it needs no server.

## Containers

```mermaid
flowchart LR
    author(["<b>Developer or AI agent</b><br/>[Person]"])

    subgraph repo["User's repository"]
        tests["<b>Test suite</b><br/>[Python]<br/>@scenario tests, step fixtures,<br/>glossaries and stories"]
        glossaryfile[("<b>Markdown glossary</b><br/>[GLOSSARY.md]")]
        renames[("<b>Rename log</b><br/>[given-renames.toml]")]
        docs[("<b>Cited documents</b><br/>[Markdown]")]
        skillsdir[("<b>Installed skills</b><br/>[.claude/skills/]")]
    end

    subgraph pg["pytest-given"]
        plugin["<b>Plugin</b><br/>[Python, inside the pytest<br/>process and each xdist worker]<br/>Records the run, writes<br/>the sinks, runs the lint"]
        cli["<b>CLI</b><br/>[Python console script]<br/>report, delta, citations,<br/>coverage, skills"]
        bundled[("<b>Bundled skills</b><br/>[Markdown in the wheel]")]
        json[("<b>JSON report</b><br/>[JSON, versioned schema]")]
        md[("<b>Markdown report</b><br/>[File or stdout]")]
        html["<b>HTML report</b><br/>[One HTML file,<br/>Alpine.js in the browser]"]
        delta["<b>Delta report</b><br/>[JSON + HTML]"]
    end

    reader(["<b>Reader</b><br/>[Person]"])

    author -- "writes" --> tests
    tests -- "imports the<br/>authoring API" --> plugin
    glossaryfile -- "loaded by" --> plugin
    plugin -- "writes" --> json
    plugin -- "writes" --> md
    plugin -- "writes" --> html
    json -- "read by" --> cli
    renames -- "read by" --> cli
    cli -- "re-renders" --> html
    cli -- "re-renders" --> md
    cli -- "compares two<br/>JSON reports into" --> delta
    cli <-- "checks and updates<br/>citations in" --> docs
    cli -- "installs" --> bundled
    bundled -. "copied to" .-> skillsdir
    md -- "read by" --> author
    html -- "opened by" --> reader
    delta -- "opened by" --> reader

    classDef external stroke-dasharray:6 4
    class tests,glossaryfile,renames,docs,skillsdir external
```

| Container | Runs in | Responsibility |
|---|---|---|
| Plugin | The pytest process, and each xdist worker | Registers the `--given-*` flags and `given_*` ini options, records scenarios as the tests run, builds the report at session finish, writes the sinks the run asked for, runs the narration lint. A bare `pytest` writes nothing. |
| CLI | Its own process | Never runs a suite: re-renders a saved JSON report, compares two into a delta report, prints story coverage, checks and updates citations, installs the bundled skills. Every subcommand exits 0, 1 or 2 by the same rule. |
| JSON report | A file | The one complete record of a run. Its schema is versioned (`REPORT_SCHEMA_VERSION`) and published under `docs/site/schemas/`. A report of another schema version is refused. Recorders in other languages are meant to write it too ([language-neutral schema spec](../../2026-11-22-language-neutral-schema-design.md)). |
| HTML report | The reader's browser | A single file with its data, Alpine.js, styles and fonts inlined, so it opens from disk or a CI artifact. `app.js` drives filtering, deep links (`#scenario=<slug>`) and the citation copy buttons. |
| Markdown report | A file or stdout | The narration as text, for diffs and agents. Carries no commit SHA, timestamp or duration, so it changes only when behavior does. |
| Delta report | A file, and the browser | The scenarios and glossary terms added, removed and changed between two reports, paired through the rename log. |
| Bundled skills | The wheel | The agent skills, version-matched to the installed package. |

Both entry points write their sinks through the same `report.emit_sinks`, so `pytest-given report` renders exactly what the plugin would have.

## Components

Both containers are built from the same nine library packages under `src/pytest_given/`. Each package exposes a whole job through its root, and imports only in the direction of the arrows.

```mermaid
flowchart TB
    subgraph entry["Entry points"]
        plugin["<b>plugin/</b><br/>pytest hooks, options, session<br/>state in config.stash, xdist merge"]
        cli["<b>cli/</b><br/>argparse root,<br/>one module per subcommand"]
    end

    capture["<b>capture/</b><br/>Authoring API, the Collector,<br/>glossaries and stories, source paths"]
    grouping["<b>grouping/</b><br/>Parametrized cases into one<br/>scenario plus a parameter table"]
    lint["<b>lint/</b><br/>Narration lint over the report<br/>model and the step bodies' AST"]
    citations["<b>citations/</b><br/>Reads and edits cited<br/>Markdown documents"]
    report["<b>report/</b><br/>Renderers and sinks: HTML, Markdown,<br/>JSON, and the delta report in report/delta/"]
    delta["<b>delta/</b><br/>Pairs two reports, rename log,<br/>word diffs, delta schema"]
    model["<b>model/</b><br/>Report schema and serde, errors,<br/>shared text rules, term refs"]

    subgraph leaves["Leaves, imported by every package"]
        markdown["<b>markdown/</b><br/>Read, write and render<br/>the inline Markdown subset"]
        git["<b>git/</b><br/>Every git subprocess call"]
    end

    plugin --> capture
    plugin --> grouping
    plugin --> lint
    plugin --> report
    cli --> report
    cli --> delta
    cli --> citations
    grouping --> capture
    grouping --> model
    capture --> model
    lint --> model
    citations --> report
    citations --> model
    report --> delta
    report --> model
    delta --> model
```

The edges from the entry points to `model/`, `markdown/` and `git/` are left out: both may import every package.

| Component | Used by | Its whole job, as the root exposes it |
|---|---|---|
| `capture/` | Plugin, test code | The authoring API re-exported from `pytest_given`, and the `Collector` the steps record into. Imports no pytest, so all of it is unit-testable. |
| `grouping/` | Plugin | `group_parametrized`: collapses a parametrized test's cases into one narrated tree and a parameter table, and refuses authoring forms that would make the tree lie. |
| `lint/` | Plugin | `run_lint`: the narration lint, run after the sinks are written so a lint failure never deletes a correct report. |
| `report/` | Both | `emit_sinks`: render, then write every sink or none. Also the `CitationIndex`, which says what each citation should read. |
| `delta/` | CLI, and `report/delta/` renders it | `compare_reports`: pairs scenarios and glossary terms across two reports. Runs no pytest. Loaded lazily, so a test session loads no delta code. |
| `citations/` | CLI | `check_citations`: reads every document before writing any. |
| `model/` | All | The report schema (`ReportData`) and its Pydantic serde, errors, and the text rules packages that cannot import each other must agree on. |
| `markdown/` | All | One set of Markdown rules for titles, steps, definitions and documents. |
| `git/` | All | The only place the package shells out. |

The CLI never imports `capture/`, `grouping/` or `lint/`: everything it needs is in the JSON report.

## Dynamic view: a test session

How one `pytest --given-html` run becomes a report. A pytest-xdist run differs only at session finish, shown in the `alt` block.

```mermaid
sequenceDiagram
    autonumber
    participant pytest
    participant plugin as plugin/
    participant capture as capture/
    participant tests as Test code
    participant grouping as grouping/
    participant report as report/
    participant lint as lint/

    pytest->>plugin: pytest_load_initial_conftests
    plugin->>capture: begin_capture_session(rootdir)
    pytest->>tests: import conftest.py and test modules
    tests->>capture: declare glossaries and stories
    pytest->>plugin: collection hooks
    plugin->>plugin: record collection order, scenario markers, parameters
    loop every test
        pytest->>plugin: pytest_fixture_setup
        plugin->>capture: record @given fixtures as steps
        pytest->>tests: run the test
        activate tests
        tests->>capture: with given/when/then, attach
        deactivate tests
        pytest->>plugin: pytest_runtest_makereport
        plugin->>capture: record status and traceback
    end
    pytest->>plugin: pytest_sessionfinish
    activate plugin
    alt pytest-xdist
        plugin->>plugin: merge the captures the workers sent
    end
    plugin->>grouping: group_parametrized
    plugin->>capture: session_glossary
    plugin->>plugin: build ReportData with the commit SHA from git/
    plugin->>report: emit_sinks
    report->>report: render every sink, then write all or none
    opt with --given-lint
        plugin->>lint: run_lint
    end
    deactivate plugin
    pytest->>plugin: pytest_terminal_summary
    plugin->>pytest: sink errors, lint findings, Markdown for stdout
```

- Grouping and glossary resolution run on every session, even one that writes no sink: each refuses its own authoring forms, so a bare `pytest` fails on them too.
- A failure while building or writing the report fails the run and leaves no half-written report. A run that selected no test writes no report, so it never replaces the previous one with an empty one.
- Session state lives in `config.stash`, not in module globals, so a nested run (`pytester`, `pytest.main`) gets its own state and leaves the outer session's alone.
