# Working with AI agents

Agents write most tests now. With pytest-given, the tests they write narrate the behavior they check, and people review that narration in the report before the test code behind it. The [diagram on the home page](index.md#written-by-agents-reviewed-by-people) shows this loop.

## Agent skills

Five [Agent Skills](https://agentskills.io) ship in the wheel, under `pytest_given/.agents/skills/`. They teach an agent to work with pytest-given as this documentation describes:

| Skill | For |
|-------|-----|
| `pytest-given-authoring` | writing scenarios, glossaries and domain stories, and converting plain tests into scenarios |
| `pytest-given-navigating` | learning a codebase from its reports instead of reading its test bodies |
| `pytest-given-reviewing` | reviewing narrated tests: the narration lint, step text against step bodies, what the report leaves out, and the glossary, tags and stories |
| `pytest-given-citing` | writing citations in Markdown documents, and fixing the citation findings of `pytest-given citations check` |
| `pytest-given-delta` | building a delta report, and recording renamed tests, cases and terms in the rename log |

Install them into your repository, where Claude Code and other harnesses that follow the format find them:

- **`pytest-given skills install`** copies them into `.claude/skills/`, or into the directory `--dest` names. Reinstalling after an upgrade overwrites them, so keep your own conventions in your project's instructions file. `--check` exits 1 when the installed skills differ from the wheel's, for a CI guard.
- **`uvx library-skills install --claude`** runs [library-skills](https://library-skills.io), which links the skills of every dependency that ships some into `.agents/skills/` and, with `--claude`, `.claude/skills/`. The links follow upgrades. On Windows without developer mode, add `--copy`.

## What the agent gets

- **A short summary of the suite.** `pytest --given-report -` prints a run's narration as [Markdown](markdown-report.md), a fraction of the tokens of the test code it summarizes. Combine it with pytest's own selection (`-k`, `--lf`, node IDs).
- **Queries.** `--given-report report.json` and `jq` filter scenarios by tag, status or glossary term.
- **A controlled vocabulary.** A [glossary](guide/glossary.md), declared in code or read from the `GLOSSARY.md` you already keep, gives the agent the same domain terms in every session.

## What reviewers get

Each `given`, `when` and `then` block keeps a claim about behavior next to the code that checks it. Asking whether the code under `with when('I insert $2')` inserts $2 is quicker than reading the test code, and the claim can't drift from the code the way separate documentation does.

- **Changes in prose.** A [delta report](delta-report.md) lists only the scenarios and glossary terms a change added, removed or changed.
- **Specs that stay true.** A design spec can [cite](guide/citations.md) the scenarios that implement it, and `pytest-given citations check` fails CI when one of them stops passing or disappears.

**Narration is auditable, not verified.** The agent writes both the code and the claim about it, and nothing checks that a step's text matches its body. The [narration lint](configuration/narration-lint.md) catches structural problems, such as an empty step, a `then` that checks nothing or a missing phase, but not a false claim. So read step text against step bodies in review, as the `pytest-given-reviewing` skill does, and treat the report as a review aid, not as evidence.

## Adopting selectively

Decorate the tests that state behavior, and leave plumbing, such as trivial getters, constructors and round-trips, as plain tests. pytest-given's own suite decorates about a sixth of its tests.
