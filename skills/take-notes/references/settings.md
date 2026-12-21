# Settings management — `--tags`, `--theme`, `--genre-lang`, `--transcription`, `--retag`

Read from Step 0 of SKILL.md, only when the invocation manages the vocabulary, the palette, the transcription backend or the notes already on disk instead of writing a note. Do what the matching row says, report the result, and **stop** — no source is fetched and nothing after Step 0 applies.

| Invocation | Command |
|---|---|
| `/take-notes --tags` | `uv run "${SKILL_DIR}/scripts/tags.py"` |
| `/take-notes --add-tag "AI"` | `uv run "${SKILL_DIR}/scripts/tags.py" --add "AI"` |
| `/take-notes --remove-tag "AI"` | `uv run "${SKILL_DIR}/scripts/tags.py" --remove "AI"` |
| `/take-notes --theme` | `uv run "${SKILL_DIR}/scripts/themes.py"` |
| `/take-notes --theme "notebook"` | `uv run "${SKILL_DIR}/scripts/themes.py" --set "notebook"` |
| `/take-notes --genre-lang` | `uv run "${SKILL_DIR}/scripts/languages.py"` |
| `/take-notes --genre-lang recipe es` | `uv run "${SKILL_DIR}/scripts/languages.py" --set recipe es` |
| `/take-notes --genre-lang recipe --unset` | `uv run "${SKILL_DIR}/scripts/languages.py" --unset recipe` |
| `/take-notes --transcription` | `uv run "${SKILL_DIR}/scripts/transcription.py"` |
| `/take-notes --transcription local` | `uv run "${SKILL_DIR}/scripts/transcription.py" --backend local` |
| `/take-notes --transcription openrouter openai/whisper-large-v3-turbo` | `uv run "${SKILL_DIR}/scripts/transcription.py" --backend openrouter --model openai/whisper-large-v3-turbo` |
| `/take-notes --transcription --language es` | `uv run "${SKILL_DIR}/scripts/transcription.py" --language es` |
| `/take-notes --retag` | re-files existing notes — the multi-step pass below |

Both editing forms are repeatable — pass `--add` or `--remove` once per tag. The script prints the resulting vocabulary; report that, and nothing more. It rewrites only the `tags` key, so `language` survives untouched.

`Unknown` cannot be removed: it is the fallback the note writer needs when a source fits nothing. The script says so and leaves it in place.

### `--genre-lang` — the language a genre is written in

`genre_language` in the config maps a genre to `en` or `es`; it beats `language` (even `"ask"`) and `--lang` beats it. Ask for it in words too — "escribe las recetas en español" is `--set recipe es`. The script rewrites only that key. Say so when reporting: notes already on disk keep their language.

### `--transcription` — how a video without captions becomes text

Captions always win; this only decides what transcribes the audio when a video has none, as every Instagram reel does. The script writes the `transcription` key of the config and prints the backend, model and language a transcript would use now, and which API keys exist — names and where they are set, never their values. Ask for it in words too — "transcribe en local" is `--backend local`.

| Backend | Needs | Default model |
|---|---|---|
| `local` | an Apple Silicon Mac and uv; the first transcript downloads a 1.25 GB model | `selcukkubur/parakeet-ultra-mlx` |
| `groq` | `GROQ_API_KEY` | `whisper-large-v3` |
| `openrouter` | `OPENROUTER_API_KEY` | `moondream/parakeet-ultra` |
| `openai` | `OPENAI_API_KEY` | `whisper-1` |

`--backend auto` (the default) takes the first key found in the order Groq, OpenRouter, OpenAI; it never picks `local`, which downloads a model. `--model` belongs to the configured backend and must return timestamped segments (`verbose_json`) — on OpenRouter, a model whose listing offers only `json` fails with the provider's 400. `--language es` hints the spoken language to the API backends; Parakeet detects it itself.

**Never ask for, accept or write an API key yourself.** A key passed through the conversation is in the transcript. When one is missing, tell the user to run `uv run "${SKILL_DIR}/scripts/setup.py" --set-key <backend>` in a terminal of their own, outside the agent, which prompts for it hidden and stores it in `~/take-notes/.env`. The script refuses to run without a terminal, so the agent cannot run it for them.

### `--theme` — the colour palette

`auto` (the default, following the system) or one of the named themes the script lists. Each is a palette *and* a type stack. The script writes `theme` to the config and leaves every other key alone; the value is baked into the gallery and into notes written from then on. Ask for it in words too — "ponlo en petrol" is this command.

Say so when reporting: **notes already on disk keep the colours they were written with.** The reader can still switch theme from the gallery's own menu, which applies in that browser and carries over to any note opened from a card.

### `--retag` — re-file the notes already on disk

This pass edits the rendered notes in place, so re-filing a note costs no refetch and no rewrite. Run it after adding tags to a vocabulary that was empty or thinner when those notes were written.

1. **Read the vocabulary** — `uv run "${SKILL_DIR}/scripts/tags.py"`. If the only entry is `Unknown`, say so and **stop**: there is nothing to file notes under yet, and the user needs `--add-tag` first.
2. **List what is on disk** — `uv run "${SKILL_DIR}/scripts/retag.py" --list`. One JSON object per note: path, title, byline, kind, date, current `tags`, an `excerpt`, and `needs_tag`.
3. **Choose from the vocabulary and nothing else.** For every note with `"needs_tag": true`, pick the entry that fits from the list read in step 1; add further tags after the primary when they genuinely apply. The list is closed — the script rejects anything not on it rather than inventing a tag that would exist on one note and in no chip. Nothing fits, leave it on `Unknown`; a wrong file is worse than an unfiled note.
4. **Write each one** — `uv run "${SKILL_DIR}/scripts/retag.py" --set "<path>" --tag "<primary>" [--tag "<extra>"]`
5. **Rebuild the gallery** so the chips match the notes — `uv run "${SKILL_DIR}/scripts/gallery.py"`
6. Report one line per note re-filed, plus how many were left on `Unknown`.

`"needs_tag": false` means the note already carries a deliberate tag. Leave those alone unless the user asked for every note; overwriting a filing someone chose is not an update.

The pass rewrites only the rail's tag row. No source is fetched and no prose is regenerated, so it costs the listing and the model's choices, nothing more.

