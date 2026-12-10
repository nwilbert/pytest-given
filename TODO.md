# TODO

## Now

- [ ] Fail the run on pytest-given's own errors when pytest swallows them, as Given.js does. Under `@pytest.mark.xfail`, an `attach()` with no open step raises `PytestGivenError`, which is reported as an expected failure, and the run stays green. A `pytest-rerunfailures` rerun that passes hides it the same way, and in a trial the rerun scenario was missing from the report too.
- [ ] Drop the per-case columns spec's outdated note that only the first consumer records a module- or session-scoped fixture that attaches (`docs/specs/2026-08-14-parametrized-case-columns-design.md`, under the edge cases and the last of its out-of-scope items): since grafting, every case has the step and its attachment. Check that a test pins it.

## Next

## Later

- [ ] continue work on the story-diagrams branch
- [ ] Story diagrams: an Excalidraw export (`.excalidraw` per story, like the egon-export branch's `.egn`), with node ids stamped in `customData` so a hand-edited file can be read back as layout pins — kept as-is while the story graph is unchanged, otherwise pinning the known nodes and placing only new ones. Excalidraw as the in-report viewer was ruled out: React bundle, CDN fonts, replay and hover rebuilt.
- [ ] Citations in diagrams. Mermaid first: a reader for `mermaid` fences pairing `click id href "…"` with the node's quoted label, so `update` stays span-based. Use case: architecture diagrams whose components cite `#tag=component/…`. Check whether GitHub and Zensical let `click` links through. Excalidraw would need a JSON reader/writer, `check.py` generalized beyond `MarkdownLink`, and a spike on whether Excalidraw refits a rewritten label's stored size on load. Narrated citations don't map to either.
- [ ] Typed glossary handles, as Given.js generates for TypeScript: a type checker cannot see into `g['Guest']`, so a misspelled term fails only at run time, and an editor neither completes term names nor shows a definition on hover. Two shapes: a generated `.pyi` stub giving the Markdown glossary's `__getitem__` a `Literal['Guest', 'Room', …]` parameter, which keeps `g['Guest']` as written and lets pyright and mypy check and complete it, but shows no definition; or a generated module of attributes (`Guest = g['Guest']` with the definition as a docstring), which has hover docs but needs a name transform for `Markdown glossary` and a collision rule (GIVEN020 on .NET and JVM). Either goes stale when the glossary changes, so the plugin would regenerate it at session start and a `pytest-given glossary --check` would catch a stale committed copy in CI, as `npx given glossary --check` does. A code glossary needs neither, since its handles are already variables.
- [ ] enable free text stories / sentences with glossary term references
- [ ] Special handling for work objects appearing multiple times in Domain Storytelling?
- [ ] Enable a module & package level default story (for auto matching / unpinned scenarios)
- [ ] Add sort option in Glossary, to sort by number of scenarios, instances, or stories
- [ ] migrate JS to TS and add unittests
- [ ] Implement flat-step-display — opt-in body hiding on `given`/`when`/`then` (see `docs/specs/proposed/2026-06-06-flat-step-display-design.md`)
- [ ] Support `attach` with images
- [ ] Support `attach` with flat dicts as a new attachment type, rendered as a key/value table instead of JSON. Decide whether every flat dict becomes a table, which changes how existing JSON attachments render, or only one the caller marks. The self-report would barely use it, since its two JSON attachments are nested, so the examples are the likelier users.
- [ ] Configurable default JSON report path: a `[tool.pytest]` setting for the path a bare `--given-json` writes and the CLI (`citations`, `report`) reads when given none, hard-coded today as `given-report/report-data.json`. The CLI reads no pytest config yet, and pytest's config discovery spans `pytest.ini`, `pyproject.toml`, `tox.ini` and `setup.cfg`. Maybe the same for `--given-html` and `--report-path`.
- [ ] Maybe: a grouped scenario's citation summarizes its cases, as in `(3 ✅ · 1 ❌)`, while tag and story summaries keep counting scenarios like the report does. Held back because adding a case would make every citation of the scenario stale, the two summaries would count different things, and a narrated citation's parameter table already shows per-case status.
