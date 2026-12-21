# AGENTS.md

Notes for AI agents working in this repo. The full contributor guide is [CONTRIBUTING.md](CONTRIBUTING.md); this file is the short list of things that are easy to get wrong from the outside.

## How we work: PRs into `dev`, releases by merging `dev` into `main`

Every change is a PR into `dev`. A version is published only when the maintainer decides to: one PR merges `dev` into `main`, and that merge is the release, carrying every feature since the last one. Open that release PR only when asked to publish. `main` stays the default branch because installs (the plugin marketplace, `npx skills`) and the gallery's update check read it, so it holds released code only.

1. **A feature or fix PR targets `dev`**: `gh pr create --base dev`. Without `--base` the PR opens against `main`, and its merge cuts a release of its own. Squash-merge it, so it lands on `dev` as one Conventional Commit.
2. **The release PR is `dev` → `main`, merged with a merge commit**: `gh pr merge --merge`. A squash leaves one commit whose subject alone decides the bump, and a subject like "Release" bumps nothing.
3. **After the release, fast-forward `dev`** to the bot's `chore(release)` commit: `git push origin main:dev`.

A hotfix is the one PR that targets `main` directly: it releases a patch on merge. Merge `main` back into `dev` afterwards.

## Leave the version to the release workflow

`.github/workflows/release.yml` runs `cz bump` when a PR merges into `main`: it reads the Conventional Commits since the last tag, writes the new version everywhere it is mirrored, commits `chore(release): X.Y.Z`, tags and pushes. Every PR leaves the version as it is. A PR of only `docs`, `chore`, `ci`, `style`, `refactor` or `test` commits releases nothing; those changes ship with the next `feat` or `fix`.

**Put the CHANGELOG entry in the PR itself**, under `## [Unreleased]` on `dev`. The bot cuts the version but cannot write prose, so an entry written after the merge lands in a commit the tag does not contain. The release PR renames the heading to the number `uvx --from commitizen cz bump --dry-run --yes` prints on `dev`; `cz changelog --dry-run` groups the commits to write from.

When the workflow fails, the manual bump and why every release must be tagged are in CONTRIBUTING.md § Releases.

## The rest, in one line each

- **Stdlib only** for anything under `scripts/`: it runs on the user's machine through `uv` with no dependencies. Dev-time tools invoked with `uvx` (like commitizen above) are not a dependency and are fine.
- **Each script carries its own asserts behind `--selftest`**, and CI runs exactly that loop; there is no other test suite. A behaviour change needs an assert; if you cannot write one, say so and explain how you checked by hand.
- **Conventional Commits** for every commit: `feat` `fix` `docs` `style` `refactor` `perf` `test` `build` `ci` `chore`. The release tooling reads them to work out the version, so a sloppy type silently produces the wrong bump.
- **The rendered notes are the database.** `gallery.py` and `export.py` parse them back through `notes.py`, so the classes listed in CONTRIBUTING.md § 3 are a contract, not styling.
- **Colour and type come from `scripts/themes.py`.** A template takes every hex and font family from it.
- **Verify in a browser as well as in asserts.** The selftests prove the values reach the HTML; they cannot tell you the result is legible.
