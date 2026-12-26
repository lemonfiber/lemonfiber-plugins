# AGENTS.md — lemonfiber-plugins

> **Start at the roadmap and board on [lemonfiber.app](https://lemonfiber.app),
> rendered from the report of where every unreleased version stands. Then the
> rules** every repository shares:
> [working in the repositories](https://github.com/lemonfiber/spec/blob/main/50-governance/working-in-the-repositories.md)
> and [the rules for agents](https://github.com/lemonfiber/spec/blob/main/50-governance/ai-contributors.md).
> This file holds only what is true of this repository.

## What this repo is

The reviewed plugin catalogue: one file per plugin saying where it is and which
revision of it somebody read. It is not where plugins live — each lives in its
own repository — and it is not the release train's list of plugins, which is the
spec's `70-operations/plugins.toml` and answers a different question. Spec page:
[30-repos/lemonfiber-plugins.md](https://github.com/lemonfiber/spec/blob/main/30-repos/lemonfiber-plugins.md).

## The rules you cannot break

- **Register, never copy** (`REPO-R60`). An entry is an origin and a commit. A
  manifest, a fixture or a proof appearing in this repository is the defect this
  design exists to avoid: two answers to what a plugin declares, with nothing to
  say which one an operator installed. The one exception is the default bundle
  (`REPO-R91`): `bundle/plugins/` copies each first-party plugin byte for byte,
  its manifest as `<id>.toml` at schema 1 and its tree as `<id>/` at schema 2,
  because the core compiles the bundle in, and `registry/bundle.py` refuses a
  copy that is not its origin's at the pinned revision (`REPO-R92`).
- **The pins of plugins that build an image move with the release train**
  (`OPS-R86`). `bundle-bump.yml` moves a pin and its copy on one rolling pull
  request when a plugin's own release dispatches it. A plugin that builds no
  image is pinned by revision and tree alone, and its pin moves by a person's
  pull request, as a plugin enters `bundle/bundle.toml`: one that says what it
  fills.
- **Nothing from a registered repository is executed** (`REPO-R62`). `check.py`
  copies data out of a fetched revision — `plugin.toml`, `fixtures/` or a
  bundled plugin's tree, `targets.toml` — and runs this repository's own
  programs over it. If you find
  yourself reaching for the registered repo's `.github/reader/`, stop: that is
  running a stranger's code to decide whether the stranger's data is safe.
- **`revision` is a full commit.** Never a tag, never a branch. A name can be
  repointed after it was read.
- **The harness is the template's harness, byte for byte.** `.github/reader/`
  is copied from `lemonfiber-plugins/template` and diffed against it in CI.
  Change it there and bring the copy across; never change it here alone.
- **Nothing here describes the manifest format** (`F10-R2`), and nothing here
  decides a verdict. The harness fetches the release `targets.toml` names, or
  builds the commit of lemonfiber's `main` it names while no release reads what
  the bundled plugins declare (`REPO-R56`), and asks it `lemonfiber plugin
  claims`; every verdict this catalogue reports is that build's own.
- **Everything must be reviewable as a diff** (`REPO-R60`). No archives, no
  encoded blobs, no generated artefacts. The one exception is `bundle/icons/`,
  the pictures the dashboard shows (`REPO-R121`): `icons.toml` there names each
  one's source, commit and digest, and `registry/bundle.py` refuses a picture
  that is not its source's file.
- **This is not a service** (`REPO-R59`) and nothing here is resolved at run
  time (`REPO-R58`). No backend, no database, no state beyond the repository.

## What is deliberately absent

- **A plugin's manifest and fixtures.** See above; they stay where they are
  published, and only the bundle's copies are held here.
- **A version number of its own.** The catalogue is not a stream the version
  train cuts (`OPS-R59`), and a plugin landing here moves no version number in
  this organisation.
- **An entry for the template, `lemonfiber-plugins/template`.** The README says
  why: it is the thing an author copies rather than a thing an operator
  installs, and the release train
  already gates on it where that question belongs. It is still *checked* here —
  `check.py --template` holds it to these same commands, at `main` rather than
  at a reviewed revision — because an author's CI is a copy of them. A check is
  not an entry, and adding one to `plugins/` is still refused.

## Before you push

```sh
GH_TOKEN=$(gh auth token) just ci
```

Every gate CI runs over the contents of this repository, in CI's order. The jobs
it leaves out are named in the `justfile` beside the recipe, with what covers
each. `just` lists the recipes it is made of.

`just ci` turns this clone's git hooks on as its first step.
