"""Orchestrator — one command runs the whole machine:

    python -m src.pipeline draft longform     # AI drafts a video (approval gate)
    python -m src.pipeline produce <id>       # render video + thumbnail
    python -m src.pipeline publish <id>        # upload + schedule + playlist
    python -m src.pipeline run longform       # draft -> produce -> publish
    python -m src.pipeline report             # weekly analytics -> REPORT.md

State lives in data/ideas.json so GitHub Actions runs are stateless.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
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


def used_titles() -> list[str]:
    ideas = _load(config.IDEAS_FILE, {"ideas": []})["ideas"]
    pub = _load(config.PUBLISHED_FILE, {"published": []})["published"]
    return [i["title"] for i in ideas] + [p.get("title", "") for p in pub]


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
        topic = trends.pick_topic(pillar, used_titles(), __import__("random").Random())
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
    if idea["status"] != "produced":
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
    p.add_argument("--count", type=int, default=1)

    p = sub.add_parser("produce")
    p.add_argument("idea_id")

    p = sub.add_parser("publish")
    p.add_argument("idea_id")

    p = sub.add_parser("run")
    p.add_argument("mode", choices=["longform", "shorts"])
    p.add_argument("--count", type=int, default=1)

    sub.add_parser("report")

    args = ap.parse_args()
    if args.cmd == "draft":
        draft(args.mode, args.count)
    elif args.cmd == "produce":
        print(produce(args.idea_id))
    elif args.cmd == "publish":
        print(publish_idea(args.idea_id))
    elif args.cmd == "run":
        run(args.mode, args.count)
    elif args.cmd == "report":
        report()


if __name__ == "__main__":
    sys.exit(main())
