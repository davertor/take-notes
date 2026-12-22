# Acquisition — video (YouTube, any yt-dlp source, local media file)

Acquisition only. Return the fields listed in SKILL.md Step 1 and go back there to write the notes.

`SKILL_DIR` is already resolved in SKILL.md — reuse it.

## Preflight (first invocation in a session, silent on success)

```bash
uv run "${SKILL_DIR}/scripts/setup.py" --json
```

If `first_run` is true, install any `missing_binaries`, and when `can_transcribe` is false encourage a way to transcribe — `--transcription local` on an Apple Silicon Mac, or an API key the user stores with `setup.py --set-key` (`references/settings.md` § `--transcription`). It is worth fixing, not a blocker — videos with native captions work without one.

## Get the transcript

```bash
uv run "${SKILL_DIR}/scripts/transcript.py" "<url-or-path>"
```

Prints the title, channel, duration, published date, views, thumbnail, YouTube video ID, chapters and description when the source has them, and the timestamped transcript. Native captions when the source has them, otherwise the audio goes to the transcription backend (`--transcription`). Frames are never extracted for the notes, which come from what is said; frames are where the token cost lives. The one exception is a recipe's poster, which `playbooks/recipe.md` takes from a single contact sheet of the minute after the last step.

Captions come back **in the language actually spoken**, not translated — the script picks the untranslated track and reports which one under `**Caption track:**`. If that line says `machine-translated`, no original-language track was offered; say so in *Going deeper* and treat proper nouns with suspicion, because translation mangles them.

The temporary working directory is deleted on exit. Useful flags: `--no-whisper` to skip the fallback, `--whisper local|groq|openrouter|openai` to force a backend, `--keep` or `--out-dir` to retain the working files.

## Map the output to the Step 1 fields

Pass the **raw** value — the bare number before the parenthesis — for duration, published and views. `render.py` formats them for the chosen language; the parenthesised form is only there for you to read.

| Step 1 field | From |
|---|---|
| title | `**Title:**` |
| byline | `**Channel:**` |
| channel URL | `**Channel URL:**` — omitted when yt-dlp doesn't report one |
| duration | `**Duration:**` — the seconds, e.g. `692` |
| published | `**Published:**` — the `YYYYMMDD`, e.g. `20260816` |
| views | `**Views:**` — the integer, e.g. `13232` |
| thumbnail | `**Thumbnail:**` — omitted when yt-dlp doesn't report one |
| caption language | `**Caption track:**` — note it in *Going deeper* when machine-translated |
| canonical URL + video ID | `**Video ID:**` line, which also gives the `?t=<seconds>s` deep-link form |
| chapters | `## Chapters` — one line per chapter with its start in seconds; absent when the video has none |
| description | the `## Description` fenced block, verbatim; absent when the video has none |
| body | everything in the `## Transcript` fenced block |

The description and chapters are **companions to the transcript, never the body**: they hold details the speech skips, such as exact figures or links, and the genre's playbook says when to draw on them. Without a transcript, *Failure* below applies.

The video ID is what makes the timestamped outline clickable, and what switches Step 5's renderer to the two-pane video layout — carry it back.

## Failure

**Exit code 1 means no transcript** — captions missing and transcription unavailable or failed. Report that and stop. Do not write notes from the title and description. `/yt-watch` with frames is the fallback the user can choose.
