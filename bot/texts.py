"""All user-facing Persian texts — the studio voice of the bot.

Design system (v2 «studio»):
    ✦ brand line ....... 🎧 یه‌پسر · <bold>section</bold>
    ──────────────────   hairline separators (18× ─)
    • bullets, ▹ sub-bullets, numbered ids as #id
    long lists inside <blockquote expandable>
    every date via date_disp (Jalali, Persian digits, bidi-safe)
"""
from __future__ import annotations

from datetime import datetime

from bot import jdate
from bot.config import (FILE_CATEGORIES, IDEA_CATEGORIES, PROJECT_STATUSES,
                        PROJECT_TYPES, ROLES, TASK_PRIORITIES, TASK_STATUSES)
from bot.utils import date_disp, esc

HAIR = "──────────────────"
BRAND = "🎧 یه‌پسر"
BRAND_FA = "🎧 یه‌پسر · استودیو"
BACK = "🔙 بازگشت"
NO_PERMISSION = "⛔ این بخش فقط برای منیجر/ادمین‌هاست."
CANCELLED = "❎ عملیات لغو شد — هیچ چیزی ذخیره نشد."
NOT_SET_ROLE = "⚠️ هنوز نقشت رو انتخاب نکردی — از منوی اصلی «🎯 نقش من» رو بزن."
UNKNOWN = "🤔 متوجه نشدم — از دکمه‌های زیر استفاده کن."

# ─────────────────────────── onboarding ───────────────────────────
WELCOME = (
    "{brand} <b>به تیم خوش اومدی، {name}</b>\n"
    f"{HAIR}\n"
    "اینجا همه‌چیزِ استودیو مدیریت می‌شه:\n"
    "   • 📁 پروژه و ددلاین   • 🧩 تسک و مسئول   • 🗂 فایل‌ها   • 💡 ایده\n"
    f"{HAIR}\n"
    "اول نقشت رو انتخاب کن تا دروازه باز شه 🚪👇"
)


def role_pick_text(name: str) -> str:
    return (
        f"🎭 <b>{name}</b>، تو تیم کی هستی؟\n"
        f"{HAIR}\n"
        "نقش = دسترسی + وظایف. بعداً می‌تونی عوضش کنی."
    )


ROLES_DESC = (
    "🎤 <b>آرتیست</b> — وکال، رایم، ایده‌های متن\n"
    "🎛️ <b>پرودیوسر</b> — بیت، میکس، مستر\n"
    "🎨 <b>دیزاینر</b> — کاور، تیزر، ویژوال\n"
    "🧑‍💼 <b>منیجر</b> — ساخت پروژه/تسک و ددلاین ⭐\n"
    "👑 <b>ادمین</b> — همه‌دسترسی (فقط با انتصاب مالک)"
)


def role_set_text(role_key: str) -> str:
    r = ROLES[role_key]
    return (
        f"🎉 <b>{r['emoji']} {r['label']}</b> — ثبت شد!\n"
        f"{HAIR}\n"
        "حالا از منوی اصلی شروع کن 👇"
    )


# ─────────────────────────── role requests ───────────────────────────
ROLE_REQUEST_SENT = (
    "🙋 درخواستت برای <b>منیجر</b> ثبت شد.\n"
    f"{HAIR}\n"
    "به مالک ربات اطلاع دادیم — نتیجه رو همین‌جا بهت می‌گیم ✅"
)
ROLE_REQUEST_DUPE = "✋ درخواستت هنوز در صف بررسیه — صبر داشته باش 🙂"
ROLE_ASK_OWNER = (
    "👤 <b>درخواست نقش منیجر</b>\n"
    f"{HAIR}\n"
    "<b>{name}</b> (@{username}) می‌خواد <b>منیجر</b> بشه:\n"
    "بتونه پروژه/تسک بسازه و ددلاین بذاره.\n"
    f"{HAIR}\n"
    "تأیید می‌کنی؟"
)
ROLE_APPROVED_DM = (
    "✅ <b>تأیید شدی!</b> حالا <b>🧑‍💼 منیجر</b> هستی —\n"
    "می‌تونی پروژه و تسک بسازی و ددلاین تعیین کنی 🚀"
)
ROLE_DENIED_DM = "🙅 درخواست منیجر این بار رد شد — جزئیات رو از مالک بپرس."
REFUSE_SELF_ADMIN = "🔐 نقش <b>ادمین/منیجر</b> رو فقط مالک ربات می‌تونه بده — از منوی نقش «🙋 درخواست» رو بزن."
# an owner tapping a working role would strip their own admin power — and then
# every manager button "disappears" from their point of view. Never allow that
# by accident; role changes for the owner go through the admin panel instead.
REFUSE_SELF_DEMOTE_ALERT = "👑 تو مالک رباتی — نقش ادمین رو با یک کلیک از خودت نمی‌گیری."
REFUSE_SELF_DEMOTE = (
    "👑 <b>مالک ربات</b> همیشه <b>ادمین</b> می‌مونه.\n"
    f"{HAIR}\n"
    "انتخاب نقش کاری (خواننده/پرودیوسر/دیزاینر) دسترسی مدیریلت رو پاک می‌کنه،\n"
    "برای همین اینجا اجازه نداره.\n"
    "─\n"
    "اگه واقعاً می‌خوای نقشت رو عوض کنی: <b>🛠 پنل ادمین ← 👥 اعضا ← انتصاب نقش</b>."
)

# ─────────────────────────── main menu ───────────────────────────
MAIN_MENU = (
    "{brand} <b>پنل تیمی</b>\n"
    f"{HAIR}\n"
    "👤 {name} {role_badge}\n"
    f"{HAIR}\n"
    "📊 <b>وضعیت استودیو</b>\n"
    "   ▹ 📁 پروژه فعال: <b>{projects}</b>\n"
    "   ▹ 🧩 تسک: <b>{tasks_done}/{tasks}</b> انجام‌شده\n"
    "   ▹ 🗂 فایل: <b>{files}</b> · 👥 تیم: <b>{members}</b> · 💡 ایده: <b>{ideas}</b>\n"
    f"{HAIR}\n"
    "یکی از دکمه‌ها 👇"
)

HELP = (
    f"{BRAND} <b>· راهنمای سریع</b>\n"
    f"{HAIR}\n"
    "📁 <b>پروژه</b> — بساز، ددلاین شمسی بذار، وضعیت بگیرید\n"
    "🧩 <b>تسک</b> — واگذاری به نفر، اولویت، وضعیت\n"
    "🗂 <b>فایل‌ها</b> — بیت/وکال/کاور هر پروژه بایگانی می‌شه\n"
    "   (روی فایل ریپلای کن و <code>/save</code> بزن تا آرشیو شه)\n"
    "⏰ <b>یادآورها</b> — نزدیک ددلاین و هر چند روز، تگ در گروه\n"
    "💡 <b>ایده‌یاب</b> — بریف کامل از کانسپت تا استراتژی ریلیز\n"
    f"{HAIR}\n"
    "🆔 <b>دستورهای گروه</b>\n"
    "   /start · /team · /tasks · /deadline · /idea · /whoami · /save\n"
    "   /files — فایل‌های پروژه\n"
    "🔐 <b>دستورهای مدیر</b>\n"
    "   /backup · /restore · /wipe · /reset_all\n"
    f"{HAIR}\n"
    "📅 همهٔ تاریخ‌ها <b>شمسی</b> است — مثال: <code>1405/08/16</code> · <code>16 آبان</code> · <code>۱۰ روز دیگر</code>"
)

# ─────────────────────────── projects ───────────────────────────
PROJECT_LIST_HEADER = f"📁 <b>پروژه‌های استودیو</b>\n{HAIR}"
PROJECT_EMPTY = (
    "📁 <b>هنوز پروژه‌ای نیست</b>\n"
    f"{HAIR}\n"
    "اولین پروژه استودیو رو بساز: اسم، نوع، ددلاین و تسک‌ها 🚀"
)
PROJECT_NEW_TITLE = "✨ <b>پروژهٔ تازه</b> — اسم پروژه رو بنویس:"
PROJECT_ASKED_TYPE = "🎚️ نوع پروژه رو انتخاب کن:"
PROJECT_ASKED_DESC = "📝 توضیح کوتاه (یا «-» برای رد):"
PROJECT_ASKED_DL = (
    "⏰ ددلاین پروژه رو مشخص کن <b>(تاریخ شمسی)</b> — یا از دکمه‌ها:"
)


def project_card_short(p) -> str:
    t = PROJECT_TYPES.get(p["ptype"], {"label": "?", "emoji": "📦"})
    s = PROJECT_STATUSES.get(p["status"], {"label": "?", "emoji": "❓"})
    dl = f"⏰ {date_disp(p['deadline'])}" if p["deadline"] else "⏰ بدون ددلاین"
    return f"{t['emoji']} <b>{esc(p['title'])}</b>  ·  {s['emoji']} {s['label']}  ·  {dl}"


def files_line(summary: dict[str, int] | None) -> str:
    """🗂 فایل‌ها: ۳ — 🎹 ۲ · 🎨 ۱"""
    n = sum((summary or {}).values())
    if not n:
        return f"🗂 فایل‌ها: <b>—</b>"
    parts = " · ".join(
        f"{FILE_CATEGORIES.get(c, {'emoji': '📦'})['emoji']} {jdate.fa_num(k)}"
        for c, k in sorted(summary.items(), key=lambda kv: -kv[1])
    )
    return f"🗂 فایل‌ها: <b>{jdate.fa_num(n)}</b> — {parts}"


def project_detail(p, tasks, files_summary: dict[str, int] | None = None) -> str:
    t = PROJECT_TYPES.get(p["ptype"], {"label": "?", "emoji": "📦"})
    s = PROJECT_STATUSES.get(p["status"], {"label": "?", "emoji": "❓"})
    lines = [
        f"{t['emoji']} <b>{esc(p['title'])}</b>",
        HAIR,
        f"📄 {esc(p['description']) or '—'}",
        f"{s['emoji']} وضعیت: <b>{s['label']}</b>",
        f"⏰ ددلاین: <b>{date_disp(p['deadline'])}</b>",
    ]
    nag = p["nag_days"] if "nag_days" in p.keys() else None
    if nag is not None:
        extra = "🔕 خاموش" if nag == 0 else f"🔁 هر {jdate.fa_num(nag)} روز یادآوری"
        lines.append(f"⏱ {extra}")
    lines.append(f"{files_line(files_summary)}")
    lines += [HAIR, f"📋 <b>تسک‌ها ({jdate.fa_num(len(tasks))}):</b>"]
    body = []
    if not tasks:
        body.append("   — هنوز تسکی ثبت نشده")
    for tk in tasks:
        ts = TASK_STATUSES.get(tk["status"], {"label": "?", "emoji": "❓"})
        pr = TASK_PRIORITIES.get(tk["priority"], {"label": "?", "emoji": "🟡"})
        who = esc(tk["assignee_name"]) or "—"
        body.append(
            f"   {ts['emoji']} <b>#{jdate.fa_num(tk['id'])}</b> {esc(tk['title'])}\n"
            f"      👤 {who} · {pr['emoji']} {pr['label']} · ⏰ {date_disp(tk['deadline'])}"
        )
    lines.append("<blockquote expandable>\n" + "\n".join(body) + "\n</blockquote>")
    return "\n".join(lines)


# ─────────────────────────── tasks ───────────────────────────
TASK_NEW_TITLE = "🧩 <b>تسک تازه</b> — عنوان تسک رو بنویس:"
TASK_NEW_DONE = "✅ <b>تمام شد!</b> تسک ثبت شد 👇"


def task_line(tk) -> str:
    ts = TASK_STATUSES.get(tk["status"], {"label": "?", "emoji": "❓"})
    pr = TASK_PRIORITIES.get(tk["priority"], {"label": "?", "emoji": "🟡"})
    return (
        f"{ts['emoji']} <b>#{jdate.fa_num(tk['id'])}</b> {esc(tk['title'])}\n"
        f"   📁 {esc(tk['project_title'])} · 👤 {esc(tk['assignee_name']) or '—'} · "
        f"{pr['emoji']} {pr['label']} · ⏰ {date_disp(tk['deadline'])}"
    )


# ─────────────────────────── files / vault ───────────────────────────
VAULT_HEADER = f"🗂 <b>آرشیو فایل پروژه</b>\n{HAIR}\nدسته رو انتخاب کن:"
VAULT_PICK_PROJECT = f"🗂 <b>فایل‌های کدوم پروژه؟</b>\n{HAIR}"
VAULT_ASK_CAT = f"📂 <b>کدوم دسته؟</b>\n{HAIR}\nاول فایل‌های مرتبط با نقشِت ستاره دارن ⭐"
VAULT_UPLOAD_ON = (
    "🔴 <b>حالت آپلود فعاله</b>\n"
    f"{HAIR}\n"
    "فایل‌ها رو یکی‌یکی بفرست — خودکار دسته‌بندی و بایگانی می‌شن 👍\n"
    "برای پایان، دکمهٔ «🏁 پایان» رو بزن.\n"
    f"<i>(تا {jdate.fa_num(3)} دقیقه وقت داری)</i>"
)


def vault_uploaded(n: int, cat: str) -> str:
    meta = FILE_CATEGORIES.get(cat, {"label": cat, "emoji": "📦"})
    return (f"{meta['emoji']} <b>{meta['label']}</b> — {jdate.fa_num(n)} فایل این دور ثبت شد ✅")


FILE_SENT_TOAST = "📤 برات ارسال شد"
FILE_DELETED = "🗑 فایل حذف شد."
FILE_NOT_FOUND = "⚠️ این فایل دیگه وجود نداره (حذف شده)."


def file_head(f, p_title: str) -> str:
    meta = FILE_CATEGORIES.get(f["category"], {"label": f['category'], 'emoji': '📦'})
    who = esc(f["uploader_name"]) if "uploader_name" in f.keys() and f["uploader_name"] else "؟"
    return (
        f"{meta['emoji']} <b>{esc(f['title'] or meta['label'])}</b>\n"
        f"{HAIR}\n📁 {esc(p_title)} · 👤 {who} · 🗓 {fmt_dt(f['created_at'])}"
    )


def save_needs_reply() -> str:
    return ("📌 <b>/save</b> باید روی یک فایل <b>ریپلای</b> بشه —\n"
            "روی همون وویس/عکس/سند ریپلای کن و <code>/save</code> بنویس، "
            "بعد پروژه و دسته رو انتخاب می‌کنی 🗂")


# ─────────────────────────── misc sections ───────────────────────────
TEAM_HEADER = f"👥 <b>تیم یه‌پسر</b>\n{HAIR}"
STATS_HEADER = f"📊 <b>آمار استودیو</b>\n{HAIR}"
DEADLINE_HEADER = f"⏰ <b>ددلاین‌های نزدیک</b>\n{HAIR}"
GROUP_LOCK_DM = (
    "🔐 <b>این ربات فقط توی گروه کاری فعاله</b>\n"
    f"{HAIR}\n"
    "اگه عضو تیمی: توی گروه <code>/start</code> بزن 🚀\n"
    "اگه عضو تیم نیستی: اینجا جای تو نیست 🙂"
)


def idea_card(category: str, text: str) -> str:
    meta = IDEA_CATEGORIES.get(category, {"label": "ایده", "emoji": "💡"})
    return (f"{meta['emoji']} <b>ایده — {meta['label']}</b>\n{HAIR}\n{text}")


def full_brief_text(brief: dict[str, str]) -> str:
    lines = [f"🧠 <b>بریف کامل پروژه — از ایده تا ریلیز</b>", HAIR]
    for key, text in brief.items():
        emoji, label = "💡", key
        meta = IDEA_CATEGORIES.get(key)
        if meta:
            emoji, label = meta["emoji"], meta["label"]
        lines.append(f"{emoji} <b>{label}:</b>\n{text}")
    lines.append(HAIR)
    lines.append("💡 با <code>/idea</code> می‌تونی دور بعدی ایده‌ها رو بگیری.")
    return "\n".join(lines)


# ─────────────────────────── panel/webapp ───────────────────────────
def panel_link_text(url: str) -> str:
    return (f"🌐 <b>پنل وب تیم</b>\n{HAIR}\n"
            f"آدرس: <a href=\"{url}\">باز کردن پنل</a>\n"
            "اگه تلگرام وب‌اپ رو ساپورت نکنه، از لینک استفاده کن 👆")


def fmt_dt(iso: str | None) -> str:
    """ISO timestamp → '۱۴۰۵/۰۸/۰۶ — ۱۲:۳۱' (Jalali, Persian digits)."""
    if not iso:
        return "—"
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    j = jdate.jalali_disp(dt.strftime("%Y-%m-%d"))
    if not j:
        return iso[:16].replace("T", " ")
    time_str = f"{dt.hour:02d}:{dt.minute:02d}".translate(jdate.FA_DIGITS)
    return f"{j} — {time_str}"
