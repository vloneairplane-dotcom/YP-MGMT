"""Role registration — self-service working roles, owner-gated power roles."""
from __future__ import annotations

import time

from telegram import Update
from telegram.ext import ContextTypes

from bot import database as db
from bot import keyboards as kb
from bot import texts
from bot.config import ADMIN_IDS, ROLES, meta as en_meta
from bot.utils import esc, user_of

REQ_COOLDOWN = 300  # seconds between duplicate manager requests per user


async def role_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not user:
        await query.answer("🤖 اول /start بزن", show_alert=True)
        return
    parts = (query.data or "").split(":")
    action = parts[1] if len(parts) > 1 else ""
    is_owner = user["tg_id"] in ADMIN_IDS

    # ---- self-service roles
    if action in ("artist", "producer", "designer"):
        if is_owner:
            await query.answer(texts.REFUSE_SELF_DEMOTE_ALERT, show_alert=True)
            await query.edit_message_text(texts.REFUSE_SELF_DEMOTE,
                                         reply_markup=kb.back("menu:main"))
            return
        db.set_role(user["tg_id"], action)
        db.log_activity(user["id"], "role", f"نقش {ROLES[action]['label']} انتخاب شد",
                        detail_en=f"Role set to {en_meta('role', action)['label']}")
        await query.answer("✅ نقش ثبت شد")
        await query.edit_message_text(
            texts.role_set_text(action), reply_markup=kb.back("menu:main"))
        return

    # ---- manager = request → owner approval
    if action in ("manager", "req"):
        await query.answer()
        last = context.user_data.get("req_ts", 0)
        if time.time() - last < REQ_COOLDOWN:
            await query.answer(texts.ROLE_REQUEST_DUPE, show_alert=True)
            return
        context.user_data["req_ts"] = time.time()
        ask = texts.ROLE_ASK_OWNER.format(name=esc(user["full_name"]),
                                          username=esc(user.get("username") or "—"))
        markup = kb.inline_rows([
            ("✅ تأیید منیجر", f"role:ok:{user['id']}"),
            ("🙅 رد", f"role:no:{user['id']}"),
        ])
        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(admin_id, ask, reply_markup=markup)
            except Exception:  # owner may not have /start-ed the bot yet
                pass
        try:
            await query.edit_message_text(texts.ROLE_REQUEST_SENT,
                                          reply_markup=kb.back("menu:main"))
        except Exception:
            pass
        return

    # ---- admin: owner-only self tag / refusal for everyone else
    if action == "admin":
        if not is_owner:
            await query.answer(texts.REFUSE_SELF_ADMIN, show_alert=True)
            return
        db.set_role(user["tg_id"], "admin")
        await query.answer("👑 ادمین شدی")
        await query.edit_message_text(texts.role_set_text("admin"),
                                      reply_markup=kb.back("menu:main"))
        return

    # ---- owner decisions
    if action in ("ok", "no") and len(parts) > 2:
        if not is_owner:
            await query.answer(texts.NO_PERMISSION, show_alert=True)
            return
        target = db.get_user_by_id(int(parts[2]))
        if not target:
            await query.answer("این درخواست دیگه معتبر نیست", show_alert=True)
            return
        if action == "ok":
            db.set_role(target["tg_id"], "manager")
            db.log_activity(user["id"], "admin",
                            f"{target['full_name']} → منیجر (درخواست)",
                            detail_en=f"{target['full_name']} approved as Manager")
            try:
                await context.bot.send_message(target["tg_id"], texts.ROLE_APPROVED_DM)
            except Exception:
                pass
            await query.edit_message_text(
                f"✅ <b>{esc(target['full_name'])}</b> حالا منیجر تیمه 🎉",
                reply_markup=kb.back("menu:main"))
        else:
            db.log_activity(user["id"], "admin",
                            f"درخواست منیجر {target['full_name']} رد شد",
                            detail_en=f"Manager request from {target['full_name']} denied")
            try:
                await context.bot.send_message(target["tg_id"], texts.ROLE_DENIED_DM)
            except Exception:
                pass
            await query.edit_message_text("🙅 رد شد.", reply_markup=kb.back("menu:main"))
        return

    await query.answer("نامشخص 🤔", show_alert=True)
