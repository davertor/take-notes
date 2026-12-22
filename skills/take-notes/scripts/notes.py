#!/usr/bin/env -S uv run --script
"""Read rendered notes back out of ~/take-notes/html_reports.

The one place that knows how to parse a note. Nothing here writes anything —
`gallery.py` lays these out as cards, `export.py` converts them to Markdown and
flashcards, and both read through this module so the scraping rules live once.

A note is its own database: the masthead classes (`.poster`, `.kicker`,
`.meta`, `.watch`, `.tag`) and the flat `<h2>`-delimited body are the contract
with assets/template.html, assets/article-template.html, and SKILL.md's
"Keep the HTML plain" rule. Break one and this module's --selftest fails,
which is the point.

It also owns `~/take-notes/config.json`, the one file the user edits by hand:
the note language, the manual tag vocabulary, the theme and the transcription
backend. API keys never go here: they are in ~/take-notes/.env. One reader, so
gallery.py and tags.py cannot disagree about what a malformed config means.
"""
from __future__ import annotations

import html
import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path


NOTES_DIR = Path.home() / "take-notes" / "html_reports"
CONFIG_FILE = Path.home() / "take-notes" / "config.json"

EXCERPT_CHARS = 190

# The tag every note falls back to. The vocabulary is curated by hand, so the
# agent needs an escape hatch it can always reach for without inventing one.
DEFAULT_TAG = "Unknown"

DATE_PREFIX = re.compile(r"^(\d{4}-\d{2}-\d{2})-")
TAGS = re.compile(r"<[^>]+>")
TAG_ROW = re.compile(r'<p class="tags">(.*?)</p>', re.DOTALL)
TAG_SPAN = re.compile(r'<span class="tag([^"]*)">(.*?)</span>', re.DOTALL)
SOURCE_ROW = re.compile(r'<p class="sources">(.*?)</p>', re.DOTALL)
SOURCE_LINK = re.compile(r'<a href="([^"]*)"[^>]*>(.*?)</a>', re.DOTALL)

# Section headings, both languages. SKILL.md fixes the English names and their
# Spanish equivalents; matching on words rather than exact strings keeps a note
# readable even when the agent titled a section slightly differently.
SECTION_WORDS = {
    "takeaway": r"\b(takeaway|conclusion|conclusi[oó]n|idea clave|lo esencial)\b",
    "key_points": r"\b(key points|puntos clave|claves)\b",
    "concepts": r"\b(concepts|conceptos|glosario|glossary)\b",
    "outline": r"\b(outline|contents|esquema|guion|gui[oó]n|indice|[ií]ndice|contenido)\b",
}


@dataclass(frozen=True)
class Note:
    """One rendered note, as much of it as a reader of the archive needs."""

    path: Path
    title: str
    byline: str
    detail: str
    excerpt: str
    thumbnail: str
    source: str
    date: str
    kind: str  # "video" | "article"
    tag: str = ""                     # primary tag, the one a card shows
    tags: tuple[str, ...] = ()        # every tag, primary first
    genre: str = "offprint"           # the content shape; offprint when unmarked
    # The companions a combined note was built from, as (label, url) in the
    # order they were rendered. `source` above stays the primary one; these are
    # the rest, and without them a note that combined a talk and its deck
    # exports as though the deck had never been read.
    sources: tuple[tuple[str, str], ...] = ()
    # The values on a recipe's card (category, times, setup…), so the shelf can
    # be searched by them. By position, not label: labels follow the language.
    card: tuple[str, ...] = ()


def read_config(path: Path | None = None) -> dict:
    """`~/take-notes/config.json` as a dict; `{}` when absent or malformed.

    Tolerant on purpose: a hand-edited file with a stray comma must never stop
    a note from being written. Every caller has a working default.
    """
    try:
        value = json.loads((path or CONFIG_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


LANGUAGES = ("en", "es")


def configured_language(config: dict | None = None, genre: str | None = None) -> str | None:
    """The language the config names for `genre`, else its `language`, else None.

    `genre_language` maps a genre name to `en` or `es` and outranks the global
    `language`, which may also be "ask". Anything else, a stray value or a
    non-object, is ignored rather than an error: the caller falls back.
    """
    config = read_config() if config is None else config
    per_genre = config.get("genre_language")
    if genre and isinstance(per_genre, dict) and per_genre.get(genre) in LANGUAGES:
        return per_genre[genre]
    value = config.get("language")
    return value if value in (*LANGUAGES, "ask") else None


def configured_tags(config: dict | None = None) -> list[str]:
    """The manual tag vocabulary, with DEFAULT_TAG guaranteed first.

    Closed by design — the note-writing skill picks from this list and never
    invents a tag, so the taxonomy stays the user's rather than the model's.
    """
    raw = (read_config() if config is None else config).get("tags")
    names = [t.strip() for t in raw if isinstance(t, str) and t.strip()] if isinstance(raw, list) else []
    seen = {DEFAULT_TAG.casefold()}
    vocabulary = [DEFAULT_TAG]
    for name in names:
        if name.casefold() not in seen:
            seen.add(name.casefold())
            vocabulary.append(name)
    return vocabulary


def text_of(fragment: str) -> str:
    """Inner HTML to plain collapsed text."""
    return re.sub(r"\s+", " ", html.unescape(TAGS.sub(" ", fragment))).strip()


def fold(text: str) -> str:
    """Lowercase and strip accents, exactly as the gallery template's filter JS
    does — the two must agree or typing "andres" misses "Andrés"."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def length_of(detail: str) -> str:
    """The one scannable number in a meta line: "11 min", "6 min read", "1 h 15 min"."""
    for part in (p.strip() for p in detail.split("·")):
        if re.search(r"\d+\s*(min|h)\b", part):
            return part
    return ""


def find(pattern: str, doc: str) -> str:
    match = re.search(pattern, doc, re.DOTALL)
    return match.group(1) if match else ""


def attr(pattern: str, doc: str) -> str:
    """Attribute value, decoded — a note's URLs carry `&amp;` in the file and
    would be double-escaped when written back out."""
    return html.unescape(find(pattern, doc))


def body_html(doc: str) -> str:
    """Everything between <article id="body"> and </article>."""
    return find(r'<article id="body">(.*?)</article>', doc)


def parse_sections(doc: str) -> list[tuple[str, str]]:
    """The note body as (heading, inner HTML) pairs, in document order.

    The body is a flat run of <h2>-delimited prose — SKILL.md's plain-HTML
    contract — so splitting on <h2> is the whole job. This mirrors what the
    note templates' own JS does at runtime to build sections; doing it in
    Python here means exporters see the same structure a reader does.
    """
    body = body_html(doc)
    if not body:
        return []
    parts = re.split(r"<h2[^>]*>(.*?)</h2>", body, flags=re.DOTALL)
    # re.split with one group yields [before, heading, chunk, heading, chunk...].
    return [
        (text_of(parts[i]), parts[i + 1].strip())
        for i in range(1, len(parts) - 1, 2)
    ]


def find_section(doc: str, kind: str) -> tuple[str, str]:
    """(heading, inner HTML) of the first section whose heading matches `kind`.

    The heading comes back as the note wrote it, so callers can reuse the
    note's own wording instead of hardcoding an English label onto a Spanish
    note.
    """
    pattern = SECTION_WORDS[kind]
    for heading, inner in parse_sections(doc):
        if re.search(pattern, heading, re.IGNORECASE):
            return heading, inner
    return "", ""


def section(doc: str, kind: str) -> str:
    """The inner HTML of the first section whose heading matches `kind`."""
    return find_section(doc, kind)[1]


def list_pairs(fragment: str) -> list[tuple[str, str]]:
    """`<li><strong>term</strong> — definition</li>` items as (term, definition).

    The shape SKILL.md mandates for Key points and Concepts alike. An item with
    no <strong> is returned whole as the term with an empty definition rather
    than dropped — a malformed bullet is still information.
    """
    pairs: list[tuple[str, str]] = []
    for item in re.findall(r"<li[^>]*>(.*?)</li>", fragment, re.DOTALL):
        match = re.search(r"<strong[^>]*>(.*?)</strong>(.*)", item, re.DOTALL)
        if not match:
            whole = text_of(item)
            if whole:
                pairs.append((whole, ""))
            continue
        term = text_of(match.group(1))
        rest = text_of(match.group(2))
        # Strip the em dash SKILL.md puts between the two halves.
        rest = re.sub(r"^[—–-]\s*", "", rest).strip()
        if term:
            pairs.append((term, rest))
    return pairs


def excerpt_of(doc: str) -> str:
    """First paragraph of the note body, trimmed on a word boundary."""
    text = text_of(find(r"<p[^>]*>(.*?)</p>", body_html(doc)))
    if len(text) <= EXCERPT_CHARS:
        return text
    cut = text[:EXCERPT_CHARS]
    head, _, _ = cut.rpartition(" ")
    return (head or cut).rstrip(",;:.—- ") + "…"


def parse_tags(doc: str) -> tuple[str, tuple[str, ...]]:
    """The rail's tag row as (primary, all tags with primary first).

    The primary is the span carrying `is-primary`, falling back to document
    order. A note written before tags existed has no row at all and comes back
    as ("", ()) rather than a guessed tag — the gallery decides what an
    untagged note is filed under, not the parser.
    """
    row = TAG_ROW.search(doc)
    if not row:
        return "", ()
    found = [(cls, text_of(inner)) for cls, inner in TAG_SPAN.findall(row.group(1))]
    names = [name for _, name in found if name]
    if not names:
        return "", ()
    primary = next((name for cls, name in found if "is-primary" in cls and name), names[0])
    return primary, (primary, *[n for n in names if n != primary])


def parse_sources(doc: str) -> tuple[tuple[str, str], ...]:
    """The companion sources, as (label, url), in the order they were written.

    Empty for the notes that combined nothing, which is most of them. The row
    deliberately carries no `class="watch"`, so the primary source parsed above
    can never be confused with one of these.
    """
    row = SOURCE_ROW.search(doc)
    if not row:
        return ()
    return tuple(
        (label, html.unescape(url))
        for url, inner in SOURCE_LINK.findall(row.group(1))
        if (label := text_of(inner)) and url
    )


def parse_card(doc: str) -> tuple[str, ...]:
    """The values of the note's `dl.facts`, without the agent-fill marks."""
    facts = find(r'<dl class="facts">(.*?)</dl>', body_html(doc))
    facts = re.sub(r'<span class="auto"[^>]*>.*?</span>', "", facts, flags=re.DOTALL)
    values = (text_of(v) for v in re.findall(r"<dd[^>]*>(.*?)</dd>", facts, re.DOTALL))
    return tuple(v for v in values if v)


def parse_note(path: Path, doc: str) -> Note:
    """Pull the masthead back out of a rendered note."""
    poster = attr(r'<a class="poster" href="([^"]*)"', doc)
    kicker = text_of(find(r'<span class="kicker">(.*?)</span>', doc))
    meta = text_of(find(r'<p class="meta">(.*?)</p>', doc))

    if kicker:  # article: byline lives in the kicker, meta is date · reading time
        byline, detail = kicker, meta
    else:       # video: meta leads with the (linked) channel
        byline, _, detail = (part.strip() for part in meta.partition("·"))

    date_match = DATE_PREFIX.match(path.name)
    tag, tags = parse_tags(doc)
    return Note(
        path=path,
        title=text_of(find(r"<title>(.*?)</title>", doc)) or path.stem,
        byline=byline,
        detail=detail,
        excerpt=excerpt_of(doc),
        thumbnail=attr(r'<a class="poster".*?<img src="([^"]*)"', doc),
        source=poster or attr(r'<a class="watch" href="([^"]*)"', doc),
        date=date_match.group(1) if date_match else "",
        kind="video" if poster else "article",
        tag=tag,
        tags=tags,
        # Declared on <html> by every template; a note written before genres
        # existed carries no attribute and is, by construction, an offprint. A
        # user's genre name is a slug, so digits and hyphens are allowed.
        genre=attr(r'<html[^>]*\sdata-genre="([a-z0-9-]+)"', doc) or "offprint",
        sources=parse_sources(doc),
        card=parse_card(doc),
    )


def read(path: Path) -> tuple[Note, str] | None:
    """A note and its raw document, or None when the file cannot be read."""
    try:
        doc = path.read_text(encoding="utf-8")
    except OSError:
        return None
    return parse_note(path, doc), doc


def collect(notes_dir: Path) -> list[Note]:
    """Every note in the directory, newest first."""
    notes = [pair[0] for path in notes_dir.glob("*.html") if (pair := read(path))]
    # Filename date first, mtime as the tiebreak for same-day notes.
    return sorted(notes, key=lambda n: (n.date, n.path.stat().st_mtime), reverse=True)


def _selftest() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import render  # the documents this module parses are render.py's output

    notes_dir = Path("/tmp/take-notes/html_reports")

    video_doc = render.build_video_document(
        "5 > 3 & rising",
        "<h2>Executive summary</h2><p>A &amp; B argue that markets rise.</p>",
        byline="La Pizarra",
        channel_url="https://youtube.com/@x",
        span="11 min",
        url="https://youtu.be/abc123",
        video_id="abc123",
        views="13.2K views",
        today="2026-01-01",
    )
    video = parse_note(notes_dir / "2026-08-18-rising.html", video_doc)
    assert video.kind == "video"
    assert video.title == "5 > 3 & rising", video.title
    assert video.byline == "La Pizarra", video.byline
    assert video.detail == "11 min · 13.2K views", video.detail
    assert video.thumbnail == "https://i.ytimg.com/vi/abc123/hqdefault.jpg"
    assert video.source == "https://youtu.be/abc123"
    assert video.date == "2026-08-18"
    assert video.excerpt == "A & B argue that markets rise."

    article_doc = render.build_article_document(
        "Título ñ",
        "<h2>Executive summary</h2><p>" + ("palabra " * 80) + "</p>",
        byline="Sitio & Co",
        span="Jan 1, 2026",
        url="https://x.test/?a=1&b=2",
        today="2026-01-01",
    )
    article = parse_note(notes_dir / "2026-08-01-titulo.html", article_doc)
    assert article.kind == "article"
    assert article.byline == "Sitio & Co", article.byline
    assert article.detail.startswith("Jan 1, 2026 ·"), article.detail
    assert article.thumbnail == ""
    assert article.source == "https://x.test/?a=1&b=2"
    assert len(article.excerpt) <= EXCERPT_CHARS + 1 and article.excerpt.endswith("…")

    # A note with no masthead at all must degrade, not explode.
    bare = parse_note(notes_dir / "stray.html", "<html><body><p>hi</p></body></html>")
    assert bare.title == "stray" and bare.kind == "article" and bare.date == ""
    assert (bare.tag, bare.tags) == ("", ()), "a note written before tags existed still parses"

    # Companion sources: every one of them comes back, not just the first, and
    # the primary is never mistaken for one. A note that combined nothing has
    # none — which is every note written before combining existed.
    assert video.sources == () and article.sources == () and bare.sources == ()
    combined_doc = render.build_article_document(
        "Combined",
        "<h2>Executive summary</h2><p>ok</p>",
        byline="Sitio", span="Jan 1, 2026", url="https://primary.test/talk",
        sources=[("Slides", "https://deck.test/d/1?a=1&b=2"), ("Repo", "https://github.test/r")],
        today="2026-01-01",
    )
    combined = parse_note(notes_dir / "2026-08-03-combined.html", combined_doc)
    assert combined.sources == (
        ("Slides", "https://deck.test/d/1?a=1&b=2"),
        ("Repo", "https://github.test/r"),
    ), combined.sources
    assert combined.source == "https://primary.test/talk", "the primary stays the primary"

    # Genre: declared on <html> by the genre templates, offprint when absent —
    # which is every note written before genres existed. Kind still comes from
    # the poster, so a video recipe is both a video and a recipe.
    assert video.genre == "offprint" and article.genre == "offprint" and bare.genre == "offprint"
    guide_doc = render.build_genre_document(
        "fieldguide", "Guide",
        '<h2>Executive summary</h2><p>Compared.</p><h2>Entries</h2>'
        '<section class="entry"><h3>A</h3></section><section class="entry"><h3>B</h3></section>',
        byline="Sitio", span="Jan 1, 2026", url="https://x.test/g", today="2026-01-01",
    )
    guide = parse_note(notes_dir / "2026-08-02-guide.html", guide_doc)
    assert guide.genre == "fieldguide" and guide.kind == "article" and guide.byline == "Sitio"
    assert guide.excerpt == "Compared." and guide.source == "https://x.test/g"
    assert "<h3>B</h3>" in body_html(guide_doc), (
        "entries are <section>s: an <article> inside #body would end the body at its first close tag"
    )
    recipe_doc = render.build_genre_document(
        "recipe", "Dish", "<h2>Description</h2><p>A dish.</p>",
        byline="Chef", channel_url="https://youtube.com/@c", span="9 min",
        url="https://youtu.be/abc123", video_id="abc123", today="2026-01-01",
    )
    recipe = parse_note(notes_dir / "2026-08-03-dish.html", recipe_doc)
    assert recipe.genre == "recipe" and recipe.kind == "video", (recipe.genre, recipe.kind)
    assert recipe.byline == "Chef" and recipe.detail == "9 min", (recipe.byline, recipe.detail)
    assert recipe.thumbnail == "https://i.ytimg.com/vi/abc123/hqdefault.jpg"
    carded = parse_note(notes_dir / "2026-08-03-dish.html", render.build_genre_document(
        "recipe", "Dish", '<h2>Card</h2><dl class="facts"><dt>Category</dt><dd>Main</dd>'
        '<dt>Total time</dt><dd>45 min <span class="auto" title="typical">✦</span></dd></dl>',
        url="https://youtu.be/abc123", video_id="abc123", today="2026-01-01",
    ))
    assert carded.card == ("Main", "45 min"), carded.card
    assert recipe.card == (), "no card, nothing to search by"
    cover = "data:image/jpeg;base64,/9j/4AAQSkZJRg+/=="
    covered = parse_note(notes_dir / "2026-08-03-dish.html", render.build_genre_document(
        "recipe", "Dish", "<h2>Description</h2><p>A dish.</p>",
        url="https://youtu.be/abc123", video_id="abc123", thumbnail=cover, today="2026-01-01",
    ))
    assert covered.thumbnail == cover, "an embedded cover reaches the gallery card intact"

    # Tags round-trip: the primary is the is-primary span, extras follow in
    # document order, and both templates carry the row.
    tagged = parse_note(
        notes_dir / "2026-08-18-tagged.html",
        render.build_article_document(
            "Tagged", "<h2>Executive summary</h2><p>ok</p>",
            byline="S", url="https://x.test", tags=["AI", "Engineering"], today="2026-01-01",
        ),
    )
    assert tagged.tag == "AI", tagged.tag
    assert tagged.tags == ("AI", "Engineering"), tagged.tags
    assert video.tag == "" and video.tags == (), (
        "an untagged render carries no tag row (see render.tags_html) and so parses as untagged"
    )
    assert parse_tags('<p class="tags"><span class="tag">R &amp; D</span></p>') == ("R & D", ("R & D",)), (
        "entities decode, and document order stands in for a missing is-primary"
    )
    assert parse_tags("<p>no tag row</p>") == ("", ())

    # Config: tolerant read, vocabulary always led by DEFAULT_TAG.
    assert read_config(Path("/tmp/take-notes/does-not-exist.json")) == {}
    assert configured_tags({}) == [DEFAULT_TAG]
    assert configured_tags({"tags": "AI"}) == [DEFAULT_TAG], "a non-list `tags` is ignored, not fatal"
    assert configured_tags({"tags": ["AI", " ", "Investing"]}) == [DEFAULT_TAG, "AI", "Investing"]
    assert configured_tags({"tags": ["AI", "ai", DEFAULT_TAG]}) == [DEFAULT_TAG, "AI"], (
        "case-insensitive dedupe, and DEFAULT_TAG is never listed twice"
    )

    assert length_of("11 min · 16 ago 2026 · 13.2K visualizaciones") == "11 min"
    assert length_of("Jan 1, 2026 · 6 min read") == "6 min read"
    assert length_of("1 h 15 min · 2026") == "1 h 15 min"
    assert length_of("Jan 1, 2026") == ""
    assert fold("La Pizarra de Andrés") == "la pizarra de andres"

    # Sections: split on <h2>, both languages, and the <li><strong>x</strong> — y shape.
    sectioned = render.build_article_document(
        "Sections",
        "<h2>Executive summary</h2><p>intro</p>"
        "<h2>The one takeaway</h2><p><strong>Big idea.</strong></p>"
        "<h2>Key points</h2><ul>"
        "<li><strong>Claim &amp; co</strong> — the detail</li>"
        "<li><strong>Second</strong> – en dash works too</li>"
        "<li>no strong at all</li></ul>"
        "<h2>Concepts</h2><ul><li><strong>term</strong> — definition</li></ul>",
        byline="S", url="https://x.test", today="2026-01-01",
    )
    headings = [h for h, _ in parse_sections(sectioned)]
    assert headings == ["Executive summary", "The one takeaway", "Key points", "Concepts"], headings
    assert "Big idea." in text_of(section(sectioned, "takeaway"))
    points = list_pairs(section(sectioned, "key_points"))
    assert points[0] == ("Claim & co", "the detail"), points[0]
    assert points[1] == ("Second", "en dash works too"), points[1]
    assert points[2] == ("no strong at all", ""), points[2]
    assert list_pairs(section(sectioned, "concepts")) == [("term", "definition")]
    assert section(sectioned, "outline") == "", "absent section returns empty, never raises"

    spanish = render.build_article_document(
        "Secciones",
        "<h2>Resumen ejecutivo</h2><p>hola</p>"
        "<h2>Puntos clave</h2><ul><li><strong>Afirmación</strong> — el detalle</li></ul>"
        "<h2>Conceptos</h2><ul><li><strong>término</strong> — definición</li></ul>",
        byline="S", url="https://x.test", lang="es", today="2026-01-01",
    )
    assert list_pairs(section(spanish, "key_points")) == [("Afirmación", "el detalle")]
    assert list_pairs(section(spanish, "concepts")) == [("término", "definición")]

    assert parse_sections("<html><body><p>no body div</p></body></html>") == []

    print("selftest: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(_selftest() if "--selftest" in sys.argv else 0)
