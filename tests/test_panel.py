#!/usr/bin/env python3
"""Panel rebuild contract: API fields, DOM ids, static assets, empty-state payload."""
from __future__ import annotations
import json, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["BOT_TOKEN"] = "999:T"
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "p.db")

FAIL = 0
def ok(name, cond, extra=""):
    global FAIL
    print(("PASS " if cond else "FAIL ") + name + (f"  — {extra!r}" if extra and not cond else ""))
    if not cond: FAIL += 1

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from bot import database as db
db.init_db()
db.upsert_user(111, "Ali", "ali_art")
uid = db.get_user(111)["id"]
from datetime import datetime, timedelta
def iso(d): return (datetime.utcnow() + timedelta(days=d)).strftime("%Y-%m-%d")
pid = db.create_project("پنل", "تست", "single", iso(1), None, None)
db.create_task(pid, "t-late", uid, "", "urgent", iso(-2))
db.create_task(pid, "t-soon", None, "", "high", iso(0))
db.log_activity(uid, "project_new", "x")
# name mentioned inside free text — the redactor must catch it too
db.log_activity(uid, "task", 'نقش Ali تغییر کرد', detail_en='Task "Hook" assigned to Ali (@ali_art)')

from fastapi.testclient import TestClient
from dashboard.app import app
cl = TestClient(app)

r = cl.get("/")
ok("GET / serves english glass html", r.status_code == 200 and 'lang="en"' in r.text
   and 'dir="ltr"' in r.text and "aurora" in r.text and "YE<em>·</em>PESARE" in r.text,
   r.status_code)
ok("css + js assets served",
   cl.get("/static/css/style.css").status_code == 200 and cl.get("/static/js/app.js").status_code == 200)
ok("health + HEAD /", cl.get("/api/health").json()["status"] == "ok" and cl.head("/").status_code == 200)

d = cl.get("/api/dashboard").json()
p0 = d["projects"][0]
ok("project risk counts", {"open_tasks", "due_soon", "overdue"} <= p0.keys() and
   p0["overdue"] >= 0, p0)
t_late = next(t for t in d["tasks"] if t["title"] == "t-late")
ok("task jalali + status keys", "deadline_disp" in t_late and t_late["status_key"] and t_late["priority_key"] == "urgent", t_late)
ok("task deadline_disp is Jalali in English",
   re.fullmatch(r"\d{2} [A-Za-z]+ \d{4}", t_late["deadline_disp"] or ""), t_late["deadline_disp"])
ok("deadline label is english", re.fullmatch(r"[A-Za-z0-9 !']+", t_late["deadline"]["label"]),
   t_late["deadline"]["label"])
# ── crew privacy: the website must not learn who is on the team ──
ok("crew hidden by default", d["team"] == [] and d["members_visible"] is False,
   (d["team"], d.get("members_visible")))
blob = json.dumps(d, ensure_ascii=False)
leaks = [needle for needle in ("Ali", "ali_art") if needle in blob]
ok("no member name/@user anywhere in the payload", not leaks, leaks)
ok("task assignee stripped", all(not t["assignee"] for t in d["tasks"]),
   [t["assignee"] for t in d["tasks"]][:3])
ok("activity author anonymised", all(a["who"] in ("Crew", "System") for a in d["activity"]),
   [a["who"] for a in d["activity"]][:3])
ok("side card falls back to upcoming deadlines",
   bool(d["upcoming"]) and all("title" in u for u in d["upcoming"]), d["upcoming"][:1])
ok("upcoming items carry no people",
   not any(k in u for u in d["upcoming"] for k in ("assignee", "who", "name", "avatar")),
   list(d["upcoming"][0].keys()) if d["upcoming"] else [])
ok("crew count still aggregate", isinstance(d["stats"]["members"], int), d["stats"]["members"])
ok("stats extended", {"overdue", "due_soon"} <= d["stats"].keys(), d["stats"])
ok("updated_at_disp is an english jalali stamp",
   re.fullmatch(r"\d{2} [A-Za-z]{3} \d{4} · \d{2}:\d{2}", d["updated_at_disp"]),
   d["updated_at_disp"])
ok("no persian digits in payload stamps",
   not any(ch in d["updated_at_disp"] for ch in "۰۱۲۳۴۵۶۷۸۹"), d["updated_at_disp"])
ok("next_deadline present", d["next_deadline"] and d["next_deadline"]["deadline_meta"]["days"] == 1, d["next_deadline"])

# ── SHOW_MEMBERS=1 opt-in brings the crew back ──
import importlib
os.environ["SHOW_MEMBERS"] = "1"
import bot.config as cfg
importlib.reload(cfg)
import dashboard.app as dash_app
importlib.reload(dash_app)
d2 = TestClient(dash_app.app).get("/api/dashboard").json()
m0 = d2["team"][0]
ok("opt-in exposes crew", d2["members_visible"] is True and m0["name"] == "Ali", m0)
ok("team avatar/admin fields", m0["avatar"] and isinstance(m0["is_admin"], bool), m0)
ok("opt-in restores assignee names", any(t["assignee"] for t in d2["tasks"]),
   [t["assignee"] for t in d2["tasks"]][:3])
os.environ["SHOW_MEMBERS"] = "0"

# cache-busting contract
html = r.text
ok("assets are version-queried in html", "/static/js/app.js?v=" in html and "/static/css/style.css?v=" in html)
ok("html served no-cache", r.headers.get("cache-control") == "no-cache", r.headers.get("cache-control"))
api_r = cl.get("/api/dashboard")
ok("api served no-store", api_r.headers.get("cache-control") == "no-store")
ok("no-cache meta fallback", 'http-equiv="Cache-Control"' in html)

# browser-level jsdom suite (node) if the sandbox has it
import shutil, subprocess as sp, json as _json, tempfile as _tf
node = shutil.which("node")
nm = None
if node:
    for cand in (os.path.join(ROOT, ".tmp-ui"), "/tmp"):
        if os.path.isdir(os.path.join(cand, "node_modules", "jsdom")):
            nm = cand
            break
if node and nm and os.path.exists(os.path.join(ROOT, "tests", "panel_ui.mjs")):
    with open(os.path.join(nm, "api.json"), "w", encoding="utf-8") as fh:
        _json.dump(d, fh, ensure_ascii=False)
    shutil.copyfile(os.path.join(ROOT, "tests", "panel_ui.mjs"),
                    os.path.join(nm, "panel_ui.run.mjs"))  # ESM needs jsdom nearby
    proc = sp.run([node, os.path.join(nm, "panel_ui.run.mjs"), nm],
                  capture_output=True, text=True, timeout=180, cwd=nm,
                  env={**os.environ, "PANEL_ROOT": ROOT})
    tailout = (proc.stdout or "").strip().splitlines()[-1:] or [""]
    ok("jsdom UI suite (clicks/search/cache-fallback)", tailout[0] == "ALL UI TESTS PASS",
       (proc.stdout or "")[-300:] + (proc.stderr or "")[-200:])
else:
    print("SKIP jsdom suite (node/jsdom unavailable)")

# JS↔HTML id contract
js = open(os.path.join(ROOT, "dashboard/static/js/app.js"), encoding="utf-8").read()
ids_used = set(re.findall(r'\$\("([\w]+)"\)', js)) | set(re.findall(r'getElementById\("([\w]+)"\)', js))
ids_have = set(re.findall(r'id="([\w]+)"', html))
missing = ids_used - ids_have
ok("all JS ids exist in html", not missing, missing)
for cls in (".projects-grid .project-card", ".chips .chip", ".task-item", ".team-item", ".idea-item", ".activity-item", ".net-err", ".empty", ".avatar", ".deadline-item"):
    sel = cls.split()[-1]
    ok(f"css styles {sel}", sel.lstrip(".") in open(os.path.join(ROOT, "dashboard/static/css/style.css"), encoding="utf-8").read())
ok("css has glass + blur tokens", "backdrop-filter" in open(os.path.join(ROOT, "dashboard/static/css/style.css"), encoding="utf-8").read())
ok("html + css + js carry no persian text",
   not re.search(r"[\u0600-\u06FF]", html)
   and not re.search(r"[\u0600-\u06FF]", open(os.path.join(ROOT, "dashboard/static/js/app.js"), encoding="utf-8").read())
   and not re.search(r"[\u0600-\u06FF]", open(os.path.join(ROOT, "dashboard/static/css/style.css"), encoding="utf-8").read()))
ok("latin display font wired", "Space Grotesk" in open(os.path.join(ROOT, "dashboard/static/css/style.css"), encoding="utf-8").read())
ok("panel is near-black", "--bg: #000104" in open(os.path.join(ROOT, "dashboard/static/css/style.css"), encoding="utf-8").read())
ok("every label the panel shows is english",
   not any(re.search(r"[\u0600-\u06FF]", x["label"])
           for coll in ("projects", "team", "tasks", "ideas")
           for it in d[coll]
           for x in [it.get("status"), it.get("type"), it.get("role"), it.get("priority"), it.get("category")]
           if isinstance(x, dict)),
   "a config label leaked Persian")
ok("activity feed english-mirrored",
   all(not re.search(r"[\u0600-\u06FF]", a["detail"]) for a in d["activity"]) or
   not d["activity"], [a["detail"] for a in d["activity"]][:2])

# filter chip statuses map to CSS pill classes s-*
css = open(os.path.join(ROOT, "dashboard/static/css/style.css"), encoding="utf-8").read()
from bot.config import PROJECT_STATUSES
ok("status pill css for every project status", all(f".s-{k}" in css for k in PROJECT_STATUSES), list(PROJECT_STATUSES))

print("ALL PANEL TESTS PASS" if FAIL == 0 else f"{FAIL} FAILURES")
sys.exit(1 if FAIL else 0)
