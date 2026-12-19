// End-to-end demo of the operator workflow against a live Core + UI: login -> scenario -> diagnosis -> alert -> work order -> closed.
// Passwords are read from a file given as argv[2] (kept outside the repo); nothing secret is printed.
const { chromium } = require("C:/Users/rehan/aquascope-3d/node_modules/playwright");
const fs = require("fs");
const API = "http://127.0.0.1:8077", UI = "http://127.0.0.1:3000", PW = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const IMG = "C:/Users/rehan/aquascope/docs/final_evaluation/img/";
const login = async (u) => (await (await fetch(API + "/api/auth/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ username: u, password: PW[u] }) })).json());
(async () => {
  const log = []; const ok = (name, cond, extra = "") => { log.push({ name, pass: !!cond, extra }); console.log(cond ? "PASS" : "FAIL", name, extra); };
  const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } }); await ctx.addInitScript(() => localStorage.setItem("aquascope.onboarded", "1")); const p = await ctx.newPage();
  const errs = []; p.on("console", (m) => m.type() === "error" && !/401|403|Failed to load resource/.test(m.text()) && errs.push(m.text())); p.on("pageerror", (e) => errs.push(String(e)));
  p.on("dialog", async (d) => { await d.accept(d.message().includes("Repair") ? "Replaced 3 m of DN200 pipe and re-sealed the joint" : d.message().includes("verify") ? "Pressure restored at both ends; flow balance normal" : "ok"); });
  // 1. unauthenticated visit is sent to /login
  await p.goto(UI + "/network"); await p.waitForURL(/\/login/, { timeout: 10000 }); ok("unauthenticated user is redirected to /login", /\/login/.test(p.url()));
  await p.fill('input[autocomplete="username"]', "engineer1"); await p.fill('input[autocomplete="current-password"]', "wrong-password-xyz"); await p.click('button:has-text("Sign in")');
  await p.waitForSelector('form [role="alert"]'); ok("wrong password shows an error and stays on /login", /Invalid/.test(await p.locator('form [role="alert"]').innerText()) && /\/login/.test(p.url()));
  // 2. real login as engineer
  await p.fill('input[autocomplete="current-password"]', PW.engineer1); await p.click('button:has-text("Sign in")'); await p.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 15000 });
  ok("engineer signs in", true);
  const eng = await login("engineer1"); const H = { "content-type": "application/json", authorization: "Bearer " + eng.access_token };
  const sc = await (await fetch(API + "/api/city/scenarios", { method: "POST", headers: H, body: JSON.stringify({ event_class: "abrupt_leak", seed: 2101, severity: 0.8 }) })).json();
  const se = await (await fetch(API + "/api/city/live/sessions", { method: "POST", headers: H, body: JSON.stringify({ scenario_id: sc.scenario_id, confirm_replace: true, start_sample: 216 }) })).json();
  await p.evaluate((sid) => sessionStorage.setItem("aquascope.city.session", sid), se.session_id);
  // 3. diagnosis page produces the alert
  await p.goto(UI + "/diagnosis"); await p.waitForTimeout(12000); await p.screenshot({ path: IMG + "r3_diagnosis.png" });
  await p.goto(UI + "/alerts"); await p.waitForSelector("table tbody tr", { timeout: 20000 });
  const row = p.locator("table tbody tr").first(); const aid = (await row.locator("td").first().innerText()).split("\n")[0].trim();
  ok("an alert exists for the diagnosis (traceable id)", /^AL-[0-9A-F]{8}$/.test(aid), aid);
  const lat = await row.locator("td").nth(7).innerText(); ok("alert shows persistence latency", /persisted in [\d.]+ ms/.test(lat), lat.replace(/\n/g, " "));
  await p.screenshot({ path: IMG + "r3_alerts.png" });
  // 4. operator view: cannot see admin, cannot assign
  await row.locator('button:has-text("Create work order")').click(); await p.waitForTimeout(1500);
  await p.goto(UI + "/workorders"); await p.waitForSelector("table tbody tr"); const wid = (await p.locator("table tbody tr").first().locator("td").first().innerText()).trim();
  ok("work order created from alert", /^WO-[0-9A-F]{8}$/.test(wid), wid);
  await p.selectOption('select[aria-label="Assign crew"]', { index: 0 }).catch(() => {});
  await fetch(API + "/api/ops/crews", { method: "POST", headers: H, body: JSON.stringify({ name: "Crew North" }) });
  await p.reload(); await p.waitForSelector("table tbody tr");
  const opt = await p.locator('select[aria-label="Assign crew"] option').allInnerTexts(); ok("crew list available to assign", opt.some((t) => t.includes("Crew North")), opt.join("|"));
  await p.selectOption('select[aria-label="Assign crew"]', { label: "Crew North" }); await p.waitForTimeout(1200);
  await p.click('button:has-text("Start work")'); await p.waitForTimeout(1200);
  await p.click('button:has-text("Record repair complete")'); await p.waitForTimeout(1200);
  ok("status REPAIR_COMPLETED after repair", /REPAIR[ _]COMPLETED/.test(await p.locator("table tbody tr").first().innerText()));
  await p.screenshot({ path: IMG + "r3_workorders_repair_done.png" });
  // 5. the same engineer must not verify their own repair; a second engineer can
  const own = await fetch(API + `/api/ops/work-orders/${wid}/verify`, { method: "POST", headers: H, body: JSON.stringify({ passed: true, note: "self check" }) });
  ok("self-verification refused (409)", own.status === 409, String(own.status));
  const e2 = await login("engineer2"); const H2 = { "content-type": "application/json", authorization: "Bearer " + e2.access_token };
  const v = await fetch(API + `/api/ops/work-orders/${wid}/verify`, { method: "POST", headers: H2, body: JSON.stringify({ passed: true, note: "Pressure restored at both ends; flow balance normal" }) });
  ok("second engineer verifies (200)", v.status === 200);
  await p.reload(); await p.waitForSelector("table tbody tr"); await p.click('button:has-text("Close")'); await p.waitForTimeout(1500);
  ok("work order CLOSED", /CLOSED/.test(await p.locator("table tbody tr").first().innerText()));
  await p.screenshot({ path: IMG + "r3_workorders_closed.png" });
  const al = await (await fetch(API + `/api/ops/alerts/${aid}`, { headers: H })).json(); ok("alert RESOLVED by closure", al.status === "RESOLVED");
  // 6. reports and admin
  await p.goto(UI + "/reports"); await p.waitForTimeout(2500); await p.screenshot({ path: IMG + "r3_reports.png" });
  ok("monthly report shows closed work orders", /Repairs completed \/ closed\s*[1-9]\d* \/ [1-9]\d*/.test((await p.locator("body").innerText()).replace(/\n/g, " ")));
  // 7. operator: no admin link, API 403
  const op = await login("operator1"); const ho = { authorization: "Bearer " + op.access_token };
  ok("operator gets 403 on audit log", (await fetch(API + "/api/admin/audit", { headers: ho })).status === 403);
  ok("operator gets 403 creating a scenario", (await fetch(API + "/api/city/scenarios", { method: "POST", headers: { ...ho, "content-type": "application/json" }, body: JSON.stringify({ event_class: "abrupt_leak" }) })).status === 403);
  const adm = await login("admin"); const ha = { authorization: "Bearer " + adm.access_token };
  const audit = await (await fetch(API + "/api/admin/audit?limit=200", { headers: ha })).json();
  const acts = new Set(audit.events.map((e) => e.action)); ok("audit log records the workflow", ["auth.login", "workorder.create", "workorder.assign", "workorder.start", "workorder.complete", "workorder.verify", "workorder.close"].every((a) => acts.has(a)), [...acts].join(","));
  ok("audit log contains no passwords", !JSON.stringify(audit).includes(PW.engineer1) && !JSON.stringify(audit).includes("wrong-password-xyz"));
  ok("no console errors", errs.length === 0, errs.slice(0, 3).join(" | "));
  fs.writeFileSync("C:/Users/rehan/aquascope/docs/final_evaluation/e2e_workflow_result.json", JSON.stringify({ at: new Date().toISOString(), results: log }, null, 1));
  await b.close();
})();
