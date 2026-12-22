# Acquisition — Instagram, TikTok and Facebook video

Acquisition only. Return the fields listed in SKILL.md Step 1 and go back there to write the notes.

`SKILL_DIR` is already resolved in SKILL.md — reuse it. This guide **adds to** `references/youtube.md`: run its Preflight and its `transcript.py` command, and map the output with its table. Only what differs is here.

## What differs

yt-dlp reads these platforms without a login, but they publish **no caption track**. A transcript always comes from the transcription backend, so the backend `youtube.md`'s Preflight encourages is required, not optional: `--transcription local` on an Apple Silicon Mac, or an API key. Without one, `transcript.py` exits 1 and names the platform; report that and stop. The post's text is never a substitute for the audio.

- **The title is generic** (`Video by <account>`). Name the note after the subject the description gives, and keep the account as the byline.
- **The description is the post's text**, often with quantities, or a pointer to an app or link that holds the full recipe. It is a companion like any description: use it as `## Extract` says, and treat a recipe it only points to as a *Gap*, never as something to guess.
- **No video ID comes back**, so the note has no timestamp links, and no poster unless a recipe passes the cover `playbooks/recipe.md` cuts out. Pass the URL you were given, without tracking parameters such as `?hvrq=`, and leave `--video-id` off.
- Duration, views and published date are often missing. Pass only the flags the output reports.

## Failure

Same as `youtube.md`: exit code 1 means no transcript. Do not write notes from the title and description.
