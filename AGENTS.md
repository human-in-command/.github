# AGENTS.md

Organization-wide files of Human in Command: community health files, issue forms, shared reusable
workflow, common labels and branch protection. Most of them apply to every repository that does
not ship its own copy. How to contribute: [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Rules that come first

1. Read `AGENT.local.md` if it exists, at the root of the main checkout (from a worktree, next to
   the directory given by `git rev-parse --git-common-dir`). It never weakens these rules.
2. Get the maintainer's approval before changing a shared file or an organization or repository
   setting: one edit here changes every repository.
3. Use only features of the free GitHub plan (maintainer decision): never propose a paid one.
4. Never write personal data, people's names or machine details in any file: this repository is public.
5. Never describe an open vulnerability in a file, an issue or a pull request
   ([`SECURITY.md`](SECURITY.md)): public text exposes it before the fix.
6. Pin every GitHub Action to a commit SHA: the organization refuses to run unpinned ones.
7. Never put an issue title or body in a `run:` script: anyone can write them, so it allows injection.
8. Keep the rules of these files up to date as follows:
   - a fact your own change makes false: update it in the same pull request and say so;
   - a mismatch you merely found: tell the maintainer first, the code may be what drifted;
   - adding, changing or removing a rule: needs the maintainer's approval.

## Checks

```sh
python3 -m unittest tools/issue_template_test.py          # needs PyYAML; CI runs it
python3 -m unittest tools/issue_content_test.py
python3 -m unittest tools/gh_issue_guard_test.py
python3 -m unittest tools/commit_hygiene_test.py
scripts/sync-labels.sh <owner/repo> --dry-run
scripts/sync-protect-main.sh <owner/repo> --dry-run
```

Run each script without `--dry-run` only with the maintainer's approval.

## Silent pitfalls

- The issue check derives the required headings from the form labels: renaming a label changes
  what issues must contain.
- Callers pin [`issue-template.yml`](.github/workflows/issue-template.yml) by SHA: a change to it,
  to the script or to the forms reaches a repository only when its caller moves to the new commit.
- The gate blocks only on exit code 3 of `issue_template.py gate`: any other failure must let the
  pull request pass.
- `sync-labels.sh` reads only one-line `- {name: "…", color: "…", description: "…"}` entries of
  `labels.yml` and skips any other form without an error.

## Read when

| File | Read when |
|---|---|
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | changing tracking, issue, pull request or commit conventions |
| [`AI_POLICY.md`](AI_POLICY.md) | preparing a pull request with an agent |
| [`SECURITY.md`](SECURITY.md) | the change touches security or a report |
| [`rulesets/protect-main.json`](rulesets/protect-main.json) | changing branch protection or merge settings |
