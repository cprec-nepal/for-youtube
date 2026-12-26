"""Render the final video with FFmpeg: scene cards + voice + ambient music.

Strategy: each scene is a rendered PNG card (captions baked in, so no font
issues), timed to its narration chunk. Scenes are concatenated and the full
voice track + a synthesized ambient loop are mixed underneath.
"""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import numpy as np

from . import config, visuals
from .tts import FFMPEG, probe_duration

SIZES = {"longform": (1920, 1080), "shorts": (1080, 1920)}


def generate_music(duration: float, out_path: Path, bpm: float = 72.0) -> Path:
    """Synthesize a soft ambient pad loop — no external audio assets needed."""
    sr = 44100
    total = int(sr * max(duration, 4.0))
    t = np.arange(total) / sr

    chords = np.array([
        [261.63, 329.63, 392.00, 493.88],  # Cmaj7
        [220.00, 261.63, 329.63, 392.00],  # Am7
        [174.61, 220.00, 261.63, 349.23],  # Fmaj7
        [196.00, 246.94, 293.66, 392.00],  # G
    ])
    seg = int(sr * (60.0 / bpm) * 4)  # one chord per 4 beats
    # Vectorised per chord segment: keeps memory small and renders in seconds
    # instead of minutes for a 10-minute video.
    parts: list[np.ndarray] = []
    for start in range(0, total, seg):
        n = min(seg, total - start)
        f = chords[(start // seg) % len(chords)]
        phase = np.outer((start + np.arange(n)) / sr, f)
        s = np.sin(2 * np.pi * phase).sum(axis=1)
        s += 0.35 * np.sin(4 * np.pi * phase).sum(axis=1)
        parts.append(s / (len(f) * 1.35))
    mix = np.concatenate(parts).astype(np.float64)

    # slow tremolo + fade in/out
    trem = 0.75 + 0.25 * np.sin(2 * np.pi * 0.15 * t)
    mix *= trem
    fade = int(sr * 2.0)
    mix[:fade] *= np.linspace(0, 1, fade)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.16  # low bed level

    pcm = (mix * 32767).astype(np.int16)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_path


def _concat_scenes(scene_paths: list[Path], durations: list[float],
                   list_path: Path) -> Path:
    lines = []
    for p, d in zip(scene_paths, durations):
        lines.append(f"file '{p}'")
        lines.append(f"duration {d:.3f}")
    lines.append(f"file '{scene_paths[-1]}'")
    list_path.write_text("\n".join(lines), encoding="utf-8")
    return list_path


def _concat_audio(audio_paths: list[Path], list_path: Path) -> Path:
    lines = [f"file '{p}'" for p in audio_paths]
    list_path.write_text("\n".join(lines), encoding="utf-8")
    return list_path


def build_video(workdir: Path, pillar: dict, scenes: list[dict],
                voice_clips: list[tuple[Path, float]], mode: str) -> Path:
    """Assemble everything into workdir/video.mp4."""
    mascot = visuals.generate_mascot()
    size = SIZES[mode]
    total = len(scenes)

    scene_paths: list[Path] = []
    for i, scene in enumerate(scenes):
        p = workdir / f"scene_{i:02d}.png"
        visuals.render_scene(pillar, scene["caption"], p, size, mascot, i, total)
        scene_paths.append(p)

    durations = [d for _, d in voice_clips]
    voice_total = sum(durations)

    scenes_list = _concat_scenes(scene_paths, durations, workdir / "scenes.txt")
    music = generate_music(voice_total, workdir / "music.wav")
    voice_list = _concat_audio([p for p, _ in voice_clips], workdir / "voice.txt")
    srt = workdir / "captions.srt"
    from .captions import build_srt
    build_srt(durations, [s["caption"] for s in scenes], srt)

    # join voice chunks into one track
    voice_full = workdir / "voice_full.mp3"
    subprocess.run(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(voice_list),
         "-c", "copy", str(voice_full)],
        check=True, capture_output=True,
    )

    out_path = workdir / "video.mp4"
    cmd = [
        FFMPEG, "-y",
        "-f", "concat", "-safe", "0", "-i", str(scenes_list),
        "-i", str(voice_full),
        "-i", str(music),
        "-filter_complex",
        "[2:a]volume=0.5[bed];[1:a][bed]amix=inputs=2:duration=first:dropout_transition=2[aout]",
        "-map", "0:v", "-map", "[aout]", "-r", "25",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        # fallback: mpeg4 encoder (works on every ffmpeg build)
        cmd[cmd.index("libx264")] = "mpeg4"
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError("ffmpeg assembly failed:\n" + proc.stderr[-2000:])
    return out_path
