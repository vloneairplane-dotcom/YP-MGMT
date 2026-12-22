"""Configuration loaded from environment / .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS: set[int] = {
    int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x
}
NAG_DEFAULT_DAYS = max(0, int(os.getenv("REMIND_EVERY_DAYS", "3") or 0))  # cycle nag every N days; 0 = off
GROUP_CHAT_ID = int(os.getenv("GROUP_CHAT_ID") or 0) or None
# Render (and similar PaaS) inject PORT — honor it so the proxy can reach us
DASH_PORT = int(os.getenv("PORT") or os.getenv("DASH_PORT", "8000"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip() or ""
VAULT_CHAT_ID = int(os.getenv("VAULT_CHAT_ID") or 0) or None
DEMO_SEED = os.getenv("DEMO_SEED", "0").strip().lower() in {"1", "true", "yes"}
# Web panel privacy: crew identities (names, @usernames, avatar initials) stay
# off the website unless you explicitly opt in. The Telegram group is unaffected.
SHOW_MEMBERS = os.getenv("SHOW_MEMBERS", "0").strip().lower() in {"1", "true", "yes"}

DB_PATH = BASE_DIR / os.getenv("DB_PATH", "data/yp_mgmt.db")

# ---------- Roles ----------
ROLES = {
    "artist": {"label": "آرتیست", "emoji": "🎤"},
    "producer": {"label": "پرودیوسر", "emoji": "🎛️"},
    "designer": {"label": "دیزاینر", "emoji": "🎨"},
    "manager": {"label": "منیجر", "emoji": "🧑‍💼"},
    "admin": {"label": "ادمین", "emoji": "👑"},
}

# Who can manage projects / assign tasks
MANAGER_ROLES = {"manager", "admin"}

# ---------- Project ----------
PROJECT_TYPES = {
    "beat": {"label": "بیت", "emoji": "🎹"},
    "demo": {"label": "دمو", "emoji": "🎙️"},
    "single": {"label": "سینگل", "emoji": "💿"},
    "ep": {"label": "ای‌پی / آلبوم", "emoji": "📀"},
    "cover": {"label": "کاور / عکاسی", "emoji": "📸"},
    "mv": {"label": "موزیک‌ویدیو", "emoji": "🎬"},
    "mix": {"label": "میکس / مستر", "emoji": "🎚️"},
    "other": {"label": "سایر", "emoji": "📦"},
}

PROJECT_STATUSES = {
    "idea": {"label": "ایده", "emoji": "💡"},
    "demo": {"label": "دمو", "emoji": "🎤"},
    "record": {"label": "ضبط", "emoji": "🎙️"},
    "mix": {"label": "میکس", "emoji": "🎛️"},
    "master": {"label": "مستر", "emoji": "🎚️"},
    "release": {"label": "ریلیز", "emoji": "🚀"},
    "done": {"label": "تمام‌شده", "emoji": "✅"},
}

STATUS_FLOW = ["idea", "demo", "record", "mix", "master", "release", "done"]

TASK_STATUSES = {
    "pending": {"label": "در انتظار", "emoji": "⏳"},
    "doing": {"label": "در حال انجام", "emoji": "🔄"},
    "review": {"label": "در حال بررسی", "emoji": "🔍"},
    "done": {"label": "انجام‌شده", "emoji": "✅"},
}

TASK_PRIORITIES = {
    "low": {"label": "کم", "emoji": "🟢"},
    "normal": {"label": "معمولی", "emoji": "🟡"},
    "high": {"label": "زیاد", "emoji": "🟠"},
    "urgent": {"label": "فوری", "emoji": "🔴"},
}

IDEA_CATEGORIES = {
    "concept": {"label": "کانسپت آهنگ", "emoji": "🎵"},
    "beat": {"label": "بیت و سبک", "emoji": "🎹"},
    "lyrics": {"label": "تم متن", "emoji": "📝"},
    "visual": {"label": "کاور و ویژوال", "emoji": "🎨"},
    "release": {"label": "استراتژی ریلیز", "emoji": "📣"},
    "collab": {"label": "کالب و همکاری", "emoji": "🤝"},
}


# ---------- File vault ----------
FILE_CATEGORIES = {
    "beat": {"label": "بیت", "emoji": "🎹"},
    "vocal": {"label": "وکال", "emoji": "🎤"},
    "cover": {"label": "کاور و عکس", "emoji": "🎨"},
    "mix": {"label": "میکس/مستر", "emoji": "🎚️"},
    "mv": {"label": "ویدیو", "emoji": "🎬"},
    "doc": {"label": "سند و متن", "emoji": "📄"},
    "other": {"label": "متفرقه", "emoji": "📦"},
}

# ───────────────────────── English label layer (web panel only) ─────────────────────────
# The Telegram bot stays Persian; the dashboard speaks English. Same keys, same
# emoji, English labels — so a status/type set from the bot renders correctly.
LABELS_EN = {
    "role": {
        "artist": "Artist", "producer": "Producer", "designer": "Designer",
        "manager": "Manager", "admin": "Admin", "": "No role",
    },
    "ptype": {
        "beat": "Beat", "demo": "Demo", "single": "Single", "ep": "EP / Album",
        "cover": "Cover / Photo", "mv": "Music Video", "mix": "Mix / Master", "other": "Other",
    },
    "status": {
        "idea": "Idea", "demo": "Demo", "record": "Recording", "mix": "Mixing",
        "master": "Mastering", "release": "Release", "done": "Done",
    },
    "tstatus": {
        "pending": "Pending", "doing": "In progress", "review": "In review", "done": "Done",
    },
    "prio": {"low": "Low", "normal": "Normal", "high": "High", "urgent": "Urgent"},
    "icat": {
        "concept": "Song concept", "beat": "Beat & style", "lyrics": "Lyric theme",
        "visual": "Cover & visual", "release": "Release strategy", "collab": "Collab",
        "": "Idea",
    },
    "fcat": {
        "beat": "Beat", "vocal": "Vocal", "cover": "Cover / Artwork", "mix": "Mix / Master",
        "mv": "Video", "doc": "Docs", "other": "Other",
    },
}


EMPTY_EMOJI = {"role": "👤", "icat": "💡", "status": "❓", "ptype": "📦",
               "tstatus": "⏳", "prio": "🟡", "fcat": "📦"}


def meta(kind: str, key: str, fallback: dict | None = None) -> dict:
    """{'emoji','label','key'} for a config key, label in English (LABELS_EN).

    Emoji always come from the Persian config maps (same icon in both UIs);
    unknown / empty keys get a neutral one instead of leaking raw text."""
    src = {"role": ROLES, "ptype": PROJECT_TYPES, "status": PROJECT_STATUSES,
           "tstatus": TASK_STATUSES, "prio": TASK_PRIORITIES,
           "icat": IDEA_CATEGORIES, "fcat": FILE_CATEGORIES}.get(kind, {})
    key = key or ""
    base = dict(src.get(key) or fallback or {})
    base.setdefault("emoji", EMPTY_EMOJI.get(kind, "•"))
    base["label"] = LABELS_EN.get(kind, {}).get(
        key, (key.replace("_", " ").title() if key else "—"))
    base["key"] = key
    return base


# which category each role works in most — starred first in pickers
ROLE_FILE_CAT = {"producer": "beat", "artist": "vocal", "designer": "cover"}
