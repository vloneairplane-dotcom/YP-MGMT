"""Bot entrypoint — wires handlers, jobs and run polling."""
from __future__ import annotations

import asyncio
import logging
import os
import warnings

from telegram import (BotCommand, BotCommandScopeChat,
                      BotCommandScopeChatAdministrators)
from telegram.constants import ParseMode
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ConversationHandler, Defaults, MessageHandler,
                          filters)
from telegram.request import HTTPXRequest
from telegram.warnings import PTBUserWarning

from bot import database as db
from bot import gate
from bot import keyboards as kb
from bot import texts
from bot.config import (ADMIN_IDS, BOT_TOKEN, DASH_PORT, GROUP_CHAT_ID,
                        WEBAPP_URL)
from bot.handlers import admin, files, group, ideas, projects, roles, start, tasks
from bot.services.reminders import check_deadlines
from bot.utils import user_of

logging.basicConfig(
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("yp-mgmt")

# mixed message/callback conversations intentionally use per_message=False
warnings.filterwarnings("ignore", message="If 'per_message=False'", category=PTBUserWarning)


async def _wizard_cancel(update, context) -> int:
    """proj:cancel — ends whichever wizard is active and clears both drafts."""
    from bot.handlers import projects as _p
    from bot.handlers import tasks as _t
    user = user_of(update, context)
    if user:
        _p._draft.pop(user["tg_id"], None)
        _t._tdraft.pop(user["tg_id"], None)
    query = update.callback_query
    if query:
        await query.answer()
        await query.edit_message_text(texts.CANCELLED, reply_markup=kb.back("menu:main"))
    return ConversationHandler.END


def wizard_conversation() -> ConversationHandler:
    """ONE merged conversation for both wizards (create-project + create-task).

    Why merged: with two separate ConversationHandlers a user could get stuck in
    one wizard — PTB skips entry_points while a conversation is active, so the
    second tap on "➕ تسک جدید" was silently dropped forever (the reported bug).
    A single handler means one active flow per user, unique state ids
    (task states are 10+), and allow_reentry=True lets tapping any wizard
    button restart the flow cleanly instead of dying silently.
    """
    from bot.handlers import projects as _p
    from bot.handlers import tasks as _t

    text_any = filters.TEXT & ~filters.COMMAND
    return ConversationHandler(
        name="wizards",
        entry_points=[
            CallbackQueryHandler(_p.new_project_start, pattern=r"^proj:new$"),
            CallbackQueryHandler(_t.new_task_start, pattern=r"^task:new:\d+$"),
        ],
        states={
            # ---- project wizard
            _p.P_TITLE: [MessageHandler(text_any, _p.new_project_title)],
            _p.P_TYPE: [CallbackQueryHandler(_p.new_project_type, pattern=r"^ptype:")],
            _p.P_DESC: [MessageHandler(text_any, _p.new_project_desc)],
            _p.P_DL: [CallbackQueryHandler(_p.new_project_dl_btn, pattern=r"^dl:"),
                      MessageHandler(text_any, _p.new_project_dl_text)],
            _p.DL_WAIT: [MessageHandler(text_any, _p.new_project_dl_text)],
            _p.P_CONFIRM: [CallbackQueryHandler(_p.new_project_confirm, pattern=r"^proj:confirm$")],
            # ---- task wizard
            _t.T_TITLE: [MessageHandler(text_any, _t.new_task_title)],
            _t.T_ASSIGN: [CallbackQueryHandler(_t.new_task_assign, pattern=r"^task:assign:")],
            _t.T_PRIO: [CallbackQueryHandler(_t.new_task_prio, pattern=r"^task:prio:")],
            _t.T_DL: [CallbackQueryHandler(_t.new_task_dl_btn, pattern=r"^dl:"),
                      MessageHandler(text_any, _t.new_task_dl_text)],
            _t.T_DL_WAIT: [MessageHandler(text_any, _t.new_task_dl_text)],
        },
        fallbacks=[CallbackQueryHandler(_wizard_cancel, pattern=r"^proj:cancel$")],
        per_message=False,
        allow_reentry=True,
    )


# ─────────────────────────── Telegram UI bootstrap ───────────────────────────
_MEMBER_CMDS = [
    BotCommand("start", "منوی اصلی"),
    BotCommand("help", "راهنما"),
    BotCommand("whoami", "نقش من"),
    BotCommand("team", "اعضای تیم"),
    BotCommand("tasks", "تسک‌های من"),
    BotCommand("deadline", "ددلاین‌های نزدیک"),
    BotCommand("idea", "یه ایده سریع"),
    BotCommand("save", "بایگانی فایل (ریپلای روی فایل)"),
    BotCommand("files", "فایل‌های پروژه"),
]
_MANAGER_CMDS = _MEMBER_CMDS + [
    BotCommand("new_project", "پروژه جدید"),
    BotCommand("backup", "بکاپ دیتابیس"),
    BotCommand("restore", "بازگردانی بکاپ"),
    BotCommand("wipe", "پاک‌سازی بورد"),
    BotCommand("reset_all", "ریست کارخانه‌ای"),
]


async def setup_telegram_ui(context) -> None:
    """Register command menus per scope, the menu button and descriptions.

    Every call is independently guarded — Telegram being picky must never
    crash the bot at startup."""
    async def _safe(coro_fn, *a, **kw):
        try:
            await coro_fn(*a, **kw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("telegram ui: %s failed: %s", getattr(coro_fn, "__name__", "call"), exc)

    await _safe(context.bot.set_my_commands, _MEMBER_CMDS)
    if GROUP_CHAT_ID:
        await _safe(context.bot.set_my_commands, _MANAGER_CMDS,
                    scope=BotCommandScopeChatAdministrators(chat_id=GROUP_CHAT_ID),
                    language_code="fa")
    for admin_id in ADMIN_IDS:
        await _safe(context.bot.set_my_commands, _MANAGER_CMDS,
                    scope=BotCommandScopeChat(chat_id=admin_id))
    await _safe(context.bot.set_chat_menu_button)
    await _safe(context.bot.set_my_description,
                "دستیار مدیریت استودیو یه‌پسر — پروژه، تسک، فایل و ددلاین، به فارسی و شمسی. 🎧")
    await _safe(context.bot.set_my_short_description, "پنل مدیریت تیم یه‌پسر 🎧")


async def _post_init(application) -> None:
    await setup_telegram_ui(application)


def build_app() -> Application:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN تنظیم نشده — فایل .env رو از روی .env.example بساز.")

    db.init_db()
    db.seed_demo()

    builder = (Application.builder().token(BOT_TOKEN)
               .defaults(Defaults(parse_mode=ParseMode.HTML))
               .post_init(_post_init))
    # Optional proxy for servers that can't reach api.telegram.org directly
    proxy = os.getenv("TELEGRAM_PROXY", "").strip()
    if proxy:
        builder = builder.request(HTTPXRequest(proxy=proxy))
        logger.info("Using TELEGRAM proxy for Telegram API")
    app = builder.build()

    app.bot_data["admin_ids"] = ADMIN_IDS
    app.bot_data["group_chat_id"] = GROUP_CHAT_ID

    # ---- group-lock gate (runs FIRST, can stop every update below it)
    app.add_handler(MessageHandler(filters.ALL, gate.message_gate), group=-1)
    app.add_handler(CallbackQueryHandler(gate.callback_gate), group=-1)
    if GROUP_CHAT_ID:
        logger.info("🔐 group-lock ON — only chat %s may use the bot", GROUP_CHAT_ID)
    else:
        logger.info("🔓 group-lock OFF — set GROUP_CHAT_ID to lock the bot to one group")

    # ---- commands (work in DM + groups)
    app.add_handler(CommandHandler("start", start.cmd_start))
    app.add_handler(CommandHandler("help", start.cmd_start))
    app.add_handler(CommandHandler("whoami", group.cmd_whoami))
    app.add_handler(CommandHandler("team", group.cmd_team))
    app.add_handler(CommandHandler("tasks", group.cmd_tasks))
    app.add_handler(CommandHandler("deadline", group.cmd_deadline))
    app.add_handler(CommandHandler("idea", group.cmd_idea))
    app.add_handler(CommandHandler("save", files.cmd_save))
    app.add_handler(CommandHandler("files", group.cmd_files))
    app.add_handler(CommandHandler("backup", admin.cmd_backup))
    app.add_handler(CommandHandler("wipe", admin.cmd_wipe))
    app.add_handler(CommandHandler("restore", admin.cmd_restore))
    app.add_handler(CommandHandler("reset_all", admin.cmd_reset_all))

    # ---- wizards: ONE merged conversation for project+task flows
    app.add_handler(wizard_conversation())

    # ---- callback routers (order matters: more specific first)
    app.add_handler(CallbackQueryHandler(tasks.task_set_status, pattern=r"^task:st:"))
    app.add_handler(CallbackQueryHandler(tasks.task_delete, pattern=r"^task:del:"))
    app.add_handler(CallbackQueryHandler(tasks.task_view, pattern=r"^task:view:"))
    app.add_handler(CallbackQueryHandler(tasks.show_project_tasks, pattern=r"^task:list:"))
    app.add_handler(CallbackQueryHandler(files.files_router, pattern=r"^pf:"))
    app.add_handler(CallbackQueryHandler(admin.admin_router, pattern=r"^admin:"))
    app.add_handler(CallbackQueryHandler(roles.role_router, pattern=r"^role:"))
    app.add_handler(CallbackQueryHandler(ideas.idea_router, pattern=r"^idea:"))
    app.add_handler(CallbackQueryHandler(projects.project_page, pattern=r"^proj:pg:"))
    app.add_handler(CallbackQueryHandler(projects.project_view, pattern=r"^proj:view:"))
    app.add_handler(CallbackQueryHandler(projects.project_next_status, pattern=r"^proj:next:"))
    app.add_handler(CallbackQueryHandler(projects.project_status_menu, pattern=r"^proj:status:"))
    app.add_handler(CallbackQueryHandler(projects.project_set_status, pattern=r"^proj:set:"))
    app.add_handler(CallbackQueryHandler(projects.project_nag_menu, pattern=r"^proj:nag:"))
    app.add_handler(CallbackQueryHandler(projects.project_nag_set, pattern=r"^proj:nagq:"))
    app.add_handler(CallbackQueryHandler(projects.project_archive, pattern=r"^proj:archive:"))
    app.add_handler(CallbackQueryHandler(projects.project_edit_pick, pattern=r"^proj:dlq:"))
    app.add_handler(CallbackQueryHandler(projects.project_edit_deadline, pattern=r"^proj:dl:"))
    app.add_handler(CallbackQueryHandler(start.menu_router, pattern=r"^menu:"))

    # ---- free text (broadcast mode etc.) + backup restore files
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, group.broadcast_text))
    app.add_handler(MessageHandler(filters.Document.ALL, admin.restore_doc))
    app.add_handler(MessageHandler(
        filters.AUDIO | filters.VOICE | filters.VIDEO | filters.VIDEO_NOTE
        | filters.PHOTO | filters.Document.ALL, files.receive_file))

    # ---- catch-all: a callback no handler matched (e.g. a stale button pressed
    # after a re-deploy wiped conversation state) — tell the user, never silence
    async def _stale_cb(update, context):
        query = update.callback_query
        if query:
            await query.answer("این دکمه منقضی شده 🕳️ — با /start منوی تازه رو باز کن",
                               show_alert=True)

    app.add_handler(CallbackQueryHandler(_stale_cb))

    # ---- graceful error logging (e.g. HTML parse hiccups from odd user text).
    # A button that silently does nothing is the worst possible outcome — the
    # user just thinks the bot is broken — so every failure answers the press
    # with a visible alert and points back to /start instead of vanishing.
    async def _on_error(update, context):
        logger.error("Update failed: %s", context.error, exc_info=context.error)
        try:
            query = getattr(update, "callback_query", None) if update else None
            if query:
                await query.answer(
                    "⚠️ یه چیزی خراب شد — دوباره امتحان کن یا /start بزن.", show_alert=True)
                return
            msg = getattr(update, "effective_message", None) if update else None
            if msg:
                await msg.reply_text(
                    "⚠️ یه چیزی خراب شد — /start بزن تا منوی تازه بیاد.")
        except Exception:  # never let the recovery path explode
            logger.debug("error recovery failed", exc_info=True)

    app.add_error_handler(_on_error)

    # ---- deadline reminders every 30 minutes
    if app.job_queue:
        app.job_queue.run_repeating(check_deadlines, interval=1800, first=15)

    logger.info("Bot application built. Dashboard port=%s", DASH_PORT)
    return app


def main() -> None:
    app = build_app()
    logger.info("Starting polling …")
    # Python 3.12+/3.14 no longer auto-creates a loop via asyncio.get_event_loop();
    # make sure one exists so run_polling's internals never crash.
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
