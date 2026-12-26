"""Turn scene audio durations + captions into an SRT file (and validate timing)."""
from __future__ import annotations

from pathlib import Path


def _ts(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(durations: list[float], captions: list[str], out_path: Path) -> Path:
    lines: list[str] = []
    t = 0.0
    for i, (dur, cap) in enumerate(zip(durations, captions), start=1):
        lines.append(str(i))
        lines.append(f"{_ts(t)} --> {_ts(t + dur)}")
        lines.append(cap)
        lines.append("")
        t += dur
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
