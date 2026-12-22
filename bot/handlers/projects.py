"""Project handlers: list, detail, create-conversation, status, archive, deadlines."""
from __future__ import annotations

from datetime import datetime, timedelta

from telegram import Update
from telegram.ext import (CallbackQueryHandler, CommandHandler, ContextTypes,
                          ConversationHandler, MessageHandler, filters)

from bot import database as db
from bot import keyboards as kb
from bot import texts
from bot.config import PROJECT_STATUSES, PROJECT_TYPES, STATUS_FLOW, meta as en_meta
from bot.jdate import fa_num
from bot.utils import (date_disp, deadline_badge, esc, is_manager, parse_deadline,
                       user_of, progress_bar)

# conversation states
P_TITLE, P_TYPE, P_DESC, P_DL, P_CONFIRM = range(5)
DL_WAIT = 100

_draft: dict[int, dict] = {}


# ----------------------------------------------------------------- list
async def show_projects(update: Update, context: ContextTypes.DEFAULT_TYPE,
                        edit: bool = False, page: int | None = None) -> None:
    user = user_of(update, context)
    projects = db.list_projects()
    pages = max(1, -(-len(projects) // kb.PAGE))
    if page is None:
        page = int(context.user_data.get("plist_page") or 0)
    page = min(max(0, page), pages - 1)
    context.user_data["plist_page"] = page

    if not projects:
        text = texts.PROJECT_EMPTY
    else:
        head = texts.PROJECT_LIST_HEADER
        if pages > 1:
            head += f"\n📄 صفحهٔ {fa_num(page + 1)} از {fa_num(pages)} · {fa_num(len(projects))} پروژه"
        lines = [head]
        for p in projects[page * kb.PAGE:(page + 1) * kb.PAGE]:
            lines.append(texts.project_card_short(p))
            lines.append(f"   {deadline_badge(p['deadline'])}")
        text = "\n".join(lines)
    markup = kb.projects_list(projects, page, is_manager(user))
    if edit and update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup)
    elif update.effective_message:
        await update.effective_message.reply_text(text, reply_markup=markup)


async def project_view(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()
    pid = int((query.data or "").split(":")[2])
    p = db.get_project(pid)
    if not p:
        await query.edit_message_text("⚠️ پروژه پیدا نشد.", reply_markup=kb.back("menu:projects"))
        return
    tasks = db.list_tasks(project_id=pid)
    done = sum(1 for t in tasks if t["status"] == "done")
    text = texts.project_detail(p, tasks, db.files_summary(pid))
    text += f"\n─────────────────────\n{progress_bar(done, len(tasks))} {done}/{len(tasks)} تسک انجام‌شده"
    text += f"\n🕐 {deadline_badge(p['deadline'])}"
    user = user_of(update, context)
    await query.edit_message_text(
        text, reply_markup=kb.project_detail(pid, is_manager(user), db.count_files(pid)),
    )


async def project_next_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not is_manager(user):
        await query.answer(texts.NO_PERMISSION, show_alert=True)
        return
    pid = int((query.data or "").split(":")[2])
    p = db.get_project(pid)
    if not p:
        return
    idx = STATUS_FLOW.index(p["status"]) if p["status"] in STATUS_FLOW else 0
    new_status = STATUS_FLOW[min(idx + 1, len(STATUS_FLOW) - 1)]
    db.set_project_status(pid, new_status)
    db.log_activity(user["id"], "project", f"وضعیت «{p['title']}» → {PROJECT_STATUSES[new_status]['label']}",
                    detail_en=f"\"{p['title']}\" → {en_meta('status', new_status)['label']}")
    await query.answer(f"✅ وضعیت: {PROJECT_STATUSES[new_status]['emoji']} {PROJECT_STATUSES[new_status]['label']}")
    await project_view(update, context)


async def project_status_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    pid = int((query.data or "").split(":")[2])
    await query.edit_message_text("📌 وضعیت جدید پروژه رو انتخاب کن:",
                                  reply_markup=kb.project_status_pick(pid))


async def project_set_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not is_manager(user):
        await query.answer(texts.NO_PERMISSION, show_alert=True)
        return
    _, _, pid, status = (query.data or "").split(":")
    if status in PROJECT_STATUSES:
        db.set_project_status(int(pid), status)
        p = db.get_project(int(pid))
        if p:
            db.log_activity(user["id"], "project", f"وضعیت «{p['title']}» → {PROJECT_STATUSES[status]['label']}",
                            detail_en=f"\"{p['title']}\" → {en_meta('status', status)['label']}")
    await project_view(update, context)


async def project_archive(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not is_manager(user):
        await query.answer(texts.NO_PERMISSION, show_alert=True)
        return
    pid = int((query.data or "").split(":")[2])
    p = db.get_project(pid)
    db.archive_project(pid)
    if p:
        db.log_activity(user["id"], "project", f"پروژه «{p['title']}» آرشیو شد",
                        detail_en=f"Project \"{p['title']}\" archived")
    await query.edit_message_text("🗄 پروژه آرشیو شد.", reply_markup=kb.back("menu:projects"))


async def project_edit_deadline(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """proj:dl:{pid} — standalone deadline editor with quick presets."""
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not is_manager(user):
        await query.answer(texts.NO_PERMISSION, show_alert=True)
        return
    pid = int((query.data or "").split(":")[2])
    p = db.get_project(pid)
    if not p:
        await query.answer("پروژه پیدا نشد", show_alert=True)
        return
    await query.answer()
    await query.edit_message_text(
        f"⏰ ددلاین فعلی «{esc(p['title'])}»: <b>{date_disp(p['deadline'])}</b>\n"
        "یک گزینه بزن یا تاریخ دستی بنویس:",
        reply_markup=kb.deadline_pick(prefix="proj:dlq", pid=pid),
    )
    context.user_data["dl_edit_pid"] = pid


async def project_edit_pick(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """proj:dlq:{pid}:{val} — apply a preset or ask for manual text."""
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not is_manager(user):
        await query.answer(texts.NO_PERMISSION, show_alert=True)
        return
    _, _, pid_s, val = (query.data or "").split(":")
    pid = int(pid_s)
    if val == "manual":
        context.user_data["dl_edit_pid"] = pid
        await query.answer()
        await query.edit_message_text(
            "✍️ تاریخ شمسی جدید رو بنویس — <code>1405/08/16</code> · <code>16 آبان</code> · <code>10 روز دیگر</code>\n"
            "برای حذف ددلاین «-» رو بفرست:",
            reply_markup=kb.back(f"proj:view:{pid}"),
        )
        return
    deadline = None
    if val.isdigit():
        deadline = (datetime.utcnow() + timedelta(days=int(val))).strftime("%Y-%m-%d")
    db.set_project_deadline(pid, deadline)
    p = db.get_project(pid)
    if p and user:
        db.log_activity(user["id"], "project",
                        f"ددلاین «{p['title']}» → {deadline or 'بدون'}",
                        detail_en=f"Deadline of \"{p['title']}\" → {deadline or 'cleared'}")
    await query.answer("✅ ددلاین به‌روزرسانی شد")
    if p:
        await project_view(update, context)


async def handle_dl_edit_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Manual date typed after proj:dlq:{pid}:manual. Returns True if consumed."""
    pid = context.user_data.pop("dl_edit_pid", None)
    if not pid or not update.effective_message:
        return False
    raw = (update.effective_message.text or "").strip()
    if raw.startswith("/"):
        context.user_data["dl_edit_pid"] = pid
        return False
    deadline = None if raw in {"-", "بدون", "ندارد"} else parse_deadline(raw)
    db.set_project_deadline(pid, deadline)
    p = db.get_project(pid)
    ok = deadline is not None or raw in {"-", "بدون", "ندارد"}
    if not ok and p:
        context.user_data["dl_edit_pid"] = pid  # let them retry
        await update.effective_message.reply_text(
            "🤔 نفهمیدم! مثال‌های معتبر: <code>1405/08/16</code> — <code>16 آبان</code> — <code>10 روز دیگر</code> — <code>فردا</code>")
        return True
    if p:
        db.log_activity(None, "project", f"ددلاین «{p['title']}» → {deadline or 'حذف'}",
                        detail_en=f"Deadline of \"{p['title']}\" → {deadline or 'cleared'}")
    await update.effective_message.reply_text(
        f"✅ ددلاین: <b>{date_disp(deadline)}</b>",
        reply_markup=kb.back(f"proj:view:{pid}") if p else None,
    )
    return True


async def show_deadlines(update: Update, context: ContextTypes.DEFAULT_TYPE,
                         edit: bool = False) -> None:
    rows = []
    for p in db.list_projects():
        d = None
        try:
            if p["deadline"]:
                d = datetime.fromisoformat(p["deadline"][:10])
        except ValueError:
            continue
        if d and d <= datetime.utcnow() + timedelta(days=7):
            rows.append(p)
    rows.sort(key=lambda r: r["deadline"] or "9999")
    if not rows:
        text = texts.DEADLINE_HEADER + "\n✅ هیچ ددلاینی برای ۷ روز آینده نیست."
    else:
        lines = [texts.DEADLINE_HEADER]
        for p in rows:
            lines.append(f"📁 <b>{esc(p['title'])}</b>\n   ⏰ {date_disp(p['deadline'])} · {deadline_badge(p['deadline'])}")
        text = "\n".join(lines)
    markup = kb.back("menu:main")
    if edit and update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup)
    elif update.effective_message:
        await update.effective_message.reply_text(text, reply_markup=markup)


# ------------------------------------------------------------- create flow
async def new_project_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    user = user_of(update, context)
    if not is_manager(user):
        if query:
            await query.answer(texts.NO_PERMISSION, show_alert=True)
        return ConversationHandler.END
    if query:
        await query.answer()
        await query.edit_message_text(
            "➕ <b>پروژه جدید</b>\n─────────────────────\nعنوان پروژه چیه؟")
    elif update.effective_message:
        await update.effective_message.reply_text("عنوان پروژه چیه؟")
    if user:
        _draft[user["tg_id"]] = {}
    return P_TITLE


async def new_project_title(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = user_of(update, context)
    if not user or not update.effective_message:
        return ConversationHandler.END
    _draft.setdefault(user["tg_id"], {})["title"] = (update.effective_message.text or "").strip()
    await update.effective_message.reply_text(
        "📦 نوع پروژه رو انتخاب کن:", reply_markup=kb.project_type_pick())
    return P_TYPE


async def new_project_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not query:
        return P_TYPE
    await query.answer()
    user = user_of(update, context)
    ptype = (query.data or "").split(":")[1]
    if user:
        _draft.setdefault(user["tg_id"], {})["ptype"] = ptype
    await query.edit_message_text(
        "📝 یه توضیح کوتاه بنویس (یا «-» برای رد شدن):")
    return P_DESC


async def new_project_desc(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = user_of(update, context)
    if not user or not update.effective_message:
        return ConversationHandler.END
    text = (update.effective_message.text or "").strip()
    _draft.setdefault(user["tg_id"], {})["description"] = "" if text == "-" else text
    await update.effective_message.reply_text(
        "⏰ ددلاین پروژه رو مشخص کن (تاریخ شمسی):",
        reply_markup=kb.deadline_pick())
    return P_DL


async def new_project_dl_btn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not query:
        return P_DL
    await query.answer()
    user = user_of(update, context)
    val = (query.data or "").split(":")[1]
    deadline = None
    if val.isdigit():
        deadline = (datetime.utcnow() + timedelta(days=int(val))).strftime("%Y-%m-%d")
    elif val == "manual":
        await query.edit_message_text(
            "✍️ تاریخ شمسی رو بنویس — مثال: <code>1405/08/16</code> یا <code>16 آبان</code> یا <code>10 روز دیگر</code>",
        )
        return DL_WAIT
    draft = _draft.setdefault(user["tg_id"] if user else 0, {})
    draft["deadline"] = deadline
    return await _confirm(update, context)


async def new_project_dl_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = user_of(update, context)
    if not user or not update.effective_message:
        return ConversationHandler.END
    deadline = parse_deadline(update.effective_message.text or "")
    _draft.setdefault(user["tg_id"], {})["deadline"] = deadline
    return await _confirm(update, context)


async def _confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = user_of(update, context)
    if not user:
        return ConversationHandler.END
    d = _draft.get(user["tg_id"], {})
    ptype = PROJECT_TYPES.get(d.get("ptype", "other"), {"label": "?", "emoji": "📦"})
    text = (
        "✅ <b>تأیید پروژه</b>\n─────────────────────\n"
        f"📌 {esc(d.get('title', '—'))}\n"
        f"{ptype['emoji']} نوع: {ptype['label']}\n"
        f"📝 {esc(d.get('description')) or '—'}\n"
        f"⏰ ددلاین: {date_disp(d.get('deadline'))}"
    )
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=kb.confirm_new_project())
    elif update.effective_message:
        await update.effective_message.reply_text(text, reply_markup=kb.confirm_new_project())
    return P_CONFIRM


async def new_project_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    user = user_of(update, context)
    if not user or not query:
        return ConversationHandler.END
    await query.answer()
    d = _draft.pop(user["tg_id"], {})
    pid = db.create_project(
        d.get("title", "بدون عنوان"), d.get("description", ""),
        d.get("ptype", "other"), d.get("deadline"),
        user["id"], update.effective_chat.id if update.effective_chat else None,
    )
    db.log_activity(user["id"], "project", f"پروژه «{d.get('title')}» ساخته شد",
                    detail_en=f"Project \"{d.get('title')}\" created")
    await query.edit_message_text(
        f"🎉 پروژه «{esc(d.get('title'))}» ساخته شد!\nحالا براش تسک تعریف کن 👇",
        reply_markup=kb.project_detail(pid, True, db.count_files(pid)),
    )
    return ConversationHandler.END


async def project_nag_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """proj:nag:{pid} — recurring idle-task nag cadence picker."""
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not is_manager(user):
        await query.answer(texts.NO_PERMISSION, show_alert=True)
        return
    pid = int((query.data or "").split(":")[2])
    p = db.get_project(pid)
    if not p:
        await query.answer("پروژه پیدا نشد", show_alert=True)
        return
    await query.answer()
    cur = p["nag_days"] if "nag_days" in p.keys() else None
    state = ("🔕 خاموش" if cur == 0 else
             f"هر {fa_num(cur)} روز یک‌بار" if cur else "پیش‌فرض کلی ربات")
    await query.edit_message_text(
        f"🔁 یادآور دوره‌ای «{esc(p['title'])}»\n"
        f"وضعیت فعلی: <b>{state}</b>\n"
        "─────────────────────\n"
        "هر چند روز، تسک‌های انجام‌نشدهٔ این پروژه با <b>تگ شدن صاحبش</b> "
        "توی گروه یادآوری بشه؟",
        reply_markup=kb.project_nag_pick(pid, cur),
    )


async def project_nag_set(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """proj:nagq:{pid}:{days} — apply cadence and redraw the project view."""
    query = update.callback_query
    if not query:
        return
    user = user_of(update, context)
    if not is_manager(user):
        await query.answer(texts.NO_PERMISSION, show_alert=True)
        return
    _, _, pid_s, days_s = (query.data or "").split(":")
    pid, days = int(pid_s), max(0, min(30, int(days_s)))
    db.set_project_nag_days(pid, days)
    p = db.get_project(pid)
    if p and user:
        label = "خاموش" if days == 0 else f"هر {fa_num(days)} روز"
        nag_en = "off" if days == 0 else f"every {days} days"
        db.log_activity(user["id"], "project", f"یادآور دوره‌ای «{p['title']}» → {label}",
                        detail_en=f"Cycle nag for \"{p['title']}\" → {nag_en}")
    await query.answer("✅ یادآور دوره‌ای تنظیم شد")
    if p:
        await project_view(update, context)

async def project_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """proj:pg:{n} — flip the projects list page."""
    query = update.callback_query
    if not query:
        return
    await query.answer()
    n = int((query.data or "").split(":")[2])
    await show_projects(update, context, edit=True, page=n)
