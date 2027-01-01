# Contributing to Human in Command projects

Thanks for your interest. This guide applies to every repository of the organization
that does not ship its own `CONTRIBUTING.md`. Each project's `AGENTS.md` gives its commands,
tests and project-specific rules: read it first.

## How we track work

- **Ideas and proposals live in GitHub Discussions (`Ideas`).** Start there for any new feature,
  improvement or exploration. Maintainers promote validated ideas to issues.
- **GitHub Issues are the validated backlog** of each repository: confirmed bugs, validated
  features/tasks, epics and validated studies (`study` label — research and recommendation only,
  no branch or pull request until a decision is made).
- **One roadmap project per product** (e.g. **Odea**, **Visum**). New issues are never added to a
  roadmap automatically; maintainers place triaged work on the product's own project.
- **Issue types**: `Bug`, `Feature`, `Task`, and `Epic` for larger goals. An epic tracks its work
  as **sub-issues**.
- **Labels** add what the type does not say: area, status, `study`, `good first issue`, `help wanted`
  (see [`labels.yml`](labels.yml)).
- **Origin & privacy**: every bug and feature issue says who raised it first, a person or an agent
  (`### Who raised this?`), never with a name. Maintainers may add a neutral origin (e.g. study,
  community discussion #N), never internal links or personal data.
- **Older references**: commits made before the move to GitHub Issues cite keys from the maintainers'
  previous internal tracker. They are kept as history and need no action.

## Reporting

- **Bugs**: use the Bug report form. Write for a public audience: **no secrets, tokens, real
  messages or personal data**, synthetic examples only.
- **Issues follow a form** (Bug report, Feature or task, Epic). With `gh issue create`, which skips
  forms, reproduce the form's `###` headings in the body.
- **An issue starts with a summary** for someone who has read nothing else: what happens, for whom,
  what changes. If it changes a screen, it shows a picture, with invented data only; if not, it
  shows an example. A line `No image: ` or `No example: ` with the reason is always enough.
- **Before publishing**, maintainers put [`tools/gh-issue-guard`](tools/gh-issue-guard) in front of
  `gh`, as a link named `gh` in a directory that comes first in `PATH`. An incomplete issue is then
  refused before it exists, with what to add. `gh issue create --attach 'file.png#what it shows'`
  adds a picture. To check a text without publishing it:
  `python3 tools/issue_template.py check --type Feature --title "…" --body-file issue.md`.
- **Enforcement**: repositories can call the reusable workflow of this repository
  ([`.github/workflows/issue-template.yml`](.github/workflows/issue-template.yml)), pinned by commit
  SHA, which labels a non-conforming issue `needs-template` and keeps one comment listing the
  missing sections. Bots and epics are exempt; `Task` issues and `study`-labeled issues follow the
  Feature form. A section added later is required only for issues created since then.
  A maintainers' issue created since 1 January 2027, 18:00 UTC, is also closed until it is complete, whatever tool
  created it, and opens again by itself once edited.
  [`issue-gate.yml`](.github/workflows/issue-gate.yml) also keeps a maintainers' pull request from
  merging while the issue it closes is incomplete. Contributors only receive advice: nothing is
  refused to them, on an issue or a pull request.
  The `issue-number` input is a number: a caller that also offers `workflow_dispatch` (whose inputs
  arrive as text) passes `${{ fromJSON(github.event.issue.number || inputs.issue-number) }}`.
- **Feature ideas & improvements**: open a topic in the repository's **Discussions → Ideas**.
- **Security issues**: never in a public issue or discussion. Follow [`SECURITY.md`](SECURITY.md).

## Taking an issue

**Want to take an issue?** Check first that nobody is assigned to it: we assign ourselves to the
issues we work on. Then comment on it, and we will assign it to you for 3 days. Tell us if you need
more time; otherwise we free it for someone else.

You can also open a pull request directly on an issue nobody is assigned to. In that case, you take
the risk that someone else is working on it at the same time, and the person assigned goes first.

## Changing code

- One topic per pull request, linked to its issue (`Fixes #N` or `Closes #N`). `main` is protected:
  nothing is pushed to it directly.
- For a large change, discuss it in an issue first, before opening the pull request.
- **Draft or ready?** Open your pull request as a draft while you are still working on it: we may
  comment, but we will not merge it. When it is finished, click "Ready for review". Only you decide
  that, never a maintainer. We then review it, and merge it or tell you what is missing.
- **Pull request titles follow the common convention**: `<type>[!]: <summary> (#<issue>)`, in English,
  with `<type>` in `feat`, `fix`, `perf`, `refactor`, `docs`, `ci`, `chore`, `test`.
  - `(#<issue>)` is required for `feat`, `fix`, and `perf` (optional for `refactor`, `docs`, `ci`, `chore`, `test`).
  - Pull requests are squash-merged using the PR title as the commit title on `main`.
  - Release notes (and `changelog.json`) are generated automatically from merged pull requests when a
    version is tagged — **do not maintain a hand-written `CHANGELOG.md`**.
- Run the repository's tests and checks before opening the pull request (see its `AGENTS.md`).
- **Before 1.0, no compatibility aliases.** A rename or removal happens in one change together with
  all callers, docs and tests. Mark the PR title with `!` (e.g. `feat!: ...`) and add a `## Breaking`
  section in the PR description explaining the migration step. Persisted data (database, configuration)
  goes through a migration, never a dual read.
- AI and agents are welcome under our [AI policy](AI_POLICY.md).

## Releases

Repositories follow a trunk-based release model on `main` with SemVer tags:

- **`main` stays green**: every merged pull request passes GitHub Actions CI. Local development and
  testing pull directly from `main` without a permanent `develop` branch.
- **Release candidates (`vX.Y.Z-rc.N`)**: tagged whenever a batch is ready for real-world testing.
  Published as a GitHub **Pre-release** (and Docker `:rc` tag when applicable; PEP 440 `X.Y.ZrcN`
  for Python packages) — never updating `Latest`, `:latest`, or `:X.Y`.
- **Release branches (`release/X.Y`)**: cut from `main` at release-candidate freeze so `main` stays
  open for the next minor version. Release candidates (`vX.Y.Z-rc.N`), the final release (`vX.Y.Z`)
  and any targeted patches (`vX.Y.Z+1`) are tagged on `release/X.Y`. Fixes land on `main` first and
  are backported to `release/X.Y` through a pull request (so CI runs and release notes stay
  complete). Drop the branch once the next minor is stable.

## Conduct

Everyone follows the [Code of Conduct](CODE_OF_CONDUCT.md).
