"""Paths, config loading and environment access for the HealthTech Decoded bot."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
CONFIG = ROOT / "config"
DATA = ROOT / "data"
ASSETS = DATA / "assets"
OUT = DATA / "out"
IDEAS_FILE = DATA / "ideas.json"
PUBLISHED_FILE = DATA / "published.json"

ASSETS.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)


def load_yaml(name: str) -> dict:
    with open(CONFIG / name, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_pillars() -> dict:
    return load_yaml("pillars.yaml")


def load_schedule() -> dict:
    return load_yaml("schedule.yaml")


def pillar_by_id(pid: str) -> dict:
    for p in load_pillars()["pillars"]:
        if p["id"] == pid:
            return p
    raise KeyError(f"unknown pillar: {pid}")


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def env_required(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise RuntimeError(
            f"Missing required environment variable {name}. "
            f"See .env.example and README.md."
        )
    return val
