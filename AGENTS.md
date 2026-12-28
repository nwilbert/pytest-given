# Agents

## Project overview

See [README.md](README.md) for the pitch and quick start, and the [documentation site](https://nwilbert.github.io/pytest-given/latest/) (sources under `docs/site/`) for the public API and CLI flags. The rest of this document is contributor-facing.

## Setup

```bash
uv sync --group dev
```

**All Python invocations go through `uv run`** — `uv run pytest …`, `uv run python -m …`, `uv run nox …`. A bare `python` or `pytest` may be missing, or may run another interpreter without the project's dependencies. This applies to one-off commands (running a single test file, REPL exploration) too, not just nox sessions.

**Never prepend `cd <path> &&` to commands.** The working directory is already set to the project root; the `cd` is redundant and triggers a permission prompt.

## Quality gates

`uv run nox` runs the default gate — `format`, `lint`, `mypy`, `coverage` (the test suite, held to 100% coverage), `citations` (the documents' citations held to the committed reports), `audit` (a `pip-audit` of the locked dependencies). **Run it (or at minimum `uv run nox -s format lint mypy coverage`) before every commit.** The sessions below are on-demand; list them all with `uv run nox -l`.

- `uv run nox -s examples` regenerates the example reports under `examples/`. Run after changes to the renderer, templates, plugin output schema, or any example test file, and commit the updated outputs.
- `uv run nox -s self_report` regenerates `examples/self-report/` — pytest-given applied to its own backend tests (see [Writing self-report scenarios](#writing-self-report-scenarios)). Run after decorating more tests or changing decorated ones, and after renderer or template changes (its HTML is one of the site's example reports), and commit the updated outputs. It also re-renders the HTML of each kept release delta in `docs/deltas/` from its JSON. `docs_build` publishes those HTML files.
- **Only commit a regenerated report when its *content* actually changed.**
  - Every regeneration rewrites `commit_sha` (to current HEAD, including the SHA-pinned source-link URLs), `timestamp`, and `duration_ms` in the JSON and HTML, so a report your change didn't really touch still shows a diff — `git checkout` those files rather than committing the noise.
  - **Read the `.md` diff first**: the Markdown carries none of those fields, so it is the behavioral delta of your change in prose. An unchanged `.md` doesn't by itself prove the JSON/HTML are noise-only (glossary and story data never surface in the Markdown, nor do anchor lines: `given_md_lines = false`). A test that only moved is noise; its SHA-pinned source link still points right.
  - Regenerate only the reports a change can affect — `examples` narrates `examples/**`, `self_report` narrates `tests/**`, and a renderer or template change affects all of them.
- `uv run nox -s reports_current` is CI's check that a change regenerated what it should: it runs both regeneration sessions and fails if any tracked `.md` changed — a report's Markdown or a document whose citations moved. Locally it leaves the regenerated files behind, to commit or `git checkout`.
- `examples` also builds the example delta under `examples/delta/` from its before and after sources and `given-renames.toml`.
- Both regeneration sessions also run `pytest-given citations update` — `self_report` over `docs/specs/`, both over `docs/site/` — so commit the documents they change with the report.
- Both regeneration sessions run the narration lint (`--given-lint`; see [Narration lint](docs/site/configuration/narration-lint.md) and the [design spec](docs/specs/2026-07-05-narration-lint-design.md)). `self_report` fails on any lint error — a real gate, keep the backend suite lint-clean. `examples` tolerates exit 1 for its intentional failures, which masks the lint exit code, so read the printed "narration lint" summary there. A step the lint mis-flags goes on the `given_lint_ignore` list (stale entries fail the run); the rule catalog, ignore mechanics, and when an ignored `missing-phase` is justified are in the authoring skill's [lint.md](src/pytest_given/.agents/skills/pytest-given-authoring/references/lint.md).
- `uv run nox -s schemas` writes the current versions' JSON Schemas to `docs/site/schemas/`. Run it with any change to the report or delta JSON's shape (see [Conventions](#conventions)). It refuses to change an existing version's file. Bump the version, or pass `-- --same-contract` when the new schema keeps the contract the [JSON schemas page](docs/site/json-schemas.md#versions) promises, as after an addition or a Pydantic upgrade that only rewords it. The committed-schema test compares the files only under the locked Pydantic, since another version may generate the same contract in other words.
- `uv run nox -s benchmark` generates the large-scenarios suite and renders its JSON + HTML into `benchmarks/`. Run it when a change could move report-generation cost.
- `uv run nox -s compat` runs the suite against the oldest supported pytest, markdown-it-py and Pydantic and the newest, on every supported Python — raising a floor in `pyproject.toml` moves its pin there too. The default gate tests only the locked versions on one Python, so this is the only check of the rest. Before a release, the [Compat workflow](.github/workflows/compat.yml) runs it on GitHub's Linux and Windows runners.
- `uv run nox -s build check_build` builds the wheel + sdist and verifies them as a consumer would. The in-repo suite imports from `src/`, so these sessions are the only thing that catches a packaging regression. CI and the release workflow both run them. `build` checks the wheel's contents and installs nothing. `check_build` installs the wheel in `dist/` with its dependencies fresh from PyPI and runs a scenario through it, so the release workflow keeps it out of the job that uploads `dist/`.
- `uv run nox -s docs_build` builds the documentation site under `site/` with `zensical build --strict`; run it after changing anything under `docs/site/` (a broken cross-page link fails it). Before changing anything under `docs/site/`, the README's diagram or its screenshots, read [docs/site-development.md](docs/site-development.md): staging, the derived diagram, the screenshot recipe, self-hosted fonts.

## Releasing

Releases go to PyPI via a manually dispatched [Release workflow](.github/workflows/release.yml), authenticated with Trusted Publishing (no tokens anywhere) and always rehearsed on TestPyPI first. The step-by-step checklist, including the version bump and CHANGELOG section it needs, lives in [docs/releasing.md](docs/releasing.md).

## Architecture

`src/pytest_given/` is nine library subpackages plus two entry points, with a
strict dependency direction (held by `tests/unit/test_architecture.py`):

```
markdown/                  a leaf — reading Markdown (blocks, tables, inline
                           spans), writing spans back, rendering them as HTML
git/                       a leaf — every `git` subprocess call
model/                     the report's schema and serde, errors, shared text
                           rules, term cross-references (`term_refs`)
capture/  lint/            each on model/ only, never on each other
delta/                     on model/ only: the delta's schema and serde, pairing
                           two reports, the rename log, word diffs; no pytest
report/                    on model/ + delta/
grouping/                  on model/ + capture/
citations/                 on model/ + report/
plugin/   cli/             the entry points; may import all nine, and hold
                           nothing the nine could
```

Every package may import `markdown/` and `git/`, which import none of the others.

What no filename tells you:

- `grouping/` — the parametrize pass: a scenario's cases collapsed into one
  narrated tree plus a parameter table, refusing the authoring forms that would
  make that tree lie. Runs at session finish *before* the sinks are written, so
  a bare `pytest` failing on one is the point, not a side effect.
- `capture/` imports pytest nowhere, so all of it is unit-testable without a
  session; a stray step warns with `model.PytestGivenWarning`, not pytest's.
- `citations/` reads and edits the user's Markdown documents. What a citation
  should say comes from `report`: its glyph, link text and summary from
  `CitationIndex`, since the HTML's copy buttons write the same lines, and a
  `<details>` citation's body from `citation_body_md`.
- `delta/` pairs two reports into a `delta.DeltaData`, and `report/delta/`
  renders it with the report's own renderer helpers and templates. Within
  `report/`, only `report/delta/` imports `delta/` at run time, and `report`
  loads it lazily, so a session that renders no delta loads no delta code.
- Each package exposes the *whole* job, not its parts: `report.emit_sinks`
  (render → write → discard-on-failure, so a failure leaves no half-written
  report), `lint.run_lint`, `citations.check_citations` (every document
  read before any is written) and `delta.compare_reports`. Both entry points reach the sinks through
  `emit_sinks`, which is what keeps `pytest-given report` behaving like the
  plugin; the lint is the plugin's alone, since the CLI re-renders a report
  rather than running a suite.

`tests/` splits `unit/` (no pytest session needed) from `integration/`, which drives the plugin end to end through `pytester` inner runs (enabled by the root `conftest.py`). Narration written inside an inner run belongs to *that* run's collector — only the outer, decorated test reaches the self-report.

The public API, including the step-text authoring forms (t-string vs lambda vs plain string, and `case` in titles), is re-exported from `__init__.py` and documented in the skill's [references/api.md](src/pytest_given/.agents/skills/pytest-given-authoring/references/api.md).

## Handling report output

Outputs are opt-in; a bare `uv run pytest` writes nothing. The workflow for reading a run's narration (`--given-report -`), querying the JSON report with `jq` by tag/term/status, and re-rendering a saved run lives in the [navigating skill](src/pytest_given/.agents/skills/pytest-given-navigating/SKILL.md).

## Report testing

Any change to `report/templates/` (Jinja, CSS, `app.js`) or the `narration` filter in `html_narration.py` **must** be Playwright-verified before commit. The project has no JS-side UI tests, and Python tests on rendered HTML cannot stand in: a substring match passes on a broken Alpine expression or a malformed `:class` binding. So:

- **No Python tests that pin frontend markup** (class names, wrapper structure, inline-handler shape, SVG strings) — they check implementation, not behavior, and rot on every renderer refactor. Python tests stay on the renderer's data-shaped contract (which `data-param` value, which scenario IDs, which counts).
- **No TDD for frontend changes**: apply the change, regenerate `examples/`, drive it in Playwright, capture the result.
- Open e.g. `examples/coffeeshop/coffeeshop.html` (regenerate via `uv run nox -s examples`) with the Playwright MCP server, check `browser_console_messages` for errors after init, then drive the changed surface (hover, click, URL hash). Use `browser_snapshot` (not screenshots) to read page content and interact with elements.
- Desktop only — assume a minimum viewport width of ~900px.
- Never save Playwright screenshots into the project directory — use the session scratchpad or omit the `filename` parameter.

**Setup and known traps** (`.mcp.json`, the `file://` page cache, browser installs) live in [docs/playwright-setup.md](docs/playwright-setup.md). `.mcp.json` is read at **session start**, so check that the `browser_*` tools exist before planning a task that ends in Playwright verification.

## Writing self-report scenarios

The narration rules live in the **`pytest-given-authoring` skill**, whose canonical source is [src/pytest_given/.agents/skills/](src/pytest_given/.agents/skills/pytest-given-authoring/SKILL.md) — every link in this document points there. The copy under `.claude/skills/` is a mirror: after editing the canonical copy, regenerate it with `uv run pytest-given skills install` and commit both (a sync test fails otherwise).

**The skill is documentation with the same sync duty as the site** — downstream agents read it instead of the site, version-matched from the wheel. A change to the public API surface or its rules updates the site page under `docs/site/` *and* [references/api.md](src/pytest_given/.agents/skills/pytest-given-authoring/references/api.md); a change to narration/lint semantics updates [references/scenarios.md](src/pytest_given/.agents/skills/pytest-given-authoring/references/scenarios.md) and friends. No check catches prose drift between the site and the skill, so ask "does the skill need this too?" on every user-facing change. The reviewing skill restates the authoring skill's rules as rubrics, so they share the same duty — change one, change both.

Before merging changes to narrated tests, run the `pytest-given-reviewing` skill.

What is specific to this repo's self-report:

- The glossary handle is `pg` — `GLOSSARY.md` loaded as a `TableGlossary` in `tests/ubiquitous_language.py`. Term-rename mechanics live under [Conventions](#conventions); regeneration and lint gating under [Quality gates](#quality-gates).
- Renaming a decorated test, or one of its case IDs, adds a `[[scenario]]` entry to [given-renames.toml](given-renames.toml), without `rev` (the [release checklist](docs/releasing.md) fills it in), so the next release delta pairs it.
- **New or changed user-facing behavior needs a scenario, not just a test** — otherwise the behavior is invisible in the report. Decorate the test that best *states* the rule, one per rule, not per branch; the edge cases around it stay plain. Two gaps to check for: a rule the [CHANGELOG](CHANGELOG.md) announces that no scenario names, and a [GLOSSARY.md](GLOSSARY.md) row *asserting* behavior (`Templatize`, `Parameter table`) that no scenario demonstrates.

## Conventions

- Use the canonical vocabulary from [GLOSSARY.md](GLOSSARY.md) in prose as well as code — docs, skill references, and specs say the official term (`term ref`, not a paraphrase like "narrated term"). Naming and rename mechanics live in the skill's [references/glossaries.md](src/pytest_given/.agents/skills/pytest-given-authoring/references/glossaries.md); here, a rename lands in one commit (glossary row, `pg\[` references, implementation naming, a `[[term]]` entry in [given-renames.toml](given-renames.toml)) plus a regenerated `uv run nox -s self_report`. Adding a term is safe, but still regenerate.
- **Docstrings only for what the code cannot say** — a non-obvious invariant, a constraint that makes the shape necessary, a trap for the next reader. Most functions need none.
  - Length follows the number of such facts, not a line limit: one to three lines is typical, and a longer one is right when every sentence states another fact a change could break (`check_rebound_params`, `pytest_runtest_makereport`). Test each sentence: if deleting it could mislead nobody changing the code, delete it.
  - Leave out: signature restatement; a walk through the body; who calls it (`X is the only caller of Y` rots fastest, and the reader can grep); why it lives in this module, unless moving it would break something; former behavior and rejected alternatives, unless someone would plausibly reintroduce them; a second sentence spelling out the consequence the first one implies.
  - State a fact once, at the code that depends on it, and point there by name from elsewhere. A reason for one line of the body is a comment on that line.
  - A module docstring says what the module is for, plus any invariant that spans its functions — not a table of contents. A test's says what the name can't: why the case matters, or what its setup tells apart.
  - Public API docstrings may also show usage, and an example suite's module docstring may describe the example at length: both address users.
  - Prefer a precise name to a sentence explaining a vague one. When you change a module, delete the sentences that have stopped being true rather than repairing them.
- Internal code annotates a glossary as the base `model.Glossary`, never `pytest_given.Glossary` (the `capture` subclass users register terms on): a report rebuilt from JSON and a Markdown glossary both carry no such subclass.
- Avoid `Any` — use precise types, generics, `TYPE_CHECKING` imports, or `ContextVar[T]` over untyped `threading.local`.
- Use `NewType` for domain-specific IDs (e.g., `NodeId`) and PEP 695 `type` statements for aliases. Avoid raw complex types like `dict[str, tuple[list[str], list[Any]]]` — introduce named types instead.
- Every package `src/` imports is a declared dependency in `pyproject.toml`, even one another dependency already brings in.
- Only module-level imports — no inline/function-level imports. A third-party package only some sessions or commands use goes in the importing module's `__lazy_modules__` (Python 3.15 defers it to first use; `tests/integration/test_lazy_imports.py` holds the entry points to it).
- **pytest config lives in `[tool.pytest]`** — native TOML mode since pytest 9.0, where lists are real arrays rather than newline-separated strings. `[tool.pytest.ini_options]` is the legacy INI-compat table; **never add it alongside** — pytest raises `UsageError` if both are present. New `addini` options take native types (a `type='linelist'` ini takes a TOML array).
- Every `pytest-given` subcommand exits 0 when it is done with nothing to report, 1 when it found something to act on, and 2 when it could not do its job.
- Cross-platform: plugin and tests must pass on native Windows, macOS, Linux, and WSL (Linux interpreter over a `/mnt/<drive>` Windows checkout). Never hardcode a path separator or assume POSIX semantics — go through `pathlib`, `as_posix()` for stored/serialized paths, resolve before comparing. Path-form folding is confined to `capture/source.py` (mechanics in its docstrings; the why, and how to run one checkout from both Windows and WSL without the venvs colliding, in [docs/wsl-development.md](docs/wsl-development.md)). Only tests asserting WSL `/mnt`-absolute behavior may `skipif(sys.platform == 'win32', …)` — native-Windows pathlib reads `/mnt/<drive>` as drive-relative, not absolute — everything else passes on all four targets.
- Relative imports inside the package throughout — `from .schema import Scenario` for siblings, `from ..model import Scenario` across subpackages (always through the subpackage root, never into its submodules). Tests use absolute imports and may reach into any internal path. The dependency direction those imports must respect is under [Architecture](#architecture).
- **Don't chase extreme corner cases when handling them costs disproportionate complexity.** This holds for code and for review findings alike: a finding can be real and still not worth fixing.
  - Always handle what, in ordinary use, breaks a correct test, loses the report or makes it wrong, and what worked in the last release.
  - For anything rarer, weigh the branches, state and tests it adds against how often someone would hit it and what it would cost them. An error from Python or pytest, or a documented workaround, is often enough.
  - A guard against an authoring mistake has to be cheap, catch a mistake people really make, and never fail a correct test.
  - Before dropping a guard, compare with the last release: a slower run or a missing step there is a regression, not a corner case.
  - Left alone on purpose: two fixtures made from one function can both show the last `@given` label (write a function for each), and a bare `given('…')` in a shared step fixture is missed when a test without `@scenario` sets the fixture up first.
- Prefer `assert` over `# pragma: no cover` for invariant guards. Asserts document the invariant and fail loudly if violated; pragmas hide the line and silently bail. Reserve `# pragma: no cover` for code that genuinely cannot be exercised by a test (e.g. `if __name__ == '__main__':` script entry).
- An additive change to the report JSON's shape (a new optional field, type or enum value), one that leaves every document already written in the version valid, keeps `REPORT_SCHEMA_VERSION` (`model/schema.py`): rewrite the current schema file with `uv run nox -s schemas -- --same-contract`. This holds while pytest-given is the JSON's only reader. Any other change bumps the version: commit the new `docs/site/schemas/report-v<N>.schema.json` that `uv run nox -s schemas` writes, and keep the old file. Either way the schema file lands in the same commit, or `tests/unit/model/test_committed_schemas.py` fails. `DELTA_SCHEMA_VERSION` likewise for the delta JSON.
- JSON reports written by older pytest-given versions are not supported: reading one of another schema version is a one-line error. Don't add readers or migrations for them. This holds while pytest-given is the report JSON's only writer: the report JSON is also the interface for recorders in other languages, and the [language-neutral schema spec](docs/specs/2026-11-22-language-neutral-schema-design.md#other-languages) says how versioning changes once the first one ships.
- Step-down rule: callers before callees, public before private. Read each file top-down from high-level API to implementation details.
- TDD: write tests first (except frontend changes — see [Report testing](#report-testing)).
- Commit messages: single line, no co-author trailers, no leading file/area labels like `TODO:` or `README:` — just describe the change ("note example cleanup as todo", not "TODO: note example cleanup"). Conventional-commit-style scope prefixes like `docs:` / `examples:` / `renderer:` are fine when they add information.
- Keep commits coherent: each commit should represent one logical change. Don't split "do X", "tests for X", and "review-fixup for X" into separate commits — squash them before pushing. Don't bundle unrelated changes either.
- **A user-facing change adds its `CHANGELOG.md` entry in the same commit**, under `## [Unreleased]`, in the fitting Keep a Changelog category (each category appears at most once per version — extend the existing heading rather than adding a second one). User-facing = public API, CLI flags, report output, lint rules, bundled skills; internal work (refactors, tests, CI, contributor docs) gets no entry.
- **One sentence per entry**, written for someone upgrading: name the symbol, flag, or surface and say what changed — no rationale, measurements, or before/after detail. Only a breaking change earns more: the migration it needs. Visual and interaction polish gets one collective bullet per release ("the sidebar and its chips are visually tidied"), never a bullet per restyled element; accessibility fixes stay on their own line. When in doubt, the shorter entry is the right one.
- Plan files under `docs/superpowers/plans/` are gitignored scratch; spec files under `docs/specs/` are committed.
- New specs land under `docs/specs/proposed/`. When a spec's implementation lands — its citations all read ✅ — `git mv` it up one level into `docs/specs/` in the same commit, and fix its relative links in the same edit — a `../`-prefixed link to a sibling spec resolves into `docs/` once the file moves. `ls docs/specs/proposed` is the canonical list of outstanding design work.
