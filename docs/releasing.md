# Releasing pytest-given to PyPI

Releases are cut by manually dispatching the [Release workflow](../.github/workflows/release.yml)
from the Actions tab. There are no API tokens anywhere: both indexes authenticate
the workflow through PyPI Trusted Publishing (OIDC), so nothing needs to be stored
in secrets and nothing needs to live on a developer machine.

Every release is rehearsed on TestPyPI first. The rehearsal is not optional
ceremony — an index will never let a version be replaced, only yanked, so a
mistake shipped to PyPI is permanent.

## Checklist

### 1. Prepare the bump

- [ ] Drop each `exclude-newer-package` exemption in `pyproject.toml` whose
      locked version is now older than the `exclude-newer` cooldown. One still
      younger stays, or the upgrade below would roll its fix back.
- [ ] Upgrade the locked dependencies with `uv lock --upgrade`, run `uv run nox`
      and `uv run nox -s bdd_example`, which CI runs but the default gate does
      not, and land the result as its own commit before the bump. Skim the
      changelogs of what moved — a new ruff rule or a pytest deprecation is
      cheaper to adopt now than to discover from a red `audit` mid-release.
- [ ] Check each action under `.github/workflows/` against its latest release,
      and land any bumps as their own commit. Apply the same 7-day cooldown as
      `exclude-newer`: take the newest release at least that old, unless a
      younger one fixes a vulnerability. Read the release notes for a new major.
      Pin the exact version tag (`@v1.2.3`), not a SHA: Dependabot raises no
      alerts for SHA pins. A third-party action's release must be immutable, so
      that its tag cannot be moved, and its pin is marked `# immutable`. Check
      that `gh api repos/<owner>/<repo>/releases/tags/<tag> --jq .immutable`
      prints `true`. If it doesn't, pin the SHA, and check the repository's
      security advisories by hand at each release. A third-party action new to
      the workflows also needs adding to the repository's allowed actions
      (see [The repository's settings](#the-repositorys-settings)).
- [ ] Move the uv pin in `.tool-versions`, which every `setup-uv` step reads,
      with the same cooldown. `require-checksums` refuses a uv the pinned
      setup-uv bundles no checksum for, so take the newest uv in that release's
      `src/download/checksum/known-checksums.json`, and run `uv run nox` with
      that uv first.
- [ ] Bump `version` in `pyproject.toml`.
- [ ] Add a `## [x.y.z] - YYYY-MM-DD` section to `CHANGELOG.md`. The workflow
      extracts this exact section as the GitHub Release body, and fails the build
      if it is missing. Repoint its documentation links from `/dev/` to the
      release's `/<major.minor>/`, so they keep showing the pages as released.
- [ ] Update the link references at the bottom of `CHANGELOG.md`: point
      `[Unreleased]` at the new tag, and add a line for the new version.
- [ ] Run `uv run nox -s examples self_report`. The reports record the plugin
      version, and the release's docs publish them as its example reports.
- [ ] Keep a delta of the release's self-report, unless the release changed no
      scenario. Follow the [delta skill](../src/pytest_given/.agents/skills/pytest-given-delta/SKILL.md)
      for the range, the two reports and the triage that adds the rename log
      entries. One exception to the skill: the *before* self-report comes from
      `uv run nox -s self_report` in a worktree of the *before* commit, with
      that commit's own environment, since the suite imports the plugin's
      internals. The version warning is expected. The two reports are each
      checkout's `examples/self-report/self-report.json`
      (`self-report-data.json` in v0.7.2 and earlier). Pass
      `--after-label v<version>`, since the tag doesn't exist yet, and
      `--before-label v<previous version>` when the *before* commit has no tag,
      as when the last delta ended before the tagged release commit.
      Write the result to `docs/deltas/<version>.json` and `.html` with
      `--embed-attachments`, since the site publishes the `.html` alone. Commit
      `docs/deltas/<version>.json.attachments/` too when there is one. The
      `.json` is written once. The `self_report` session re-renders the `.html`
      from it. A `schema_version` change inside the range leaves the *before*
      report unreadable, and 0.6.0's has none. Convert that report by hand with
      a scratch script, following the CHANGELOG's **Breaking** entries on the
      JSON report, until `pytest-given delta` reads it. Don't commit the script.
      A report no script can convert keeps no delta, and the next range starts
      at its release.
      Add a line to the release's `CHANGELOG.md` section that links
      `https://nwilbert.github.io/pytest-given/latest/deltas/<version>.html`.
- [ ] Mark the `given-renames.toml` entries added since the last release. An
      entry without a `rev` was written in its renaming pull request, so its
      `rev` is the full SHA of the commit that added it to `main`:
      `git log --reverse --format=%H -S '<its old line>' -- given-renames.toml`,
      the first line. Then end each of these entries' `rev` line with
      `# v<version>`.
- [ ] Commit the bump, the changelog, the delta, the rename log and the regenerated reports as one commit,
      land it on `main`, and wait for CI to go green. Releases can only be
      dispatched from `main`.
- [ ] Actions → **Compat** → Run workflow on `main`, and wait for both jobs to
      go green. It runs `nox -s compat` — the suite on every supported Python,
      against pytest 9.0.x and the newest pytest — on Linux and Windows. CI
      covers only the locked pytest on Python 3.15 on Linux, so this is the one
      check of the pytest floor, of Python 3.14, and of Windows.

A PR is not required: `main` requires none, CI gates direct pushes too, and the
release workflow re-runs the whole gate in `verify` and `build` before
publishing anything, so a red `main` cannot produce a bad release. A PR only
buys running CI *before* the commit lands — worth it for substantive changes,
thin for a version bump.

No local `nox` run is listed here, on purpose: CI already runs the default gate
(minus `format`, which rewrites files where `lint`'s `ruff format --check`
already fails on the same drift) plus `nox -s build check_build`, and the release workflow
then runs it again. The usual "run `uv run nox` before committing" rule from
[AGENTS.md](../AGENTS.md) applies to the bump commit like any other — it just
isn't a release-specific step. The exception is a change to packaging itself
(build config, the sdist include list, anything affecting what lands in the
wheel): there `uv run nox -s build check_build` locally is worth the faster loop, and it is
the only place a Windows-side packaging problem can surface at all, since CI and
the release workflow build on Linux only.

### 2. Rehearse on TestPyPI

- [ ] Actions → **Release** → Run workflow → target **`testpypi`**.
- [ ] `uv run nox -s check_release -- testpypi <run number>`, with the number
      the Actions tab shows for that run (`#31` is `31`).
- [ ] Open <https://test.pypi.org/project/pytest-given/> and check the README
      renders, the diagram image loads, the links resolve, and the sidebar shows
      the four project URLs, the MIT license, and the right classifiers. This is
      the only place the rendered page can be checked before it is permanent.

`check_release` installs what the index actually serves into a throwaway
environment, runs a real scenario through it, and asserts the reports come out.
It deliberately runs from a temporary directory outside the project, so what it
imports is the published distribution and not `src/`. The awkward parts of doing
this by hand — taking `pytest-given` alone from TestPyPI and every dependency
from real PyPI, since anyone can register a dependency's name on TestPyPI,
exempting `pytest-given` from the `exclude-newer` cooldown, and bypassing uv's
index cache so a rehearsal published moments ago is visible — are handled in the
session.

Rehearsals publish as `<version>.dev<run number>`, never the bare version, so the
same version can be re-rehearsed as many times as needed. The dev suffix sorts
*before* the release under PEP 440, so a rehearsal can never shadow the real
thing. Nothing is tagged.

### 3. Release to PyPI

- [ ] Actions → **Release** → Run workflow → target **`pypi`**.
- [ ] Approve the `publish` job's deployment to the `pypi` environment from
      the run page. It then waits one more minute, which is the environment's
      wait timer, not a hang.
- [ ] Confirm the run created the `v<version>` tag and a GitHub Release carrying
      the changelog section and both artifacts.
- [ ] `uv run nox -s check_release` — the same check as step 2, against real
      PyPI. It installs exactly the version in `pyproject.toml`, so it fails
      until the index serves it, which can take a little while: run it again.
- [ ] Confirm <https://nwilbert.github.io/pytest-given/latest/> resolves. If
      the `docs` job was cancelled by a concurrent push to `main` (the two
      share the `gh-pages` concurrency group), dispatch the Docs workflow with
      version `<major.minor>` and alias `latest`.

### 4. After

- [ ] Add a fresh empty `## [Unreleased]` section to `CHANGELOG.md`.

## Documentation site

The site at <https://nwilbert.github.io/pytest-given/> is built with Zensical and
published by [mike](https://github.com/squidfunk/mike) into the `gh-pages` branch:
`/dev/` on every push to `main` (the [Docs workflow](../.github/workflows/docs.yml)),
`/<major.minor>/` plus the `latest` alias by the `docs` job of the Release workflow
after a `pypi` release. The site root follows `latest` once a release has been
published, `dev` before that.

One-time setup, already done: **Settings → Pages → Build and deployment → Source:
Deploy from a branch → `gh-pages` / `(root)`**. If the site ever needs to be
republished by hand — a botched `gh-pages` commit, a moved alias — dispatch the
Docs workflow with the version and alias to publish; it runs the same
`nox -s docs_deploy` the automated paths use.

## What the workflow does

| job | runs | notes |
| --- | --- | --- |
| `verify` | `nox -s lint mypy coverage audit`, then `nox -s build check_build` | Re-run rather than trusted from CI, because dispatch can target any ref. Smoke-tests a throwaway build. |
| `build` | guards, then `nox -s build` | Uploads `dist/` as a workflow artifact. Installs nothing from outside the lock. |
| `publish` | `pypa/gh-action-pypi-publish` | Environment-scoped, `id-token: write`. |
| `github-release` | `gh release create` | Creates the `v<version>` tag and the GitHub Release. Skipped for rehearsals. |
| `docs` | `nox -s docs_deploy -- <major.minor> latest` | Publishes the release's docs as `/<major.minor>/` and moves the `latest` alias there. Skipped for rehearsals. |

The `build` job refuses to proceed if the tag already exists, if the version is
already on the target index, if `CHANGELOG.md` has no section for it, or — for
`pypi` — if the dispatch did not come from `main`.

**The `publish` job deliberately runs no project code.** It does not check out the
repository and does not run nox; it downloads the artifacts `build` already
verified and hands them to the publish action. Two reasons: the artifacts that get
uploaded are then provably the ones that passed the packaging checks, and the one
job holding a credential that can publish under your name never executes your
dependency tree beside it.

**The `build` job installs nothing from outside the lock.** The smoke test
installs the wheel's dependencies fresh from PyPI, as a user would, so a
compromised release among them could rewrite `dist/` before the upload. `verify`
runs it instead, on a build of its own, before `build` has made the artifacts.

**No release job restores a cache**, nor does the docs deploy. Any job that runs
code on `main` can write `main`'s caches, and `build` makes the wheel from what
it installs.

**The docs deploy keeps its write token away from dependency code too.** Its
`build` job runs mike with a read-only token and commits to a local `gh-pages`
only. It hands the new commits to the `push` job as a git bundle. `push` holds
`contents: write`, runs no nox and no uv, and fast-forwards `gh-pages` and
nothing else. A compromised documentation dependency can change the site, but
not the repository. If `gh-pages` moved while `build` ran, the push is rejected
and the deploy needs dispatching again.

## The repository's settings

What the release relies on beyond the workflows, set once for the repository:

- **Rulesets.** `main` refuses updates and deletion from anyone but a repository
  admin, so you can push to it, force pushes included, and a workflow's token
  cannot. Tags `v*` refuse updates and deletion. Creating a tag stays open:
  `github-release` creates them. `gh-pages` refuses force pushes and deletion
  from anyone but a repository admin.
- **The `pypi` environment.** Only `main` can deploy to it. A deployment waits
  for approval from `nwilbert`, who may approve their own dispatch, and then
  for a one-minute timer. Admins cannot bypass either. The `testpypi`
  environment has no protection rules.
- **Immutable releases.** Once published, a GitHub Release's tag and artifacts
  cannot change.
- **Actions.** Only GitHub's own actions, `astral-sh/setup-uv` and
  `pypa/gh-action-pypi-publish` run. Any other action needs adding under
  Settings → Actions first.
- **Forks.** A pull request from any outside contributor waits for approval
  before its workflows run.
