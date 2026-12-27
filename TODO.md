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
- [ ] Special handling for work objects appearing multiple times in Domain Storytelling?
- [ ] Enable a module & package level default story (for auto matching / unpinned scenarios)
- [ ] Add sort option in Glossary, to sort by number of scenarios, instances, or stories
- [ ] migrate JS to TS and add unittests
- [ ] Implement flat-step-display — opt-in body hiding on `given`/`when`/`then` (see `docs/specs/proposed/2026-06-06-flat-step-display-design.md`)
- [ ] Maybe: a grouped scenario's citation summarizes its cases, as in `(3 ✅ · 1 ❌)`, while tag and story summaries keep counting scenarios like the report does. Held back because adding a case would make every citation of the scenario stale, the two summaries would count different things, and a narrated citation's parameter table already shows per-case status.
