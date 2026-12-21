# AGENTS.md

Notes for AI agents working in this repo. The full contributor guide is
[CONTRIBUTING.md](CONTRIBUTING.md) — this file is the short list of things that
are easy to get wrong from the outside.

## Open feature PRs against `dev`, never `main`

Work collects on `dev` and ships to `main` as one release, so a version carries
every feature since the last one.

- **A feature or fix PR targets `dev`**: `gh pr create --base dev`. `main` is
  the default branch, so leaving out `--base` opens it against `main` and the
  merge cuts a release of its own. Squash-merge it, so it lands on `dev` as one
  Conventional Commit.
- **The release PR is `dev` → `main`, merged with a merge commit**
  (`gh pr merge --merge`). A squash leaves one commit whose subject alone
  decides the bump, and a subject like "Release" bumps nothing.
- **After the release, fast-forward `dev`** to the bot's `chore(release)`
  commit: `git push origin main:dev`.
- **A hotfix may go straight to `main`** and releases a patch on merge. Merge
  `main` back into `dev` afterwards.

`main` stays the default branch because installs (the plugin marketplace,
`npx skills`) and the gallery's update check read it: it must only ever hold
released code.

## Cut the release, or the version never moves

**A feature branch does not touch the version by hand, and neither do you.**
`.github/workflows/release.yml` runs `cz bump` when a PR is merged into `main`
— the release PR from `dev`, or a hotfix — and only then: it reads the Conventional Commits since the last tag, decides
patch / minor / major, rewrites the version in all five places that mirror it,
commits `chore(release): X.Y.Z`, tags, and pushes. A PR carrying only `docs`,
`chore`, `ci`, `style`, `refactor` or `test` releases nothing and passes — those
changes ship with the next `feat` or `fix`.

**Put the CHANGELOG entry in the PR itself**, under `## [Unreleased]` on
`dev`. The release PR renames that heading to the number
`uvx --from commitizen cz bump --dry-run --yes` prints on `dev`, which reads
every commit since the last tag. The bot cuts the version but cannot write
prose, so an entry written after the fact lands in a commit the tag does not
contain. `cz changelog --dry-run` groups the commits to write from.

**A commit pushed straight to `main` does not get a release of its own.** It
stays unreleased and rides the bump that follows the next merged PR, which is
why the increment is read from a range of commits and not from the last one.

If the workflow is ever wrong, the same bump by hand is:

```sh
uvx --from commitizen cz bump --yes && git push --follow-tags
```

**Every release is tagged.** The increment is read from the commits since the
last tag, so a release that ships without one widens the range the next bump
reads and can turn a `feat!` from two releases ago into an unwanted major.
`git push --follow-tags` is part of the command above for that reason.

`cz` deliberately writes no CHANGELOG of its own: the entries here are prose
that explains what changed and why, not a list of commit subjects.

## The rest, in one line each

- **Stdlib only** for anything under `scripts/` — it runs on the user's machine
  through `uv` with no dependencies. Dev-time tools invoked with `uvx` (like
  commitizen above) are not a dependency and are fine.
- **There is no test suite.** Each script carries its own asserts behind
  `--selftest`, and CI runs exactly that loop. A behaviour change needs an
  assert; if you cannot write one, say so and explain how you checked by hand.
- **Conventional Commits**, no exceptions — `feat` `fix` `docs` `style`
  `refactor` `perf` `test` `build` `ci` `chore`. The release tooling reads them
  to work out the version, so a sloppy type silently produces the wrong bump.
- **The rendered notes are the database.** `gallery.py` and `export.py` parse
  them back through `notes.py`, so the classes listed in CONTRIBUTING.md § 3
  are a contract, not styling.
- **Colour and type come from `scripts/themes.py`.** A template never hard-codes
  a hex or a font family.
- **Verify in a browser, not only in asserts.** The selftests prove the values
  reach the HTML; they cannot tell you the result is legible.
