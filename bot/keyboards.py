"""Inline keyboards v2 — studio style, one language for every menu.

Callback namespaces:  menu: · role: · proj: · task: · ptype: · dl: · idea:
                      admin: · pf: (file vault)
"""
from __future__ import annotations

from telegram import (InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo)

from bot import texts
from bot.config import (FILE_CATEGORIES, IDEA_CATEGORIES, PROJECT_STATUSES,
                        PROJECT_TYPES, ROLES, ROLE_FILE_CAT, TASK_PRIORITIES,
                        TASK_STATUSES)
from bot.jdate import fa_num

PAGE = 8  # projects / files per page


def inline_rows(pairs) -> InlineKeyboardMarkup:
    """[[ (text, callback_data), ... ], ...] or a flat list → one row."""
    if pairs and not isinstance(pairs[0], (list, tuple)) or (
            pairs and isinstance(pairs[0], tuple) and isinstance(pairs[0][0], str)):
        pairs = [pairs]
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(t, callback_data=d) for t, d in row] for row in pairs])


def back(to: str = "menu:main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(texts.BACK, callback_data=to)]])


# ───────────────────────── roles ─────────────────────────
def role_pick(owner: bool = False) -> InlineKeyboardMarkup:
    """Working roles are self-service; manager is a request, admin owner-only."""
    rows = [
        [InlineKeyboardButton("🎤 آرتیست", callback_data="role:artist"),
         InlineKeyboardButton("🎛️ پرودیوسر", callback_data="role:producer")],
        [InlineKeyboardButton("🎨 دیزاینر", callback_data="role:designer"),
         InlineKeyboardButton("🙋 درخواست منیجر", callback_data="role:req")],
    ]
    if owner:
        rows.append([InlineKeyboardButton("👑 انتصاب ادمین", callback_data="role:admin")])
    return InlineKeyboardMarkup(rows)


# ───────────────────────── main menu ─────────────────────────
def main_menu(has_role: bool = True, is_manager: bool = False,
              webapp_url: str = "", is_private: bool = False,
              files_total: int = 0) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("📁 پروژه‌ها", callback_data="menu:projects"),
         InlineKeyboardButton(f"🗂 فایل‌ها{f' ({fa_num(files_total)})' if files_total else ''}",
                              callback_data="pf:pick")],
        [InlineKeyboardButton("📊 وضعیت تسک", callback_data="menu:tasks"),
         InlineKeyboardButton("💡 ایده بگیر", callback_data="menu:ideas")],
        [InlineKeyboardButton("⏰ ددلاین‌ها", callback_data="menu:deadlines"),
         InlineKeyboardButton("👥 تیم", callback_data="menu:team")],
    ]
    if is_manager:
        rows.append([InlineKeyboardButton("➕ پروژه جدید", callback_data="proj:new"),
                     InlineKeyboardButton("⚙️ ادمین", callback_data="menu:admin")])
    if webapp_url:
        if is_private:
            rows.append([InlineKeyboardButton("🌐 پنل تیمی (وب‌اپ)", web_app=WebAppInfo(webapp_url))])
        else:
            rows.append([InlineKeyboardButton("🌐 پنل تیمی", url=webapp_url)])
    rows.append([InlineKeyboardButton("📖 راهنما", callback_data="menu:help")])
    if not has_role:
        rows.insert(0, [InlineKeyboardButton("🎯 انتخاب نقش من", callback_data="menu:role")])
    return InlineKeyboardMarkup(rows)


# ───────────────────────── projects ─────────────────────────
def projects_list(projects, page: int = 0, is_manager: bool = True) -> InlineKeyboardMarkup:
    pages = max(1, -(-len(projects) // PAGE))
    page = min(max(0, page), pages - 1)
    rows = []
    for p in projects[page * PAGE:(page + 1) * PAGE]:
        t = PROJECT_TYPES.get(p["ptype"], {"emoji": "📦"})
        s = PROJECT_STATUSES.get(p["status"], {"emoji": "❓"})
        rows.append([InlineKeyboardButton(f"{t['emoji']} {p['title'][:26]} · {s['emoji']}",
                                          callback_data=f"proj:view:{p['id']}")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("🔙", callback_data=f"proj:pg:{page - 1}"))
    if pages > 1:
        nav.append(InlineKeyboardButton(f"صفحه {fa_num(page + 1)}/{fa_num(pages)}", callback_data="noop"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton("🔜", callback_data=f"proj:pg:{page + 1}"))
    if nav:
        rows.append(nav)
    if is_manager:
        rows.append([InlineKeyboardButton("➕ پروژه جدید", callback_data="proj:new")])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data="menu:main")])
    return InlineKeyboardMarkup(rows)


def project_detail(pid: int, is_manager: bool, files_count: int = 0) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("📋 تسک‌ها", callback_data=f"task:list:{pid}"),
         InlineKeyboardButton("➕ تسک جدید", callback_data=f"task:new:{pid}")],
        [InlineKeyboardButton(f"🗂 فایل‌ها{f' ({fa_num(files_count)})' if files_count else ''}",
                              callback_data=f"pf:home:{pid}")],
    ]
    if is_manager:
        rows += [
            [InlineKeyboardButton("➡️ وضعیت بعدی", callback_data=f"proj:next:{pid}"),
             InlineKeyboardButton("📌 وضعیت…", callback_data=f"proj:status:{pid}")],
            [InlineKeyboardButton("✏️ ددلاین", callback_data=f"proj:dl:{pid}"),
             InlineKeyboardButton("🔁 یادآور", callback_data=f"proj:nag:{pid}")],
            [InlineKeyboardButton("🗄 آرشیو", callback_data=f"proj:archive:{pid}")],
        ]
    rows.append([InlineKeyboardButton(texts.BACK, callback_data="menu:projects")])
    return InlineKeyboardMarkup(rows)


def project_nag_pick(pid: int, current: int | None) -> InlineKeyboardMarkup:
    opts = [(1, "📆 هر روز"), (2, "⏳ هر ۲ روز"), (3, "⏳ هر ۳ روز"),
            (7, "🗓 هر هفته"), (0, "🔕 خاموش")]
    rows = []
    for i in range(0, len(opts), 2):
        row = []
        for d, label in opts[i:i + 2]:
            mark = " ✅" if current is not None and current == d else ""
            row.append(InlineKeyboardButton(label + mark, callback_data=f"proj:nagq:{pid}:{d}"))
        rows.append(row)
    rows.append([InlineKeyboardButton(texts.BACK, callback_data=f"proj:view:{pid}")])
    return InlineKeyboardMarkup(rows)


def project_status_pick(pid: int) -> InlineKeyboardMarkup:
    rows, items = [], list(PROJECT_STATUSES.items())
    for i in range(0, len(items), 2):
        rows.append([InlineKeyboardButton(f"{m['emoji']} {m['label']}",
                                          callback_data=f"proj:set:{pid}:{k}")
                     for k, m in items[i:i + 2]])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data=f"proj:view:{pid}")])
    return InlineKeyboardMarkup(rows)


def project_type_pick() -> InlineKeyboardMarkup:
    rows, items = [], list(PROJECT_TYPES.items())
    for i in range(0, len(items), 2):
        rows.append([InlineKeyboardButton(f"{m['emoji']} {m['label']}",
                                          callback_data=f"ptype:{k}")
                     for k, m in items[i:i + 2]])
    return InlineKeyboardMarkup(rows)


def project_picker(projects, action: str, counts: dict[int, int] | None = None) -> InlineKeyboardMarkup:
    rows = []
    for p in projects[:10]:
        n = (counts or {}).get(p["id"], 0)
        rows.append([InlineKeyboardButton(
            f"📁 {p['title'][:24]}" + (f" · 🗂 {fa_num(n)}" if n else ""),
            callback_data=f"{action}:{p['id']}")])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data="menu:main")])
    return InlineKeyboardMarkup(rows)


def deadline_pick(prefix: str = "dl", pid: int | None = None) -> InlineKeyboardMarkup:
    def data(val: str) -> str:
        return f"{prefix}:{pid}:{val}" if pid is not None else f"{prefix}:{val}"

    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📅 ۳ روز", callback_data=data("3")),
         InlineKeyboardButton("📅 ۱ هفته", callback_data=data("7"))],
        [InlineKeyboardButton("📅 ۲ هفته", callback_data=data("14")),
         InlineKeyboardButton("📅 ۱ ماه", callback_data=data("30"))],
        [InlineKeyboardButton("✍️ تاریخ دستی", callback_data=data("manual")),
         InlineKeyboardButton("🚫 بدون ددلاین", callback_data=data("none"))],
    ])


# ───────────────────────── tasks ─────────────────────────
def tasks_list(tasks, prefix: str = "task:view") -> InlineKeyboardMarkup:
    rows = []
    for tk in tasks[:PAGE * 2]:
        ts = TASK_STATUSES.get(tk["status"], {"emoji": "❓"})
        rows.append([InlineKeyboardButton(f"{ts['emoji']} #{fa_num(tk['id'])} {tk['title'][:24]}",
                                          callback_data=f"{prefix}:{tk['id']}")])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data="menu:main")])
    return InlineKeyboardMarkup(rows)


def task_detail(tid: int, project_id: int, is_manager: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("✅ انجام شد", callback_data=f"task:st:{tid}:done"),
         InlineKeyboardButton("🔄 در حال انجام", callback_data=f"task:st:{tid}:doing")],
        [InlineKeyboardButton("🔍 بررسی", callback_data=f"task:st:{tid}:review"),
         InlineKeyboardButton("⏳ انتظار", callback_data=f"task:st:{tid}:pending")],
    ]
    if is_manager:
        rows.append([InlineKeyboardButton("🗑 حذف تسک", callback_data=f"task:del:{tid}")])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data=f"proj:view:{project_id}")])
    return InlineKeyboardMarkup(rows)


def task_assignee_pick(users, project_id: int) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(
        f"{ROLES.get(u['role'] or '', {'emoji': '👤'})['emoji']} {u['full_name'][:22]}",
        callback_data=f"task:assign:{project_id}:{u['id']}")] for u in users]
    return InlineKeyboardMarkup(rows)


def task_priority_pick(project_id: int) -> InlineKeyboardMarkup:
    rows, items = [], list(TASK_PRIORITIES.items())
    for i in range(0, len(items), 2):
        rows.append([InlineKeyboardButton(f"{m['emoji']} {m['label']}",
                                          callback_data=f"task:prio:{project_id}:{k}")
                     for k, m in items[i:i + 2]])
    return InlineKeyboardMarkup(rows)


# ───────────────────────── file vault ─────────────────────────
def category_pick(prefix: str, pid: int, role: str | None = None,
                  prefer: str | None = None) -> InlineKeyboardMarkup:
    """Category buttons; the role's (or given) category is starred first ⭐."""
    star = prefer or ROLE_FILE_CAT.get(role or "", "")
    cats = list(FILE_CATEGORIES.items())
    if star and star in dict(cats):
        cats.sort(key=lambda kv: kv[0] != star)
    rows = []
    for i in range(0, len(cats), 2):
        row = []
        for key, meta in cats[i:i + 2]:
            label = (f"⭐ {meta['emoji']} {meta['label']}" if key == star
                     else f"{meta['emoji']} {meta['label']}")
            row.append(InlineKeyboardButton(label, callback_data=f"{prefix}:{pid}:{key}"))
        rows.append(row)
    rows.append([InlineKeyboardButton(texts.BACK, callback_data=f"pf:home:{pid}")])
    return InlineKeyboardMarkup(rows)


def vault_home(pid: int, summary: dict[str, int]) -> InlineKeyboardMarkup:
    rows = []
    for key, meta in FILE_CATEGORIES.items():
        n = summary.get(key, 0)
        if not n:
            continue
        rows.append([InlineKeyboardButton(
            f"{meta['emoji']} {meta['label']} · {fa_num(n)}",
            callback_data=f"pf:c:{pid}:{key}:0")])
    act = []
    if rows:
        act.append(InlineKeyboardButton("⬆️ آپلود فایل", callback_data=f"pf:u:{pid}"))
        rows.append(act)
    else:
        rows.append([InlineKeyboardButton("⬆️ اولین فایل را آپلود کن",
                                          callback_data=f"pf:u:{pid}")])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data=f"proj:view:{pid}")])
    return InlineKeyboardMarkup(rows)


def vault_list(pid: int, cat: str, files, page: int = 0, pages: int = 1) -> InlineKeyboardMarkup:
    rows = []
    for f in files:
        meta = FILE_CATEGORIES.get(f["category"], {"emoji": "📦"})
        rows.append([InlineKeyboardButton(f"{meta['emoji']} {(f['title'] or meta['label'])[:28]}",
                                          callback_data=f"pf:v:{f['id']}")])
    nav = []
    if pages > 1:
        if page > 0:
            nav.append(InlineKeyboardButton("🔙", callback_data=f"pf:c:{pid}:{cat}:{page - 1}"))
        if page < pages - 1:
            nav.append(InlineKeyboardButton("🔜", callback_data=f"pf:c:{pid}:{cat}:{page + 1}"))
        rows.append(nav)
    rows.append([InlineKeyboardButton("➕ افزودن فایل", callback_data=f"pf:u:{pid}")])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data=f"pf:home:{pid}")])
    return InlineKeyboardMarkup(rows)


def file_actions(fid: int, pid: int, cat: str, can_delete: bool) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton("📤 ارسال دوباره", callback_data=f"pf:v:{fid}")]]
    if can_delete:
        rows.append([InlineKeyboardButton("🗑 حذف فایل", callback_data=f"pf:d:{fid}")])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data=f"pf:c:{pid}:{cat}:0")])
    return InlineKeyboardMarkup(rows)


def file_delete_confirm(fid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🗑 آره، حذف کن", callback_data=f"pf:dy:{fid}"),
         InlineKeyboardButton("🙅 ول کن", callback_data=f"pf:v:{fid}")],
    ])


def upload_active(pid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🏁 پایان آپلود", callback_data="pf:ue")],
        [InlineKeyboardButton("🗂 آرشیو پروژه", callback_data=f"pf:home:{pid}")],
    ])


# ───────────────────────── ideas ─────────────────────────
def ideas_menu() -> InlineKeyboardMarkup:
    rows, items = [], list(IDEA_CATEGORIES.items())
    for i in range(0, len(items), 2):
        rows.append([InlineKeyboardButton(f"{m['emoji']} {m['label']}",
                                          callback_data=f"idea:{k}")
                     for k, m in items[i:i + 2]])
    rows.append([InlineKeyboardButton("🧠 بریف کامل پروژه", callback_data="idea:full")])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data="menu:main")])
    return InlineKeyboardMarkup(rows)


def idea_again(category: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 یه ایده‌ی دیگه", callback_data=f"idea:{category}")],
        [InlineKeyboardButton("💡 بقیه‌ی دسته‌ها", callback_data="menu:ideas"),
         InlineKeyboardButton(texts.BACK, callback_data="menu:main")],
    ])


def idea_full_again() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 بریف جدید", callback_data="idea:full")],
        [InlineKeyboardButton(texts.BACK, callback_data="menu:main")],
    ])


# ───────────────────────── admin ─────────────────────────
def admin_menu(is_owner: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("📊 آمار کامل", callback_data="admin:stats"),
         InlineKeyboardButton("👥 مدیریت اعضا", callback_data="admin:members")],
        [InlineKeyboardButton("🗄 آرشیو", callback_data="admin:archived"),
         InlineKeyboardButton("📣 اعلان همگانی", callback_data="admin:broadcast")],
        [InlineKeyboardButton("💾 بکاپ", callback_data="admin:backup"),
         InlineKeyboardButton("📦 بازگردانی", callback_data="admin:restore")],
        [InlineKeyboardButton("🧹 پاک‌سازی بورد", callback_data="admin:wipe")],
        [InlineKeyboardButton(texts.BACK, callback_data="menu:main")],
    ]
    return InlineKeyboardMarkup(rows)


def wipe_confirm() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💾 اول بکاپ بگیر", callback_data="admin:backup"),
         InlineKeyboardButton("🧹 بله، پاک کن", callback_data="admin:wipe_go")],
        [InlineKeyboardButton(texts.BACK, callback_data="menu:admin")],
    ])


def reset_confirm() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🧨 بله، ریست کامل", callback_data="admin:reset_go"),
         InlineKeyboardButton("🙅 لغو", callback_data="admin:reset_no")],
    ])


def members_manage(users) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(
        f"{ROLES.get(u['role'] or '', {'emoji': '👤'})['emoji']} {u['full_name'][:24]}",
        callback_data=f"admin:user:{u['id']}")] for u in users[:PAGE * 3]]
    rows.append([InlineKeyboardButton(texts.BACK, callback_data="menu:admin")])
    return InlineKeyboardMarkup(rows)


def member_role_pick(user_db_id: int, is_owner: bool = False) -> InlineKeyboardMarkup:
    rows, items = [], [kv for kv in ROLES.items() if is_owner or kv[0] != "admin"]
    for i in range(0, len(items), 2):
        rows.append([InlineKeyboardButton(f"{m['emoji']} {m['label']}",
                                          callback_data=f"admin:setrole:{user_db_id}:{k}")
                     for k, m in items[i:i + 2]])
    rows.append([InlineKeyboardButton(texts.BACK, callback_data="admin:members")])
    return InlineKeyboardMarkup(rows)


def confirm_new_project() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تأیید و ساخت", callback_data="proj:confirm")],
        [InlineKeyboardButton("❎ لغو", callback_data="proj:cancel")],
    ])
