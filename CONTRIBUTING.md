# Contributing to Human in Command projects

Thanks for your interest. This guide applies to every repository of the organization
that does not ship its own `CONTRIBUTING.md`. Each project's `AGENTS.md` gives its commands,
tests and project-specific rules: read it first.

## How we track work

- **GitHub Issues are the single source of truth.** Bugs, features and plans live in the issues
  of the repository they concern. One topic lives in one place, never mirrored elsewhere.
- **Issue types**: `Bug`, `Feature`, `Task`, and `Epic` for larger goals. An epic tracks its work
  as **sub-issues**.
- **Labels** add what the type does not say: area, status, `good first issue`, `help wanted`
  (see [`labels.yml`](labels.yml)).
- **Older references**: commits made before the move to GitHub Issues cite keys from the maintainers'
  previous internal tracker. They are kept as history and need no action.

## Reporting

- Use the issue forms. Write for a public audience: **no secrets, tokens, real messages or
  personal data**, synthetic examples only.
- Security issues: never in a public issue. Follow [`SECURITY.md`](SECURITY.md).

## Changing code

- One topic per pull request, linked to its issue (`Fixes #N` or `Closes #N`). `main` is protected:
  nothing is pushed to it directly.
- For a large change, discuss it in an issue first, before opening the pull request.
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

## Conduct

Everyone follows the [Code of Conduct](CODE_OF_CONDUCT.md).
