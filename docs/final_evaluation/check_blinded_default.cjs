// With auth OFF (all permissions): the injected-fault marker must be OFF by default and appear only after ticking the facilitator box.
const { chromium } = require("C:/Users/rehan/aquascope-3d/node_modules/playwright");
const API = "http://127.0.0.1:8077";
(async () => {
  const j = (path, body) => fetch(API + path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).then((r) => r.json());
  const sc = await j("/api/city/scenarios", { event_class: "abrupt_leak", seed: 51, severity: 0.8, location: "P037" });
  const se = await j("/api/city/live/sessions", { scenario_id: sc.scenario_id, confirm_replace: true, start_sample: 216 });
  const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  const errs = []; p.on("console", (m) => m.type() === "error" && errs.push(m.text())); p.on("pageerror", (e) => errs.push(String(e)));
  await p.addInitScript(([sid]) => { sessionStorage.setItem("aquascope.city.session", sid); sessionStorage.setItem("aquascope.city.injected", JSON.stringify({ family: "leak", location: "P037" })); }, [se.session_id]);
  await p.goto("http://127.0.0.1:3000/network", { waitUntil: "networkidle" }); await p.waitForTimeout(6000);
  const box = p.locator('input[type="checkbox"].accent-red-400');
  const out = { toggle_visible: await box.count() === 1, unticked_by_default: await box.count() ? !(await box.isChecked()) : null,
    legend_before: (await p.getByText("Injected fault (facilitator)").count()) > 0 };
  if (await box.count()) { await box.check(); await p.waitForTimeout(1500); out.legend_after_tick = (await p.getByText("Injected fault (facilitator)").count()) > 0; }
  out.console_errors = errs.length; out.errs = errs.slice(0, 2); out.body = (await p.locator("body").innerText()).slice(0, 200);
  console.log(JSON.stringify(out));
  const ok = out.toggle_visible && out.unticked_by_default && !out.legend_before && out.legend_after_tick && !errs.length;
  console.log(ok ? "PASS blinded by default" : "FAIL"); await b.close(); process.exit(ok ? 0 : 1);
})();
