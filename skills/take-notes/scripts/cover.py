#!/usr/bin/env -S uv run --script
"""Find the finished dish in a recipe video and cut it out as the note's cover.

A video's thumbnail is a title card more often than a dish: words over the
food, or every dish of a three-recipe video at once. The dish itself is almost
always shown plated right after the last step, so this looks there and only
there — one short window, one image to read — instead of at every frame:

    uv run cover.py sheet <url-or-file> --from 434
    uv run cover.py pick --out-dir <dir sheet printed> --cell 4

`sheet` fetches only the window (a URL through yt-dlp, video only, at most
720p; a local file is read in place) and tiles a frame every few seconds into
one contact sheet. `pick` cuts the chosen cell out at full resolution as
`cover.jpg`, which render.py embeds into the note through `--thumbnail`.

Stdlib only; it shells out to yt-dlp, ffmpeg and ffprobe, which video sources
already need.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlparse

COLS = 5
CELL_WIDTH = 300          # 5 × 300 px stays under the width a model reads unscaled
DEFAULT_SPAN_S = 60.0     # the plated shot came 27 s after the last step in the case this was built on
DEFAULT_EVERY_S = 2.0
MAX_CELLS = 40            # one sheet stays legible; past this, narrow the window or space the frames
COVER_WIDTH = 960         # wide enough for the poster, small enough to embed
PLAN_FILE = "cover.json"
CLIP_STEM = "clip"


@dataclass(frozen=True)
class Plan:
    """What `pick` needs to find the frame `sheet` showed in a given cell."""

    source: str     # the downloaded clip, or the local file itself
    offset: float   # where the window starts inside `source`
    origin: float   # where the window starts in the original video, for the labels
    every: float
    cells: int
    cols: int = COLS


def is_url(source: str) -> bool:
    parsed = urlparse(source)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def window(start: float, end: float | None, length: float | None = None) -> tuple[float, float]:
    """The [start, end) seconds to look at, inside the video when its length is known."""
    if start < 0:
        raise ValueError(f"--from must be 0 or more, got {start:g}")
    end = start + DEFAULT_SPAN_S if end is None else end
    if length is not None:
        if start >= length:
            raise ValueError(f"--from {start:g} s is past the end of the video ({length:g} s)")
        end = min(end, length)
    if end <= start:
        raise ValueError(f"--to ({end:g}) must come after --from ({start:g})")
    return start, end


def cell_count(seconds: float, every: float) -> int:
    if every <= 0:
        raise ValueError(f"--every must be more than 0, got {every:g}")
    cells = max(1, math.ceil(seconds / every - 1e-6))
    if cells > MAX_CELLS:
        raise ValueError(
            f"{seconds:g} s at one frame every {every:g} s is {cells} cells; one sheet holds "
            f"{MAX_CELLS} — narrow the window or raise --every"
        )
    return cells


def rows_of(plan: Plan) -> int:
    return math.ceil(plan.cells / plan.cols)


def sample_filter(plan: Plan) -> str:
    """The frames the sheet shows, one per interval.

    `pick` runs this same chain and keeps one frame of it, so the cover is the
    very frame in the cell. Seeking to a computed time instead lands wherever
    the fps filter did not: a second off is a different shot in an edited video.
    """
    return f"fps=1/{plan.every:g}"


def clock(seconds: float) -> str:
    whole = int(round(seconds))
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def sheet_filter(plan: Plan) -> str:
    return f"{sample_filter(plan)},scale={CELL_WIDTH}:-2,tile={plan.cols}x{rows_of(plan)}"


def cover_filter(plan: Plan, cell: int) -> str:
    """Keep the frame of `cell` (1-based) from the sheet's own sampling."""
    if not 1 <= cell <= plan.cells:
        raise ValueError(f"--cell must be between 1 and {plan.cells}, got {cell}")
    return f"{sample_filter(plan)},select='eq(n,{cell - 1})',scale='min({COVER_WIDTH},iw)':-2"


def window_input(plan: Plan) -> list[str]:
    return ["-ss", f"{plan.offset:g}", "-t", f"{plan.cells * plan.every:g}", "-i", plan.source]


def legend(plan: Plan) -> list[str]:
    """One line per row of the sheet: the time in the original video of each cell."""
    lines = []
    for row in range(rows_of(plan)):
        first = row * plan.cols + 1
        last = min(first + plan.cols - 1, plan.cells)
        times = "  ".join(
            f"{cell}≈{clock(plan.origin + (cell - 1) * plan.every)}" for cell in range(first, last + 1)
        )
        lines.append(f"  row {row + 1}: {times}")
    return lines


def _need(*tools: str) -> None:
    missing = [t for t in tools if shutil.which(t) is None]
    if missing:
        raise SystemExit(
            f"cover: {', '.join(missing)} not installed — run setup.py, or `brew install {' '.join(missing)}`"
        )


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, stdout=sys.stderr, stderr=sys.stderr)
    if result.returncode != 0:
        raise SystemExit(f"cover: {cmd[0]} failed (exit {result.returncode})")


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise SystemExit(f"cover: ffprobe could not read the length of {path}: {out.stderr.strip()}")


def fetch_clip(url: str, start: float, end: float, out_dir: Path) -> Path:
    """Only the window, video only: a minute at 720p is a few MB, the whole video is not."""
    _need("yt-dlp", "ffmpeg")
    _run([
        "yt-dlp", "--quiet", "--no-warnings", "--no-playlist",
        "-f", "bv*[height<=720]/b[height<=720]/bv*/b",
        "--download-sections", f"*{start:g}-{end:g}",
        "-o", str(out_dir / f"{CLIP_STEM}.%(ext)s"),
        "--", url,
    ])
    clips = sorted(p for p in out_dir.glob(f"{CLIP_STEM}.*") if p.suffix not in (".part", ".json"))
    if not clips:
        raise SystemExit(f"cover: yt-dlp wrote no clip to {out_dir}")
    return clips[0]


def plan_window(source: str, start: float, end: float | None, every: float, out_dir: Path) -> Plan:
    if is_url(source):
        first, last = window(start, end)
        clip = fetch_clip(source, first, last, out_dir)
        length = probe_duration(clip)
        return Plan(str(clip), 0.0, first, every, cell_count(length, every))
    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise SystemExit(f"cover: no such file {path}")
    first, last = window(start, end, probe_duration(path))
    return Plan(str(path), first, first, every, cell_count(last - first, every))


def write_sheet(plan: Plan, out_dir: Path) -> Path:
    sheet = out_dir / "sheet.jpg"
    _run([
        "ffmpeg", "-v", "error", "-y", *window_input(plan),
        "-vf", sheet_filter(plan), "-frames:v", "1", "-q:v", "4", str(sheet),
    ])
    return sheet


def write_cover(plan: Plan, cell: int, out_dir: Path) -> Path:
    cover = out_dir / "cover.jpg"
    _run([
        "ffmpeg", "-v", "error", "-y", *window_input(plan),
        "-vf", cover_filter(plan, cell), "-frames:v", "1", "-q:v", "3", str(cover),
    ])
    return cover


def save_plan(plan: Plan, out_dir: Path) -> None:
    (out_dir / PLAN_FILE).write_text(json.dumps(asdict(plan)), encoding="utf-8")


def load_plan(out_dir: Path) -> Plan:
    try:
        return Plan(**json.loads((out_dir / PLAN_FILE).read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise SystemExit(f"cover: no {PLAN_FILE} in {out_dir} — run `cover.py sheet` first")


def cmd_sheet(args: argparse.Namespace) -> int:
    _need("ffmpeg", "ffprobe")
    out_dir = Path(args.out_dir).expanduser() if args.out_dir else Path(tempfile.mkdtemp(prefix="take-notes-cover-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        plan = plan_window(args.source, args.start, args.end, args.every, out_dir)
    except ValueError as err:
        print(f"cover: {err}", file=sys.stderr)
        return 2
    sheet = write_sheet(plan, out_dir)
    save_plan(plan, out_dir)
    print(f"sheet: {sheet}")
    print(f"out-dir: {out_dir}")
    print(f"grid: {plan.cols} columns × {rows_of(plan)} rows, left to right then top to bottom; "
          f"cell = (row - 1) × {plan.cols} + column")
    print("times are approximate, to orient by; the cell number is what `pick` takes")
    print("\n".join(legend(plan)))
    print(f"next: cover.py pick --out-dir {out_dir} --cell <n>")
    return 0


def cmd_pick(args: argparse.Namespace) -> int:
    _need("ffmpeg")
    out_dir = Path(args.out_dir).expanduser()
    plan = load_plan(out_dir)
    try:
        cover = write_cover(plan, args.cell, out_dir)
    except ValueError as err:
        print(f"cover: {err}", file=sys.stderr)
        return 2
    print(f"cover: {cover}")
    return 0


def _selftest() -> int:
    assert window(434, None) == (434, 494)
    assert window(434, 470) == (434, 470)
    assert window(30, None, length=50) == (30, 50), "the window stops at the end of the video"
    for bad in ((-1, None, None), (10, 5, None), (60, None, 50)):
        try:
            window(*bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"window{bad} should refuse")

    assert cell_count(60, 2) == 30
    assert cell_count(59.9, 2) == 30, "a partial last interval still gets its cell"
    assert cell_count(60.0000001, 2) == 30, "float noise from ffprobe adds no empty cell"
    assert cell_count(1, 2) == 1
    for bad in ((60, 0), (120, 2)):
        try:
            cell_count(*bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"cell_count{bad} should refuse")

    plan = Plan("clip.mp4", 0.0, 475.0, 2.0, 30)
    assert rows_of(plan) == 6
    assert rows_of(Plan("x", 0, 0, 2, 31)) == 7
    assert cover_filter(plan, 4) == "fps=1/2,select='eq(n,3)',scale='min(960,iw)':-2", (
        "pick keeps the 4th frame of the sheet's own sampling"
    )
    assert window_input(Plan("v.mp4", 100.0, 100.0, 2.0, 5)) == ["-ss", "100", "-t", "10", "-i", "v.mp4"], (
        "a local file is read from the window, for as long as the sheet covers"
    )
    for bad in (0, 31):
        try:
            cover_filter(plan, bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"cell {bad} should refuse")

    assert clock(481) == "8:01"
    assert clock(3725) == "1:02:05"
    assert sheet_filter(plan) == "fps=1/2,scale=300:-2,tile=5x6"
    rows = legend(plan)
    assert len(rows) == 6 and rows[0].startswith("  row 1: 1≈7:55  2≈7:57"), rows[0]
    assert "4≈8:01" in rows[0], "the legend labels cells with the original video's time"
    assert rows[-1].endswith("30≈8:53")
    assert legend(Plan("x", 0, 0, 2, 7))[-1] == "  row 2: 6≈0:10  7≈0:12", "a short last row lists only its cells"

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        save_plan(plan, out)
        assert load_plan(out) == plan, "the plan survives the round trip between sheet and pick"

        if shutil.which("ffmpeg") and shutil.which("ffprobe"):
            # Brightness climbs one step a second, so every cell has its own
            # shade and the cover can be matched to the cell it came from.
            video = out / "sample.mp4"
            _run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                  "-i", "nullsrc=s=1280x720:r=10:d=12,geq=lum='16+floor(T)*18':cb=128:cr=128,format=yuv420p",
                  str(video)])
            local = plan_window(str(video), 2, 10, 2, out)
            assert (local.offset, local.cells) == (2, 4)
            sheet = write_sheet(local, out)
            cover = write_cover(local, 3, out)

            def size(p: Path) -> str:
                return subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(p)],
                    capture_output=True, text=True,
                ).stdout.strip()

            def brightness(p: Path, crop: str = "iw:ih:0:0") -> float:
                out = subprocess.run(
                    ["ffmpeg", "-v", "info", "-i", str(p), "-vf",
                     f"crop={crop},signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-f", "null", "-"],
                    capture_output=True, text=True,
                )
                return float(out.stderr.rsplit("YAVG=", 1)[1].split()[0])

            assert size(sheet) == f"{COLS * CELL_WIDTH},168", size(sheet)
            assert size(cover) == "960,540", "the cover is capped at COVER_WIDTH, aspect kept"
            cells = [brightness(sheet, f"{CELL_WIDTH}:168:{i * CELL_WIDTH}:0") for i in range(4)]
            nearest = min(range(4), key=lambda i: abs(cells[i] - brightness(cover)))
            assert nearest == 2, f"the cover is the frame of cell 3, not cell {nearest + 1}: {cells}"
        else:
            print("selftest: ffmpeg not found, skipped the end-to-end sheet and pick", file=sys.stderr)

    print("selftest: ok")
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return _selftest()
    ap = argparse.ArgumentParser(prog="cover", description="Find the finished dish in a recipe video and cut it out as the cover.")
    sub = ap.add_subparsers(dest="command", required=True)

    sheet = sub.add_parser("sheet", help="Tile a window of the video into one contact sheet")
    sheet.add_argument("source", help="Video URL yt-dlp supports, or a local media file")
    sheet.add_argument("--from", dest="start", type=float, required=True,
                       help="Second the window starts at: where the last step starts")
    sheet.add_argument("--to", dest="end", type=float, default=None,
                       help=f"Second the window ends at (default: --from + {DEFAULT_SPAN_S:g})")
    sheet.add_argument("--every", type=float, default=DEFAULT_EVERY_S,
                       help=f"Seconds between frames (default: {DEFAULT_EVERY_S:g})")
    sheet.add_argument("--out-dir", default=None, help="Working folder (default: a new temporary one)")
    sheet.set_defaults(run=cmd_sheet)

    pick = sub.add_parser("pick", help="Cut one cell of the sheet out as cover.jpg")
    pick.add_argument("--out-dir", required=True, help="The folder `sheet` printed")
    pick.add_argument("--cell", type=int, required=True, help="Cell number from the sheet's legend")
    pick.set_defaults(run=cmd_pick)

    args = ap.parse_args()
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
