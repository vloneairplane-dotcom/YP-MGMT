"""Per-project file vault (🗂).

Two entry flows:
  • «⬆️ آپلود فایل» from the project archive → pick a category → the bot enters
    an upload window; every media/file the user sends is copied into the vault
    (optional VAULT_CHAT_ID channel) and catalogued silently with a 👍 reaction.
  • /save as a reply to any file message in the group → pick project + category.

Duplicate files (same Telegram file_unique_id in the same project) get 🤝 and
are never stored twice. Deletion: uploader or a manager, with a confirm step.
"""
from __future__ import annotations

import logging
import time

from telegram import Update
from telegram.ext import ContextTypes

from bot import database as db
from bot import keyboards as kb
from bot import texts
from bot.config import FILE_CATEGORIES, ROLE_FILE_CAT, VAULT_CHAT_ID
from bot.jdate import fa_num
from bot.utils import esc, is_manager, user_of

logger = logging.getLogger(__name__)

UPLOAD_TTL = 180  # seconds of upload mode after choosing a category
PAGE = 8          # files per page

def _describe(msg):
    """(kind, file_id, file_unique_id, default_title) of a media message."""
    if getattr(msg, "audio", None):
        a = msg.audio
        return ("audio", a.file_id, a.file_unique_id,
                getattr(a, "title", "") or getattr(a, "file_name", "") or "🎵 فایل صوتی")
    if getattr(msg, "voice", None):
        v = msg.voice
        return ("voice", v.file_id, v.file_unique_id, "🎙 وویس")
    if getattr(msg, "video", None):
        v = msg.video
        return ("video", v.file_id, v.file_unique_id,
                getattr(v, "file_name", "") or "🎬 ویدیو")
    if getattr(msg, "video_note", None):
        v = msg.video_note
        return ("video", v.file_id, v.file_unique_id, "🎬 استوری‌ویدیو")
    if getattr(msg, "photo", None):
        big = msg.photo[-1]
        return ("photo", big.file_id, big.file_unique_id, getattr(msg, "caption", "") or "🖼 عکس")
    if getattr(msg, "document", None):
        d = msg.document
        return ("doc", d.file_id, d.file_unique_id,
                getattr(d, "caption", "") or getattr(d, "file_name", "") or "📄 سند")
    return None


async def receive_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Message handler: catalogue files while the user is in upload mode."""
    msg = update.effective_message
    user = user_of(update, context)
    up = context.user_data.get("upload")
    if not msg or not user or not up:
        return
    if time.time() - up.get("ts", 0) > UPLOAD_TTL:
        context.user_data.pop("upload", None)
        try:
            await msg.reply_text("⌛ پنجرهٔ آپلود بسته شد — دوباره «⬆️ آپلود فایل» رو بزن.")
        except Exception:
            pass
        return
    if msg.chat_id != up.get("chat_id"):
        return  # uploads are accepted only from the chat that armed them
    info = _describe(msg)
    if not info:
        return
    kind, file_id, unique_id, title = info
    row_id = db.add_file(up["pid"], up["cat"], kind, file_id, unique_id,
                         title=title, uploaded_by=user["id"])
    if row_id is None:  # already archived in this project
        await _react(msg, "🤝")
        return
    await _react(msg, "👍")
    up["count"] = up.get("count", 0) + 1
    context.user_data["upload"] = up
    if VAULT_CHAT_ID:
        try:
            copy = await context.bot.copy_message(
                chat_id=VAULT_CHAT_ID, from_chat_id=msg.chat_id, message_id=msg.message_id)
            db.set_file_vault(row_id, getattr(copy, "message_id", None))
        except Exception as exc:  # noqa: BLE001 — vault copy is best-effort
            logger.warning("vault copy failed: %s", exc)


async def _react(msg, emoji: str) -> None:
    """👍/🤝 quiet acknowledgement; reactions are a bonus, never fatal."""
    try:
        await msg.set_reaction(emoji)
    except Exception:  # noqa: BLE001 — old clients / disabled features
        pass


# ─────────────────────────────────────────────────────────────────
async def files_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """All pf:* callbacks."""
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not user:
        await query.answer("🤖 اول /start بزن", show_alert=True)
        return
    parts = (query.data or "").split(":")
    action = parts[1] if len(parts) > 1 else ""

    if action == "pick":                      # which project?
        await query.answer()
        projects = db.list_projects()
        if not projects:
            await query.edit_message_text("📁 اول یک پروژه بساز، بعد فایل بایگانی کن.",
                                          reply_markup=kb.back("menu:main"))
            return
        counts = {p["id"]: db.count_files(p["id"]) for p in projects}
        await query.edit_message_text(texts.VAULT_PICK_PROJECT,
                                      reply_markup=kb.project_picker(projects, "pf:home", counts))
        return

    # file-first actions carry a file id (not a project id) in parts[2]
    if action in ("v", "d", "dy"):
        pid, p = None, None
    else:
        pid = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
        p = db.get_project(pid) if pid else None
        if pid and not p:
            await query.answer(texts.FILE_NOT_FOUND, show_alert=True)
            return
    mgr = is_manager(user)

    if action == "home":
        await query.answer()
        summary = db.files_summary(pid)
        await query.edit_message_text(
            f"🗂 <b>{esc(p['title'])}</b>\n{texts.HAIR}\n"
            + texts.files_line(summary) + "\n\nدسته‌ی فایل رو انتخاب کن:",
            reply_markup=kb.vault_home(pid, summary))

    elif action == "u":                        # start upload → category picker
        await query.answer()
        await query.edit_message_text(
            texts.VAULT_ASK_CAT,
            reply_markup=kb.category_pick("pf:ua", pid, (user or {}).get("role")))

    elif action == "ua":                       # arm upload mode in category
        cat = parts[3] if len(parts) > 3 and parts[3] in FILE_CATEGORIES else "other"
        context.user_data["upload"] = {
            "pid": pid, "cat": cat,
            "chat_id": query.message.chat_id if query.message else None,
            "panel_id": query.message.message_id if query.message else None,
            "count": 0, "ts": time.time(),
        }
        await query.answer("🔴 حالت آپلود فعال شد")
        await query.edit_message_text(texts.VAULT_UPLOAD_ON,
                                      reply_markup=kb.upload_active(pid))

    elif action == "ue":                        # finish upload mode
        up = context.user_data.pop("upload", None) or {}
        n = max(up.get("count", 0), db.count_files(up.get("pid", 0), up.get("cat")))
        await query.answer("🏁 بسته شد")
        await query.edit_message_text(
            texts.vault_uploaded(up.get("count", 0), up.get("cat", "other")),
            reply_markup=kb.back(f"pf:home:{up.get('pid', pid or 0)}") if up else None)
        _ = n

    elif action == "c":                         # list a category (paged)
        await query.answer()
        cat = parts[3]
        page = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 0
        files = db.list_files(pid, cat)
        pages = max(1, -(-len(files) // PAGE))
        page = min(page, pages - 1)
        meta = FILE_CATEGORIES.get(cat, {"label": cat, "emoji": "📦"})
        await query.edit_message_text(
            f"{meta['emoji']} <b>{meta['label']}</b> — {esc(p['title'])}\n{texts.HAIR}\n"
            f"{fa_num(len(files))} فایل · صفحهٔ {fa_num(page + 1)} از {fa_num(pages)}",
            reply_markup=kb.vault_list(pid, cat, files[page * PAGE:(page + 1) * PAGE], page, pages))

    elif action == "v":                         # resend a file + actions panel
        fid = int(parts[2])
        f = db.get_file(fid)
        await query.answer()
        if f:
            pid, p = f["project_id"], db.get_project(f["project_id"])
        if not f:
            await query.edit_message_text(texts.FILE_NOT_FOUND,
                                          reply_markup=kb.back("pf:pick"))
            return
        proj = db.get_project(f["project_id"])
        await _deliver(context, query, f)
        can_del = mgr or (user and f["uploaded_by"] == user["id"])
        await query.edit_message_text(
            texts.file_head(f, proj["title"] if proj else "—"),
            reply_markup=kb.file_actions(fid, f["project_id"], f["category"], can_del))

    elif action == "d":                         # ask confirmation
        fid = int(parts[2])
        f = db.get_file(fid)
        if not f:
            await query.answer(texts.FILE_NOT_FOUND, show_alert=True)
            return
        pid = f["project_id"]
        if not (mgr or (user and f["uploaded_by"] == user["id"])):
            await query.answer("🔒 فقط آپلودکننده یا منیجر می‌تونه حذف کنه", show_alert=True)
            return
        await query.answer("مطمئنی؟")
        await query.edit_message_reply_markup(reply_markup=kb.file_delete_confirm(fid))

    elif action == "dy":                        # confirmed delete
        fid = int(parts[2])
        f = db.get_file(fid)
        if not f:
            await query.answer(texts.FILE_NOT_FOUND, show_alert=True)
            return
        pid = f["project_id"]
        if not (mgr or (user and f["uploaded_by"] == user["id"])):
            await query.answer("🔒 فقط آپلودکننده یا منیجر می‌تونه حذف کنه", show_alert=True)
            return
        db.del_file(fid)
        db.log_activity(user["id"], "file", f"فایل «{f['title']}» حذف شد",
                        detail_en=f"File \"{f['title']}\" deleted")
        await query.answer("🗑 حذف شد")
        try:
            await query.message.delete()
        except Exception:
            pass

    elif action == "sv":                        # /save step 2 → category picker
        pend = context.user_data.get("pending_save")
        if not pend:
            await query.answer(texts.save_needs_reply(), show_alert=True)
            return
        await query.answer()
        kind = (pend.get("kind") or "doc")
        prefer = "cover" if kind == "photo" else ROLE_FILE_CAT.get((user or {}).get("role") or "", "")
        await query.edit_message_text(
            f"🗂 <b>این {kind} رو تو کدوم دسته بذارم؟</b>\n{texts.HAIR}",
            reply_markup=kb.category_pick("pf:sc", pid, (user or {}).get("role"), prefer=prefer or None))

    elif action == "sc":                        # /save step 3 → store it
        pend = context.user_data.pop("pending_save", None)
        if not pend:
            await query.answer(texts.save_needs_reply(), show_alert=True)
            return
        cat = parts[3] if len(parts) > 3 and parts[3] in FILE_CATEGORIES else "other"
        row_id = db.add_file(pid, cat, pend["kind"], pend["file_id"], pend["unique_id"],
                             title=pend.get("title", ""), uploaded_by=user["id"])
        if row_id is None:
            await query.answer("🤝 این فایل قبلاً تو همین پروژه بود")
        else:
            if VAULT_CHAT_ID and pend.get("src"):
                try:
                    m = pend["src"]
                    cp = await context.bot.copy_message(
                        chat_id=VAULT_CHAT_ID, from_chat_id=m["chat_id"], message_id=m["message_id"])
                    db.set_file_vault(row_id, getattr(cp, "message_id", None))
                except Exception as exc:  # noqa: BLE001
                    logger.warning("vault copy failed: %s", exc)
            await query.answer("🗂 ذخیره شد")
        await query.edit_message_text(
            f"🗂 <b>بایگانی شد!</b>\n{texts.HAIR}\n"
            f"📁 {esc(p['title']) if p else '—'} · {FILE_CATEGORIES[cat]['emoji']} "
            f"{FILE_CATEGORIES[cat]['label']}",
            reply_markup=kb.back(f"pf:home:{pid}"))

    else:
        await query.answer("🤔", show_alert=True)


async def _deliver(context, query, f) -> None:
    chat_id = query.message.chat_id if query.message else None
    kw = {"chat_id": chat_id}
    arg = {"audio": "audio", "voice": "voice", "video": "video",
           "photo": "photo"}.get(f["kind"], "document")
    kw[arg] = f["file_id"]
    caption = (f"🗂 <b>{esc(f['title'])}</b>\n"
               f"دسته: {FILE_CATEGORIES.get(f['category'], {}).get('label', f['category'])} · "
               f"پروژه #{f['project_id']}")
    kw["caption"] = caption
    send_name = "send_" + ("audio" if f["kind"] == "audio" else
                           "voice" if f["kind"] == "voice" else
                           "video" if f["kind"] == "video" else
                           "photo" if f["kind"] == "photo" else "document")
    try:
        await getattr(context.bot, send_name)(**kw)
    except Exception as exc:  # noqa: BLE001
        logger.warning("file resend failed: %s", exc)


async def cmd_save(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/save — reply to a file message to archive it into a project."""
    msg = update.effective_message
    user = user_of(update, context)
    if not msg or not user:
        return
    repl = msg.reply_to_message
    info = _describe(repl) if repl else None
    if not info:
        await msg.reply_text(texts.save_needs_reply())
        return
    kind, file_id, unique_id, title = info
    context.user_data["pending_save"] = {
        "kind": kind, "file_id": file_id, "unique_id": unique_id,
        "title": title, "msg": repl,
        "src": {"chat_id": repl.chat_id, "message_id": repl.message_id},
    }
    projects = db.list_projects()
    if not projects:
        await msg.reply_text("📁 اول یک پروژه بساز تا فایل رو توش بایگانی کنم.")
        context.user_data.pop("pending_save", None)
        return
    counts = {p["id"]: db.count_files(p["id"]) for p in projects}
    await msg.reply_text(
        f"🗂 <b>{esc(title)}</b> — کدوم پروژه؟",
        reply_markup=kb.project_picker(projects, "pf:sv", counts))
