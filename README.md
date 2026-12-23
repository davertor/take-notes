<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/hero-dark.png">
    <img src="docs/hero-light.png" width="900" alt="take·notes — turns a video, article, paper, or repo into didactic study notes, one self-contained HTML page you keep. Claude Code, Codex, Cursor, OpenCode, Gemini CLI.">
  </picture>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-1.12.0-ab2f19?style=flat-square&labelColor=191511" alt="Version 1.12.0">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-57503f?style=flat-square&labelColor=191511" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/agents-any%20Agent%20Skills%20host-57503f?style=flat-square&labelColor=191511" alt="Compatible with any Agent Skills host">
  <img src="https://img.shields.io/badge/output-html%20%C2%B7%20md%20%C2%B7%20anki-57503f?style=flat-square&labelColor=191511" alt="Output: HTML, Markdown, Anki">
</p>

**Notes you can learn from — not a transcript dump, not a one-paragraph summary.**

Point it at a video, an article, a paper, a slide deck or a repo, or at several at once to fold them into one note. You get one self-contained HTML page shaped to what the source is: an argument gets a summary, the one takeaway, key points and an outline; a catalogue of tools gets a matrix and a card per tool; a recipe gets a ticket, the ingredients and the method. The page is written to `~/take-notes/html_reports/` and opens in your browser. The notes pile up into an archive you own and can browse, on your disk, in plain HTML that will still open in ten years.

<table>

<tr>

<td align="center" width="50%">

<a href="docs/video-note.png"><img src="docs/video-note.png" width="380" alt="Video note — rail with poster, timestamped index, and scroll-spy sections">

</a>

<br><sub><b>Video note</b> — poster, timestamped index, scroll-spy</sub>

</td>

<td align="center" width="50%">

<a href="docs/article-note.png"><img src="docs/article-note.png" width="380" alt="Article note — rail with byline kicker, numbered index, and scroll-spy sections">

</a>

<br><sub><b>Article note</b> — byline kicker, numbered index, scroll-spy</sub>

</td>

</tr>

</table>

<p align="center">
  <a href="#why-i-built-it">Why I built it</a> ·
  <a href="#how-to-use">How to use</a> ·
  <a href="#install">Install</a> ·
  <a href="#gallery">Gallery</a> ·
  <a href="#credits">Credits</a>
</p>

---

## Why I built it

I kept watching hour-long videos and reading long posts, feeling like I'd learned something, and then having nothing to show for it a week later. The summaries I could get were either a wall of transcript or three bland sentences, and neither helped me remember anything.

So the rule this skill follows is: **explain, don't compress.** A bullet only someone who already watched the video would understand has failed. Order things by what has to be understood first, not by when they were said. Say what the source left unanswered. And keep every note as one HTML file on my own disk, because notes that live in someone else's product stop being yours eventually.

## How to use

Point it at a URL:

```sh
/take-notes https://www.youtube.com/watch?v=NiKtZgImBdY
/take-notes https://simonwillison.net/2025/Jan/11/phi-4-bug-fixes/
/take-notes https://arxiv.org/abs/2407.09141
/take-notes https://docs.google.com/presentation/d/1hcGZ4U9TjZZzcGNbH2K6wYD45qwZTyo_gosCQsnHlnc/edit
/take-notes https://github.com/ggml-org/llama.cpp
```

It writes `~/take-notes/html_reports/YYYY-MM-DD-<slug>.html` and opens it. Run it again on the same source the same day and it **updates** that note instead of writing a near-duplicate beside it.

It runs only when you call it. A URL you mention in conversation does not start it, in any tool it's installed in.

### Sources

| | |
|---|---|
| **YouTube** | any video URL, including the many non-YouTube sites yt-dlp supports |
| **Instagram, TikTok, Facebook** | reels and clips; they have no captions, so they need a transcription backend: local Parakeet on a Mac, or an API key |
| **Local media** | video or audio already on disk |
| **Web articles** | blog posts, docs pages, news articles |
| **arXiv papers** | full text via arXiv's HTML rendering, not just the abstract |
| **Google Slides** | slide text plus the speaker notes, and the deck's diagrams as figures |
| **GitHub repos** | an orientation note: what it does, how it's laid out, what to read first |

### Several sources, one note

Pass more than one URL and they combine into a **single** note, such as a talk and the deck it was given from, or a paper and the repo that implements it:

```sh
/take-notes https://youtu.be/rNgUoH7Wbv8 https://docs.google.com/presentation/d/1hcGZ…/edit
```

Any mix of the sources above works. The note reads them against each other instead of stapling two summaries together. Overlap is written once, from whichever source explains it better. The gaps are the point: the diagram that is on a slide and in no transcript, the number said out loud that is on no slide. Where the sources disagree, the note says so.

The **first URL is the primary source**. It gives the note its title, byline and layout: lead with the video for the two-pane note with a poster and clickable timestamps, or with the deck or the article for the reading layout. The other sources are listed under the source link in the rail and stay traceable inline: a point that came from slide 7 links to slide 7.

If a companion source can't be fetched, the note is still written from the rest and says what was missing. If the *primary* can't be fetched, the run stops.

### Focus

Add a phrase after the URL to narrow the run to it:

```sh
/take-notes https://unsloth.ai/docs/basics/dynamic-3.0-ggufs "just the v3.0 methodology"
/take-notes https://youtu.be/… "only the part about retrieval"
```

Focus narrows two things: **what gets fetched** and **what the finished notes emphasise**. Only the sections in scope are pulled in, and that is where the token saving comes from, since the source text is by far the largest input in a run. It pays on a docs page that stacks several versions of itself, a paper where you want one section, or a two-hour video where twenty minutes matter. A short single-topic post has nothing to trim. Leave focus off to cover a source in full.

### Theme

A theme is a **palette and a typeface**. `auto` is the default: warm paper by day, graphite by night.

<p align="center">
<a href="docs/themes.png"><img src="docs/themes.png" width="900" alt="The same note in three themes — notebook in handwriting on ruled paper, acid in Space Grotesk on near-black, barbie in Bodoni on pink"></a>
<br><sub>The same note, three themes. A theme changes the stock, the ink and the typeface; the composition never moves.</sub>
</p>

| | |
|---|---|
| `paper` `field` `blueprint` `graphite` | the house voice: Fraunces over Newsreader, on warm, green, blue and near-black stock |
| `bureau` | Swiss neutral, Space Grotesk, red signal accent |
| `acid` | highlighter green on near-black, Space Grotesk, hard 2px rules |
| `barbie` | Bodoni over Jost, hot pink, rounded corners |
| `petrol` | cream and petrol, Jost for everything |
| `notebook` | handwriting on ruled paper, blue biro, red correction pen |

```sh
/take-notes --theme                 # list them, marking the one in force
/take-notes --theme "notebook"      # set it, write no note
```

The gallery has its own **theme menu** in the filter bar. It repaints at once, remembers your pick in that browser, and passes it to any note you open from a card, so an archive written in one theme reads in another. The config sets the theme baked into new notes; the menu sets the one you are reading in. Neither rewrites notes already on disk.

### Genres

A note's **genre** is the shape of its content: which sections it has and which template renders them. The skill picks it from what the source *is*, after reading it, so a cooking video and a conference talk come out as different objects instead of the same outline with different words:

| The source is… | Genre | You get |
|---|---|---|
| an argument: a talk, an article, a paper, a docs page, a repo | `offprint` | the annotated offprint: summary, the one takeaway, key points, outline, concepts |
| several things of one kind on shared axes: tools, models, products, options | `fieldguide` | a full-bleed masthead, a matrix, a card per thing with the same facets, a recommendation |
| a dish | `recipe` | a ticket of facts, the ingredients pinned beside the method, numbered steps with cooking time and heat level; from a video, the plated dish as the poster instead of the thumbnail |

The default is `offprint`, and it stays the default whenever the call is not obvious, because a wrong genre is worse than the plain one. Override it for a run with `--genre` or in words ("write it as a recipe"). The skill says which genre it chose whenever it is not the offprint.

Each genre is one playbook under [`skills/take-notes/playbooks/`](skills/take-notes/playbooks/). The file opens with a front-matter block that names its layout and holds the `when:` line the router reads. Then comes `## Extract`: the facts the genre needs and where to get them, like a recipe's quantities from the page's structured data or the video description. The sections the skill writes follow, rendered by one of three layouts under `assets/`. The colour [theme](#theme) applies to all of them.

**Your own genres** go in `~/take-notes/playbooks/<name>.md`, in the same shape. Pick a layout and write the sections. Give it a `when:` line and the router can pick it; leave the line out and use it by name with `--genre <name>`, which is the safe way to try one. A file named like a bundled genre replaces it: copy `recipe.md` there and change the facts on the card to have your own recipe. `uv run skills/take-notes/scripts/genres.py --list` prints the installed genres in the order the router reads them. A `~/take-notes/genres/` folder from an older version is still read, and the skill asks you to move its files to `playbooks/`.

### Language

Notes are written in **English** unless you set another language:

```jsonc
// ~/take-notes/config.json
{ "language": "es" }   // "en" (default) | "es" | "ask"
```

`"ask"` asks on every run and offers the source's own language first.

Override it for one run with `--lang`. The flag beats the config, `"ask"` included, since an explicit flag is not a question:

```sh
/take-notes https://youtu.be/… --lang en
```

Precedence is `--lang` → a language named in words ("…in English") → the genre's entry in the config (below) → `language` → English. A missing or malformed config falls back to English instead of failing, and an unsupported `--lang` is reported, not silently applied. When the source's language differs from the note's, the skill says so, so a Spanish video never turns into English notes without a word.

#### A language per genre

A genre can have its own language, which beats `language`, even `"ask"`:

```jsonc
// ~/take-notes/config.json
{ "language": "en", "genre_language": { "recipe": "es" } }
```

Edit it with `/take-notes --genre-lang recipe es`, drop it with `uv run skills/take-notes/scripts/languages.py --unset recipe`, or say "escribe las recetas en español". Notes already written keep their language.

### Tags

Every note is filed under one **primary tag**, plus any extras that apply. The vocabulary lives beside `language` in the same config, and it is **closed**: the skill picks from your list and never invents a tag, so the taxonomy stays yours.

```jsonc
// ~/take-notes/config.json
{ "language": "es", "tags": ["Unknown", "AI", "Investing", "Engineering"] }
```

When nothing fits, or no vocabulary is set, the note lands on `Unknown` without asking you for a tag mid-run.

<p align="center">
<a href="docs/gallery-tags.png"><img src="docs/gallery-tags.png" width="820" alt="Gallery with tags — a chip per tag under the filter bar, and each card's primary tag beside its kind in the card foot"></a>
<br><sub><b>A tagged archive</b> — the primary tag sits beside the kind on each card, and every tag in use gets a chip. The notes are the four real examples; the tags on them are illustrative.</sub>
</p>

The full grammar, for reference:

```sh
/take-notes <url> [more urls…] [focus] [--lang en|es] [--genre <name>]
/take-notes --tags | --add-tag "AI" | --remove-tag "AI" | --retag
/take-notes --theme | --theme "notebook"
```

The second line manages tags instead of writing a note. Edit the list from the skill, or from the CLI when you're already in a terminal:

```sh
/take-notes --tags                  # list it
/take-notes --add-tag "AI"          # add, report, write no note
/take-notes --remove-tag "AI"       # remove

uv run skills/take-notes/scripts/tags.py --add AI --add Investing
uv run skills/take-notes/scripts/tags.py --remove Investing
```

Both edit the same file and leave `language` untouched. `Unknown` is the fallback the skill needs, so it can't be removed.

If you set up the vocabulary after taking notes, `--retag` files the notes on disk against it. It refetches no source and rewrites no prose: it edits the tag row and nothing else.

```sh
/take-notes --retag
```

It reads each note's title and opening, picks only from your vocabulary, and leaves a note that fits nothing on `Unknown`. Notes that already carry a tag you chose are left alone. To file one note by hand, use the script underneath:

```sh
uv run skills/take-notes/scripts/retag.py --list                  # notes + current tags, as JSON
uv run skills/take-notes/scripts/retag.py --set NOTE.html --tag AI --tag Engineering
```

Rebuild the gallery afterwards so the chips match. You can also change one note's tag by re-running `/take-notes` on its source the same day: same file, new tag.

### Export

Both exporters read the rendered notes, so neither needs an agent or costs tokens.

The Markdown copy needs no command: saving a note, or changing its tags, writes `~/take-notes/markdown/<same name>.md`. Point other agents at that folder. Run `--format md` to build the copies of notes you already had. Deleting a note by hand leaves its `.md` behind.

```sh
uv run skills/take-notes/scripts/export.py --format md     # → ~/take-notes/markdown/
uv run skills/take-notes/scripts/export.py --format anki   # → ~/take-notes/take-notes.txt
```

- **`md`**: one Markdown file per note with YAML frontmatter. Drop the folder into an Obsidian vault, or import it into Notion. Timestamp links survive as real Markdown links, and the note's tags land in the frontmatter `tags:` list, which is what Obsidian's tag pane reads.
- **`anki`**: a tab-separated deck file. Cards come from *Key points* (claim → detail), *Concepts* (term → definition), and the one takeaway. The note's tags join the card kind in the tags column, so a deck filters by topic too. Import with **File → Import** and leave *Allow HTML in fields* on.

## Install

Works in **any [Agent Skills](https://agentskills.io)-compatible tool**: Claude Code, Codex, Cursor, OpenCode, Gemini CLI, and any other host that reads the standard `SKILL.md`, with no per-tool variants. Every script is stdlib-only Python run through `uv`, so there is nothing to `pip install`.

**Claude Code** (auto-updates via the marketplace):

```text
/plugin marketplace add davertor/take-notes
/plugin install take-notes@take-notes
```

Use this route if you have Claude Code: it is the only one that auto-updates. The two options below cover the other tools and editing the skill yourself. Neither auto-updates: re-run the install, or `git pull`, for the latest.

### Option A — clone + symlink, for tinkering

```sh
git clone https://github.com/davertor/take-notes
cd take-notes
./link-skill.sh              # every tool
AGENT=claude ./link-skill.sh # one tool only
```

[`link-skill.sh`](link-skill.sh) symlinks `skills/take-notes` into each tool's skills directory (`claude`, `codex`, `cursor`, `opencode`, `gemini`, `agents`). It is idempotent and replaces anything already at a target. You get a real checkout: edit `skills/take-notes/` directly, or `git pull` for upstream changes.

### Option B — the skills CLI

**Codex, Cursor, OpenCode, Gemini CLI**, or any other [Agent Skills](https://agentskills.io) host:

```sh
npx skills add davertor/take-notes -g                  # install for your user
npx skills add davertor/take-notes -g -a claude-code   # one agent only
```

**Pass `-g`** to install into your user directories. Without it, `add` installs into the current project folder. Update with `npx skills update take-notes`.

### Prerequisites

| | |
|---|---|
| [**uv**](https://docs.astral.sh/uv/) | runs the scripts; provisions its own Python, no separate install |
| **yt-dlp + ffmpeg** | video sources only; `scripts/setup.py` installs them via Homebrew on macOS |
| **Transcription** | only for videos without captions: a Groq, OpenRouter or OpenAI key in `~/take-notes/.env`, or Parakeet on an Apple Silicon Mac after `/take-notes --transcription local` |

Web articles need none of the above, because that path uses the agent's fetch tool. Google Slides needs only `uv`: the deck reader is standard library and needs no API key.

Every install route gives you `/take-notes`. The Claude Code plugin also registers it as `/take-notes:take-notes`, which you need only if another command already uses the bare name.

## Gallery

Notes pile up. `scripts/gallery.py` reads whatever is in `~/take-notes/html_reports/`, writes `~/take-notes/gallery.html` and opens it. The gallery has a card per note, newest first, with a poster for videos and a filing plate for articles, and a filter box (`/` focuses it, `Esc` clears it).

Under the filter bar is a chip per [tag](#tags) in use: click one to narrow the grid to that tag, click it again to clear. Chip and text filter combine.

<p align="center">
<a href="docs/gallery.png"><img src="docs/gallery.png" width="820" alt="Gallery — a grid of note cards, a poster for the video note and numbered filing plates for the articles, above a filter bar"></a>
<br><sub><b>The gallery</b> — the four notes in <a href="docs/examples"><code>docs/examples/</code></a>, every one of them real output. Clone the repo and open any of them to see a note in full.</sub>
</p>

```sh
uv run ~/.claude/skills/take-notes/scripts/gallery.py   # or your checkout path
```

Worth an alias, since you'll run it more than once:

```sh
alias notes='uv run ~/.claude/skills/take-notes/scripts/gallery.py'
```

It's a **plain script, not a skill**: building an index of files on disk needs no model, so no agent runs and no tokens are spent. Re-run it after taking notes. It rebuilds from scratch every time, so a note you delete by hand drops out of it.

Flags: `--no-open`, `--notes-dir`, `--out`, `--lang en|es` (defaults to the `language` in `~/take-notes/config.json`).

Building the gallery also checks for a newer release and says so in the footer if your copy is behind. The clone and `npx skills` routes don't auto-update, and a stale copy has no other symptom. The check reads one small file from GitHub and stays quiet on any failure, so being offline changes nothing. Set `TAKE_NOTES_NO_UPDATE_CHECK=1` to skip it.

## Credits

Issues and pull requests are welcome. **[CONTRIBUTING.md](CONTRIBUTING.md)** has the setup, the self-checks, and the things that are easy to trip over. The most useful issue you can open is a source it handled badly, with the URL. Released changes are logged in [CHANGELOG.md](CHANGELOG.md).

- [bradautomates/claude-video](https://github.com/bradautomates/claude-video) by Bradley Bonanno (MIT).

## Star this repo

If a note from this saved you rewatching an hour of video to find the one thing you needed, a star costs you nothing and is how the next person finds it. ⭐
