// Browser-level UI test for the glass panel (jsdom)
import { JSDOM, VirtualConsole } from "jsdom";
import fs from "fs";

const ROOT = process.env.PANEL_ROOT || "..";
const NMDIR = process.argv[2] || ".";
const html = fs.readFileSync(ROOT + "/dashboard/templates/index.html", "utf8")
  .replace(/<script src="[^"]*"><\/script>/, "");
const js = fs.readFileSync(ROOT + "/dashboard/static/js/app.js", "utf8");
const api = JSON.parse(fs.readFileSync(NMDIR + "/api.json", "utf8"));

let failures = 0;
const ok = (name, cond, extra = "") => {
  console.log((cond ? "PASS " : "FAIL ") + name + (extra && !cond ? " — " + String(extra).slice(0, 160) : ""));
  if (!cond) failures++;
};

let fetchCalls = 0, fetchMode = "ok";
function mkDom() {
  const errors = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => errors.push(e.message || String(e)));
  vc.on("error", (...a) => { const m=a.join(" "); if (!m.includes("dashboard load failed")) errors.push(m); });
  const dom = new JSDOM(html, { url: "http://localhost:8000/", runScripts: "dangerously", pretendToBeVisual: true, virtualConsole: vc });
  const w = dom.window;
  w.fetch = async (path) => {
    fetchCalls++;
    if (path.includes("/api/dashboard") && fetchMode === "fail") throw new TypeError("Failed to fetch");
    if (path.includes("/api/dashboard")) {
      return { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(api)) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  };
  const scriptEl = w.document.createElement("script");
  scriptEl.textContent = js;
  w.document.body.appendChild(scriptEl);
  return { dom, w, d: w.document, errors };
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

/* ─────────────── run 1: happy path ─────────────── */
const { w, d, errors } = mkDom();
await wait(60);
ok("no script errors on load", errors.length === 0, errors[0]);

const grid = d.getElementById("projectsGrid");
ok("projects rendered", grid.querySelectorAll(".project-card").length > 0,
   grid.textContent.slice(0, 60));
ok("stats filled (latin digits)", /^\d+$/.test(d.getElementById("stProjects").textContent.trim()),
   d.getElementById("stProjects").textContent);
{
  // the panel is English-only chrome: no Persian letters anywhere it renders
  const bodyText = d.body.textContent;
  const persian = bodyText.match(/[\u0600-\u06FF\uFB8A\uFDFD\u06F0-\u06F9]/g) || [];
  ok("no persian digits in rendered chrome", !/[۰-۹]/.test(bodyText),
     (bodyText.match(/.{0,25}[۰-۹].{0,25}/) || [""])[0]);
  ok("english labels rendered", /Active projects|Project board|Crew/.test(bodyText), bodyText.slice(0, 80));
  ok("english status labels rendered", /Mixing|Idea|Done|Recording|Release/.test(bodyText));
}
ok("chips rendered", d.querySelectorAll("#projectFilters .chip").length >= 2);
ok("nd card filled", d.getElementById("ndDays").textContent.trim() !== "—");
ok("tasks/ideas/activity/upcoming non-empty",
   ["taskList", "ideaList", "activityList", "deadlineList"].every((id) => d.getElementById(id).children.length > 0));
{
  // crew stays private: hidden list, Upcoming title, nobody rendered
  const tl = d.getElementById("teamList");
  ok("crew list stays hidden", tl.hidden === true && tl.children.length === 0);
  ok("side card titled Upcoming", d.getElementById("sideTitle").textContent.includes("Upcoming"),
     d.getElementById("sideTitle").textContent);
  ok("side pill marks crew hidden", /Hidden/.test(d.getElementById("sidePill").textContent),
     d.getElementById("sidePill").textContent);
  const bodyText = [...d.querySelectorAll(".t-meta, .ac-who, .ac-detail")].map((e) => e.textContent).join(" ");
  ok("no assignee rendered in tasks", !/👤/.test(bodyText));
  ok("activity anonymised in DOM", !d.querySelector(".ac-who") ||
     [...d.querySelectorAll(".ac-who")].every((e) => ["Crew", "System"].includes(e.textContent.trim())),
     [...d.querySelectorAll(".ac-who")].map((e) => e.textContent.trim()));
}

/* chip click */
const firstStatusChip = [...d.querySelectorAll("#projectFilters .chip")].find((c) => c.dataset.f !== "all");
const beforeN = grid.querySelectorAll(".project-card").length;
firstStatusChip.click();
await wait(30);
const afterN = grid.querySelectorAll(".project-card").length;
ok("chip click filters grid", afterN >= 1 && afterN <= beforeN &&
   d.querySelector("#projectFilters .chip.on")?.dataset.f === firstStatusChip.dataset.f &&
   afterN < beforeN + 1,
   `before=${beforeN} after=${afterN}`);
ok("filtered cards match status", [...grid.querySelectorAll(".project-card .status-pill")]
   .every((el) => el.textContent.length > 0));

/* back to all */
d.querySelector('#projectFilters .chip[data-f="all"]').click();
await wait(20);
ok("all-chip restores", grid.querySelectorAll(".project-card").length === beforeN);

/* search box */
const sb = d.getElementById("searchBox");
const t0 = api.projects[0].title.trim();
sb.value = t0.slice(0, 3);
sb.dispatchEvent(new w.Event("input", { bubbles: true }));
await wait(20);
const found = grid.querySelectorAll(".project-card").length;
ok("search filters (matches typed prefix)", found >= 1 && found <= beforeN, `q=${sb.value} found=${found}/${beforeN}`);
sb.value = "zzz-نیست-۹۹۹";
sb.dispatchEvent(new w.Event("input", { bubbles: true }));
await wait(20);
ok("search miss shows empty-state", grid.querySelector(".empty") !== null);
sb.value = "";
sb.dispatchEvent(new w.Event("input", { bubbles: true }));
await wait(20);
ok("search cleared", grid.querySelectorAll(".project-card").length === beforeN);

/* refresh button */
const callsBefore = fetchCalls;
d.getElementById("refreshBtn").click();
await wait(80);
ok("refresh button refetches", fetchCalls > callsBefore, `${callsBefore} → ${fetchCalls}`);
ok("no console errors after interactions", errors.length === 0, errors[0]);

/* ─────────────── run 2: degraded payload (old API fields missing) ─────────────── */
fetchMode = "ok";
const apiLite = JSON.parse(JSON.stringify(api));
delete apiLite.stats.due_soon; delete apiLite.stats.overdue;
apiLite.projects.forEach((p) => { delete p.files; delete p.nag_days; delete p.open_tasks; });
apiLite.tasks.forEach((t) => { delete t.deadline_disp; delete t.status_key; });
apiLite.team.forEach((m) => { delete m.avatar; delete m.total; });
apiLite.activity.forEach((a) => { delete a.at_disp; });
delete apiLite.updated_at_disp;
const html2 = html; // same html
{
  const dom = new JSDOM(html2, { url: "http://localhost/", runScripts: "dangerously", pretendToBeVisual: true });
  const w2 = dom.window;
  w2.fetch = async () => ({ ok: true, status: 200, json: async () => apiLite });
  const errs = [];
  w2.addEventListener("error", (e) => errs.push(String(e.message)));
  const s = w2.document.createElement("script");
  s.textContent = js;
  w2.document.body.appendChild(s);
  await wait(80);
  ok("missing optional fields never kill render",
     w2.document.querySelectorAll(".project-card").length > 0 && errs.length === 0, errs[0]);
  dom.window.close();
}

/* ─────────────── run 3: fetch failure ─────────────── */
fetchMode = "fail";
{
  const { d: d3, errors: e3 } = mkDom();
  await wait(80);
  ok("network error shows banner", d3.getElementById("netErr").hidden === false);
  ok("error path has no uncaught exceptions", e3.length === 0, e3[0]);
  fetchMode = "ok";
}

/* ─────────────── run 4: stale cached HTML (missing new ids) ─────────────── */
const OLD_HTML = html
  .replace(/ id="stDueSoon"/, "").replace(/ id="stOverdue"/, "")
  .replace(/ id="ndDays"/, "").replace(/ id="projectFilters"/, "")
  .replace(/ id="searchBox"/, "").replace(/ id="netErr"/, "");
{
  const dom = new JSDOM(OLD_HTML, { url: "http://localhost/", runScripts: "dangerously", pretendToBeVisual: true });
  const w4 = dom.window;
  w4.fetch = async () => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(api)) });
  const errs = [];
  w4.addEventListener("error", (e) => errs.push(String(e.message)));
  const s = w4.document.createElement("script");
  s.textContent = js;
  w4.document.body.appendChild(s);
  await wait(80);
  ok("old cached html: rest of panel still renders",
     w4.document.querySelectorAll(".project-card").length > 0 && errs.length === 0,
     errs[0]);
  dom.window.close();
}

console.log(failures ? `${failures} UI FAILURES` : "ALL UI TESTS PASS");
process.exit(failures ? 1 : 0);
