<!-- Title in Conventional Commits form: feat(take-notes): … / fix(skills): … / docs: … -->

## What and why

<!-- The diff says what changed; use this for why. -->

## Checks

- [ ] Base branch is `dev` — or `main` only for a hotfix or the `dev` → `main` release PR (see AGENTS.md)
- [ ] `for s in render notes gallery export transcript transcription whisper setup tags languages retag slides themes genres structured cover; do uv run skills/take-notes/scripts/$s.py --selftest; done` passes
- [ ] No new third-party dependency (see CONTRIBUTING.md)
- [ ] English throughout — code, comments, commit messages

## If you touched…

- [ ] **a note template** — re-ran `notes.py --selftest`; the masthead classes and body structure it parses are unchanged
- [ ] **`SKILL.md` Sections** — the `<li><strong>term</strong> — definition</li>` shape still holds, so Anki export still finds cards
- [ ] **`disable-model-invocation`** — made the matching change in `agents/openai.yaml`
- [ ] **the version** — left it alone (the release bot bumps it) and added the `CHANGELOG.md` entry under `## [Unreleased]`
- [ ] **anything user-facing** — updated `README.md` (and `README.es.md` if you can)
