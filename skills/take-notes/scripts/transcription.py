#!/usr/bin/env -S uv run --script
"""Choose how a video without captions is transcribed, in ~/take-notes/config.json.

    uv run transcription.py                                      # what a transcript would use now
    uv run transcription.py --backend local                      # Parakeet on this Mac, no key
    uv run transcription.py --backend openrouter                 # always use OpenRouter
    uv run transcription.py --backend openrouter --model openai/whisper-large-v3-turbo
    uv run transcription.py --language es                        # hint the spoken language
    uv run transcription.py --reset                              # back to auto-detection

Settings live under the `transcription` key of the config, next to the theme
and the tags. API keys never do: they are secrets, so they live in
~/take-notes/.env (or the environment) and are written by `setup.py --set-key`,
which prompts for them instead of taking them as an argument the agent would
see. ~/.config/watch/.env, where earlier versions kept them, is still read.

`local` runs Parakeet through parakeet-mlx on Apple Silicon: free, private and
keyless, but the first transcript downloads a 1.25 GB model, so it is never
picked by auto-detection — only when configured or forced.

This module is also the one place that resolves a backend, model and key for
`transcript.py`, so the listing above and an actual transcript cannot disagree.
"""
from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from notes import CONFIG_FILE, read_config  # noqa: E402
from tags import write  # noqa: E402


KEYS_FILE = Path.home() / "take-notes" / ".env"
LEGACY_KEYS_FILE = Path.home() / ".config" / "watch" / ".env"


@dataclass(frozen=True)
class Backend:
    name: str
    key_name: str | None  # None: runs locally, needs no key
    endpoint: str
    default_model: str
    # Largest audio chunk sent in one request. OpenRouter's upstream providers
    # time out after 60 s per request, so it gets slices short enough to finish
    # well inside that; Groq and OpenAI only cap the upload at 25 MB.
    max_upload_bytes: int


# parakeet-mlx is pinned: it is fetched by uvx on first use, and an unpinned
# tool would change under the user between two transcripts.
PARAKEET_MLX = "parakeet-mlx==0.8.2"

BACKENDS: dict[str, Backend] = {
    b.name: b
    for b in (
        Backend("local", None, "", "selcukkubur/parakeet-ultra-mlx", 0),
        Backend("groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1/audio/transcriptions",
                "whisper-large-v3", 24 * 1024 * 1024),
        Backend("openrouter", "OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/audio/transcriptions",
                "moondream/parakeet-ultra", 8 * 1024 * 1024),
        Backend("openai", "OPENAI_API_KEY", "https://api.openai.com/v1/audio/transcriptions",
                "whisper-1", 24 * 1024 * 1024),
    )
}
# Auto-detection order when no backend is configured. Groq stays first so an
# install that already had a Groq key keeps transcribing exactly as before.
# `local` is absent on purpose: see the module docstring.
AUTO_ORDER = ("groq", "openrouter", "openai")

LANGUAGE = re.compile(r"^[a-z]{2}$")


@dataclass(frozen=True)
class Choice:
    """What one transcript will use. `key_source` names where the key came from."""

    backend: str
    model: str
    api_key: str = field(repr=False)  # "" for the local backend; never printed
    language: str | None
    key_source: str


def parse_env(text: str) -> dict[str, str]:
    """KEY=value lines to a dict: comments, blanks and malformed lines skipped.

    Quoted values lose their quotes; an unquoted value loses an inline comment
    (a `#` after whitespace), so `KEY=abc  # note` is `abc`. A `#` inside a
    key itself is kept, since API keys may contain one.
    """
    values: dict[str, str] = {}
    for line in text.splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        key, _, value = raw.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        values[key.strip()] = value
    return values


_WARNED: set[Path] = set()


def read_env(path: Path) -> dict[str, str]:
    """A .env file as a dict; `{}` when absent or unreadable.

    Warns once per process when other users can read it: it holds API keys.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        if path.stat().st_mode & 0o044 and path not in _WARNED:
            _WARNED.add(path)
            print(f"[take-notes] WARNING: {path} is readable by other users. Run: chmod 600 {path}",
                  file=sys.stderr)
    except OSError:
        pass
    return parse_env(text)


def key_files() -> tuple[Path, ...]:
    """Where keys are read from, first match wins: the current file, then the legacy one."""
    return (KEYS_FILE, LEGACY_KEYS_FILE)


def find_key(name: str, environ: dict[str, str], files: dict[Path, dict[str, str]]) -> tuple[str, str] | None:
    """(value, source) for key `name`: the environment, then each file in order."""
    value = (environ.get(name) or "").strip()
    if value:
        return value, "environment"
    for path, values in files.items():
        value = (values.get(name) or "").strip()
        if value:
            return value, str(path)
    return None


def local_runner(system: str, machine: str, which=shutil.which) -> list[str] | None:
    """The command that runs parakeet-mlx here, or None where MLX cannot run.

    An installed `parakeet-mlx` wins; otherwise uvx fetches the pinned version,
    so a Mac with uv needs no install step.
    """
    if system != "Darwin" or machine != "arm64":
        return None
    if which("parakeet-mlx"):
        return ["parakeet-mlx"]
    if which("uvx"):
        return ["uvx", "--from", PARAKEET_MLX, "parakeet-mlx"]
    return None


def settings(config: dict) -> dict:
    """The `transcription` table, keeping only values that mean something."""
    raw = config.get("transcription")
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {}
    if raw.get("backend") in BACKENDS:
        out["backend"] = raw["backend"]
        if isinstance(raw.get("model"), str) and raw["model"].strip():
            out["model"] = raw["model"].strip()
    if isinstance(raw.get("language"), str) and LANGUAGE.match(raw["language"]):
        out["language"] = raw["language"]
    return out


def resolve(
    config: dict,
    environ: dict[str, str],
    files: dict[Path, dict[str, str]],
    forced: str | None = None,
    local_ok: bool = False,
) -> Choice | None:
    """The backend, model and key a transcript would use, or None when none is usable.

    `forced` (transcript.py --whisper) beats the configured backend, which beats
    auto-detection. A configured model belongs to the configured backend: forcing
    another backend uses that backend's default model, never a model it lacks.
    `local_ok` says whether parakeet-mlx can run on this machine.
    """
    table = settings(config)
    configured = table.get("backend")
    candidates = (forced,) if forced else (configured,) if configured else AUTO_ORDER
    for name in candidates:
        backend = BACKENDS[name]
        if backend.key_name is None:
            if not local_ok:
                continue
            key, source = "", "local"
        else:
            found = find_key(backend.key_name, environ, files)
            if found is None:
                continue
            key, source = found
        model = table.get("model") if name == configured else None
        return Choice(name, model or backend.default_model, key, table.get("language"), source)
    return None


def current(forced: str | None = None) -> Choice | None:
    """resolve() against the real config, environment and key files."""
    files = {path: read_env(path) for path in key_files()}
    return resolve(read_config(), dict(os.environ), files, forced, local_ok=can_run_local())


def can_run_local() -> bool:
    return local_runner(platform.system(), platform.machine()) is not None


def apply(
    config: dict,
    backend: str | None = None,
    model: str | None = None,
    language: str | None = None,
    reset: bool = False,
) -> dict:
    """A copy of `config` with the transcription settings updated, never mutated."""
    table = {} if reset else settings(config)
    if backend is not None:
        if backend == "auto":
            table = {k: v for k, v in table.items() if k == "language"}
        elif backend in BACKENDS:
            table = {k: v for k, v in table.items() if k == "language"} | {"backend": backend}
        else:
            raise ValueError(f"unknown backend {backend!r}: use auto, {', '.join(BACKENDS)}")
    if model is not None:
        if "backend" not in table:
            raise ValueError("a model belongs to a backend: pass --backend with --model")
        if model in ("", "default"):
            table = {k: v for k, v in table.items() if k != "model"}
        else:
            table = {**table, "model": model.strip()}
    if language is not None:
        if language == "auto":
            table = {k: v for k, v in table.items() if k != "language"}
        elif LANGUAGE.match(language.strip().lower()):
            table = {**table, "language": language.strip().lower()}
        else:
            raise ValueError(f"language {language!r} is not a two-letter ISO-639-1 code or `auto`")
    rest = {k: v for k, v in config.items() if k != "transcription"}
    return {**rest, "transcription": table} if table else rest


def describe(config: dict, choice: Choice | None, files: dict[Path, dict[str, str]], environ: dict[str, str]) -> str:
    """What `transcription.py` prints: the settings, the resolved choice, and which keys exist.

    Key values are never printed — only whether each is set and where.
    """
    table = settings(config)
    lines = [
        f"backend:  {table.get('backend', 'auto')}"
        + ("" if "backend" in table else f" (first key found of {', '.join(AUTO_ORDER)})"),
        f"model:    {table.get('model', 'backend default')}",
        f"language: {table.get('language', 'auto-detect')}",
        "",
    ]
    if choice is None:
        wanted = BACKENDS.get(table.get("backend", ""))
        missing = (
            "parakeet-mlx needs Apple Silicon and uv" if wanted and wanted.key_name is None
            else f"no {wanted.key_name if wanted else 'API key'} found"
        )
        lines.append(f"in use:   none — {missing}; videos without captions cannot be transcribed")
    else:
        where = "runs on this machine" if choice.backend == "local" else f"key from {choice.key_source}"
        lines.append(f"in use:   {choice.backend} · {choice.model} ({where})")
    lines.append("")
    lines.append("keys:")
    for backend in BACKENDS.values():
        if backend.key_name is None:
            continue
        found = find_key(backend.key_name, environ, files)
        lines.append(f"  {backend.key_name}: {'set in ' + found[1] if found else 'not set'}")
    return "\n".join(lines)


def _selftest() -> int:
    env_text = (
        "# comment\n"
        "GROQ_API_KEY=\n"
        "OPENROUTER_API_KEY='sk-or-1'\n"
        "OPENAI_API_KEY=sk-a#b  # inline note\n"
        "not a line\n"
    )
    parsed = parse_env(env_text)
    assert parsed == {"GROQ_API_KEY": "", "OPENROUTER_API_KEY": "sk-or-1", "OPENAI_API_KEY": "sk-a#b"}, parsed

    new, legacy = Path("/new/.env"), Path("/legacy/.env")
    only_legacy_groq = {new: {"GROQ_API_KEY": ""}, legacy: {"GROQ_API_KEY": "g-old"}}
    assert find_key("GROQ_API_KEY", {}, only_legacy_groq) == ("g-old", str(legacy)), "an empty new entry falls through"
    assert find_key("GROQ_API_KEY", {"GROQ_API_KEY": " g-env "}, only_legacy_groq) == ("g-env", "environment")
    assert find_key("OPENAI_API_KEY", {}, only_legacy_groq) is None

    # Auto: Groq first, then OpenRouter, then OpenAI; default model per backend.
    both = {new: {"OPENROUTER_API_KEY": "or", "OPENAI_API_KEY": "oa"}}
    auto = resolve({}, {}, both)
    assert auto == Choice("openrouter", "moondream/parakeet-ultra", "or", None, str(new)), auto
    groq_first = resolve({}, {"GROQ_API_KEY": "g"}, both)
    assert groq_first is not None and groq_first.backend == "groq", groq_first
    assert resolve({}, {}, {}) is None

    # Configured backend + model + language.
    config = {"theme": "notebook", "transcription": {
        "backend": "openrouter", "model": "openai/whisper-large-v3-turbo", "language": "es"}}
    chosen = resolve(config, {"GROQ_API_KEY": "g"}, both)
    assert chosen == Choice("openrouter", "openai/whisper-large-v3-turbo", "or", "es", str(new)), chosen
    # A configured backend without its key does not silently fall back to another.
    assert resolve({"transcription": {"backend": "openrouter"}}, {"GROQ_API_KEY": "g"}, {}) is None
    # Forcing another backend drops the configured model, keeps the language.
    forced = resolve(config, {}, both, forced="openai")
    assert forced == Choice("openai", "whisper-1", "oa", "es", str(new)), forced

    # Local: never auto-detected; configured, it needs MLX but no key.
    assert resolve({}, {}, {}, local_ok=True) is None, "auto-detection never downloads a model"
    local = {"transcription": {"backend": "local"}}
    assert resolve(local, {}, {}, local_ok=True) == Choice(
        "local", "selcukkubur/parakeet-ultra-mlx", "", None, "local")
    assert resolve(local, {"GROQ_API_KEY": "g"}, {}, local_ok=False) is None, "no silent fallback off a Mac"
    forced_local = resolve({}, {}, {}, forced="local", local_ok=True)
    assert forced_local is not None and forced_local.backend == "local", forced_local
    assert local_runner("Darwin", "arm64", lambda n: n == "parakeet-mlx") == ["parakeet-mlx"]
    assert local_runner("Darwin", "arm64", lambda n: n == "uvx") == ["uvx", "--from", PARAKEET_MLX, "parakeet-mlx"]
    assert local_runner("Darwin", "arm64", lambda n: None) is None
    assert local_runner("Darwin", "x86_64", lambda n: n) is None
    assert local_runner("Linux", "arm64", lambda n: n) is None
    assert "needs Apple Silicon" in describe(local, None, {}, {})
    assert "(runs on this machine)" in describe(local, resolve(local, {}, {}, local_ok=True), {}, {})

    # Malformed settings are ignored, not fatal.
    assert settings({"transcription": "openrouter"}) == {}
    assert settings({"transcription": {"backend": "azure", "model": "x", "language": "spanish"}}) == {}
    assert settings({"transcription": {"model": "x"}}) == {}, "a model without its backend means nothing"

    # apply: read-modify-write, other keys survive, never mutates.
    before = dict(config)
    updated = apply(config, backend="groq")
    assert config == before, "apply never mutates its argument"
    assert updated == {"theme": "notebook", "transcription": {"language": "es", "backend": "groq"}}, updated
    assert apply(updated, model="whisper-large-v3-turbo")["transcription"]["model"] == "whisper-large-v3-turbo"
    assert apply(config, model="default")["transcription"] == {
        "backend": "openrouter", "language": "es"}
    assert apply(config, backend="auto") == {"theme": "notebook", "transcription": {"language": "es"}}
    assert apply(config, reset=True) == {"theme": "notebook"}, "an empty table removes the key"
    assert apply({}, language="ES") == {"transcription": {"language": "es"}}
    assert apply(config, language="auto")["transcription"].get("language") is None
    rejected = {
        "unknown backend": lambda: apply({}, backend="azure"),
        "model without backend": lambda: apply({}, model="x"),
        "language name": lambda: apply({}, language="spanish"),
    }
    for case, call in rejected.items():
        try:
            call()
        except ValueError:
            continue
        raise AssertionError(f"apply must reject: {case}")

    assert "sk-or-1" not in repr(Choice("openrouter", "m", "sk-or-1", None, "env")), "a Choice never shows its key"

    # The listing never prints a key, only where it is set.
    text = describe(config, chosen, both, {"GROQ_API_KEY": "g-secret"})
    assert "g-secret" not in text, text
    assert "GROQ_API_KEY: set in environment" in text and "in use:   openrouter" in text, text
    assert "none — no OPENROUTER_API_KEY found" in describe(
        {"transcription": {"backend": "openrouter"}}, None, {}, {})

    # Round trip through the real writer, on a scratch file.
    path = Path("/tmp/take-notes/transcription-selftest.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"tags": ["Unknown", "AI"]}\n', encoding="utf-8")
    write(apply(read_config(path), backend="openrouter", language="es"), path)
    assert read_config(path) == {"tags": ["Unknown", "AI"],
                                 "transcription": {"backend": "openrouter", "language": "es"}}
    path.unlink(missing_ok=True)

    print("selftest: ok")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="transcription", description=f"Transcription settings in {CONFIG_FILE}.")
    ap.add_argument("--backend", help=f"auto, {', '.join(BACKENDS)}")
    ap.add_argument("--model", help="Model for the configured backend; `default` drops it")
    ap.add_argument("--language", help="Spoken language as ISO-639-1 (es, en…); `auto` drops it")
    ap.add_argument("--reset", action="store_true", help="Drop every transcription setting")
    ap.add_argument("--selftest", action="store_true", help="Run internal asserts and exit")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    config = read_config()
    if args.reset or args.backend is not None or args.model is not None or args.language is not None:
        if not config and CONFIG_FILE.exists() and CONFIG_FILE.read_text(encoding="utf-8").strip() not in ("", "{}"):
            # read_config() is tolerant and returns {} for a file it cannot
            # parse; writing that back would erase the tags, theme and language.
            print(f"transcription: {CONFIG_FILE} is not valid JSON — fix it first, nothing written",
                  file=sys.stderr)
            return 2
        try:
            config = apply(config, args.backend, args.model, args.language, args.reset)
        except ValueError as err:
            print(f"transcription: {err}", file=sys.stderr)
            return 2
        write(config)

    files = {path: read_env(path) for path in key_files()}
    environ = dict(os.environ)
    choice = resolve(config, environ, files, local_ok=can_run_local())
    print(describe(config, choice, files, environ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
