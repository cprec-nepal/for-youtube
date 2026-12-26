"""Voiceover synthesis. Default: free edge-tts. Optional: ElevenLabs."""
from __future__ import annotations

import asyncio
import subprocess
import warnings
from pathlib import Path

import numpy as np
import imageio_ffmpeg

from . import config

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

EDGE_VOICE_DEFAULT = "en-US-GuyNeural"


def probe_duration(path: Path) -> float:
    """Return media duration in seconds by parsing ffmpeg output."""
    proc = subprocess.run(
        [FFMPEG, "-i", str(path)],
        capture_output=True, text=True,
    )
    for line in proc.stderr.splitlines():
        line = line.strip()
        if line.startswith("Duration:"):
            hhmmss = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = hhmmss.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    raise RuntimeError(f"could not probe duration of {path}")


async def _edge_say(text: str, voice: str, out_path: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(str(out_path))


def _eleven_say(text: str, voice: str, out_path: Path) -> None:
    import requests

    api_key = config.env_required("ELEVENLABS_API_KEY")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice}"
    resp = requests.post(
        url,
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        json={"text": text, "model_id": "eleven_multilingual_v2",
              "voice_settings": {"stability": 0.45, "similarity_boost": 0.75}},
        timeout=120,
    )
    resp.raise_for_status()
    out_path.write_bytes(resp.content)


def synthesize(text: str, out_path: Path, voice: str | None = None) -> Path:
    """Synthesize one narration chunk to an audio file."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if config.env("ELEVENLABS_API_KEY"):
        _eleven_say(text, voice or config.env("ELEVENLABS_VOICE", "Sam"), out_path)
        return out_path
    try:
        asyncio.run(_edge_say(text, voice or EDGE_VOICE_DEFAULT, out_path))
    except Exception as exc:  # pragma: no cover - network dependent
        warnings.warn(f"edge-tts failed ({exc}); run 'pip install edge-tts' or check network")
        raise
    return out_path


def synthesize_scenes(narrations: list[str], workdir: Path,
                      voice: str | None = None) -> list[tuple[Path, float]]:
    """Synthesize every scene and return (audio_path, duration) pairs."""
    out: list[tuple[Path, float]] = []
    for i, narration in enumerate(narrations):
        audio = workdir / f"voice_{i:02d}.mp3"
        synthesize(narration.strip(), audio, voice)
        out.append((audio, probe_duration(audio)))
    return out
