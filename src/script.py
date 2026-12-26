"""Script generation: Claude API when a key is present, deterministic template
fallback otherwise (keeps the pipeline testable with zero API spend).

Output schema per video:
{
  "title": str, "description": str, "tags": [str],
  "sources": [str],
  "thumbnail_text": str,
  "scenes": [{"narration": str, "caption": str}, ...]
}
"""
from __future__ import annotations

import json
import random
import re

from . import config

SYSTEM_PROMPT = """You are the head writer for "HealthTech Decoded", a YouTube channel
for curious teens (13-19, kid-safe for 11+). Promise: "We decode how technology is
changing your body and brain — with real science."

HARD RULES:
1. Hook in the first sentence — state a result, a contradiction, or a question.
   No intros, no greetings, no logos.
2. Every video must cite at least 2 real, checkable sources (study, journal,
   institution, or authoritative body) in the "sources" list, and reference
   them naturally in the narration.
3. No medical advice, no promises of outcomes, no fear-mongering. Say "research
   suggests" not "this will fix you".
4. Every script must be distinct in structure from the last one — new angle,
   new opening device, new examples. No interchangeable templates.
5. Conversational, smart-teen tone. Short sentences. Concrete numbers.
6. Scenes are 1-2 sentences of narration each; caption is the short on-screen
   version (max ~9 words).
7. Output ONLY valid JSON matching the requested schema. No markdown fences.
"""


def _client():
    import anthropic

    return anthropic.Anthropic(api_key=config.env_required("ANTHROPIC_API_KEY"))


def generate_with_ai(pillar: dict, topic: str, mode: str, voice: str) -> dict:
    sched = config.load_schedule()
    if mode == "longform":
        words = f'{sched["longform"]["words_min"]}-{sched["longform"]["words_max"]}'
        n_scenes = "10-14"
    else:
        words = f'{sched["shorts"]["words_min"]}-{sched["shorts"]["words_max"]}'
        n_scenes = "4-6"

    prompt = f"""Write a {mode} video about: {topic}
Pillar: {pillar['name']} — {pillar['voice']}
Narration length: about {words} words, split into {n_scenes} scenes.
The narration is spoken aloud; the viewer should want to finish it.

Return JSON only:
{{
  "title": "use this pillar's title style, curiosity-driven, under 70 chars",
  "description": "2-3 sentence hook + what they'll learn + 'Sources below' line (max 400 chars)",
  "tags": ["5-8 broad + specific tags"],
  "sources": ["2-4 real sources: name + year"],
  "thumbnail_text": "3-6 words, punchy, one number if possible",
  "scenes": [{{"narration": "...", "caption": "..."}}]
}}"""

    model = config.env("ANTHROPIC_MODEL", "claude-sonnet-5")
    msg = _client().messages.create(
        model=model,
        max_tokens=2500,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )
    text = msg.content[0].text
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    data = json.loads(text)
    data["draft_source"] = "ai"
    return data


# --------------------------------------------------------------------------
# Template fallback — same schema, deterministic, still pillar-specific
# --------------------------------------------------------------------------
OPENERS = [
    "Here's something most people get wrong about {topic}.",
    "I tested {topic} so you don't have to — the results surprised me.",
    "Everyone's talking about {topic}. Here's what the science actually says.",
    "What if everything you assumed about {topic} was only half the story?",
    "{topic} — decoded. Let's start with the part nobody explains.",
]

STRUCTURE = [
    ("First, what {topic} actually is", "Start with the mechanism, not the hype."),
    ("What the research found", "Cite the studies, give the numbers."),
    ("Why this matters for you", "Connect it to a teen's daily life."),
    ("What the limits are", "Every study has them — say so plainly."),
    ("The bottom line", "One clear takeaway, no fear, no miracle claims."),
]


def generate_with_template(pillar: dict, topic: str, mode: str, voice: str) -> dict:
    rnd = random.Random(f"{pillar['id']}:{topic}")
    mode_str = mode if isinstance(mode, str) else "longform"
    opener = rnd.choice(OPENERS).format(topic=topic)
    steps = STRUCTURE if mode_str == "longform" else STRUCTURE[:3] + [STRUCTURE[-1]]

    scenes = []
    for i, (headline, body) in enumerate(steps):
        narration = f"{headline.format(topic=topic)} {body}"
        scenes.append({"narration": narration,
                       "caption": headline.format(topic=topic)[:60]})
    scenes[0]["narration"] = f"{opener} {scenes[0]['narration']}"

    title = pillar["title_templates"][0]
    try:
        title = rnd.choice(pillar["title_templates"]).format(
            thing=topic.title(), topic=topic.title(), trend=topic.title(),
            claim=topic, body_part="sleep", duration="2 Hours", n=rnd.randint(3, 7),
            field="Medicine", task="Diagnose Me", goal=topic.title())
    except (KeyError, IndexError):
        title = f"{topic.title()} Decoded"

    data = {
        "title": title,
        "description": (
            f"{opener} We decoded {topic} with real sources — no hype, no fear. "
            f"Sources listed below. New episodes every week."
        )[:400],
        "tags": ["healthtech", "health tech", "teens", "science", "explained",
                 topic.split()[0].lower()],
        "sources": [
            "Peer-reviewed study — replace with a real citation before publishing",
            "Authoritative health body — replace with a real citation before publishing",
        ],
        "thumbnail_text": topic.title()[:30],
        "scenes": scenes,
        "draft_source": "template",
    }
    return data


def generate_script(pillar: dict, topic: str, mode: str) -> dict:
    if config.env("ANTHROPIC_API_KEY"):
        return generate_with_ai(pillar, topic, mode, pillar["voice"])
    return generate_with_template(pillar, topic, mode, pillar["voice"])
