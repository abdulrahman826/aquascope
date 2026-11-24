// Operates the real AquaScope app (frontend :3000 + backend :8077 must be running) in headless Edge,
// records each guided demo as a video, logs event times, and saves step screenshots for the PDF.
// Usage: node scripts/capture.mjs        -> demo videos (public/capture/*.mp4 + event times)
//        node scripts/capture.mjs shots  -> 2x-resolution step screenshots for the PDF (submission/img)
import { execFileSync } from "node:child_process";
const SHOTS_MODE = process.argv[2] === "shots";
import puppeteer from "puppeteer-core";
import fs from "node:fs";
import path from "node:path";

const EDGE = path.resolve("node_modules/.remotion/chrome-headless-shell/158.0.8127.2-remotion-v3/win64/chrome-headless-shell-win64/chrome-headless-shell.exe");
const OUT = path.resolve("public/capture");
const SHOTS = path.resolve("../submission/img");
fs.mkdirSync(OUT, { recursive: true });
fs.mkdirSync(SHOTS, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// voiceover clip lengths (python scripts/narration.py) -> the app waits for each spoken line
const VO = JSON.parse(fs.readFileSync("public/vo/durations.json", "utf8"));

const CURSOR = `
(() => {
  if (window.__cur) return;
  const st = document.createElement('style'); st.textContent = 'nextjs-portal{display:none!important}'; document.head.appendChild(st);
  const c = document.createElement('div');
  c.innerHTML = '<svg width="34" height="34" viewBox="0 0 24 24"><path d="M4 2l16 9.5-7 1.6L9.6 20z" fill="#fff" stroke="#0b1220" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  Object.assign(c.style, {position:'fixed', left:'960px', top:'700px', zIndex:99999, pointerEvents:'none', filter:'drop-shadow(0 3px 6px rgba(0,0,0,.6))'});
  document.body.appendChild(c);
  window.__cur = c; window.__pos = [960, 700];
  window.__move = (x, y, ms) => new Promise((res) => {
    const [x0, y0] = window.__pos, t0 = performance.now();
    const step = (t) => {
      const k = Math.min(1, (t - t0) / ms), e = k < .5 ? 4*k*k*k : 1 - Math.pow(-2*k + 2, 3) / 2;
      const nx = x0 + (x - x0) * e, ny = y0 + (y - y0) * e;
      c.style.left = nx + 'px'; c.style.top = ny + 'px'; window.__pos = [nx, ny];
      k < 1 ? requestAnimationFrame(step) : res();
    };
    requestAnimationFrame(step);
  });
  window.__ripple = (x, y) => {
    const r = document.createElement('div');
    Object.assign(r.style, {position:'fixed', left:(x-30)+'px', top:(y-30)+'px', width:'60px', height:'60px', borderRadius:'50%',
      border:'3px solid #22d3ee', zIndex:99998, pointerEvents:'none', transition:'all .6s ease-out', opacity:'1', transform:'scale(.3)'});
    document.body.appendChild(r);
    requestAnimationFrame(() => { r.style.transform = 'scale(1.4)'; r.style.opacity = '0'; });
    setTimeout(() => r.remove(), 700);
  };
})();`;

async function run(name, steps) {
  const browser = await puppeteer.launch({ executablePath: EDGE, headless: "shell", userDataDir: "C:/Users/rehan/AppData/Local/Temp/claude/70bf79a5575d038c/1ec9a255-ebe5-416c-89d9-4d11de880c97/scratchpad/edge-pptr", defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: SHOTS_MODE ? 2 : 1 },
    args: ["--window-size=1920,1080", "--hide-scrollbars"] });
  const page = await browser.newPage();
  await page.goto("http://localhost:3000", { waitUntil: "networkidle0" });
  await page.waitForFunction(() => document.body.innerText.includes("Burst pipe"));
  await page.evaluate(CURSOR);
  await sleep(500);
  const events = [];
  const t0 = Date.now();
  const now = () => (Date.now() - t0) / 1000;
  const mark = (label) => { events.push({ t: now(), label }); console.log(name, label, events.at(-1).t); return events.at(-1).t; };
  // wait until voice line `id` (started at time `from`) is done; `lead` = seconds of cursor motion before the next click lands
  const until = async (from, id, lead = 2.1) => { const ms = (from + VO[id] + 0.5 - lead - now()) * 1000; if (ms > 0) await sleep(ms); };
  const rec = SHOTS_MODE ? null : await page.screencast({ path: path.join(OUT, `${name}.webm`) });

  const find = (text) => page.evaluateHandle((text) => {
    const els = [...document.querySelectorAll("button")];
    return els.find((b) => b.innerText.includes(text) && !b.disabled);
  }, text);
  const scrollTo = async (text, block = "center") => {
    await page.evaluate((text, block) => {
      const el = [...document.querySelectorAll("button, h2, h3, p, div")].reverse().find((e) => e.innerText?.startsWith(text));
      el?.scrollIntoView({ behavior: "smooth", block });
    }, text, block);
    await sleep(1100);
  };
  const click = async (text) => {
    await page.waitForFunction((text) => [...document.querySelectorAll("button")].some((b) => b.innerText.includes(text) && !b.disabled), { timeout: 120000 }, text);
    await scrollTo(text);
    const b = await find(text);
    const box = await b.boundingBox();
    const x = box.x + Math.min(box.width / 2, 120), y = box.y + box.height / 2;
    await page.evaluate((x, y) => window.__move(x, y, 900), x, y);
    await sleep(250);
    await page.evaluate((x, y) => window.__ripple(x, y), x, y);
    const t = mark(`click:${text}`);
    await b.click();
    return t;
  };
  const waitText = async (text) => {
    await page.waitForFunction((t) => document.body.innerText.includes(t), { timeout: 180000 }, text);
    return mark(`shown:${text}`);
  };
  const shotStep = async (title, file) => {
    const h = await page.evaluateHandle((title) => {
      const t = [...document.querySelectorAll("*")].find((e) => e.childElementCount === 0 && e.textContent.startsWith(title));
      let el = t; while (el && !(el.className?.includes?.("rounded-lg"))) el = el.parentElement;
      return el;
    }, title);
    if (!SHOTS_MODE) return;
    await page.evaluate(() => { window.__cur.style.opacity = "0"; });
    await h.asElement()?.screenshot({ path: path.join(SHOTS, file) });
    await page.evaluate(() => { window.__cur.style.opacity = "1"; });
  };
  const shotMap = async (file) => {
    const h = await page.evaluateHandle(() => {
      const t = [...document.querySelectorAll("*")].find((e) => e.childElementCount === 0 && /the water network/i.test(e.textContent));
      let el = t; while (el && !(el.className?.includes?.("rounded-lg"))) el = el.parentElement;
      return el;
    });
    if (!SHOTS_MODE) return;
    await page.evaluate(() => { window.__cur.style.opacity = "0"; });
    await h.asElement()?.screenshot({ path: path.join(SHOTS, file) });
    await page.evaluate(() => { window.__cur.style.opacity = "1"; });
  };

  const start = mark("start");
  await sleep(1500);
  await steps({ click, waitText, sleep, scrollTo, shotStep, shotMap, page, mark, until, start: start + 0.3 });
  mark("end");
  await browser.close();
  if (SHOTS_MODE) return;
  await rec.stop();
  fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify(events, null, 1));
  // screencast WebM has no duration metadata -> constant-30fps MP4 for Remotion
  execFileSync("ffmpeg", ["-v", "error", "-y", "-i", path.join(OUT, `${name}.webm`), "-vf", "fps=30", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-an", path.join(OUT, `${name}.mp4`)]);
  fs.rmSync(path.join(OUT, `${name}.webm`));
  const clipsFile = path.join(OUT, "clips.json"); // clip lengths for the Remotion timeline
  const clips = fs.existsSync(clipsFile) ? JSON.parse(fs.readFileSync(clipsFile, "utf8")) : {};
  clips[name] = Number(execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path.join(OUT, `${name}.mp4`)]).toString());
  fs.writeFileSync(clipsFile, JSON.stringify(clips, null, 1));
}

// Voice line ids match scripts/narration.py and src/scenes.tsx; each starts at the event noted beside it.
await run("burst", async ({ click, waitText, sleep, scrollTo, shotStep, shotMap, page, until, start }) => {
  if (SHOTS_MODE) { await page.evaluate(() => { window.__cur.style.opacity = "0"; }); await page.screenshot({ path: path.join(SHOTS, "home.png") }); await page.evaluate(() => { window.__cur.style.opacity = "1"; }); }
  await until(start, "b1", 3.6); // b1 @ start
  await click("Burst pipe");
  const t2 = await waitText("What AquaScope thinks is happening"); // b2
  await sleep(600); await scrollTo("What AquaScope thinks", "start"); await sleep(1500);
  await until(t2, "b2");
  await shotStep("What AquaScope thinks", "burst_step2.png");
  const t3 = await click("Find the best place to measure"); // b3
  await waitText("Take the reading");
  await sleep(1500);
  await until(t3, "b3");
  await shotMap("burst_map_measure.png");
  const t4 = await click("Take the reading"); // b4
  await waitText("Reading:");
  await sleep(1500);
  await until(t4, "b4");
  await shotStep("Double-check with one extra reading", "burst_step3.png");
  const t5 = await click("Get the recommended action"); // b5
  await waitText("Simulation result only");
  await sleep(600); await scrollTo("What should be done", "start"); await sleep(1500);
  await until(t5, "b5");
  await shotStep("What should be done", "burst_step4.png");
  const t6 = await click("Test it"); // b6
  await waitText("What really happened");
  await sleep(600); await scrollTo("Did it work", "start"); await sleep(1500);
  await until(t6, "b6", -2.5);
  await shotStep("Did it work", "burst_step5.png");
  await shotMap("burst_map_final.png");
});

await run("sensor", async ({ click, waitText, sleep, scrollTo, shotStep, until, start }) => {
  await until(start, "s1", 3.6); // s1 @ start
  await click("Broken sensor");
  const t2 = await waitText("What AquaScope thinks is happening"); // s2
  await sleep(600); await scrollTo("What AquaScope thinks", "start"); await sleep(1500);
  await until(t2, "s2");
  await shotStep("What AquaScope thinks", "sensor_step2.png");
  const t3 = await click("Get the recommended action"); // s3
  await waitText("Simulation result only");
  await sleep(600); await scrollTo("What should be done", "start"); await sleep(1500);
  await until(t3, "s3");
  await shotStep("What should be done", "sensor_step4.png");
  const t4 = await click("Test it"); // s4
  await waitText("What really happened");
  await sleep(600); await scrollTo("Did it work", "start"); await sleep(1500);
  await until(t4, "s4", -2.5);
  await shotStep("Did it work", "sensor_step5.png");
});

await run("normal", async ({ click, waitText, sleep, scrollTo, shotStep, until, start }) => {
  await click("Normal day"); // n1 @ start
  await waitText("What AquaScope thinks is happening");
  await sleep(600); await scrollTo("What AquaScope thinks", "start"); await sleep(1500);
  await until(start, "n1", -2);
  await shotStep("What AquaScope thinks", "normal_step2.png");
});
