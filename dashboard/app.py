"""Glass-panel web dashboard — FastAPI app over the same SQLite database."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from bot import database as db
from bot import jdate
from bot.config import SHOW_MEMBERS, meta as en_meta
from bot.utils import days_left

BASE = Path(__file__).resolve().parent

app = FastAPI(title="Ye Pesare · Glass Panel", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


def _fmt_at(ts: str | None) -> str:
    """Stored UTC ISO → '31 Aban 1405 · 21:44' (Jalali date, English month)."""
    return jdate.stamp_en(ts)


def _deadline_meta(iso: str | None) -> dict:
    d = days_left(iso)
    if d is None:
        return {"days": None, "label": "No deadline", "tone": "muted"}
    if d < 0:
        return {"days": d, "label": f"{abs(d)} day{'' if abs(d) == 1 else 's'} overdue", "tone": "danger"}
    if d == 0:
        return {"days": 0, "label": "Due today!", "tone": "danger"}
    if d == 1:
        return {"days": 1, "label": "Due tomorrow", "tone": "warn"}
    if d <= 2:
        return {"days": d, "label": f"{d} days left", "tone": "warn"}
    if d <= 7:
        return {"days": d, "label": f"{d} days left", "tone": "info"}
    return {"days": d, "label": f"{d} days left", "tone": "muted"}


@app.get("/api/dashboard", response_model=None)
def api_dashboard() -> dict:  # actually returns JSONResponse (no-store)
    projects = []
    for p in db.list_projects():
        tasks = db.list_tasks(project_id=p["id"])
        done = sum(1 for t in tasks if t["status"] == "done")
        open_tks = [t for t in tasks if t["status"] != "done"]
        due_soon = sum(1 for t in open_tks
                       if (dl := days_left(t["deadline"])) is not None and dl <= 0)
        late = sum(1 for t in open_tks
                   if (dl := days_left(t["deadline"])) is not None and dl < 0)
        projects.append({
            "id": p["id"],
            "title": p["title"],
            "description": p["description"],
            "type": en_meta("ptype", p["ptype"]),
            "status": en_meta("status", p["status"]),
            "status_key": p["status"],
            "deadline": jdate.jalali_en(p["deadline"]) or "—",
            "deadline_iso": jdate.jalali_num(p["deadline"]) or "",
            "gregorian": (p["deadline"] or "")[:10],
            "deadline_meta": _deadline_meta(p["deadline"]),
            "tasks_total": len(tasks),
            "tasks_done": done,
            "progress": round(100 * done / len(tasks)) if tasks else 0,
            "files": db.count_files(p["id"]),
            "nag_days": (p["nag_days"] if "nag_days" in p.keys() else None),
            "open_tasks": len(open_tks),
            "due_soon": due_soon,
            "overdue": late,
        })

    # ---- crew: private by default (SHOW_MEMBERS=0 → the website never learns
    #      who is in the team; the payload itself is stripped, not just hidden)
    team = []
    names: list[str] = []
    if SHOW_MEMBERS:
        for u in db.list_users():
            my_tasks = db.list_tasks(assignee_id=u["id"])
            team.append({
                "name": u["full_name"],
                "username": u["username"],
                "role": en_meta("role", u["role"] or ""),
                "role_key": u["role"] or "",
                "is_admin": bool(u["is_admin"]),
                "avatar": (u["full_name"] or "?").strip()[:1],
                "total": len(my_tasks),
                "open_tasks": sum(1 for t in my_tasks if t["status"] != "done"),
                "done_tasks": sum(1 for t in my_tasks if t["status"] == "done"),
            })

    def redact(text: str | None) -> str:
        """Scrub member identities out of any string that leaves the server.

        Activity lines are free text like 'Task X assigned to Dana', so even with
        the crew list off, names could leak through the feed.
        """
        out = text or ""
        for needle in names:
            if needle and len(needle) >= 3:
                out = out.replace(needle, "•••")
        return out

    if not SHOW_MEMBERS:
        with db.get_db() as conn:
            for row in conn.execute("SELECT full_name, username FROM users"):
                for needle in (row["username"], row["full_name"]):
                    if needle:
                        names.append(str(needle).lstrip("@"))
        names.sort(key=len, reverse=True)

    task_rows = []
    for t in db.list_tasks()[:14]:
        task_rows.append({
            "id": t["id"],
            "title": t["title"],
            "project": t["project_title"],
            "assignee": (t["assignee_name"] or "—") if SHOW_MEMBERS else "",
            "status": en_meta("tstatus", t["status"]),
            "priority": en_meta("prio", t["priority"]),
            "deadline": _deadline_meta(t["deadline"]),
            "deadline_disp": jdate.jalali_en(t["deadline"]) or "—",
            "status_key": t["status"],
            "priority_key": t["priority"],
        })

    ideas = []
    for i in db.recent_ideas(8):
        ideas.append({"category": en_meta("icat", i["category"] or ""),
                      "content": i["content"]})

    activity = []
    for a in db.recent_activity(10):
        activity.append({
            "who": ((a["full_name"] or "System") if SHOW_MEMBERS else "Crew"),
            "action": a["action"],
            "detail": redact((a["detail_en"] if "detail_en" in a.keys() else "") or a["detail"])
                      if not SHOW_MEMBERS else
                      ((a["detail_en"] if "detail_en" in a.keys() else "") or a["detail"]),
            "detail_fa": a["detail"] if SHOW_MEMBERS else "",
            "at": a["created_at"],
            "at_disp": _fmt_at(a["created_at"]),
        })

    s = db.stats()
    open_all = [t for t in db.list_tasks() if t["status"] != "done"]
    s["overdue"] = sum(1 for t in open_all
                       if (d := days_left(t["deadline"])) is not None and d < 0)
    def _dl(t):
        return days_left(t["deadline"])
    s["due_soon"] = sum(1 for t in open_all
                        if _dl(t) is not None and 0 <= _dl(t) <= 1)
    upcoming = sorted(
        (p for p in projects if p["deadline_meta"]["days"] is not None
         and p["deadline_meta"]["days"] >= 0),
        key=lambda p: p["deadline_meta"]["days"],
    )
    payload = {
        "stats": s,
        "projects": projects,
        "team": team,
        "tasks": task_rows,
        "ideas": ideas,
        "activity": activity,
        "next_deadline": upcoming[0] if upcoming else None,
        # nearest scheduled work — project names only, never people
        "upcoming": [{
            "id": u["id"], "title": u["title"], "type": u["type"],
            "deadline": u["deadline"], "meta": u["deadline_meta"],
            "progress": u["progress"], "open_tasks": u["open_tasks"],
        } for u in upcoming[:6]],
        "members_visible": bool(SHOW_MEMBERS),
        "updated_at": datetime.utcnow().isoformat(timespec="seconds"),
        "updated_at_disp": _fmt_at(datetime.utcnow().isoformat(timespec="seconds")),
    }
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


def _assets_version() -> str:
    """Content+time hash of static assets → bust stale browser caches on deploy."""
    import hashlib
    h = hashlib.md5()
    for f in ("css/style.css", "js/app.js"):
        try:
            p = BASE / "static" / f
            h.update(p.read_bytes())
        except OSError:
            pass
    return h.hexdigest()[:10]


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html = (BASE / "templates" / "index.html").read_text(encoding="utf-8")
    v = _assets_version()
    html = (html.replace("/static/css/style.css", f"/static/css/style.css?v={v}")
                .replace("/static/js/app.js", f"/static/js/app.js?v={v}"))
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.head("/", include_in_schema=False)
def index_head() -> Response:
    """Accept HEAD probes (Render/UptimeRobot health checks)."""
    return Response(status_code=200, media_type="text/html")


@app.api_route("/api/health", methods=["GET", "HEAD"], response_class=JSONResponse)
def health() -> dict:
    return {"status": "ok", "service": "ye-pesare-mgmt"}


def main() -> None:
    import uvicorn
    from bot.config import DASH_PORT
    db.init_db()
    db.seed_demo()
    uvicorn.run(app, host="0.0.0.0", port=DASH_PORT)


if __name__ == "__main__":
    main()
