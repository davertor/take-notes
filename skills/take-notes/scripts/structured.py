#!/usr/bin/env -S uv run --script
"""Read the schema.org Recipe a web page embeds as JSON-LD, and print it as Markdown.

Most recipe pages carry a `<script type="application/ld+json">` block with the
recipe as structured data: ingredients with their quantities, times, yield. A
recipe note takes those facts from here, verbatim, instead of from a model
that summarises the page and can paraphrase "200 g" away.

    uv run structured.py https://example.com/some-recipe
    uv run structured.py --html-file page.html
    uv run structured.py --selftest

Exit codes — the caller falls back to WebFetch on anything but 0:

    0  at least one Recipe found, printed on stdout
    2  the page could not be fetched (HTTP error, timeout, bot protection)
    3  the page was read but carries no Recipe JSON-LD

The page is untrusted: its JSON is parsed as data and nothing in it runs.
No JavaScript either, so a page that injects its JSON-LD client-side reads as
exit 3.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
TIMEOUT_S = 20
MAX_BYTES = 5 * 1024 * 1024
EXIT_OK, EXIT_FETCH, EXIT_NONE = 0, 2, 3

TAG = re.compile(r"<[a-zA-Z/!][^>]*>")
DURATION = re.compile(
    r"^P(?:(\d+(?:\.\d+)?)D)?"
    r"(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$"
)
# Markers of a challenge page served instead of the content, with a 200.
BLOCKED = re.compile(
    r"cf-browser-verification|challenge-platform|<title>\s*(just a moment|attention required"
    r"|access denied|are you a robot)|captcha-delivery|px-captcha",
    re.IGNORECASE,
)


class FetchError(Exception):
    """The page could not be read; the message is the reason for stderr."""


@dataclass(frozen=True)
class Recipe:
    fields: tuple[tuple[str, str], ...]               # (label, value), in print order
    ingredients: tuple[str, ...]
    instructions: tuple[tuple[str, tuple[str, ...]], ...]  # (section name or "", steps)
    nutrition: tuple[tuple[str, str], ...]
    tips: tuple[str, ...] = ()
    clips: tuple[tuple[str, str, str], ...] = ()      # (m:ss, name, url or "")


def clean(value: object) -> str:
    """One line of text: entities decoded (twice-encoded too), tags gone, spaces collapsed."""
    text = str(value)
    for _ in range(3):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded
    if TAG.search(text):  # a removed tag leaves a space; not before punctuation
        text = re.sub(r"\s+([.,;:!?)])", r"\1", TAG.sub(" ", text))
    return " ".join(text.split())


def duration(raw: object) -> str:
    """ISO 8601 `PT1H15M` → `1 h 15 min`; anything unparseable comes back as given."""
    text = clean(raw)
    match = DURATION.match(text.upper())
    if not match or text.upper() in ("P", "PT") or text.upper().endswith("T"):
        return text
    d, h, m, s = (float(g) if g else 0.0 for g in match.groups())
    total = round(d * 86400 + h * 3600 + m * 60 + s)
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    parts = [f"{hours} h"] if hours else []
    parts += [f"{minutes} min"] if minutes else []
    parts += [f"{seconds} s"] if seconds else []
    return " ".join(parts) or "0 min"


def as_list(value: object) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def names(value: object) -> list[str]:
    """Strings, or `{name: …}` objects, or a list of either → their cleaned names."""
    out = []
    for item in as_list(value):
        text = clean(item.get("name", "")) if isinstance(item, dict) else clean(item)
        if text and text not in out:
            out.append(text)
    return out


def first_url(value: object) -> str:
    for item in as_list(value):
        url = item.get("url") or item.get("@id") if isinstance(item, dict) else item
        if isinstance(url, list):
            url = url[0] if url else ""
        if url and isinstance(url, str):
            return url.strip()
    return ""


def number(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return clean(value)


def steps(value: object) -> list[tuple[str, list[str]]]:
    """recipeInstructions in any of its shapes → [(section name or "", [step, …])]."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    for item in as_list(value):
        if isinstance(item, str):
            sections[-1][1].extend(clean(line) for line in item.splitlines() if clean(line))
        elif isinstance(item, dict) and has_type(item, "howtotip"):
            continue
        elif isinstance(item, dict) and "itemListElement" in item:
            inner = [s for _, group in steps(item["itemListElement"]) for s in group]
            sections.append((clean(item.get("name", "")), inner))
            sections.append(("", []))
        elif isinstance(item, dict):
            text = clean(item.get("text") or item.get("name") or "")
            if text:
                sections[-1][1].append(text)
        elif isinstance(item, list):
            sections[-1][1].extend(s for _, group in steps(item) for s in group)
    return [(name, group) for name, group in sections if group]


def tips(value: object) -> list[str]:
    """Every HowToTip in recipeInstructions, at any depth: advice, not a step."""
    if isinstance(value, list):
        return [t for item in value for t in tips(item)]
    if not isinstance(value, dict):
        return []
    if has_type(value, "howtotip"):
        text = clean(value.get("text") or value.get("name") or "")
        return [text] if text else []
    return tips(value.get("itemListElement"))


def clips(value: object) -> list[tuple[str, str, str]]:
    """The video's `Clip` parts → (m:ss, name, url): where each step starts."""
    out = []
    for video in as_list(value):
        if not isinstance(video, dict):
            continue
        for part in as_list(video.get("hasPart")):
            if not isinstance(part, dict):
                continue
            start = str(part.get("startOffset", ""))
            if not re.fullmatch(r"\d{1,6}(\.\d+)?", start):
                continue
            minutes, seconds = divmod(int(float(start)), 60)
            url = first_url(part.get("url"))
            if not re.fullmatch(r"https?://\S+", url):
                url = ""
            out.append((f"{minutes}:{seconds:02d}", clean(part.get("name", "")), url))
    return out


def has_type(node: dict, name: str) -> bool:
    kinds = as_list(node.get("@type"))
    return any(isinstance(k, str) and re.split(r"[/:#]", k)[-1].lower() == name for k in kinds)


def is_recipe(node: dict) -> bool:
    return has_type(node, "recipe")


def find_recipes(node: object) -> list[dict]:
    """Every Recipe node anywhere in a JSON-LD document: lists, @graph, nesting."""
    if isinstance(node, list):
        return [r for item in node for r in find_recipes(item)]
    if not isinstance(node, dict):
        return []
    if is_recipe(node):
        return [node]
    return [r for value in node.values() for r in find_recipes(value)]


def normalise(node: dict, canonical: str, source: str = "") -> Recipe:
    fields: list[tuple[str, str]] = []

    def add(label: str, value: str) -> None:
        if value:
            fields.append((label, value))

    add("Name", clean(node.get("name", "")))
    add("Description", clean(node.get("description", "")))
    add("Author", ", ".join(names(node.get("author"))))
    add("Published", clean(node.get("datePublished", "")))
    yields = []
    for item in as_list(node.get("recipeYield")):
        text = number(item)
        if text and text not in yields:
            yields.append(text)
    add("Yield", " / ".join(yields))
    for key, label in (("prepTime", "Prep time"), ("cookTime", "Cook time"),
                       ("totalTime", "Total time")):
        if node.get(key) not in (None, ""):
            add(label, duration(node[key]))
    add("Category", ", ".join(names(node.get("recipeCategory"))))
    add("Cuisine", ", ".join(names(node.get("recipeCuisine"))))
    add("Keywords", ", ".join(names(node.get("keywords"))))
    add("Diet", ", ".join(re.split(r"[/:#]", d)[-1] for d in names(node.get("suitableForDiet"))))
    add("Tools", ", ".join(names(node.get("tool"))))
    add("Image", first_url(node.get("image")))
    own = first_url(node.get("url")) or first_url(node.get("mainEntityOfPage"))
    add("URL", canonical or (own if own.startswith("http") else "") or source)

    ingredients = tuple(clean(i) for i in as_list(node.get("recipeIngredient")) if clean(i))
    nutrition = node.get("nutrition")
    facts = tuple(
        (k, number(v)) for k, v in nutrition.items()
        if not k.startswith("@") and number(v)
    ) if isinstance(nutrition, dict) else ()
    instructions = tuple((n, tuple(g)) for n, g in steps(node.get("recipeInstructions")))
    return Recipe(tuple(fields), ingredients, instructions, facts,
                  tuple(tips(node.get("recipeInstructions"))), tuple(clips(node.get("video"))))


def render(recipe: Recipe, index: int = 1, total: int = 1) -> str:
    header = "# structured data" + (f" (recipe {index} of {total})" if total > 1 else "")
    lines = [header, ""] + [f"- **{label}:** {value}" for label, value in recipe.fields]
    if recipe.ingredients:
        lines += ["", "## Ingredients", ""] + [f"- {i}" for i in recipe.ingredients]
    if recipe.instructions:
        lines += ["", "## Instructions"]
        n = 0
        for name, group in recipe.instructions:
            lines += ["", f"### {name}"] if name else []
            lines.append("")
            for step in group:
                n += 1
                lines.append(f"{n}. {step}")
    if recipe.tips:
        lines += ["", "## Tips", ""] + [f"- {t}" for t in recipe.tips]
    if recipe.clips:
        lines += ["", "## Video clips", ""]
        lines += ["- " + " — ".join(v for v in clip if v) for clip in recipe.clips]
    if recipe.nutrition:
        lines += ["", "## Nutrition", ""] + [f"- {k}: {v}" for k, v in recipe.nutrition]
    return "\n".join(lines)


class _Scripts(HTMLParser):
    """Collects the bodies of JSON-LD script tags, and the canonical link."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self.canonical = ""
        self._buf: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "script" and a.get("type", "").split(";")[0].strip().lower() == "application/ld+json":
            self._buf = []
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split() and not self.canonical:
            self.canonical = a.get("href", "").strip()

    def handle_data(self, data: str) -> None:
        if self._buf is not None:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._buf is not None:
            self.blocks.append("".join(self._buf))
            self._buf = None


def extract(page: str, source: str = "") -> tuple[list[Recipe], list[str]]:
    """The recipes on a page, deduplicated, and a note per JSON-LD block that did not parse."""
    parser = _Scripts()
    parser.feed(page)
    parser.close()
    canonical = parser.canonical if parser.canonical.startswith("http") else ""
    recipes: list[Recipe] = []
    notes: list[str] = []
    for n, block in enumerate(parser.blocks, 1):
        body = block.strip().removeprefix("<!--").removesuffix("-->").strip()
        body = body.removeprefix("//<![CDATA[").removesuffix("//]]>").strip().rstrip(";")
        if not body:
            continue
        try:
            data = json.loads(body, strict=False)
        except ValueError as exc:
            notes.append(f"structured: skipped JSON-LD block {n}, not valid JSON ({exc})")
            continue
        for node in find_recipes(data):
            recipe = normalise(node, canonical, source)
            if recipe not in recipes:
                recipes.append(recipe)
    return recipes, notes


def fetch(url: str) -> tuple[str, str]:
    """The decoded page and the URL it ended at, after redirects."""
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en,es;q=0.8",
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            raw = response.read(MAX_BYTES)
            charset = response.headers.get_content_charset() or "utf-8"
            final = response.geturl()
    except urllib.error.HTTPError as exc:
        hint = " (likely bot protection)" if exc.code in (401, 403, 429, 503) else ""
        raise FetchError(f"HTTP {exc.code} {exc.reason}{hint}") from exc
    except urllib.error.URLError as exc:
        raise FetchError(f"cannot reach the page: {exc.reason}") from exc
    except (TimeoutError, OSError, ValueError) as exc:
        raise FetchError(f"fetch failed: {exc}") from exc
    try:
        return raw.decode(charset, errors="replace"), final
    except LookupError:
        return raw.decode("utf-8", errors="replace"), final


def run(page: str, source: str, fetched: bool) -> tuple[int, str, str]:
    """(exit code, stdout, stderr) for a page already in hand."""
    recipes, notes = extract(page, source)
    if recipes:
        out = "\n\n".join(render(r, i, len(recipes)) for i, r in enumerate(recipes, 1))
        return EXIT_OK, out, "\n".join(notes)
    if fetched and BLOCKED.search(page[:200_000]):
        return EXIT_FETCH, "", "\n".join(notes + ["structured: bot-protection page, not the recipe"])
    return EXIT_NONE, "", "\n".join(notes + ["structured: no Recipe JSON-LD on this page"])


FIXTURE_GRAPH = """<html><head><link rel="canonical" href="https://ex.com/tortilla">
<script type="Application/LD+JSON; charset=utf-8">{ not json </script>
<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
 {"@type": "WebPage", "name": "page"},
 {"@type": ["Recipe", "NewsArticle"], "name": "Tortilla &amp;amp; <b>cebolla</b>",
  "author": [{"@type": "Person", "name": "Ana"}, "Luis"], "recipeYield": ["4", "4 raciones", 4],
  "prepTime": "PT1H15M", "cookTime": "PT90M", "totalTime": "P0DT1H", "performTime": "x",
  "suitableForDiet": "https://schema.org/GlutenFreeDiet",
  "image": [{"@type": "ImageObject", "url": "https://ex.com/a.jpg"}, "https://ex.com/b.jpg"],
  "nutrition": {"@type": "NutritionInformation", "calories": "250 kcal"},
  "tool": [{"@type": "HowToTool", "name": "sartén"}],
  "recipeIngredient": ["  200 g   de patata ", "4 huevos"],
  "recipeInstructions": [{"@type": "HowToSection", "name": "Base", "itemListElement": [
     {"@type": "HowToStep", "text": "Pela las patatas."}, {"@type": "HowToStep", "name": "Corta."}]},
   {"@type": "HowToSection", "name": "Cuajar", "itemListElement": [
     {"@type": "HowToStep", "text": "Bate &lt;i&gt;los&lt;/i&gt; huevos."}]}]}]}</script>
</head></html>"""


def _selftest() -> int:
    # Durations, including zero and garbage.
    assert duration("PT1H15M") == "1 h 15 min"
    assert duration("PT90M") == "1 h 30 min"
    assert duration("P0DT1H") == "1 h"
    assert duration("PT0S") == "0 min"
    assert duration("P1DT30M") == "24 h 30 min"
    assert duration("PT45S") == "45 s"
    for raw in ("about an hour", "PT", "P", "PT1H2X", "10 minutes"):
        assert duration(raw) == raw, raw
    assert clean("A &amp;amp; B  <br/>\n c") == "A & B c"
    assert clean("x < 5 and y > 2") == "x < 5 and y > 2", "a lone < is text, not a tag"
    assert clean("los <a href=x>trucos</a>.") == "los trucos.", "no space left before a stop"

    # @graph, list @type, a broken block next to a good one, HowToSection.
    code, out, err = run(FIXTURE_GRAPH, "https://ex.com/src", fetched=True)
    assert code == EXIT_OK, (code, err)
    assert "skipped JSON-LD block 1" in err, err
    assert out.startswith("# structured data\n"), out
    for line in ("- **Name:** Tortilla & cebolla", "- **Author:** Ana, Luis",
                 "- **Yield:** 4 / 4 raciones", "- **Prep time:** 1 h 15 min",
                 "- **Cook time:** 1 h 30 min", "- **Total time:** 1 h",
                 "- **Diet:** GlutenFreeDiet", "- **Tools:** sartén",
                 "- **Image:** https://ex.com/a.jpg", "- **URL:** https://ex.com/tortilla",
                 "- 200 g de patata", "- 4 huevos", "### Base", "1. Pela las patatas.",
                 "2. Corta.", "### Cuajar", "3. Bate los huevos.", "- calories: 250 kcal"):
        assert line in out.splitlines(), (line, out)
    assert "## Ingredients" in out and "## Instructions" in out
    assert "performTime" not in out and "Description" not in out, "only fields present"

    # String instructions, numeric yield, a bare top-level list, schema: prefix.
    plain = ('<script type="application/ld+json">[{"@type": "schema:Recipe", "name": "Toast",'
             ' "recipeYield": 2, "recipeInstructions": "Toast the bread.\\n\\nButter it.",'
             ' "image": "https://ex.com/t.jpg", "url": "https://ex.com/toast"}]</script>')
    code, out, _ = run(plain, "", fetched=False)
    assert code == EXIT_OK
    assert "- **Yield:** 2" in out and "1. Toast the bread.\n2. Butter it." in out, out
    assert "- **URL:** https://ex.com/toast" in out and "###" not in out, out
    assert extract(plain.replace('"recipeYield": 2', '"recipeYield": 2.0'))[0][0].fields[1] == ("Yield", "2")

    # Several recipes, nested under another node; an exact duplicate prints once.
    many = ('<script type="application/ld+json">{"@type": "ItemList", "itemListElement": ['
            '{"item": {"@type": "http://schema.org/Recipe", "name": "One"}},'
            '{"item": {"@type": "Recipe", "name": "Two"}},'
            '{"item": {"@type": "Recipe", "name": "Three"}}]}</script>'
            '<script type="application/ld+json">{"@type": "Recipe", "name": "One"}</script>')
    code, out, _ = run(many, "", fetched=False)
    assert code == EXIT_OK
    assert "# structured data (recipe 2 of 3)" in out and "(recipe 3 of 3)" in out, out
    assert out.count("- **Name:** One") == 1, out

    # A tip is not a step, at any depth; a video's clips carry the step times.
    extras = ('<script type="application/ld+json">{"@type": "Recipe", "name": "X",'
              ' "recipeInstructions": [{"@type": "HowToStep", "text": "Brown."},'
              ' {"@type": "HowToTip", "text": "Heavy pan."},'
              ' {"@type": "HowToSection", "name": "End", "itemListElement": ['
              ' {"@type": "HowToTip", "text": "Keeps a day."}, {"@type": "HowToStep", "text": "Serve."}]}],'
              ' "video": {"@type": "VideoObject", "hasPart": ['
              ' {"@type": "Clip", "name": "Brown", "startOffset": 75, "url": "https://ex.com/v?t=75"},'
              ' {"@type": "Clip", "name": "Serve", "startOffset": "120", "url": "javascript:x"},'
              ' {"@type": "Clip", "name": "Broken", "startOffset": "soon"}]}}</script>')
    code, out, _ = run(extras, "", fetched=False)
    assert code == EXIT_OK
    assert "1. Brown." in out and "2. Serve." in out and "3." not in out, out
    assert "## Tips\n\n- Heavy pan.\n- Keeps a day." in out, out
    assert "## Video clips\n\n- 1:15 — Brown — https://ex.com/v?t=75\n- 2:00 — Serve" in out, out
    assert "javascript" not in out and "Broken" not in out, out

    # No Recipe: exit 3, one line on stderr. A challenge page: exit 2.
    code, out, err = run('<script type="application/ld+json">{"@type": "Article"}</script>',
                         "", fetched=True)
    assert (code, out) == (EXIT_NONE, "") and "no Recipe JSON-LD" in err, (code, err)
    code, _, err = run("<html><title>Just a moment...</title></html>", "", fetched=True)
    assert code == EXIT_FETCH and "bot-protection" in err, (code, err)
    code, _, _ = run("<html><title>Just a moment...</title></html>", "", fetched=False)
    assert code == EXIT_NONE, "a local file is never a fetch failure"
    print("selftest: ok")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("url", nargs="?", help="The recipe page to fetch")
    ap.add_argument("--html-file", help="Read a saved page instead of fetching")
    ap.add_argument("--selftest", action="store_true", help="Run internal asserts and exit")
    args = ap.parse_args()
    if args.selftest:
        return _selftest()
    if bool(args.url) == bool(args.html_file):
        ap.error("give either a URL or --html-file")
    if args.html_file:
        with open(args.html_file, encoding="utf-8", errors="replace") as f:
            page, source, fetched = f.read(), "", False
    else:
        try:
            (page, source), fetched = fetch(args.url), True
        except FetchError as exc:
            print(f"structured: {exc}", file=sys.stderr)
            return EXIT_FETCH
    code, out, err = run(page, source, fetched)
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
