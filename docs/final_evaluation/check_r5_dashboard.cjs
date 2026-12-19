// R5 wired into the MAIN dashboard: language switch (login + shell), translated ops pages, onboarding, voice alert, 360 px bottom nav.
// Needs Core (auth ON) + UI running; passwords from argv[2] (kept outside the repo).
const { chromium } = require("C:/Users/rehan/aquascope-3d/node_modules/playwright");
const fs = require("fs");
const API = "http://127.0.0.1:8077", UI = "http://127.0.0.1:3000", PW = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const read = (f) => fs.readFileSync("C:/Users/rehan/aquascope/frontend/src/lib/i18n/" + f, "utf8");
const pick = (src, key) => (src.match(new RegExp(`"?${key}"?: "([^"]+)"`)) || [])[1];
(async () => {
  const res = []; const ok = (n, c, x = "") => { res.push(c); console.log(c ? "PASS" : "FAIL", n, x); };
  const hi = read("hi.ts"), te = read("te.ts");
  const tok = (await (await fetch(API + "/api/auth/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ username: "engineer1", password: PW.engineer1 }) })).json()).access_token;
  const H = { "content-type": "application/json", authorization: "Bearer " + tok };
  const sc = await (await fetch(API + "/api/city/scenarios", { method: "POST", headers: H, body: JSON.stringify({ event_class: "abrupt_leak", seed: 4242, severity: 0.8, location: "P037" }) })).json();
  const se = await (await fetch(API + "/api/city/live/sessions", { method: "POST", headers: H, body: JSON.stringify({ scenario_id: sc.scenario_id, confirm_replace: true, start_sample: 216 }) })).json();
  const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.addInitScript(() => { window.__spoken = []; if (window.speechSynthesis) { window.speechSynthesis.speak = (u) => window.__spoken.push({ text: u.text, lang: u.lang }); } });
  const p = await ctx.newPage(); const errs = [];
  p.on("console", (m) => m.type() === "error" && !/401|403|Failed to load resource/.test(m.text()) && errs.push(m.text())); p.on("pageerror", (e) => errs.push(String(e)));
  // 1. login page: switch to Hindi
  await p.goto(UI + "/login", { waitUntil: "networkidle" });
  await p.getByRole("button", { name: /Language/ }).click(); await p.getByText("हिंदी").first().click(); await p.waitForTimeout(500);
  ok("login page translates to Hindi", (await p.locator("form").innerText()).includes(pick(hi, "subtitle")));
  // 2. sign in (engineer1), onboarding must show on first visit
  await p.locator('input[autocomplete="username"]').fill("engineer1"); await p.locator('input[type="password"]').fill(PW.engineer1); await p.locator('button[type="submit"], form button').last().click();
  await p.waitForURL(UI + "/", { timeout: 15000 }); await p.waitForTimeout(1500);
  ok("language persists after login (shell nav in Hindi)", (await p.locator("nav").first().innerText()).includes("अलर्ट"));
  const body0 = await p.locator("body").innerText();
  ok("onboarding modal shows on first visit (Hindi)", body0.includes(pick(hi, "step1_title")));
  await p.getByText(pick(hi, "skip")).first().click(); await p.waitForTimeout(400);
  ok("onboarding can be skipped and stays dismissed", !(await p.locator("body").innerText()).includes(pick(hi, "step1_title")));
  // 3. Telugu on the ops pages
  await p.getByRole("button", { name: /भाषा|Language/ }).click(); await p.getByText("తెలుగు").first().click(); await p.waitForTimeout(500);
  await p.goto(UI + "/alerts", { waitUntil: "networkidle" }); await p.waitForTimeout(1500);
  let t0 = await p.locator("main").innerText();
  ok("Alerts page in Telugu", t0.includes(pick(te, "intro")) || t0.includes(pick(te, "empty")) || t0.includes("హెచ్చరిక"));
  await p.goto(UI + "/workorders", { waitUntil: "networkidle" }); await p.waitForTimeout(1500);
  ok("Work orders page in Telugu", (await p.locator("main").innerText()).includes("పని ఆదేశ"));
  await p.goto(UI + "/reports", { waitUntil: "networkidle" }); await p.waitForTimeout(1500);
  ok("Reports page in Telugu", (await p.locator("main").innerText()).includes(pick(te, "monthly")));
  // 4. voice alert on a diagnosis (Hindi)
  await p.getByRole("button", { name: /भाषा|భాష|Language/ }).click(); await p.getByText("हिंदी").first().click();
  await p.locator(`header button[aria-label="${pick(hi, "voiceOff")}"]`).click();
  ok("voice alerts toggle on", (await p.evaluate(() => localStorage.getItem("aquascope.voiceEnabled"))) === "true");
  await p.evaluate(([sid]) => { sessionStorage.setItem("aquascope.city.session", sid); }, [se.session_id]);
  await p.goto(UI + "/diagnosis", { waitUntil: "networkidle" }); await p.waitForTimeout(7000);
  if (!(await p.evaluate(() => window.__spoken.length))) { await p.locator("aside button", { hasText: new RegExp(pick(hi, "diagnoseNow") + "|" + pick(hi, "diagnoseAgain")) }).first().click({ timeout: 5000 }).catch(() => {}); await p.waitForTimeout(6000); }
  const spoken = await p.evaluate(() => window.__spoken);
  ok("a spoken alert was issued in Hindi", spoken.some((s) => s.lang === "hi-IN" && s.text.length > 5), JSON.stringify(spoken.slice(-2)).slice(0, 160));
  // 5. 360 px mobile layout
  await p.setViewportSize({ width: 360, height: 740 }); await p.goto(UI + "/", { waitUntil: "networkidle" }); await p.waitForTimeout(1200);
  const nav = await p.locator("nav:visible").first().boundingBox();
  ok("360 px: navigation is a fixed bottom bar", nav && nav.y + nav.height >= 735, JSON.stringify(nav));
  ok("360 px: bottom bar labels are in Hindi", (await p.locator("nav:visible").first().innerText()).includes("अलर्ट"));
  ok("360 px: no horizontal page overflow", await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1 && document.body.scrollWidth <= window.innerWidth + 1));
  await p.screenshot({ path: "C:/Users/rehan/aquascope/docs/final_evaluation/img/r5_mobile_360.png" });
  ok("no console errors", errs.length === 0, errs.slice(0, 2).join(" | "));
  await b.close(); process.exit(res.every(Boolean) ? 0 : 1);
})();
