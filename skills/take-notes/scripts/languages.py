#!/usr/bin/env -S uv run --script
"""Choose the language of the notes per genre, in ~/take-notes/config.json.

    uv run languages.py                    # list the per-genre languages
    uv run languages.py --set recipe es    # recipes are written in Spanish
    uv run languages.py --unset recipe     # recipes follow `language` again
    uv run languages.py --for recipe       # what the config gives a recipe

A genre's entry beats the global `language` (even "ask"); `--lang` in an
invocation beats both. Read-modify-write: every other key is kept untouched.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from notes import CONFIG_FILE, LANGUAGES, configured_language, read_config  # noqa: E402
from tags import write  # noqa: E402


def apply(config: dict, set_: tuple[str, str] | None = None, unset: str | None = None) -> dict:
    """A copy of `config` with the per-genre languages updated, never mutated."""
    current = config.get("genre_language")
    table = {k: v for k, v in current.items() if v in LANGUAGES} if isinstance(current, dict) else {}
    if set_:
        genre, lang = set_[0].strip(), set_[1].strip().lower()
        if lang not in LANGUAGES:
            raise ValueError(f"unsupported language {set_[1]!r}: use one of {', '.join(LANGUAGES)}")
        if not genre:
            raise ValueError("a genre name is required")
        table = {**table, genre: lang}
    if unset:
        table = {k: v for k, v in table.items() if k != unset.strip()}
    rest = {k: v for k, v in config.items() if k != "genre_language"}
    return {**rest, "genre_language": table} if table else rest


def _selftest() -> int:
    path = Path("/tmp/take-notes/languages-selftest.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"language": "en", "tags": ["Unknown", "AI"]}\n', encoding="utf-8")

    write(apply(read_config(path), set_=("recipe", "ES")), path)
    config = read_config(path)
    assert config["genre_language"] == {"recipe": "es"}, config
    assert config["tags"] == ["Unknown", "AI"] and config["language"] == "en", "other keys survive"
    assert configured_language(config, "recipe") == "es"
    assert configured_language(config, "offprint") == "en", "other genres follow `language`"
    assert configured_language(config, None) == "en"

    # A genre entry beats "ask"; without it "ask" is passed through for the caller.
    asking = {**config, "language": "ask"}
    assert configured_language(asking, "recipe") == "es"
    assert configured_language(asking, "offprint") == "ask"

    # Invalid values are ignored, not fatal.
    assert configured_language({"genre_language": {"recipe": "fr"}, "language": "es"}, "recipe") == "es"
    assert configured_language({"genre_language": "es"}, "recipe") is None
    assert configured_language({}, "recipe") is None

    try:
        apply(config, set_=("recipe", "fr"))
    except ValueError:
        pass
    else:
        raise AssertionError("an unsupported language must be rejected")

    before = dict(config)
    apply(config, unset="recipe")
    assert config == before, "apply never mutates its argument"
    write(apply(read_config(path), unset="recipe"), path)
    assert "genre_language" not in read_config(path), "the last entry removes the key"

    path.write_text("{ not json", encoding="utf-8")
    assert apply(read_config(path), set_=("recipe", "es")) == {"genre_language": {"recipe": "es"}}

    path.unlink(missing_ok=True)
    print("selftest: ok")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="languages", description=f"Per-genre note language in {CONFIG_FILE}.")
    ap.add_argument("--set", nargs=2, metavar=("GENRE", "LANG"), help="Write GENRE's notes in LANG (en|es)")
    ap.add_argument("--unset", metavar="GENRE", help="Drop GENRE's entry")
    ap.add_argument("--for", dest="for_genre", metavar="GENRE", help="Print the language the config gives GENRE")
    ap.add_argument("--selftest", action="store_true", help="Run internal asserts and exit")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    config = read_config()
    if args.set or args.unset:
        try:
            config = apply(config, tuple(args.set) if args.set else None, args.unset)
        except ValueError as err:
            print(f"languages: {err}", file=sys.stderr)
            return 2
        write(config)

    if args.for_genre:
        print(configured_language(config, args.for_genre) or "en")
        return 0
    table = config.get("genre_language") or {}
    print("\n".join(f"{genre}: {lang}" for genre, lang in table.items()) or "(none: every genre follows `language`)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
