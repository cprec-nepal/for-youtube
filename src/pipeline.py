"""Orchestrator — one command runs the whole machine:

    python -m src.pipeline draft longform     # AI drafts a video (approval gate)
    python -m src.pipeline produce <id>       # render video + thumbnail
    python -m src.pipeline publish <id>        # upload + schedule + playlist
    python -m src.pipeline approve longform    # approval click: publish the pending draft
    python -m src.pipeline run longform       # draft -> produce -> publish
    python -m src.pipeline report             # weekly analytics -> REPORT.md

State lives in data/ideas.json so GitHub Actions runs are stateless.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import random
import sys
from pathlib import Path

from . import config, publish, script, trends, tts, visuals
from .assemble import build_video

STATUSES = ("drafted", "produced", "published", "failed")


# ---------------------------------------------------------------- state ----
def _load(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def _save(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def used_topics() -> list[str]:
    ideas = _load(config.IDEAS_FILE, {"ideas": []})["ideas"]
    published = _load(config.PUBLISHED_FILE, {"published": []})["published"]
    return [i.get("topic", "") for i in ideas + published if i.get("topic")]


def add_idea(idea: dict) -> None:
    data = _load(config.IDEAS_FILE, {"ideas": []})
    data["ideas"].append(idea)
    _save(config.IDEAS_FILE, data)


def update_idea(idea_id: str, **fields) -> dict:
    data = _load(config.IDEAS_FILE, {"ideas": []})
    for idea in data["ideas"]:
        if idea["id"] == idea_id:
            idea.update(fields)
            _save(config.IDEAS_FILE, data)
            return idea
    raise KeyError(f"idea {idea_id} not found")


def get_idea(idea_id: str) -> dict:
    data = _load(config.IDEAS_FILE, {"ideas": []})
    for idea in data["ideas"]:
        if idea["id"] == idea_id:
            return idea
    raise KeyError(f"idea {idea_id} not found")


def pending_ideas(mode: str) -> list[dict]:
    """Every idea of this mode still waiting for approval, oldest first."""
    data = _load(config.IDEAS_FILE, {"ideas": []})
    return [i for i in data["ideas"]
            if i.get("mode") == mode and i.get("status") in {"drafted", "produced"}]


def default_count(mode: str) -> int:
    """Use the configured Shorts batch size, or one long-form video."""
    if mode == "shorts":
        return int(config.load_schedule()["shorts"]["per_run"])
    return 1


def approve(mode: str, ensure: bool = False, latest: bool = False) -> list[dict]:
    """The human approval click: render + publish the pending draft(s).

    With ensure=True a missing draft is created first (full-auto cron path).
    With latest=True only the most recent pending idea is published.
    """
    ideas = pending_ideas(mode)
    if not ideas:
        if not ensure:
            raise SystemExit(
                f"no drafted {mode} idea to approve — run 'draft {mode}' first"
            )
        ideas = draft(mode, default_count(mode))
    if latest:
        ideas = ideas[-1:]
    results = []
    for idea in ideas:
        print(f"  approving: {idea['title']}  (id={idea['id']})")
        results.append(publish_idea(idea["id"]))
    return results


# ------------------------------------------------------------- stages ------
def draft(mode: str, count: int = 1) -> list[dict]:
    pillars = config.load_pillars()["pillars"]
    ideas = _load(config.IDEAS_FILE, {"ideas": []})["ideas"]
    pub = _load(config.PUBLISHED_FILE, {"published": []})["published"]
    n_by_pillar = {p["id"]: 0 for p in pillars}
    for i in ideas + pub:
        if i.get("pillar_id") in n_by_pillar:
            n_by_pillar[i["pillar_id"]] += 1

    created = []
    for n in range(count):
        pillar = min(pillars, key=lambda p: n_by_pillar[p["id"]])
        topic = trends.pick_topic(pillar, used_topics(), random.Random())
        print(f"[{mode}] pillar={pillar['name']} topic={topic}")
        meta = script.generate_script(pillar, topic, mode)
        idea_id = hashlib.sha1(
            f"{mode}:{pillar['id']}:{topic}:{dt.datetime.now(dt.timezone.utc).isoformat()}".encode()
        ).hexdigest()[:10]
        idea = {
            "id": idea_id,
            "mode": mode,
            "pillar_id": pillar["id"],
            "pillar_name": pillar["name"],
            "topic": topic,
            "status": "drafted",
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "draft_source": meta.get("draft_source", "unknown"),
            **meta,
        }
        add_idea(idea)
        n_by_pillar[pillar["id"]] += 1
        created.append(idea)
        print(f"  drafted: {idea['title']}  (id={idea_id})")
    return created


def produce(idea_id: str) -> dict:
    idea = get_idea(idea_id)
    workdir = config.OUT / idea_id
    workdir.mkdir(parents=True, exist_ok=True)

    clips = tts.synthesize_scenes([s["narration"] for s in idea["scenes"]], workdir)
    video = build_video(workdir, config.pillar_by_id(idea["pillar_id"]),
                        idea["scenes"], clips, idea["mode"])
    thumb = visuals.render_thumbnail(idea["thumbnail_text"],
                                     config.pillar_by_id(idea["pillar_id"]),
                                     workdir / "thumbnail.png",
                                     visuals.generate_mascot())
    return update_idea(idea_id, status="produced",
                       video_path=str(video), thumb_path=str(thumb))


def publish_idea(idea_id: str) -> dict:
    idea = get_idea(idea_id)
    if idea["status"] == "published" and idea.get("youtube_id"):
        # Approval/retry must not create a duplicate YouTube upload.
        return {
            "id": idea["youtube_id"],
            "url": idea.get("url", f"https://youtube.com/watch?v={idea['youtube_id']}"),
            "scheduled_at": idea.get("scheduled_at"),
        }
    video_path = Path(idea.get("video_path", ""))
    thumb_path = Path(idea.get("thumb_path", ""))
    if (idea["status"] != "produced" or not video_path.is_file()
            or not thumb_path.is_file()):
        # Rendered assets are intentionally gitignored; re-render if a produced
        # state was restored from git without its local output files.
        idea = produce(idea_id)
    playlist = config.env(f"PLAYLIST_{idea['pillar_id'].upper()}")
    result = publish.publish(Path(idea["video_path"]), Path(idea["thumb_path"]),
                             idea, idea["mode"], playlist)
    update_idea(idea_id, status="published", youtube_id=result["id"],
                url=result["url"], scheduled_at=result["scheduled_at"])
    pub = _load(config.PUBLISHED_FILE, {"published": []})
    pub["published"].append({
        "id": idea_id, "title": idea["title"], "mode": idea["mode"],
        "youtube_id": result["id"], "url": result["url"],
        "topic": idea.get("topic", ""), "pillar_id": idea.get("pillar_id", ""),
        "published_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    })
    _save(config.PUBLISHED_FILE, pub)
    return result


def run(mode: str, count: int = 1) -> list[dict]:
    results = []
    for idea in draft(mode, count):
        results.append(publish_idea(idea["id"]))
        print(f"  published: {results[-1]['url']}")
    return results


def report() -> None:
    stats = publish.channel_stats()
    lines = [
        "# HealthTech Decoded — weekly report",
        "",
        f"Channel: **{stats['title']}**",
        f"Subscribers: **{int(stats['subscriberCount']):,}**",
        f"Total views: **{int(stats['viewCount']):,}**",
        f"Videos: **{int(stats['videoCount']):,}**",
        "",
        "_Generated by `python -m src.pipeline report`_",
    ]
    (config.ROOT / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


# ------------------------------------------------------------------ cli ----
def main() -> None:
    ap = argparse.ArgumentParser(prog="healthtech-decoded-bot")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("draft")
    p.add_argument("mode", choices=["longform", "shorts"])
    p.add_argument("--count", type=int, default=None)

    p = sub.add_parser("produce")
    p.add_argument("idea_id")

    p = sub.add_parser("publish")
    p.add_argument("idea_id")

    p = sub.add_parser("approve")
    p.add_argument("mode", choices=["longform", "shorts"])
    p.add_argument("--ensure", action="store_true",
                   help="draft the scheduled batch first if nothing is pending")
    p.add_argument("--latest", action="store_true",
                   help="publish only the most recent pending idea")

    p = sub.add_parser("run")
    p.add_argument("mode", choices=["longform", "shorts"])
    p.add_argument("--count", type=int, default=None)

    sub.add_parser("report")

    args = ap.parse_args()
    if args.cmd == "draft":
        draft(args.mode, args.count if args.count is not None else default_count(args.mode))
    elif args.cmd == "produce":
        print(produce(args.idea_id))
    elif args.cmd == "publish":
        print(publish_idea(args.idea_id))
    elif args.cmd == "approve":
        approve(args.mode, args.ensure, args.latest)
    elif args.cmd == "run":
        run(args.mode, args.count if args.count is not None else default_count(args.mode))
    elif args.cmd == "report":
        report()


if __name__ == "__main__":
    sys.exit(main())
