"""YouTube Data API v3 publishing: upload, thumbnail, playlist, schedule.

Auth uses a long-lived refresh token (created once by scripts/setup_youtube_auth.py)
— no browser needed inside GitHub Actions.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from . import config

SCOPE = "https://www.googleapis.com/auth/youtube"


def get_service():
    creds = Credentials(
        token=None,
        refresh_token=config.env_required("YOUTUBE_REFRESH_TOKEN"),
        client_id=config.env_required("YOUTUBE_CLIENT_ID"),
        client_secret=config.env_required("YOUTUBE_CLIENT_SECRET"),
        token_uri="https://oauth2.googleapis.com/token",
        scopes=[SCOPE],
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def next_slot(mode: str, now: dt.datetime | None = None) -> dt.datetime:
    """Return the next future publishing slot in UTC.

    Long-form uses the configured weekday/time, including today when the slot
    is still ahead (the Friday cron runs before its 16:00 publishing slot).
    Shorts use the next day's 16:00 UTC slot.
    """
    sched = config.load_schedule()
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    else:
        now = now.astimezone(dt.timezone.utc)
    if mode == "longform":
        days_ahead = (sched["longform"]["weekday"] - now.weekday()) % 7
        slot = (now + dt.timedelta(days=days_ahead)).replace(
            hour=sched["longform"]["hour_utc"],
            minute=sched["longform"]["minute_utc"],
            second=0, microsecond=0,
        )
        if slot <= now:
            slot += dt.timedelta(days=7)
        return slot
    slot = now + dt.timedelta(days=1)
    return slot.replace(hour=16, minute=0, second=0, microsecond=0)


def _resumable_upload(request):
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  upload {int(status.progress() * 100)}%")
    return response


def publish(video_path: Path, thumb_path: Path, meta: dict, mode: str,
            playlist_id: str | None = None) -> dict:
    service = get_service()
    publish_at = next_slot(mode).strftime("%Y-%m-%dT%H:%M:%SZ")

    body = {
        "snippet": {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta.get("tags", []),
            "categoryId": config.load_pillars()["channel"]["category_id"],
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": "scheduled",
            "publishAt": publish_at,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=8 * 1024 * 1024,
                            resumable=True, mimetype="video/mp4")
    req = service.videos().insert(
        part="snippet,status", body=body, media=media,
        notifySubscribers=bool(config.load_schedule()["youtube"]["notify_subscribers"]),
    )
    inserted = _resumable_upload(req)
    video_id = inserted["id"]
    print(f"  uploaded: https://youtube.com/watch?v={video_id} (scheduled {publish_at})")

    service.thumbnails().set(
        videoId=video_id,
        media_body=MediaFileUpload(str(thumb_path), mimetype="image/png"),
    ).execute()
    print("  thumbnail set")

    if playlist_id:
        service.playlistItems().insert(
            part="snippet",
            body={"snippet": {"playlistId": playlist_id,
                              "resourceId": {"kind": "youtube#video",
                                             "videoId": video_id}}},
        ).execute()
        print(f"  added to playlist {playlist_id}")

    return {"id": video_id, "url": f"https://youtube.com/watch?v={video_id}",
            "scheduled_at": publish_at}


def channel_stats() -> dict:
    service = get_service()
    resp = service.channels().list(part="statistics,snippet", mine=True).execute()
    items = resp.get("items", [])
    if not items:
        raise RuntimeError("channel not found for this account")
    return {"title": items[0]["snippet"]["title"], **items[0]["statistics"]}


def video_stats(video_id: str) -> dict:
    service = get_service()
    resp = service.videos().list(part="statistics", id=video_id).execute()
    items = resp.get("items", [])
    return items[0]["statistics"] if items else {}
