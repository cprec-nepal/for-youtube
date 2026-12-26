# HealthTech Decoded — Fully Automated YouTube Pipeline

An AI-run YouTube channel for teens: **trend research → script → voiceover → animated
video → thumbnail → scheduled publish**, orchestrated by GitHub Actions cron.
The mascot is **DEC**, an animated robot — clearly animated content, so no AI
disclosure label is required and the character carries Shorts → long-form recognition.

> **The honest fine print:** ~90% hands-off. Three things always stay human:
> (1) a one-time 20-minute API setup, (2) the approval click (unless you enable
> full-auto), (3) YouTube itself — AdSense, policy emails, and the fact that
> YouTube's monetization rules *require* original, non-template content. The
> approval gate is a feature, not a bug: it keeps you monetization-safe.

---

## What runs, and when (all times UTC)

| Job | Trigger | What happens |
|---|---|---|
| `weekly-longform.yml` | Fri 08:00 | Drafts one 8–12 min video into `data/ideas.json` |
| `daily-shorts.yml` | Daily 12:00 | Drafts 2 Shorts |
| `weekly-report.yml` | Sun 10:00 | Writes `REPORT.md` with subs/views |

When you're ready to publish: click **Actions → Weekly long-form → Run workflow**
(or **Daily Shorts** for Shorts). This is the one-click approval. It renders,
uploads, sets the thumbnail, adds the playlist and **schedules the video for the
next publishing slot** (Friday 16:00 UTC for long-form). The default
`approval_gate.auto_publish: false` keeps every cron run draft-only. Set it to
`true`, or run a workflow with `auto: true`, to remove the click entirely.

---

## One-time setup (~20 minutes)

1. **Google Cloud project**
   - console.cloud.google.com → new project → enable **YouTube Data API v3**
   - APIs & Services → OAuth consent screen → External → add scope
     `https://www.googleapis.com/auth/youtube` → add yourself as a test user
   - ⚠️ Then set **Publishing status → In production** (Publish app). While an app
     sits in "Testing", refresh tokens expire after 7 days and your crons die
     silently every week. Publishing for a single-user app needs no verification.
   - Credentials → Create OAuth 2.0 Client ID → **Desktop app** → download JSON
     → save as `scripts/client_secret.json`
2. **Verify your YouTube channel** at youtube.com/verify (required for API uploads)
3. **Get the refresh token**
   ```bash
   pip install -r requirements.txt
   python scripts/setup_youtube_auth.py   # opens a browser once
   ```
4. **Push this repo to GitHub**, then add **Repository secrets**
   (Settings → Secrets and variables → Actions):
   `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`,
   and optionally `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`, `PLAYLIST_*`.
   For local use, copy `.env.example` to `.env`; the pipeline loads it automatically.
   - ⚠️ New repos ship with Actions disabled — go to Settings → Actions → General
     → "Allow all actions and reusable workflows" before the crons will run.
   - Cron workflows only run on the **default branch** — keep `main` as default.
5. **Create 5 playlists** on your channel (Body, Tech vs You, Future, Myth, Biohack)
   and paste their IDs as `PLAYLIST_BODY` … `PLAYLIST_BIOHACK` secrets.

That's it. The crons take over from here.

---

## Local test (draft and render; no YouTube account needed)

```bash
pip install -r requirements.txt             # Python 3.11+
python -m src.pipeline draft longform       # writes data/ideas.json
python -m src.pipeline produce <idea_id>    # renders video + thumbnail
# find the video: data/out/<idea_id>/video.mp4
```

Publishing additionally requires the YouTube secrets. The approval command
renders and publishes the pending draft; `run` bypasses the approval gate:

```bash
python -m src.pipeline approve longform     # the approval click (produce + publish)
python -m src.pipeline run longform         # draft -> produce -> publish, no gate
```

Without `ANTHROPIC_API_KEY` the bot uses a built-in template writer, so the whole
pipeline works with zero API spend. With the key, Claude writes every script and
the bot deliberately varies structure, opener and examples per video — that
variation is what keeps the channel clear of YouTube's "mass-produced content"
monetization ban.

## How it works

```
.github/workflows/       cron: weekly long-form, daily Shorts, weekly report
config/pillars.yaml      5 pillars, colors, title formulas, curated topics
config/schedule.yaml     Friday 16:00 UTC slot, shorts cadence, auto_publish flag
src/trends.py            Google Trends rising queries → topics (curated fallback)
src/script.py            Claude script JSON (or template fallback)
src/tts.py               edge-tts (free) or ElevenLabs
src/captions.py          SRT from scene timings
src/visuals.py           DEC mascot + scene cards + thumbnails (Pillow)
src/assemble.py          FFmpeg: scenes + voice + synthesized ambient music
src/publish.py           YouTube API: upload → thumbnail → playlist → schedule
src/pipeline.py          draft | produce | publish | approve | run | report
data/ideas.json          the queue + status of every video (committed to git)
```

## Costs

| Service | Default | Cost |
|---|---|---|
| Voice | edge-tts | free |
| Scripting | template fallback | free (Claude optional) |
| Music/b-roll | synthesized / generated | free |
| Compute | GitHub Actions | free tier (2,000 min/mo) |

Optional upgrades: ElevenLabs (~$5/mo) for a more human voice, Claude API
(~$0.50/video) for stronger scripts.

## Policy & safety notes (read before full-auto)

- Animated DEC = no AI-use disclosure needed. Keep it animated, not photorealistic.
- Health claims: the bot is prompted to cite real sources and avoid promises —
  **review drafted scripts** for the health topics you publish, and replace the
  template fallback's placeholder citations with real ones before publishing.
  The template fallback is for drafting/testing, not a source of verified medical
  claims.
- Never present DEC as a medical professional giving advice — DEC explains science.
- Keep every script distinct (the AI is instructed to vary structure) — template
  sameness is what triggers the inauthentic-content policy.
- **Deadline:** from 1 Feb 2027 the YPP bar for new channels rises to 8,000 watch
  hours / 20M Shorts views. Channels that join before then keep today's lower
  threshold (4,000 h / 10M views).

## Switching to full-auto

In **Actions**, run the workflow with `auto: true`, set
`approval_gate.auto_publish: true`, or locally run
`python -m src.pipeline run longform`. The daily Shorts workflow has the same
`auto` input. Recommended: run gated for the first month, then flip.
