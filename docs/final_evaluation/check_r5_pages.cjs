// R5 on the remaining dashboard pages (Overview, Network, Telemetry, Scenario lab, Diagnosis, Benchmark) in Hindi and Telugu.
// For each language: translated text must be present and none of the known English UI phrases may remain. Needs Core (auth ON) + UI; argv[2] = passwords JSON.
const { chromium } = require("C:/Users/rehan/aquascope-3d/node_modules/playwright");
const fs = require("fs");
const API = "http://127.0.0.1:8077", UI = "http://127.0.0.1:3000", PW = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const NAV = { hi: "अलर्ट", te: "హెచ్చరిక" };
// English phrases that were hard-coded before; they must be gone from the translated pages.
const ENGLISH = {
  "/": ["Loading network", "Junctions", "Reservoirs", "Min pressure", "Latest diagnosis", "Held-out scenarios", "Fault-type accuracy", "Full benchmark", "synthetic-benchmark figures", "Live scenario"],
  "/network": ["Inspector", "Select a sensor, node or pipe", "configured sensors", "Valves", "OK sensor", "Suspect pipe", "Deviating", "Flow sensor", "Reservoir", "anomaly detected", "none active"],
  "/telemetry": ["Sensor readings", "Component", "Reading", "Updated", "Select a sensor", "Trend", "model expectation", "no data"],
  "/scenario": ["How it works", "The four fault families", "A scenario is running", "Open the network", "run a diagnosis"],
  "/diagnosis": ["The diagnosis is computed by Core", "synthetic, not field accuracy", "Suspected location"],
  "/benchmark": ["Evaluation split", "What this is", "Acceptance criteria", "Model comparison", "Scenario counts", "Runtime (CPU)", "Precision", "Recall", "Held-out test", "Mean hops"],
};
(async () => {
  const res = []; const ok = (n, c, x = "") => { res.push(c); console.log(c ? "PASS" : "FAIL", n, x); };
  const tok = (await (await fetch(API + "/api/auth/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ username: "engineer1", password: PW.engineer1 }) })).json()).access_token;
  const H = { "content-type": "application/json", authorization: "Bearer " + tok };
  const sc = await (await fetch(API + "/api/city/scenarios", { method: "POST", headers: H, body: JSON.stringify({ event_class: "abrupt_leak", seed: 4243, severity: 0.8, location: "P037" }) })).json();
  const se = await (await fetch(API + "/api/city/live/sessions", { method: "POST", headers: H, body: JSON.stringify({ scenario_id: sc.scenario_id, confirm_replace: true, start_sample: 216 }) })).json();
  const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
  for (const lang of ["hi", "te"]) {
    const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
    await ctx.addInitScript(([l]) => { localStorage.setItem("aquascope.lang", JSON.stringify(l)); localStorage.setItem("aquascope.onboarded", "true"); }, [lang]);
    const p = await ctx.newPage(); const errs = [];
    p.on("console", (m) => m.type() === "error" && !/401|403|Failed to load resource/.test(m.text()) && errs.push(m.text())); p.on("pageerror", (e) => errs.push(String(e)));
    await p.goto(UI + "/login", { waitUntil: "networkidle" });
    await p.locator('input[autocomplete="username"]').fill("engineer1"); await p.locator('input[type="password"]').fill(PW.engineer1); await p.locator('button[type="submit"], form button').last().click();
    await p.waitForURL(UI + "/", { timeout: 15000 });
    await p.evaluate(([sid]) => sessionStorage.setItem("aquascope.city.session", sid), [se.session_id]);
    for (const route of Object.keys(ENGLISH)) {
      await p.goto(UI + route, { waitUntil: "networkidle" }); await p.waitForTimeout(route === "/telemetry" || route === "/diagnosis" ? 9000 : 3000);
      const txt = await p.locator("body").innerText();
      const left = ENGLISH[route].filter((w) => txt.includes(w));
      ok(`${lang} ${route}: no leftover English UI phrases`, left.length === 0, left.join(" | "));
      const nonLatin = (txt.match(lang === "hi" ? /[\u0900-\u097F]/g : /[\u0C00-\u0C7F]/g) || []).length;
      ok(`${lang} ${route}: translated text present`, nonLatin > 40, `${nonLatin} chars`);
      if (route === "/network") await p.screenshot({ path: `C:/Users/rehan/aquascope/docs/final_evaluation/img/r5_pages_${lang}_network.png` });
    }
    ok(`${lang}: no console errors`, errs.length === 0, errs.slice(0, 2).join(" | "));
    await ctx.close();
  }
  await b.close(); process.exit(res.every(Boolean) ? 0 : 1);
})();
