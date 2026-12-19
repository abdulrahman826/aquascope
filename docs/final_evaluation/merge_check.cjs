const { chromium } = require("C:/Users/rehan/aquascope-3d/node_modules/playwright");
const API = "http://127.0.0.1:8077";
(async () => {
  const sc = await (await fetch(API + "/api/city/scenarios", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ event_class: "abrupt_leak", seed: 4242, severity: 0.6, location: "P037" }) })).json();
  const se = await (await fetch(API + "/api/city/live/sessions", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ scenario_id: sc.scenario_id, confirm_replace: true, start_sample: 216 }) })).json();
  const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = []; p.on("console", (m) => m.type() === "error" && errs.push(m.text())); p.on("pageerror", (e) => errs.push(String(e)));
  await p.addInitScript((sid) => sessionStorage.setItem("aquascope.city.session", sid), se.session_id);
  const out = {};
  for (const [name, path] of [["overview", "/"], ["network", "/network"], ["diagnosis", "/diagnosis"], ["telemetry", "/telemetry"], ["scenario", "/scenario"], ["benchmark", "/benchmark"], ["net1", "/net1"]]) {
    await p.goto("http://127.0.0.1:3000" + path, { waitUntil: "networkidle" }); await p.waitForTimeout(name === "network" || name === "diagnosis" ? 9000 : 2500);
    await p.screenshot({ path: `C:/Users/rehan/aquascope/docs/final_evaluation/img/merge_${name}.png` });
    out[name] = (await p.locator("body").innerText()).slice(0, 160).replace(/\s+/g, " ");
  }
  await p.goto("http://127.0.0.1:3000/net1"); await p.waitForTimeout(2500);
  out.net1_back_link = await p.locator('[data-testid="back-to-dashboard"]').count();
  console.log(JSON.stringify({ out, errs: errs.slice(0, 6) }, null, 1)); await b.close();
})();
