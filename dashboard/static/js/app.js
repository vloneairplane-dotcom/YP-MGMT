/* Ye Pesare · Glass Panel — live renderer (filters, search, count-up)
   The panel UI is English; crew content (titles, notes) is shown as typed. */
"use strict";

const $ = (id) => document.getElementById(id);
/* one broken element must never kill the whole panel */
const safe = (label, fn, ...a) => {
  try { fn(...a); } catch (e) { console.warn("panel: " + label + " skipped:", e && e.message); }
};
/* Latin digits everywhere — the bot uses Persian digits, this panel never does */
const n = (v) => String(v ?? "");

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));

/* user-typed text can be Persian — keep it readable inside the LTR layout */
const txt = (s) => `<bdi dir="auto">${esc(s)}</bdi>`;

const T = {
  noProjects: "No projects yet — create the first one in Telegram with <code>/new_project</code>.",
  noFilter: "Nothing matches this filter 🤷",
  noTasks: "✅ No tasks left open",
  noTeam: "Nobody signed up yet — <code>/join</code>",
  noIdeas: "💡 No ideas logged yet",
  noActivity: "No activity recorded yet",
  calm: "All clear ✅",
  noNear: "No upcoming deadline",
  daysWord: "d",
  today: "Today",
  proj: "projects",
  shown: "shown",
  member: "crew",
  memberHidden: "Hidden",
  upcoming: "Upcoming",
  noUpcoming: "Nothing scheduled yet",
  all: "All",
  refresh: "Refresh",
  complete: "Complete",
  off: "Off",
  every: "every",
  days: "days",
  progress: "Progress",
  open: "open",
};

const state = { filter: "all", q: "", countdown: 30, timer: null, tick: null };

/* ── count-up animation for stat numbers ── */
function setNum(el, v) {
  if (!el) return;
  const from = parseInt(el.dataset.v || "0", 10);
  if (from === v) { el.textContent = n(v); return; }
  el.dataset.v = v;
  const t0 = performance.now(), dur = 650;
  const step = (t) => {
    const k = Math.min(1, (t - t0) / dur);
    const e = 1 - Math.pow(1 - k, 3);
    el.textContent = n(Math.round(from + (v - from) * e));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/* ── filter chips ── */
function renderChips(projects) {
  const box = $("projectFilters");
  if (!box) return;
  const counts = new Map();
  projects.forEach((p) => counts.set(p.status_key, (counts.get(p.status_key) || 0) + 1));
  const order = [...counts.keys()];
  const chip = (key, label, c) =>
    `<button class="chip ${state.filter === key ? "on" : ""}" data-f="${esc(key)}">${label}${c ? ` ${n(c)}` : ""}</button>`;
  box.innerHTML =
    chip("all", T.all, projects.length) +
    order.map((k) => {
      const meta = projects.find((p) => p.status_key === k).status;
      return chip(k, `${meta.emoji} ${esc(meta.label)}`, counts.get(k));
    }).join("");
}

function visibleProjects(projects) {
  const q = state.q.trim().toLowerCase();
  return projects.filter((p) => {
    if (state.filter !== "all" && p.status_key !== state.filter) return false;
    if (q && !(`${p.title} ${p.description || ""}`.toLowerCase().includes(q))) return false;
    return true;
  });
}

/* ── project cards ── */
function renderProjects(projects) {
  const shown = visibleProjects(projects);
  renderChips(projects);
  const pc = $("projCount"); if (pc) pc.textContent = `${n(projects.length)} ${T.proj}` +
    (shown.length !== projects.length ? ` · ${n(shown.length)} ${T.shown}` : "");

  if (!projects.length) {
    $("projectsGrid").innerHTML =
      `<div class="empty"><span class="e-emoji">🌱</span>${T.noProjects}</div>`;
    return;
  }
  if (!shown.length) {
    $("projectsGrid").innerHTML = `<div class="empty"><span class="e-emoji">🔍</span>${T.noFilter}</div>`;
    return;
  }

  $("projectsGrid").innerHTML = shown.map((p) => {
    let badge = "";
    if (p.overdue > 0) badge = `<span class="pc-badge late">⛔ ${n(p.overdue)}</span>`;
    else if (p.due_soon > 0) badge = `<span class="pc-badge due">⚡ ${n(p.due_soon)}</span>`;
    else if (p.progress === 100 && p.tasks_total > 0) badge = `<span class="pc-badge ok">✅ ${T.complete}</span>`;
    const risk = p.overdue > 0 ? " risk" : "";
    const cyc = p.nag_days == null ? "" :
      `<span class="pc-badge cyc">🔁 ${p.nag_days === 0 ? T.off : `${T.every} ${n(p.nag_days)} ${T.days}`}</span>`;
    return `
    <div class="project-card${risk}">
      <div class="pc-top">
        <div>
          <div class="pc-title">${p.type.emoji} ${txt(p.title)}</div>
          <div class="pc-type">${esc(p.type.label)}</div>
        </div>
        <span class="status-pill s-${esc(p.status_key)}">${p.status.emoji} ${esc(p.status.label)}</span>
      </div>
      <div class="pc-desc">${txt(p.description || "—")}</div>
      <div class="bar" title="${T.progress}"><i style="width:${p.progress}%"></i></div>
      <div class="pc-foot">
        <span>🧩 <bdi>${n(p.tasks_done)}/${n(p.tasks_total)}</bdi> · ${n(p.progress)}%</span>${p.files ? `<span>🗂 ${n(p.files)}</span>` : ""}
        ${badge}${cyc}
        <span class="tone-${p.deadline_meta.tone}">⏰ ${txt(p.deadline)} · ${esc(p.deadline_meta.label)}</span>
      </div>
    </div>`;
  }).join("");
}

/* ── next deadline ── */
function renderNext(d) {
  const nd = d.next_deadline, box = $("nextDeadline");
  if (!box) return;
  if (nd) {
    const days = nd.deadline_meta.days;
    const daysEl = $("ndDays");
    if (daysEl) daysEl.innerHTML = days === 0
      ? `<span>${T.today}</span>`
      : `${n(days)}<small>${T.daysWord}</small>`;
    const ttl = box.querySelector(".nd-title");
    if (ttl) ttl.innerHTML = `${nd.type.emoji} ${txt(nd.title)}`;
    const whn = box.querySelector(".nd-when");
    if (whn) whn.innerHTML =
      `${txt(nd.deadline)} · <span class="tone-${nd.deadline_meta.tone}">${esc(nd.deadline_meta.label)}</span>`;
  } else {
    const daysEl = $("ndDays"); if (daysEl) daysEl.textContent = "✓";
    const ttl = box.querySelector(".nd-title");
    if (ttl) ttl.textContent = T.calm;
    const whn = box.querySelector(".nd-when");
    if (whn) whn.textContent = T.noNear;
  }
}

/* ── tasks ── */
function renderTasks(tasks) {
  $("taskList").innerHTML = tasks.map((t) => `
    <li class="task-item">
      <span class="t-emoji">${t.status.emoji}</span>
      <div class="t-body">
        <div class="t-title">${txt(t.title)}</div>
        <div class="t-meta">📁 ${txt(t.project)}${t.assignee ? ` · 👤 ${txt(t.assignee)}` : ""}</div>
      </div>
      <div class="t-right">
        <div><span class="prio-dot p-${esc(t.priority_key)}"></span>${esc(t.priority.label)}</div>
        <div class="tone-${t.deadline.tone}">⏰ ${txt(t.deadline_disp)}${t.deadline_disp !== "—" ? " · " : ""}${esc(t.deadline.label)}</div>
      </div>
    </li>`).join("") || `<li class="activity-item">${T.noTasks}</li>`;
}

/* ── side card: crew is private by default → show upcoming deadlines instead ── */
const AV = ["", "c-pnk", "c-amb", "c-grn"];
function renderSide(d) {
  const team = d.members_visible ? (d.team || []) : [];
  const teamList = $("teamList"), dlList = $("deadlineList");
  const title = $("sideTitle"), pill = $("sidePill");
  if (teamList) teamList.hidden = !team.length;
  if (dlList) dlList.hidden = Boolean(team.length);
  if (title) title.textContent = team.length ? "👥 Crew" : "📅 Upcoming";

  if (team.length) {
    if (pill) pill.textContent = `${n(team.length)} ${T.member}`;
    teamList.innerHTML = team.map((m, i) => {
      const pct = m.total ? Math.round(100 * m.done_tasks / m.total) : 0;
      return `
      <li class="team-item">
        <div class="avatar ${AV[i % AV.length]}">${txt(m.avatar)}</div>
        <div>
          <div class="tm-name">${m.is_admin ? "👑 " : ""}${txt(m.name)}</div>
          <div class="tm-role">${esc(m.role.emoji)} ${esc(m.role.label)}${m.username ? " · @" + esc(m.username) : ""}</div>
          <div class="tm-bar"><div class="bar" style="margin-top:5px"><i style="width:${pct}%"></i></div></div>
        </div>
        <div class="tm-tasks"><b>${n(m.open_tasks)}</b>${T.open} · ${n(m.done_tasks)} ✅</div>
      </li>`;
    }).join("");
    return;
  }

  if (pill) pill.textContent = `${T.memberHidden} 🔒`;
  const items = d.upcoming || [];
  if (dlList) dlList.innerHTML = items.map((u) => `
    <li class="deadline-item">
      <span class="dl-emoji">${u.type.emoji}</span>
      <div class="dl-mid">
        <div class="dl-title">${txt(u.title)}</div>
        <div class="dl-meta">${esc(u.type.label)} · 🧩 ${n(u.open_tasks)} ${T.open}</div>
      </div>
      <div class="dl-right tone-${u.meta.tone}">
        <div class="dl-when">${txt(u.deadline)}</div>
        <div class="dl-in">${esc(u.meta.label)}</div>
      </div>
    </li>`).join("") || `<li class="activity-item">${T.noUpcoming}</li>`;
}

/* ── ideas / activity ── */
function renderIdeas(ideas) {
  $("ideaList").innerHTML = ideas.map((i) => `
    <li class="idea-item">
      <div class="idea-cat">${i.category.emoji} ${esc(i.category.label)}</div>
      ${txt(i.content)}
    </li>`).join("") || `<li class="activity-item">${T.noIdeas}</li>`;
}

function renderActivity(acts) {
  $("activityList").innerHTML = acts.map((a) => `
    <li class="activity-item">
      <span class="ac-dot"></span>
      <div>
        <span class="ac-who">${txt(a.who)}</span>
        <span class="ac-time">· ${txt(a.at_disp || "")}</span>
        <div class="ac-detail">${txt(a.detail || a.action)}</div>
      </div>
    </li>`).join("") || `<li class="activity-item">${T.noActivity}</li>`;
}

/* ── master render ── */
function render(d) {
  safe("stats", () => {
    setNum($("stProjects"), d.stats.projects);
    setNum($("stTasks"), d.stats.tasks);
    setNum($("stTasksDone"), d.stats.tasks_done);
    setNum($("stDueSoon"), d.stats.due_soon ?? 0);
    setNum($("stOverdue"), d.stats.overdue ?? 0);
    setNum($("stMembers"), d.stats.members);
    setNum($("stIdeas"), d.stats.ideas);
  });
  safe("clock", () => { const el = $("updatedAt"); if (el) el.textContent = d.updated_at_disp || d.updated_at || "—"; });
  safe("next-deadline", () => renderNext(d));
  safe("projects", () => renderProjects(d.projects || []));
  safe("tasks", () => renderTasks(d.tasks || []));
  safe("side", () => renderSide(d));
  safe("ideas", () => renderIdeas(d.ideas || []));
  safe("activity", () => renderActivity(d.activity || []));
}

/* ── loading + auto refresh ── */
async function load(manual) {
  const btn = $("refreshBtn");
  if (manual) btn.classList.add("spin");
  try {
    const ctl = new AbortController();
    const to = setTimeout(() => ctl.abort(), 9000);
    const res = await fetch("/api/dashboard", { signal: ctl.signal });
    clearTimeout(to);
    if (!res.ok) throw new Error("HTTP " + res.status);
    render(await res.json());
    const ne = $("netErr"); if (ne) ne.hidden = true;
  } catch (e) {
    console.error("dashboard load failed", e);
    const ne = $("netErr"); if (ne) ne.hidden = false;
  } finally {
    if (manual) setTimeout(() => btn.classList.remove("spin"), 450);
    state.countdown = 30;
  }
}

function bind() {
  const rb = $("refreshBtn");
  if (rb) rb.addEventListener("click", () => load(true));
  const sb = $("searchBox");
  if (sb) sb.addEventListener("input", (e) => { state.q = e.target.value; load0(); });
  const pf = $("projectFilters");
  if (pf) pf.addEventListener("click", (e) => {
    const b = e.target.closest(".chip");
    if (!b) return;
    state.filter = b.dataset.f;
    load0();
  });
  setInterval(() => {
    if (--state.countdown <= 0) load(false);
    else tickLabel();
  }, 1000);
}

/* re-render from last cached payload without refetching (filters/search) */
let last = null;
const _render = render;
render = (d) => { last = d; _render(d); tickLabel(); };
function load0() { if (last) render(last); }
function tickLabel() {
  const el = $("refreshBtn");
  if (!el || el.classList.contains("spin")) return;
  el.title = `${T.refresh} — ${n(state.countdown)}s`;
}

bind();
load(false);
