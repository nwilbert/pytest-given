# TODO

## Now

## Next

- [ ] continue with the Mermaid diagram integrations (sequence diagram as story, citations)
    - see the examples in the diagram-spikes folder
    - enable glossary citations from diagrams via **bold** (seems not supported in Github yet, https://github.com/orgs/community/discussions/61266)
- [ ] decide what to do with the story-diagrams branch
    - this could be combined with the diagram spikes above
    - replace the layout engine with an agent skill, and let the agent fix the layout?
        - for reference: https://github.com/cathrynlavery/diagram-design
    - decide on export to egon (see egon-export branch)
    - possible excalidraw export: export (`.excalidraw` per story, like the egon-export branch's `.egn`), with node ids stamped in `customData` so a hand-edited file can be read back as layout pins — kept as-is while the story graph is unchanged, otherwise pinning the known nodes and placing only new ones. Excalidraw as the in-report viewer was ruled out: React bundle, CDN fonts, replay and hover rebuilt.
- [ ] decide what to do with the jGiven adaptor (see jgiven-import branch)

## Later

- [ ] Support `attach` with flat dicts as a new attachment type, rendered as a key/value table instead of JSON. Decide whether every flat dict becomes a table, which changes how existing JSON attachments render, or only one the caller marks. The self-report would barely use it, since its two JSON attachments are nested, so the examples are the likelier users.
- [ ] Let a looked-up term read as the lookup spells it: `g['given command']` would read *given command* and `g['Given command']` *Given command*, where both read as the glossary spells the term today. A lookup would then hardly need `.l`, which 95% of the term refs in our own tests carry, and a name that `.l` gets wrong, such as `Markdown glossary`, would read right. A code glossary's handles keep `.l`, since a variable carries no spelling. It breaks only a suite that spells a lookup differently from its glossary, which our own tests never do. Decide it together with the typed glossary handles below: a stub would list both spellings, and a generated module would bring attribute access (`terms.given_command`), which needs its own way to tell the two readings apart. Given.js plans two keys per term in its generated module, `givenCommand` and `GivenCommand`.
- [ ] Typed glossary handles, as Given.js generates for TypeScript: a type checker cannot see into `g['Guest']`, so a misspelled term fails only at run time, and an editor neither completes term names nor shows a definition on hover. Two shapes: a generated `.pyi` stub giving the Markdown glossary's `__getitem__` a `Literal['Guest', 'Room', …]` parameter, which keeps `g['Guest']` as written and lets pyright and mypy check and complete it, but shows no definition; or a generated module of attributes (`Guest = g['Guest']` with the definition as a docstring), which has hover docs but needs a name transform for `Markdown glossary` and a collision rule (GIVEN020 on .NET and JVM). Either goes stale when the glossary changes, so the plugin would regenerate it at session start and a `pytest-given glossary --check` would catch a stale committed copy in CI, as `npx given glossary --check` does. A code glossary needs neither, since its handles are already variables.
- [ ] Special handling for work objects appearing multiple times in Domain Storytelling?
- [ ] Enable a module & package level default story (for auto matching / unpinned scenarios)
- [ ] Add sort option in Glossary, to sort by number of scenarios, instances, or stories
- [ ] migrate JS to TS and add unittests
- [ ] Implement flat-step-display — opt-in body hiding on `given`/`when`/`then` (see `docs/specs/proposed/2026-06-06-flat-step-display-design.md`)
- [ ] Maybe: a grouped scenario's citation summarizes its cases, as in `(3 ✅ · 1 ❌)`, while tag and story summaries keep counting scenarios like the report does. Held back because adding a case would make every citation of the scenario stale, the two summaries would count different things, and a narrated citation's parameter table already shows per-case status.
