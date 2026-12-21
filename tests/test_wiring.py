#!/usr/bin/env python3
"""End-to-end callback wiring, driven through the REAL PTB Application.

This exists because the «پروژه‌ها» button was dead in production: show_projects()
raised UnboundLocalError/NameError, our error handler swallowed it, and the user
saw nothing. Unit tests missed it because they called handlers with fake objects.
Here every tap is a genuine Update, so anything that blows up is caught.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(tempfile.mkdtemp(), "old.db")
os.environ.update(BOT_TOKEN="9:T", DB_PATH=DB, GROUP_CHAT_ID="-100555", ADMIN_IDS="777")

# ── v1-era schema + one project: exactly what a /restore'd backup looks like
con = sqlite3.connect(DB)
con.executescript("""
CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, tg_id INTEGER UNIQUE, full_name TEXT,
    username TEXT, role TEXT, is_admin INTEGER DEFAULT 0, is_banned INTEGER DEFAULT 0, joined_at TEXT);
CREATE TABLE projects (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
    description TEXT DEFAULT '', ptype TEXT DEFAULT 'other', status TEXT DEFAULT 'idea',
    deadline TEXT, created_by INTEGER, chat_id INTEGER, archived INTEGER DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,
    assignee_id INTEGER, title TEXT NOT NULL, description TEXT DEFAULT '',
    priority TEXT DEFAULT 'normal', status TEXT DEFAULT 'pending', deadline TEXT, created_at TEXT);
CREATE TABLE ideas (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, category TEXT,
    content TEXT, created_at TEXT);
CREATE TABLE activity (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
    detail TEXT, created_at TEXT);
CREATE TABLE reminders (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, task_id INTEGER,
    kind TEXT NOT NULL, sent_at TEXT NOT NULL, UNIQUE(project_id, task_id, kind));
INSERT INTO users (tg_id, full_name, username, role, is_admin, joined_at)
    VALUES (777,'Owner','own','admin',1,'2026-11-01T00:00:00');
INSERT INTO projects (title, description, ptype, status, deadline, created_by, chat_id, archived, created_at)
    VALUES ('تپه','d','single','demo','2026-12-05',1,-100555,0,'2026-11-20T10:00:00');
""")
con.commit()
con.close()

from bot import database as db  # noqa: E402
from bot import keyboards as kb_mod  # noqa: E402
from bot.main import build_app  # noqa: E402

FAIL = 0


def ok(name, cond, extra=""):
    global FAIL
    print(("PASS " if cond else "FAIL ") + name + (f"  — {extra}" if extra and not cond else ""))
    if not cond:
        FAIL += 1


def cb_update(bot, data):
    from telegram import Update
    raw = {"update_id": 1, "callback_query": {
        "id": f"c{data}{abs(hash(data))}",
        "from": {"id": 777, "is_bot": False, "first_name": "Owner"},
        "message": {"message_id": 5, "from": {"id": 111, "is_bot": True, "first_name": "b"},
                    "chat": {"id": -100555, "type": "supergroup"}, "date": 1700000000, "text": "x"},
        "data": data, "chat_instance": "x"}}
    return Update.de_json(raw, bot)


def msg_update(bot, text):
    from telegram import Update
    raw = {"update_id": 2, "message": {
        "message_id": 77, "from": {"id": 777, "is_bot": False, "first_name": "Owner"},
        "chat": {"id": -100555, "type": "supergroup"}, "date": 1700000000, "text": text}}
    return Update.de_json(raw, bot)


async def main():
    app = build_app()
    bot = app.bot
    posts: list = []

    async def fake_post(endpoint, data=None, params=None, **kw):
        posts.append((endpoint, dict(params or {}), dict(data or {})))
        if endpoint == "getMe":
            return {"id": 111, "is_bot": True, "first_name": "yp", "username": "yptest_bot"}
        if endpoint in ("sendMessage", "editMessageText"):
            return {"message_id": 999, "date": 1700000000,
                    "chat": {"id": (params or {}).get("chat_id", -100555), "type": "supergroup"}}
        return True

    bot._post = fake_post

    hits: list = []

    class _Spy(logging.Handler):
        def emit(self, record):
            try:
                hits.append(record.getMessage())
            except Exception:
                pass

    mgmt = logging.getLogger("yp-mgmt")          # our _on_error logs here
    spy = _Spy()
    mgmt.addHandler(spy)

    await app.initialize()
    await app.start()

    async def tap(data, label=None, expect="render", roles_ok=None):
        posts.clear()
        hits.clear()
        await app.process_update(cb_update(bot, data))
        await asyncio.sleep(0.06)
        failed = [h for h in hits if "Update failed" in h]
        drawn = [p for p in posts if p[0] in ("sendMessage", "editMessageText") and "text" in p[2]]
        alerted = [p for p in posts if p[0] == "answerCallbackQuery" and p[2].get("show_alert")]
        answered = any(p[0] == "answerCallbackQuery" for p in posts)
        if expect == "render":
            good = not failed and bool(drawn)
        elif expect == "alert":
            good = not failed and bool(alerted)
        else:  # "answer" — a no-op tap must still acknowledge the press
            good = not failed and answered
        if not good and failed:
            detail = failed[0][:150]
        elif not good:
            detail = f"posts={[(p[0], bool(p[2].get('show_alert'))) for p in posts]}"
        else:
            detail = ""
        ok(label or f"tap {data!r}", good, detail)
        return drawn

    async def say(text, label):
        posts.clear()
        hits.clear()
        await app.process_update(msg_update(bot, text))
        await asyncio.sleep(0.06)
        failed = [h for h in hits if "Update failed" in h]
        drawn = [p for p in posts if p[0] in ("sendMessage", "editMessageText") and "text" in p[2]]
        ok(label, not failed and bool(drawn), (failed[0][:150] if failed else f"posts={[p[0] for p in posts]}"))

    # ── 1. the button bar the user actually walks
    await tap("menu:main")
    await tap("menu:projects", label="🔴 menu:projects renders the list (the reported bug)")
    await tap("proj:view:1", label="proj:view renders project detail")
    await tap("proj:pg:1", label="proj:pg page flip responds", expect="render")
    await tap("task:list:1", label="task:list renders")
    await tap("pf:home:1", label="pf:home vault renders")
    await tap("pf:u:1", label="pf:u category picker renders")
    await tap("proj:status:1", label="proj:status picker renders")
    await tap("proj:dl:1", label="proj:dl deadline editor renders")
    await tap("proj:nag:1", label="proj:nag cadence picker renders")
    await tap("menu:team", label="menu:team renders")
    await tap("menu:deadlines", label="menu:deadlines renders")
    await tap("menu:ideas", label="menu:ideas renders")
    await tap("menu:tasks", label="menu:tasks renders")
    await tap("menu:help", label="menu:help renders")
    await tap("menu:admin", label="menu:admin renders")
    await tap("admin:stats", label="admin:stats renders")
    await tap("admin:members", label="admin:members renders")
    await tap("admin:archived", label="admin:archived renders")
    await tap("admin:broadcast", label="admin:broadcast renders")
    await tap("idea:full", label="idea:full renders")

    # ── 1b. real pagination: more than PAGE projects must flip the CONTENT
    for i in range(9):
        db.create_project(f"پروژه {i}", "", "single", None, 777, -100555)
    order = [r["title"] for r in db.list_projects()]
    p0 = await tap("proj:pg:0", label="proj:pg:0 → page 1")
    p1 = await tap("proj:pg:1", label="proj:pg:1 → page 2")
    t0 = p0[-1][2]["text"] if p0 else ""
    t1 = p1[-1][2]["text"] if p1 else ""
    on0 = [t for t in order if f"<b>{t}</b>" in t0]
    on1 = [t for t in order if f"<b>{t}</b>" in t1]
    ok("page 1 lists the first window", on0 == order[:kb_mod.PAGE], f"{len(on0)} of {len(order)}")
    ok("page 2 lists the rest", on1 == order[kb_mod.PAGE:], f"{on1} vs {order[kb_mod.PAGE:]}")
    ok("pages never overlap", not (set(on0) & set(on1)), f"{set(on0) & set(on1)}")
    ok("page counter renders in Persian digits", "صفحهٔ ۲" in t1, t1[:80].replace(chr(10), " ┃ "))
    await tap("menu:projects", label="menu:projects returns to page 1")
    t_back = (await tap("proj:pg:0", label="proj:pg:0 again"))
    ok("jumping back to page 1 works", bool(t_back))

    # ── 2. wizard end-to-end (entry point + every state's button/typing)
    await tap("proj:new", label="proj:new opens the wizard")
    await say("یک آهنگ جدید", label="wizard: title accepted")
    await tap("ptype:single", label="wizard: ptype:* matches the keyboard")
    await say("-", label="wizard: '-' skips the description")
    await tap("dl:7", label="wizard: dl:7 preset accepted")
    await tap("proj:confirm", label="wizard: confirm saves")
    titles = [r["title"] for r in db.list_projects()]
    ok("wizard really created the project", "یک آهنگ جدید" in titles, str(titles))

    # ── 3. task wizard on the fresh project
    fresh = next((r for r in db.list_projects() if r["title"] == "یک آهنگ جدید"), None)
    if fresh:
        await tap(f"task:new:{fresh['id']}", label="task:new opens")
        await say("میکس و مستر", label="task wizard: title accepted")
        await tap(f"task:assign:{fresh['id']}:1", label="task wizard: assignee picked")
        await tap(f"task:prio:{fresh['id']}:high", label="task wizard: priority picked")
        await tap("dl:3", label="task wizard: deadline preset creates it")
        await tap("task:assign:x", label="malformed task:assign → alert, no crash", expect="alert")
        ok("task really created", len(db.list_tasks(project_id=fresh["id"])) == 1,
           f"{len(db.list_tasks(project_id=fresh['id']))} tasks")

    # ── 4. dead / stale callback data must alert, not hang
    await tap("nope:whatever", label="unknown callback → alert (stale keyboard)", expect="alert")
    await tap("task:confirm", label="orphan task:confirm → alert", expect="alert")

    # ── 5. the OWNER must never lose admin powers by tapping a working role
    #       (that is how "the projects button does nothing" looks from the couch)
    await tap("role:producer", label="owner tapping a worker role → alert, not demotion",
              expect="alert")
    ok("owner keeps the admin role", db.get_user(777)["role"] == "admin", db.get_user(777)["role"])
    await tap("proj:new", label="proj:new still works for the owner")

    mgmt.removeHandler(spy)
    await app.stop()
    print("ALL WIRING TESTS PASS" if FAIL == 0 else f"{FAIL} FAILURES")
    return 1 if FAIL else 0


sys.exit(asyncio.run(main()))
