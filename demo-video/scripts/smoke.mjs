// Browser smoke test of the real app. Frontend :3000 and backend :8077 must be running.
// Runs the Burst preset, opens every tab, computes v1 + v2 measurement plans, and fails on any
// uncaught page error, any role=alert error box, or any 5xx from the backend.
// Usage (from demo-video/): node scripts/smoke.mjs
import puppeteer from "puppeteer-core";
import os from "node:os";
import path from "node:path";

const EDGE = path.resolve("node_modules/.remotion/chrome-headless-shell/158.0.8127.2-remotion-v3/win64/chrome-headless-shell-win64/chrome-headless-shell.exe");
const TABS = ["Overview", "Network", "Telemetry", "Diagnosis", "Investigation", "Remediation", "Evidence", "Experiments", "Sewer", "Start here"];
const problems = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({ executablePath: EDGE, headless: "shell", userDataDir: path.join(os.tmpdir(), "aquascope-smoke"),
  defaultViewport: { width: 1440, height: 900 } });
try {
  const page = await browser.newPage();
  page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
  page.on("response", (r) => { if (r.url().includes(":8077") && r.status() >= 500) problems.push(`HTTP ${r.status()} ${r.url()}`); });
  const text = (t, timeout = 120000) => page.waitForFunction((t) => document.body.innerText.toLowerCase().includes(t.toLowerCase()), { timeout }, t);
  const click = async (label, timeout = 120000) => {
    await page.waitForFunction((l) => [...document.querySelectorAll("button")].some((b) => b.innerText.trim().startsWith(l) && !b.disabled), { timeout }, label);
    await page.evaluate((l) => [...document.querySelectorAll("button")].find((b) => b.innerText.trim().startsWith(l) && !b.disabled).click(), label);
  };
  const alerts = () => page.evaluate(() => [...document.querySelectorAll("[role=alert]")].map((a) => a.innerText.trim()).filter(Boolean));

  await page.goto("http://localhost:3000", { waitUntil: "networkidle0" });
  await text("backend ok");
  await click("Burst pipe");
  await text("abrupt_leak");

  for (const tab of TABS) {
    await click(tab);
    await sleep(1500);
    if (tab === "Investigation") {
      await click("Compute measurement recommendation");
      await click("Compute v2 comparison", 180000);
      await text("v2 · experimental", 180000);
    }
    if (tab === "Experiments") await text("Pre-registered demo gate");
    if (tab === "Evidence") await text("Scenario simulated");
    if (tab === "Sewer") await page.waitForFunction(() => /manual-only|switched off/i.test(document.body.innerText), { timeout: 30000 });
    for (const a of await alerts()) problems.push(`${tab}: alert "${a}"`);
    console.log(`ok  ${tab}`);
  }
} catch (e) {
  problems.push(`step failed: ${e.message}`);
} finally {
  await browser.close();
}
if (problems.length) { console.error(problems.join("\n")); process.exit(1); }
console.log("smoke test passed");
