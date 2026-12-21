#!/usr/bin/env python3
"""Transcribe a video's audio: an OpenAI-compatible API, or Parakeet on this Mac.

Strategy: extract audio (mono 16kHz mp3, tiny payload), then either upload it
to the backend `transcription.py` resolved (Groq, OpenRouter, OpenAI) or hand
it to parakeet-mlx. Returns segments in the same shape as transcribe.parse_vtt
so the rest of the pipeline doesn't care where the transcript came from.

Pure stdlib — no `pip install groq` or `pip install openai` needed; the local
backend runs parakeet-mlx as an external command, like yt-dlp and ffmpeg.

    uv run whisper.py <video-path> [<audio-out.mp3>] [--backend local|groq|openrouter|openai]
    uv run whisper.py --selftest
"""
from __future__ import annotations

import io
import json
import math
import mimetypes
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import uuid
import platform
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transcription import BACKENDS, Choice, current, local_runner  # noqa: E402


# Groq's free tier and OpenAI whisper-1 cap uploads at 25 MB. We target a
# margin under that so multipart framing overhead never pushes a chunk over.
# Each backend may set a lower cap: see transcription.Backend.
MAX_UPLOAD_BYTES = 24 * 1024 * 1024


def plan_chunks(
    total_seconds: float,
    total_bytes: int,
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> list[tuple[float, float]]:
    """Split a duration into contiguous (offset, duration) chunks under max_bytes.

    Size scales linearly with duration (constant-bitrate mono mp3), so an even
    time split yields evenly-sized chunks. Returns a single full-length chunk
    when the audio already fits.
    """
    if total_bytes <= max_bytes or total_seconds <= 0:
        return [(0.0, total_seconds)]

    n = math.ceil(total_bytes / max_bytes)
    chunk = total_seconds / n
    plan: list[tuple[float, float]] = []
    for i in range(n):
        offset = i * chunk
        # The last chunk absorbs any rounding remainder so durations sum exactly.
        duration = (total_seconds - offset) if i == n - 1 else chunk
        plan.append((round(offset, 3), round(duration, 3)))
    return plan


def extract_audio(video_path: str, out_path: Path) -> Path:
    """Extract mono 16kHz 64kbps mp3 — ~480 kB/min, fits any Whisper limit."""
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg is not installed. Install with: brew install ffmpeg")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-i", str(Path(video_path).resolve()),
        "-vn",
        "-acodec", "libmp3lame",
        "-ar", "16000",
        "-ac", "1",
        "-b:a", "64k",
        str(out_path.resolve()),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"ffmpeg audio extraction failed: {result.stderr.strip()}")
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise SystemExit("ffmpeg produced no audio — video may have no audio track")
    return out_path


def audio_duration(audio_path: Path) -> float:
    """Return the duration of an audio file in seconds via ffprobe."""
    if shutil.which("ffprobe") is None:
        raise SystemExit("ffprobe is not installed. Install with: brew install ffmpeg")

    result = subprocess.run(
        [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            str(audio_path.resolve()),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"ffprobe failed: {result.stderr.strip()}")
    fmt = json.loads(result.stdout or "{}").get("format", {})
    return float(fmt.get("duration") or 0.0)


def split_audio(
    full_audio: Path,
    work_dir: Path,
    plan: list[tuple[float, float]],
) -> list[tuple[Path, float]]:
    """Slice full_audio into per-plan chunk files, returning (path, offset) pairs.

    Uses stream copy (`-c copy`) so there is no re-encode and no quality loss;
    mp3 frame boundaries are close enough for transcription's purposes.
    """
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg is not installed. Install with: brew install ffmpeg")

    work_dir.mkdir(parents=True, exist_ok=True)
    chunks: list[tuple[Path, float]] = []
    for index, (offset, duration) in enumerate(plan):
        out_path = work_dir / f"chunk_{index:03d}.mp3"
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-y",
            "-ss", f"{offset:.3f}",
            "-i", str(full_audio.resolve()),
            "-t", f"{duration:.3f}",
            "-c", "copy",
            str(out_path.resolve()),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
            raise SystemExit(
                f"ffmpeg failed to split audio chunk {index + 1}: {result.stderr.strip()}"
            )
        chunks.append((out_path, offset))
    return chunks


def _build_multipart(fields: dict[str, str], file_path: Path) -> tuple[bytes, str]:
    """Assemble a multipart/form-data body the Whisper APIs accept.

    Whisper's multipart upload is small and predictable — doing it by hand
    keeps us on pure stdlib instead of pulling requests/groq/openai SDKs.
    """
    boundary = f"----WatchBoundary{uuid.uuid4().hex}"
    eol = b"\r\n"
    buf = io.BytesIO()

    for name, value in fields.items():
        buf.write(f"--{boundary}".encode()); buf.write(eol)
        buf.write(f'Content-Disposition: form-data; name="{name}"'.encode()); buf.write(eol)
        buf.write(eol)
        buf.write(str(value).encode()); buf.write(eol)

    mimetype = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    buf.write(f"--{boundary}".encode()); buf.write(eol)
    buf.write(
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"'.encode()
    )
    buf.write(eol)
    buf.write(f"Content-Type: {mimetype}".encode()); buf.write(eol)
    buf.write(eol)
    buf.write(file_path.read_bytes())
    buf.write(eol)
    buf.write(f"--{boundary}--".encode()); buf.write(eol)

    return buf.getvalue(), boundary


MAX_ATTEMPTS = 4       # initial + 3 retries
MAX_429_RETRIES = 2
RETRY_BASE_DELAY = 2.0


def request_fields(model: str, language: str | None) -> dict[str, str]:
    """The multipart form fields every OpenAI-compatible backend accepts.

    verbose_json is what carries per-segment timestamps; a model that only
    answers `json` fails with the provider's 400, which names the problem.
    """
    fields = {"model": model, "response_format": "verbose_json", "temperature": "0"}
    return {**fields, "language": language} if language else fields


def _post_whisper(endpoint: str, api_key: str, fields: dict[str, str], audio_path: Path) -> dict:
    body, boundary = _build_multipart(fields, audio_path)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        # Groq sits behind Cloudflare — the default `Python-urllib/3.x` UA
        # trips WAF rule 1010 (403) before auth even runs. Any non-default
        # UA clears it; we identify honestly.
        "User-Agent": "take-notes/1.0 (python-urllib)",
    }

    context = ssl.create_default_context()
    rate_limit_hits = 0
    last_exc: Exception | None = None
    last_detail = ""

    for attempt in range(MAX_ATTEMPTS):
        request = Request(endpoint, data=body, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=300, context=context) as response:
                payload = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = _read_error_body(exc)
            last_exc, last_detail = exc, detail

            # 4xx other than 429 are client errors — no retry will fix them.
            if 400 <= exc.code < 500 and exc.code != 429:
                raise SystemExit(f"Whisper request failed: {exc}{detail}")

            if exc.code == 429:
                rate_limit_hits += 1
                if rate_limit_hits >= MAX_429_RETRIES:
                    raise SystemExit(f"Whisper request failed: {exc}{detail}")
                delay = _retry_after(exc) or RETRY_BASE_DELAY * (2 ** attempt) + 1
            else:
                delay = RETRY_BASE_DELAY * (2 ** attempt)

            if attempt < MAX_ATTEMPTS - 1:
                print(
                    f"[take-notes] whisper HTTP {exc.code} — retrying in {delay:.1f}s "
                    f"(attempt {attempt + 2}/{MAX_ATTEMPTS})",
                    file=sys.stderr,
                )
                time.sleep(delay)
            continue
        except (urllib.error.URLError, TimeoutError, ConnectionResetError, OSError) as exc:
            last_exc, last_detail = exc, ""
            if attempt < MAX_ATTEMPTS - 1:
                delay = RETRY_BASE_DELAY * (attempt + 1)
                print(
                    f"[take-notes] whisper network error ({type(exc).__name__}: {exc}) — "
                    f"retrying in {delay:.1f}s (attempt {attempt + 2}/{MAX_ATTEMPTS})",
                    file=sys.stderr,
                )
                time.sleep(delay)
            continue

        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Whisper returned non-JSON response: {exc}: {payload[:200]}")

    raise SystemExit(
        f"Whisper request failed after {MAX_ATTEMPTS} attempts: {last_exc}{last_detail}"
    )


def _read_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        body = exc.read()
    except Exception:
        return ""
    if not body:
        return ""
    try:
        return f" — {body.decode('utf-8', errors='replace')[:400]}"
    except Exception:
        return ""


def _retry_after(exc: urllib.error.HTTPError) -> float | None:
    header = exc.headers.get("Retry-After") if getattr(exc, "headers", None) else None
    if not header:
        return None
    try:
        return float(header)
    except ValueError:
        return None


def shift_segments(segments: list[dict], offset_seconds: float) -> list[dict]:
    """Return a copy of segments with start/end shifted by offset_seconds.

    Each chunk is transcribed in isolation, so Whisper returns 0-based timestamps
    per chunk; shifting by the chunk's offset stitches them into source time.
    """
    if offset_seconds == 0:
        return segments
    return [
        {
            "start": round(seg["start"] + offset_seconds, 2),
            "end": round(seg["end"] + offset_seconds, 2),
            "text": seg["text"],
        }
        for seg in segments
    ]


def _segments_from_response(data: dict) -> list[dict]:
    """Convert Whisper verbose_json into our {start, end, text} segment format."""
    out: list[dict] = []
    for seg in data.get("segments") or []:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        out.append({
            "start": round(float(seg.get("start") or 0.0), 2),
            "end": round(float(seg.get("end") or 0.0), 2),
            "text": text,
        })

    if not out:
        full = (data.get("text") or "").strip()
        if full:
            out.append({"start": 0.0, "end": 0.0, "text": full})

    return out


def transcribe_chunks(
    chunks: list[tuple[Path, float]],
    transcribe_one,
) -> list[dict]:
    """Transcribe each chunk, shift its segments by the chunk offset, concatenate.

    A chunk that fails after its own retries is logged and skipped so one bad
    slice doesn't discard the whole transcript. Raises only if every chunk fails.
    """
    segments: list[dict] = []
    failures = 0
    for index, (path, offset) in enumerate(chunks):
        try:
            chunk_segments = transcribe_one(path)
        except SystemExit as exc:
            failures += 1
            print(
                f"[take-notes] chunk {index + 1}/{len(chunks)} failed — skipping ({exc})",
                file=sys.stderr,
            )
            continue
        segments.extend(shift_segments(chunk_segments, offset))
        print(
            f"[take-notes] chunk {index + 1}/{len(chunks)} → {len(chunk_segments)} segments",
            file=sys.stderr,
        )

    if failures == len(chunks):
        raise SystemExit("Whisper failed on every audio chunk")
    return segments


def segments_from_parakeet(data: dict) -> list[dict]:
    """parakeet-mlx's JSON (`sentences` with start/end/text) to {start, end, text}."""
    out: list[dict] = []
    for sentence in data.get("sentences") or []:
        text = (sentence.get("text") or "").strip()
        if not text:
            continue
        out.append({
            "start": round(float(sentence.get("start") or 0.0), 2),
            "end": round(float(sentence.get("end") or 0.0), 2),
            "text": text,
        })
    if not out and (data.get("text") or "").strip():
        out.append({"start": 0.0, "end": 0.0, "text": data["text"].strip()})
    return out


def parakeet_command(runner: list[str], model: str, audio_path: Path, out_dir: Path) -> list[str]:
    """The parakeet-mlx call. Format and file name are explicit so its PARAKEET_*
    environment variables cannot move the output somewhere we do not read."""
    return [
        *runner, str(audio_path.resolve()),
        "--model", model,
        "--output-format", "json",
        "--output-template", "{filename}",
        "--output-dir", str(out_dir.resolve()),
    ]


def _transcribe_local(model: str, audio_path: Path) -> list[dict]:
    """Run Parakeet on this Mac. Long audio is chunked by parakeet-mlx itself."""
    runner = local_runner(platform.system(), platform.machine())
    if runner is None:
        raise SystemExit(
            "The local backend needs Apple Silicon and uv (or parakeet-mlx on PATH). "
            "Pick an API backend with `transcription.py --backend`."
        )
    out_dir = audio_path.parent / "parakeet"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[take-notes] running {model} locally (the first run downloads ~1.25 GB)…", file=sys.stderr)
    result = subprocess.run(parakeet_command(runner, model, audio_path, out_dir), capture_output=True, text=True)
    output = out_dir / f"{audio_path.stem}.json"
    if result.returncode != 0 or not output.exists():
        tail = (result.stderr or result.stdout).strip()[-600:]
        raise SystemExit(f"parakeet-mlx failed (exit {result.returncode}): {tail}")
    try:
        return segments_from_parakeet(json.loads(output.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"parakeet-mlx wrote unreadable JSON: {exc}")


def transcribe_video(video_path: str, audio_out: Path, choice: Choice) -> list[dict]:
    """Run the full flow: extract audio → transcribe → parse segments.

    Raises SystemExit on any failure.
    """
    print(f"[take-notes] extracting audio for {choice.backend} · {choice.model}…", file=sys.stderr)
    audio_path = extract_audio(video_path, audio_out)

    if choice.backend == "local":
        segments = _transcribe_local(choice.model, audio_path)
    else:
        backend = BACKENDS[choice.backend]
        fields = request_fields(choice.model, choice.language)

        def transcribe_one(path: Path) -> list[dict]:
            return _segments_from_response(_post_whisper(backend.endpoint, choice.api_key, fields, path))

        limit = min(MAX_UPLOAD_BYTES, backend.max_upload_bytes)
        audio_bytes = audio_path.stat().st_size
        if audio_bytes <= limit:
            print(f"[take-notes] audio: {audio_bytes / 1024:.0f} kB — uploading to {backend.name}…",
                  file=sys.stderr)
            segments = transcribe_one(audio_path)
        else:
            plan = plan_chunks(audio_duration(audio_path), audio_bytes, limit)
            print(
                f"[take-notes] audio: {audio_bytes / (1024 * 1024):.0f} MB exceeds "
                f"{limit // (1024 * 1024)} MB — splitting into {len(plan)} chunks…",
                file=sys.stderr,
            )
            chunks = split_audio(audio_path, audio_out.parent / "chunks", plan)
            segments = transcribe_chunks(chunks, transcribe_one)

    if not segments:
        raise SystemExit(f"{choice.backend} returned no transcript segments")

    print(f"[take-notes] transcribed {len(segments)} segments via {choice.backend}", file=sys.stderr)
    return segments


def _selftest() -> int:
    assert plan_chunks(60.0, 1000, 2000) == [(0.0, 60.0)]
    assert plan_chunks(90.0, 3000, 1000) == [(0.0, 30.0), (30.0, 30.0), (60.0, 30.0)]
    assert abs(sum(plan_chunks(100.0, 2500, 1000)[-1]) - 100.0) < 1e-3, "the last chunk ends at the end"

    assert request_fields("m", None) == {"model": "m", "response_format": "verbose_json", "temperature": "0"}
    assert request_fields("m", "es")["language"] == "es"

    assert shift_segments([{"start": 1.0, "end": 2.0, "text": "a"}], 10) == [
        {"start": 11.0, "end": 12.0, "text": "a"}]
    assert _segments_from_response({"segments": [{"start": 0, "end": 1.5, "text": " hola "}, {"text": " "}]}) == [
        {"start": 0.0, "end": 1.5, "text": "hola"}]
    assert _segments_from_response({"text": "solo texto"}) == [{"start": 0.0, "end": 0.0, "text": "solo texto"}]

    parakeet = {
        "text": "Para esta tarta. Hornea 25 minutos.",
        "sentences": [
            {"start": 0.0, "end": 8.4, "text": " Para esta tarta.", "duration": 8.4, "tokens": []},
            {"start": 8.4, "end": 15.26, "text": " Hornea 25 minutos.", "confidence": 0.9},
            {"start": 15.3, "end": 15.4, "text": "  "},
        ],
    }
    assert segments_from_parakeet(parakeet) == [
        {"start": 0.0, "end": 8.4, "text": "Para esta tarta."},
        {"start": 8.4, "end": 15.26, "text": "Hornea 25 minutos."},
    ], segments_from_parakeet(parakeet)
    assert segments_from_parakeet({"text": "x", "sentences": []}) == [{"start": 0.0, "end": 0.0, "text": "x"}]
    assert segments_from_parakeet({}) == []

    cmd = parakeet_command(["parakeet-mlx"], "org/model", Path("/a/audio.mp3"), Path("/a/out"))
    assert cmd[:2] == ["parakeet-mlx", "/a/audio.mp3"], cmd
    for flag, value in (("--model", "org/model"), ("--output-format", "json"),
                        ("--output-template", "{filename}"), ("--output-dir", "/a/out")):
        assert cmd[cmd.index(flag) + 1] == value, (flag, cmd)

    print("selftest: ok")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    if len(sys.argv) < 2:
        print(__doc__.split("\n\n")[-1], file=sys.stderr)
        raise SystemExit(2)

    video = sys.argv[1]
    audio_out = Path(sys.argv[2]) if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else Path("audio.mp3")
    at = sys.argv.index("--backend") if "--backend" in sys.argv else None
    forced = sys.argv[at + 1] if at is not None and at + 1 < len(sys.argv) else None
    if at is not None and forced not in BACKENDS:
        raise SystemExit(f"unknown backend {forced!r}: use {', '.join(BACKENDS)}")
    chosen = current(forced)
    if chosen is None:
        raise SystemExit("No usable transcription backend. Run transcription.py to see why.")
    segments = transcribe_video(video, audio_out, chosen)
    print(json.dumps({"backend": chosen.backend, "model": chosen.model, "segments": segments}, indent=2))
