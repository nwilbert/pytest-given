# TypeScript Integration: Playwright Test — Design Spec

## Goal

Bring Given.js to Playwright Test, so browser tests narrate their scenarios and attach screenshots.
This adds `@given-js/playwright` beside `@given-js/vitest`, on the Core the
[TypeScript integration](2026-11-22-typescript-integration-design.md) builds: steps, tagged
templates, source reading, grouping, the glossary, slugs and the report writer stay as that spec
describes them. This spec says only what Playwright changes.

It lands after two others: the TypeScript integration, and the
[image attachments spec](2026-11-27-image-attachments-design.md), since a screenshot is the
attachment a browser test most wants and the report holds images only from then on.

## Non-goals

- Playwright's videos and traces in the report. The report holds images only, by the image
  attachments spec's [non-goal](2026-11-27-image-attachments-design.md#non-goals).
- Playwright's component testing.

## Architecture

```
 @given-js/core        unchanged
 @given-js/playwright  scenario, test (with an automatic fixture), reporter
```

`@given-js/playwright` depends on Core, has `@playwright/test` as a peer dependency, and
re-exports Core's authoring API. A suite imports `scenario`, `test` and the steps from it.

## Authoring

**Scenarios.** `scenario` defines a test through Playwright's `test` and passes `body` unwrapped,
since Playwright reads the body's first parameter to decide which fixtures to set up. The body
receives Playwright's fixtures and `testInfo`, after the row in `scenario.each`.
`scenario.fails` is Playwright's `test.fail`, and a body may call `test.skip(condition, reason)` as
usual.

**Tags.** `scenario` passes its tags to Playwright with the leading `@` Playwright requires, plus
`@given`, and the report shows each tag without the `@`. `--grep @given` selects the scenarios, as
`-m pytest_given` does under pytest.

**Steps are asynchronous.** Each step body also runs inside `test.step(text, body)`, so
Playwright's trace viewer and HTML report show the narrated text. Playwright's steps are always
asynchronous, so the adapter's `Given`, `When` and `Then` return promises.

**Screenshots.** `attach` takes a `Uint8Array` or a `Buffer` as an image, by the rules of the
[image attachments spec](2026-11-27-image-attachments-design.md#writing):
`attach('Cart', await page.screenshot())`. The files go beside the report, by the
[image attachments spec](2026-11-27-image-attachments-design.md#the-schema), in any layout, since a
reader only follows `path`. The same `attach` then takes images under Vitest too.

**A project is a parameter.** Playwright runs each test once per configured project (`chromium`,
`firefox`, `webkit`), as pytest-playwright parametrizes a test by browser. With more than one
project, each case carries a `project` parameter, so a plain scenario becomes a grouped one whose
table has one row per project. A row key named `project` then fails at definition.

**Setup.** Test-scoped fixtures of Playwright's `test.extend` run while the test is current, so
their `Given` steps record directly. A worker-scoped fixture runs outside any test, so its step
records nothing and warns once, as the TypeScript integration's shared setup does where the runner
cannot say which block a hook belongs to.

## Runtime capture

**The current test.** `@given-js/playwright` exports `test`, Playwright's `test` extended with an
automatic fixture that takes `testInfo` and sets the current test, a `TestIdentity` keyed by
`testInfo.testId`. The reporter receives the same test ID.

**From worker to reporter.** The automatic fixture attaches the recorded case to the test result
as a JSON attachment under a reserved name. It reaches the reporter with the result, and the
reporter leaves it out of Playwright's own HTML report. Each retry's attachment replaces the one
before, so what is left is the last attempt.

**Shards.** `npx playwright merge-reports` replays every shard's blob report into the configured
reporters, attachments included, so the reporter builds one report from a sharded run as it does
for Vitest.

**Outcomes.** Playwright's add these rows to the TypeScript integration's table:

| Playwright outcome | Status |
|---|---|
| `timedOut` | `failed`, or `error` by the same hook and fixture rules |
| `fixme` | `skipped`, with Playwright's note as `reason` |
| `interrupted` | `error` |

Playwright reports a `test.fail()` that failed with `expectedStatus` `failed`, so `xfailed` is never
guessed. It reports hooks as steps of the category `hook`, which tells `error` from `failed`.

**Tracebacks.** Playwright hands over the stack as text, which the recorder parses line by line
(`at fn (file:line:column)`), as a recorder may parse its own runner's output.

**Identities.** Playwright joins a full name with ` › `, so `id` and `case_identity.node_id` do
too, and a case's node ID puts its project first.

## The report

`metadata.tools` names `@playwright/test` and its version as the runner, and
`@given-js/playwright` as the recorder.

## Running it

```ts
// playwright.config.ts
reporter: [['list'], ['@given-js/playwright/reporter', { output: 'reports/given' }]],
```

The options are the Vitest plugin's: `output`, `formats` and the glossary.

## Testing

A small Playwright suite against a static page writes a golden report beside the Vitest ones, with
a screenshot, two projects and a retried test, and runs sharded and not.

## Phases

1. **Spikes** (below).
2. **The adapter.** Scenarios, the fixture, the reporter, `test.step`, tags.
3. **Images and projects.** Screenshots, projects as a parameter.
4. **Shards.**

## Spikes

1. **Source reading under Playwright's transform.** Does `module.findSourceMap` map a step's call
   site to the `.ts` line and column?
2. **`test.step` nesting.** Does Playwright's step tree follow ours when steps nest and when
   branches run concurrently inside a step?
3. **Merged shards.** Does `npx playwright merge-reports` hand the reporter each case's reserved
   attachment and test ID, as an unsharded run does?

## Left to the builder

- The reserved attachment's name.
