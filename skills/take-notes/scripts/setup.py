#!/usr/bin/env python3
"""Setup / preflight for /take-notes.

Modes:
  setup.py --check            Silent preflight. Exit 0 if ready, 2/3/4 on failure.
  setup.py --json             Machine-readable status for the agent to parse.
  setup.py --set-key BACKEND  Prompt for BACKEND's API key and store it. Run it
                              yourself in a terminal: the agent must never see it.
  setup.py                    Installer. Auto-installs deps, scaffolds .env, marks SETUP_COMPLETE.
  setup.py --selftest         Run internal asserts and exit.

Design:
- Silent on success: --check exits 0 with no output when everything's ready so
  that /take-notes doesn't spam "setup is complete" on every turn.
- Idempotent: re-running the installer is safe — it never clobbers existing
  keys and only appends missing ones.
- SETUP_COMPLETE=true in ~/take-notes/.env tells us the user has been through a
  successful installer run at least once. ~/.config/watch/.env, where earlier
  versions kept it and the keys, is still read but never written.
- Never sudo. On macOS, auto-install via brew. Elsewhere, print exact commands.
- An API key reaches disk only through --set-key, typed at a hidden prompt.
"""
from __future__ import annotations

import getpass
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from transcription import BACKENDS, KEYS_FILE, current, key_files, read_env  # noqa: E402


REQUIRED_BINARIES = ["ffmpeg", "ffprobe", "yt-dlp"]
ENV_TEMPLATE = """# /take-notes API keys — secrets only; every other setting is in config.json.
#
# Used only for videos without captions, to transcribe the audio. Which backend
# runs is chosen with `transcription.py` (or `/take-notes --transcription`);
# with none chosen, the first key found below in this order wins: Groq,
# OpenRouter, OpenAI. On an Apple Silicon Mac, `--backend local` needs no key.
#
# Set a key with `uv run setup.py --set-key groq|openrouter|openai`, which
# prompts for it, or edit this file by hand (keep it chmod 600).
#
# Groq:        https://console.groq.com/keys
# OpenRouter:  https://openrouter.ai/settings/keys
# OpenAI:      https://platform.openai.com/api-keys

GROQ_API_KEY=
OPENROUTER_API_KEY=
OPENAI_API_KEY=
"""


def _which(name: str) -> str | None:
    return shutil.which(name)


def _check_binaries() -> list[str]:
    return [b for b in REQUIRED_BINARIES if not _which(b)]


def _env_value(name: str) -> str | None:
    """`name` from the environment, else the first key file that sets it."""
    value = (os.environ.get(name) or "").strip()
    if value:
        return value
    for path in key_files():
        value = (read_env(path).get(name) or "").strip()
        if value:
            return value
    return None


def is_first_run() -> bool:
    """True if the installer hasn't completed successfully yet."""
    return _env_value("SETUP_COMPLETE") != "true"


def _write_private(path: Path, text: str) -> None:
    """Write `text` to a file only its owner can read, from its first byte on."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    try:
        path.chmod(0o600)  # an existing file keeps its old mode through os.open
    except OSError:
        pass


def _scaffold_env() -> bool:
    """Create ~/take-notes/.env with placeholders if missing."""
    if KEYS_FILE.exists():
        return False
    _write_private(KEYS_FILE, ENV_TEMPLATE)
    return True


def with_entry(text: str, name: str, value: str) -> str:
    """`text` with `name=value` set: the first live line for `name` replaced, else appended.

    Commented-out lines are left alone; later duplicates are dropped so the file
    cannot hold two values that disagree.
    """
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*=")
    out: list[str] = []
    done = False
    for line in text.splitlines():
        if pattern.match(line):
            if not done:
                out.append(f"{name}={value}")
                done = True
            continue
        out.append(line)
    if not done:
        out.append(f"{name}={value}")
    return "\n".join(out) + "\n"


def _set_entry(name: str, value: str) -> None:
    existing = KEYS_FILE.read_text(encoding="utf-8") if KEYS_FILE.exists() else ENV_TEMPLATE
    _write_private(KEYS_FILE, with_entry(existing, name, value))


def _write_setup_complete() -> None:
    """Mark a fully successful install. Future sessions stay silent on --check."""
    if KEYS_FILE.exists() and read_env(KEYS_FILE).get("SETUP_COMPLETE") == "true":
        return
    _set_entry("SETUP_COMPLETE", "true")


def cmd_set_key(name: str) -> int:
    backend = BACKENDS.get(name)
    if backend is None or backend.key_name is None:
        keyed = [b.name for b in BACKENDS.values() if b.key_name]
        print(f"[setup] --set-key takes one of: {', '.join(keyed)}", file=sys.stderr)
        return 2
    if not sys.stdin.isatty():
        # The agent's shell has no terminal: refusing here keeps a key from ever
        # being passed through the conversation.
        print(
            f"[setup] run this yourself in a terminal: uv run {Path(__file__).resolve()} --set-key {name}",
            file=sys.stderr,
        )
        return 2
    value = getpass.getpass(f"{backend.key_name} (input hidden): ").strip()
    if not value:
        print("[setup] empty key — nothing written", file=sys.stderr)
        return 2
    _set_entry(backend.key_name, value)
    print(f"[setup] {backend.key_name} saved to {KEYS_FILE}")
    return 0


def _brew_pkg(missing: list[str]) -> list[str]:
    pkgs: list[str] = []
    for bin_name in missing:
        if bin_name in ("ffmpeg", "ffprobe"):
            if "ffmpeg" not in pkgs:
                pkgs.append("ffmpeg")
        elif bin_name == "yt-dlp":
            if "yt-dlp" not in pkgs:
                pkgs.append("yt-dlp")
        else:
            pkgs.append(bin_name)
    return pkgs


def _install_macos(missing: list[str]) -> tuple[bool, str]:
    if _which("brew") is None:
        return False, (
            "Homebrew is not installed. Install it from https://brew.sh, then re-run setup. "
            "Or install manually: `brew install " + " ".join(_brew_pkg(missing)) + "`"
        )
    pkgs = _brew_pkg(missing)
    if not pkgs:
        return True, "nothing to install"
    cmd = ["brew", "install", *pkgs]
    print(f"[setup] running: {' '.join(cmd)}", file=sys.stderr)
    result = subprocess.run(cmd)
    if result.returncode != 0:
        return False, f"brew install failed with exit code {result.returncode}"
    return True, f"installed via brew: {', '.join(pkgs)}"


def _install_hint_linux(missing: list[str]) -> str:
    pkgs = _brew_pkg(missing)
    hints = []
    if "ffmpeg" in pkgs:
        hints.append("apt: `sudo apt install ffmpeg` or dnf: `sudo dnf install ffmpeg`")
    if "yt-dlp" in pkgs:
        hints.append("`pipx install yt-dlp` (recommended) or `pip install --user yt-dlp`")
    return "\n  ".join(hints) if hints else "nothing to install"


def _install_hint_windows(missing: list[str]) -> str:
    pkgs = _brew_pkg(missing)
    hints = []
    if "ffmpeg" in pkgs:
        hints.append("winget: `winget install Gyan.FFmpeg`")
    if "yt-dlp" in pkgs:
        hints.append("winget: `winget install yt-dlp.yt-dlp` or pip: `pip install --user yt-dlp`")
    return "\n  ".join(hints) if hints else "nothing to install"


def _status() -> dict:
    """Structured preflight snapshot.

    `status` describes the *ideal* state (a way to transcribe is encouraged), so
    a fresh install with none still reports `needs_key` on the very first run —
    that's the agent's cue to encourage one.

    `can_proceed` is the operational gate: /take-notes can run as long as the
    binaries are present AND it can either transcribe or the user already
    finished setup (consciously opting out). Such a user is NOT nagged on every call.
    """
    missing = _check_binaries()
    choice = current()
    can_transcribe = choice is not None
    setup_complete = not is_first_run()

    if not missing and can_transcribe:
        status = "ready"
    elif missing and not can_transcribe:
        status = "needs_install_and_key"
    elif missing:
        status = "needs_install"
    else:
        status = "needs_key"

    return {
        "status": status,
        "can_proceed": (not missing) and (can_transcribe or setup_complete),
        "first_run": not setup_complete,
        "setup_complete": setup_complete,
        "missing_binaries": missing,
        "can_transcribe": can_transcribe,
        "transcription": {"backend": choice.backend, "model": choice.model} if choice else None,
        "keys_file": str(KEYS_FILE),
        "platform": platform.system(),
    }


def cmd_check() -> int:
    """Silent-on-success preflight.

    Exit 0 with no output when /take-notes can run. A user without a way to
    transcribe who already finished setup (SETUP_COMPLETE=true) counts as ready
    — transcription is encouraged, not required — so they are never nagged.

    On a state that blocks /take-notes, print one actionable line to stderr:
      2 → binaries missing
      3 → genuine first run with no way to transcribe (encourage one)
      4 → both missing
    """
    s = _status()
    if s["can_proceed"]:
        return 0

    parts = []
    if s["missing_binaries"]:
        parts.append(f"missing binaries: {', '.join(s['missing_binaries'])}")
    if not s["can_transcribe"] and not s["setup_complete"]:
        parts.append("no transcription backend (an API key, or `transcription.py --backend local` on a Mac)")
    sys.stderr.write(
        f"[take-notes] setup incomplete ({'; '.join(parts)}). "
        f"Run: uv run {Path(__file__).resolve()}\n"
    )
    sys.stderr.flush()

    if s["missing_binaries"] and not s["can_transcribe"]:
        return 4
    if s["missing_binaries"]:
        return 2
    return 3


def cmd_json() -> int:
    json.dump(_status(), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


def cmd_install() -> int:
    missing = _check_binaries()
    installed_deps = False
    if missing:
        system = platform.system()
        if system == "Darwin":
            ok, msg = _install_macos(missing)
            print(f"[setup] {msg}", file=sys.stderr)
            if not ok:
                return 2
            still_missing = _check_binaries()
            if still_missing:
                print(f"[setup] still missing after install: {', '.join(still_missing)}", file=sys.stderr)
                return 2
            installed_deps = True
        elif system == "Linux":
            print("[setup] dependencies missing on Linux — please install:", file=sys.stderr)
            print("  " + _install_hint_linux(missing), file=sys.stderr)
            return 2
        elif system == "Windows":
            print("[setup] dependencies missing on Windows — please install:", file=sys.stderr)
            print("  " + _install_hint_windows(missing), file=sys.stderr)
            return 2
        else:
            print(f"[setup] unsupported platform ({system}) for auto-install. Install manually:", file=sys.stderr)
            print(f"  missing: {', '.join(missing)}", file=sys.stderr)
            return 2

    created = _scaffold_env()
    print(f"[setup] {'created' if created else 'keys file exists'}: {KEYS_FILE}")

    choice = current()
    if choice is not None:
        _write_setup_complete()
        print(f"[setup] ready. transcription: {choice.backend} · {choice.model}")
        if installed_deps:
            print("[setup] installed dependencies; /take-notes is fully set up.")
        return 0

    print("")
    print("[setup] one step left: give it a way to transcribe videos without captions.")
    print("")
    print("  On an Apple Silicon Mac, free and keyless (downloads a 1.25 GB model on first use):")
    print(f"    uv run {SCRIPT_DIR / 'transcription.py'} --backend local")
    print("  Or store an API key (prompts for it; run it yourself, not through the agent):")
    print(f"    uv run {Path(__file__).resolve()} --set-key groq|openrouter|openai")
    print("")
    print("  Without either, videos with native captions still work; the rest are skipped.")
    return 3


def _selftest() -> int:
    text = "# GROQ_API_KEY=commented\nGROQ_API_KEY=\nOTHER=1\nGROQ_API_KEY=dup\n"
    assert with_entry(text, "GROQ_API_KEY", "g") == "# GROQ_API_KEY=commented\nGROQ_API_KEY=g\nOTHER=1\n"
    assert with_entry("A=1", "B", "2") == "A=1\nB=2\n"
    assert with_entry("", "B", "2") == "B=2\n"
    assert with_entry("XGROQ_API_KEY=1\n", "GROQ_API_KEY", "g") == "XGROQ_API_KEY=1\nGROQ_API_KEY=g\n"
    for backend in BACKENDS.values():
        if backend.key_name:
            assert f"\n{backend.key_name}=\n" in ENV_TEMPLATE, f"template lacks {backend.key_name}"
    print("selftest: ok")
    return 0


def main() -> int:
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg == "--check":
            return cmd_check()
        if arg == "--json":
            return cmd_json()
        if arg == "--selftest":
            return _selftest()
        if arg == "--set-key":
            if len(sys.argv) < 3:
                print("[setup] usage: setup.py --set-key groq|openrouter|openai", file=sys.stderr)
                return 2
            return cmd_set_key(sys.argv[2])
    return cmd_install()


if __name__ == "__main__":
    raise SystemExit(main())
