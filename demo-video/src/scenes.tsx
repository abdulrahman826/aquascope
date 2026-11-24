import React from "react";
import { AbsoluteFill, Easing, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";
import { Audio, Video } from "@remotion/media";
import VO from "../public/vo/durations.json";
import { Bars, C, Card, Counter, display, Kicker, Logo, Reveal, Scene, Source, Title, useIn } from "./ui";

/* ---------- 1. Hook: the global problem ---------- */
export const Hook: React.FC = () => (
  <Scene>
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", textAlign: "center", padding: 120 }}>
      <Reveal at={5}><div style={{ fontSize: 46, color: C.dim }}>Every year, water utilities lose</div></Reveal>
      <Reveal at={20}>
        <div style={{ fontFamily: display, fontSize: 210, fontWeight: 700, color: C.cyan, lineHeight: 1.1, textShadow: `0 0 60px ${C.cyan}66` }}>
          <Counter to={126} at={20} dur={75} /> billion m³
        </div>
      </Reveal>
      <Reveal at={70}><div style={{ fontSize: 46 }}>of treated water that never earns revenue: leaks, theft, metering errors</div></Reveal>
      <Reveal at={130}>
        <div style={{ marginTop: 40, display: "inline-block", padding: "16px 36px", borderRadius: 999, border: `2px solid ${C.red}`, color: C.red, fontSize: 44, fontFamily: display, fontWeight: 700 }}>
          ≈ US$ 39 billion lost every year
        </div>
      </Reveal>
    </AbsoluteFill>
    <Source at={170}>Liemberger &amp; Wyatt (2019), “Quantifying the global non-revenue water problem”, <i>Water Supply</i> 19(3), IWA Publishing</Source>
  </Scene>
);

/* ---------- 2. India ---------- */
export const India: React.FC = () => {
  const f = useCurrentFrame();
  const p = interpolate(f, [30, 110], [0, 0.39], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const R = 230, L = 2 * Math.PI * R;
  return (
    <Scene>
      <div style={{ display: "flex", alignItems: "center", gap: 110, height: "100%" }}>
        <div style={{ position: "relative", width: 560, height: 560 }}>
          <svg width={560} height={560} style={{ rotate: "-90deg" }}>
            <circle cx={280} cy={280} r={R} stroke="#13213a" strokeWidth={46} fill="none" />
            <circle cx={280} cy={280} r={R} stroke={C.red} strokeWidth={46} fill="none" strokeDasharray={`${p * L} ${L}`} strokeLinecap="round" />
            <circle cx={280} cy={280} r={R} stroke={C.green} strokeWidth={8} fill="none" strokeDasharray={`4 ${L}`} strokeDashoffset={-0.2 * L} opacity={useIn(120)} />
          </svg>
          <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", justifyContent: "center", alignItems: "center" }}>
            <div style={{ fontFamily: display, fontSize: 150, fontWeight: 700, color: C.red }}>{Math.round(p * 100)}%</div>
            <div style={{ fontSize: 32, color: C.dim }}>water not billed</div>
          </div>
        </div>
        <div style={{ flex: 1 }}>
          <Kicker>Closer to home</Kicker>
          <Title at={10}>In Indian cities, about <span style={{ color: C.red }}>4 in 10 litres</span> never earn revenue</Title>
          <Reveal at={120}><div style={{ fontSize: 40, color: C.dim, marginTop: 36 }}>
            National benchmark: <b style={{ color: C.green }}>20%</b>. Every leak found faster closes that gap.</div></Reveal>
        </div>
      </div>
      <Source at={150}>28-city NRW pilot study (2008–09): average 39%, as reported to the Lok Sabha; benchmark per MoHUA service-level benchmarks</Source>
    </Scene>
  );
};

/* ---------- 3. Why it is hard ---------- */
const QUESTIONS = [
  { q: "Is it a leak?", c: C.cyan },
  { q: "A broken sensor?", c: C.amber },
  { q: "A pump problem?", c: C.blue },
  { q: "Or just unusual demand?", c: C.green },
];
export const Hard: React.FC = () => {
  const f = useCurrentFrame();
  const pulse = 0.6 + 0.4 * Math.abs(Math.sin(f / 8));
  return (
    <Scene hue={C.red}>
      <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
        <div style={{ width: 28, height: 28, borderRadius: 14, background: C.red, opacity: pulse, boxShadow: `0 0 30px ${C.red}` }} />
        <Kicker color={C.red}>Pressure alarm at 02:14</Kicker>
      </div>
      <Title at={10}>The control room has to guess…</Title>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 28, marginTop: 50 }}>
        {QUESTIONS.map((x, i) => (
          <Reveal key={x.q} at={40 + i * 18}>
            <Card glow={x.c} style={{ fontSize: 50, fontFamily: display, fontWeight: 700, color: x.c, padding: "30px 40px" }}>{x.q}</Card>
          </Reveal>
        ))}
      </div>
      <Reveal at={130}><div style={{ fontSize: 44, marginTop: 44 }}>…and <b style={{ color: C.cyan }}>where?</b> A wrong guess sends a crew to dig up the wrong street while the real leak keeps running.</div></Reveal>
      <Source at={180}>Romero-Ben et al. (2023), “Leak detection and localization in water distribution networks: review and perspective”, <i>Annual Reviews in Control</i> 55: the sensors utilities install are not designed for leak localisation</Source>
    </Scene>
  );
};

/* ---------- 4. Solution ---------- */
const STEPS = [
  { n: "1", t: "Diagnose", d: "Physics model + machine learning weigh every explanation and say how sure they are. If unsure, it says so.", c: C.cyan },
  { n: "2", t: "Measure", d: "Picks the one junction where a portable pressure gauge best separates the top explanations.", c: C.blue },
  { n: "3", t: "Act safely", d: "Only on a confirmed fault. Every action is simulated first; anything that drops customer pressure is rejected.", c: C.green },
  { n: "4", t: "Verify", d: "The chosen action is checked against the hidden true network.", c: C.amber },
];
export const Solution: React.FC = () => (
  <Scene>
    <Reveal at={0}><Logo size={110} /></Reveal>
    <Reveal at={20}><div style={{ fontSize: 50, marginTop: 20, color: C.dim }}>Find the leak. <span style={{ color: C.text }}>Not the wrong street.</span></div></Reveal>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 30, marginTop: 70 }}>
      {STEPS.map((s, i) => (
        <Reveal key={s.n} at={70 + i * 55}>
          <Card glow={s.c} style={{ height: 500 }}>
            <div style={{ width: 76, height: 76, borderRadius: 38, background: s.c, color: C.bg, fontFamily: display, fontWeight: 700, fontSize: 44, display: "flex", alignItems: "center", justifyContent: "center" }}>{s.n}</div>
            <div style={{ fontFamily: display, fontSize: 50, fontWeight: 700, marginTop: 28, color: s.c }}>{s.t}</div>
            <div style={{ fontSize: 30, marginTop: 16, lineHeight: 1.32, color: C.text }}>{s.d}</div>
          </Card>
        </Reveal>
      ))}
    </div>
    <Source at={330}>Hydraulics: EPANET (US EPA) via EPyT-Flow (Artelt et al., <i>JOSS</i> 2024) on the standard Net1 benchmark network</Source>
  </Scene>
);

/* ---------- 5–7. Live demos (real recordings of the app, paced to the voiceover) ---------- */
type Ev = { t: number; label: string };
/** Times come from the events the capture script logged; `at` is an event label prefix ("start", "click:Test it", ...). */
const evT = (ev: Ev[], at: string) => ev.find((e) => e.label.startsWith(at))!.t;
type Cap = { at: string; vo: keyof typeof VO; text: React.ReactNode };
/** focus keyframes: [event label, offset s, zoom, origin x %, origin y %] */
type Focus = [string, number, number, number, number][];
export const trimOf = (ev: Ev[]) => evT(ev, "start");
export const demoFrames = (ev: Ev[], clipSeconds: number) => Math.floor((clipSeconds - trimOf(ev)) * 30) - 2;

/** Voice line start times: at its event (+0.3 s at "start"), but never before the previous line has finished. */
const voiceStarts = (ev: Ev[], caps: Cap[]) => {
  let prevEnd = -1;
  return caps.map((c) => {
    const s = Math.max(evT(ev, c.at) + (c.at === "start" ? 0.3 : 0), prevEnd + 0.25);
    prevEnd = s + VO[c.vo];
    return s;
  });
};

export const Demo: React.FC<{ src: string; label: string; ev: Ev[]; caps: Cap[]; focus: Focus }> = ({ src, label, ev, caps, focus }) => {
  const f = useCurrentFrame();
  const trim = trimOf(ev);
  const t = trim + f / 30;
  const starts = voiceStarts(ev, caps);
  let capIdx = -1;
  starts.forEach((s, i) => { if (t >= s) capIdx = i; });
  const cap = caps[capIdx];
  const capStart = capIdx >= 0 ? (starts[capIdx] - trim) * 30 : 0;
  const cp = interpolate(f, [capStart, capStart + 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fr = focus.map((k) => (evT(ev, k[0]) + k[1] - trim) * 30);
  const z = (i: 2 | 3 | 4) => interpolate(f, fr, focus.map((k) => k[i]), { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) });
  const clicks = ev.filter((e) => e.label.startsWith("click:")).map((e) => e.t);
  return (
    <AbsoluteFill style={{ fontFamily: "inherit", color: C.text }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse at 50% 0%, #0d2140 0%, ${C.bg} 65%)` }} />
      <div style={{ position: "absolute", top: 22, left: 260, display: "flex", alignItems: "center", gap: 18 }}>
        <div style={{ padding: "6px 18px", borderRadius: 999, background: C.red, fontFamily: display, fontWeight: 700, fontSize: 24, letterSpacing: 3 }}>● LIVE APP</div>
        <div style={{ fontFamily: display, fontSize: 34, fontWeight: 700 }}>{label}</div>
      </div>
      <div style={{ position: "absolute", top: 76, left: 260, width: 1400, borderRadius: 18, overflow: "hidden", border: `2px solid ${C.line}`, boxShadow: "0 30px 90px #000c" }}>
        <div style={{ height: 38, background: "#0f1a2e", display: "flex", alignItems: "center", gap: 10, padding: "0 16px" }}>
          {[C.red, C.amber, C.green].map((c) => <div key={c} style={{ width: 13, height: 13, borderRadius: 7, background: c }} />)}
          <div style={{ marginLeft: 20, fontSize: 18, color: C.dim, background: "#08111f", borderRadius: 8, padding: "3px 16px" }}>localhost:3000 · AquaScope</div>
        </div>
        <div style={{ overflow: "hidden" }}>
          <Video src={staticFile(src)} trimBefore={Math.round(trim * 30)} muted style={{ width: 1400, display: "block", scale: z(2), transformOrigin: `${z(3)}% ${z(4)}%` }} />
        </div>
      </div>
      {cap && (
        <div style={{ position: "absolute", left: 260, right: 260, bottom: 26, opacity: cp, translate: `0px ${(1 - cp) * 30}px` }}>
          <div style={{ display: "flex", alignItems: "center", gap: 24, background: "rgba(5,10,20,0.93)", border: `2px solid ${C.cyan}`, borderRadius: 22, padding: "16px 28px", boxShadow: `0 0 50px ${C.cyan}44` }}>
            <div style={{ minWidth: 58, height: 58, borderRadius: 29, background: C.cyan, color: C.bg, fontFamily: display, fontWeight: 700, fontSize: 32, display: "flex", alignItems: "center", justifyContent: "center" }}>{capIdx + 1}</div>
            <div style={{ fontSize: 34, lineHeight: 1.25 }}>{cap.text}</div>
          </div>
        </div>
      )}
      {clicks.map((c) => <Sequence key={c} from={Math.round((c - trim) * 30) - 3} durationInFrames={10}><Audio src={staticFile("click.wav")} volume={0.7} /></Sequence>)}
      {caps.map((c, i) => <Sequence key={c.vo} from={Math.round((starts[i] - trim) * 30)}><Audio src={staticFile(`vo/${c.vo}.mp3`)} /></Sequence>)}
    </AbsoluteFill>
  );
};

const B = (s: string) => <b style={{ color: C.cyan }}>{s}</b>;
export const BURST_CAPS: Cap[] = [
  { at: "start", vo: "b1", text: <>We simulate a {B("burst pipe")}. AquaScope is not told where it is.</> },
  { at: "shown:What AquaScope thinks", vo: "b2", text: <>Honest answer: a leak, but it can&apos;t yet tell {B("which pipe")}, and it says so.</> },
  { at: "click:Find the best place", vo: "b3", text: <>It picks {B("junction 32")}: the one spot where a pressure gauge best tells pipe 31 from pipe 121.</> },
  { at: "click:Take the reading", vo: "b4", text: <>Gauge reading: 105.9 m → the leak is on {B("pipe 121")}.</> },
  { at: "click:Get the recommended", vo: "b5", text: <>Confirmed, so now it acts: {B("close off pipe 121")}. About 864 m³ of water saved over the next day.</> },
  { at: "click:Test it", vo: "b6", text: <>Checked against the hidden truth: {B("right pipe, leak stopped")}, every customer kept pressure ✓</> },
];
export const SENSOR_CAPS: Cap[] = [
  { at: "start", vo: "s1", text: <>Now a {B("pressure sensor")} starts reading wrong.</> },
  { at: "shown:What AquaScope thinks", vo: "s2", text: <>AquaScope is 99% sure: the fault is {B("sensor 22")}, not the pipes.</> },
  { at: "click:Get the recommended", vo: "s3", text: <>So: {B("no digging, no valve changes")}. Recalibrate the sensor instead.</> },
  { at: "click:Test it", vo: "s4", text: <>Verified: it really was {B("sensor 22")} ✓</> },
];
export const NORMAL_CAPS: Cap[] = [
  { at: "start", vo: "n1", text: <>A normal day: {B("no false alarm, no action")}. A tool that cries wolf gets ignored.</> },
];
// zoom onto the left (steps) column, or the map on the right while the measuring point is shown
const L = 28, Y = 30, Z = 1.55, SH = "shown:What AquaScope thinks", DONE = "shown:What really happened";
export const BURST_FOCUS: Focus = [["start", 0, 1, 50, 50], [SH, 0.3, 1, 50, 50], [SH, 1.3, Z, L, Y], ["click:Find", 0.3, Z, L, Y], ["click:Find", 1.1, Z, 100, 14],
  ["click:Take", -0.4, Z, 100, 14], ["click:Take", 0.4, Z, L, Y], [DONE, 0.3, Z, L, Y], [DONE, 1.5, Z, L, 100], ["end", 0, Z, L, 100]];
export const SENSOR_FOCUS: Focus = [["start", 0, 1, 50, 50], [SH, 0.3, 1, 50, 50], [SH, 1.3, Z, L, Y], ["click:Get", 0.3, Z, L, Y], ["click:Get", 1.5, Z, L, 75],
  [DONE, 0.3, Z, L, 75], [DONE, 1.5, Z, L, 100], ["end", 0, Z, L, 100]];
export const NORMAL_FOCUS: Focus = [["start", 0, 1, 50, 50], [SH, 0.3, 1, 50, 50], [SH, 1.3, Z, L, Y], ["end", 0, Z, L, Y]];

/** A voiceover line for a non-demo scene, starting shortly after the scene does. */
export const Voice: React.FC<{ id: keyof typeof VO }> = ({ id }) => <Sequence from={12}><Audio src={staticFile(`vo/${id}.mp3`)} /></Sequence>;
/** Scene length: at least `min` frames, and long enough for its voice line plus a short pause. */
export const voiceFrames = (id: keyof typeof VO, min: number) => Math.max(min, Math.ceil((VO[id] + 1.3) * 30));

/* ---------- 8. Proof ---------- */
export const Proof: React.FC = () => (
  <Scene>
    <Kicker>The proof</Kicker>
    <Title at={8} size={70}>Measured on scenarios it had never seen</Title>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 34, marginTop: 50 }}>
      <Reveal at={40}><Card style={{ height: 560 }}>
        <div style={{ fontFamily: display, fontSize: 36, fontWeight: 700 }}>Diagnosis accuracy</div>
        <div style={{ fontSize: 24, color: C.dim, margin: "8px 0 34px" }}>macro-F1 · 600 unseen test scenarios · 10 fault types</div>
        <Bars at={60} max={1} unit="" decimals={2} rows={[{ label: "Physics model only", value: 0.80 }, { label: "AquaScope (ML, in use)", value: 0.92, hi: true }, { label: "Hybrid variant", value: 0.94 }]} />
      </Card></Reveal>
      <Reveal at={120}><Card style={{ height: 560 }}>
        <div style={{ fontFamily: display, fontSize: 36, fontWeight: 700 }}>One extra reading</div>
        <div style={{ fontSize: 24, color: C.dim, margin: "8px 0 34px" }}>% of cases the reading settles correctly</div>
        <Bars at={140} max={100} unit="%" rows={[{ label: "No extra reading", value: 76.9 }, { label: "Random junction", value: 81.7 }, { label: "AquaScope's pick", value: 98.5, hi: true }]} />
      </Card></Reveal>
      <Reveal at={200}><Card style={{ height: 560 }} glow={C.green}>
        <div style={{ fontFamily: display, fontSize: 36, fontWeight: 700 }}>Harmful or useless actions</div>
        <div style={{ fontSize: 24, color: C.dim, margin: "8px 0 34px" }}>240 pipe, pump &amp; valve faults · lower is better</div>
        <Bars at={220} max={100} unit="%" rows={[{ label: "Random action", value: 91.8 }, { label: "Act on top guess", value: 33.8 }, { label: "AquaScope", value: 0, hi: true }]} />
      </Card></Reveal>
    </div>
    <Reveal at={330}><div style={{ fontSize: 30, color: C.dim, marginTop: 30 }}>The model in use was chosen by a rule fixed <b style={{ color: C.text }}>before</b> testing. AquaScope acted in 0 cases that broke a pressure constraint.</div></Reveal>
  </Scene>
);

/* ---------- 9. Quick stats ---------- */
const STATS = [
  { v: 96, d: 0, u: "%", l: "of faults detected" },
  { v: 0.2, d: 1, u: "", l: "false alarms per day" },
  { v: 59, d: 0, u: " ms", l: "per full diagnosis" },
  { v: 181, d: 0, u: "", l: "automated tests passing" },
];
export const Stats: React.FC = () => (
  <Scene>
    <AbsoluteFill style={{ padding: "0 120px", justifyContent: "center" }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 30 }}>
        {STATS.map((s, i) => (
          <Reveal key={s.l} at={i * 15}>
            <Card style={{ textAlign: "center", padding: "50px 20px" }}>
              <div style={{ fontFamily: display, fontSize: 110, fontWeight: 700, color: C.cyan }}><Counter to={s.v} at={i * 15} dur={50} decimals={s.d} />{s.u}</div>
              <div style={{ fontSize: 34, color: C.dim, marginTop: 8 }}>{s.l}</div>
            </Card>
          </Reveal>
        ))}
      </div>
      <Reveal at={80}><div style={{ fontSize: 36, textAlign: "center", marginTop: 60 }}>94 full end-to-end runs across every fault type: <b style={{ color: C.green }}>0 errors</b>, <b style={{ color: C.green }}>0 actions on a wrong diagnosis</b>.</div></Reveal>
    </AbsoluteFill>
  </Scene>
);

/* ---------- 10. Research foundations ---------- */
const REFS = [
  ["Liemberger & Wyatt (2019)", "Water Supply 19(3)", "Size of the global non-revenue water problem"],
  ["Romero-Ben et al. (2023)", "Annual Reviews in Control 55", "Review of leak detection & localisation methods"],
  ["Rossman (2000)", "EPANET 2 Users Manual, US EPA", "Industry-standard hydraulic simulation engine"],
  ["Artelt et al. (2024)", "J. Open Source Software 9(103)", "EPyT-Flow toolkit & benchmark networks"],
];
export const Research: React.FC = () => (
  <Scene>
    <Kicker>Built on research</Kicker>
    <Title at={8} size={70}>Standing on peer-reviewed foundations</Title>
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 30, marginTop: 56 }}>
      {REFS.map(([a, j, d], i) => (
        <Reveal key={a} at={40 + i * 20}>
          <Card style={{ padding: "30px 36px" }}>
            <div style={{ fontFamily: display, fontSize: 40, fontWeight: 700, color: C.cyan }}>{a}</div>
            <div style={{ fontSize: 28, color: C.dim, fontStyle: "italic", marginTop: 4 }}>{j}</div>
            <div style={{ fontSize: 32, marginTop: 14 }}>{d}</div>
          </Card>
        </Reveal>
      ))}
    </div>
    <Reveal at={150}><div style={{ fontSize: 32, color: C.dim, marginTop: 40 }}>Stack: Python · FastAPI · scikit-learn · EPyT-Flow/EPANET · Next.js · TypeScript</div></Reveal>
  </Scene>
);

/* ---------- 11. Honest limits + next steps ---------- */
export const Limits: React.FC = () => (
  <Scene>
    <Kicker>Honest by design</Kicker>
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 40, marginTop: 40 }}>
      <Reveal at={15}><Card glow={C.amber} style={{ height: 600 }}>
        <div style={{ fontFamily: display, fontSize: 52, fontWeight: 700, color: C.amber }}>Today</div>
        {["Tested in simulation on the standard EPANET Net1 benchmark", "Advisory only: it never touches a real valve or pump", "Acts only on confirmed faults: safety before speed"].map((x, i) => (
          <Reveal key={x} at={40 + i * 15}><div style={{ fontSize: 38, marginTop: 34, lineHeight: 1.3 }}>• {x}</div></Reveal>))}
      </Card></Reveal>
      <Reveal at={80}><Card glow={C.green} style={{ height: 600 }}>
        <div style={{ fontFamily: display, fontSize: 52, fontWeight: 700, color: C.green }}>Next</div>
        {["Calibrate on a real city's network model and alarm history", "Read-only plug-in for existing SCADA dashboards", "Pilot with a municipal water board"].map((x, i) => (
          <Reveal key={x} at={105 + i * 15}><div style={{ fontSize: 38, marginTop: 34, lineHeight: 1.3 }}>• {x}</div></Reveal>))}
      </Card></Reveal>
    </div>
  </Scene>
);

/* ---------- 12. Outro ---------- */
export const Outro: React.FC = () => (
  <Scene>
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", textAlign: "center" }}>
      <Reveal at={0}><Logo size={150} /></Reveal>
      <Reveal at={25}><div style={{ fontSize: 58, marginTop: 30, fontFamily: display }}>Find the leak. <span style={{ color: C.cyan }}>Not the wrong street.</span></div></Reveal>
      <Reveal at={60}><div style={{ fontSize: 38, marginTop: 60, color: C.dim }}>Team <b style={{ color: C.text }}>ZeroOne</b> · HackWithAditya 2026 · Infrastructure</div></Reveal>
      <Reveal at={80}><div style={{ fontSize: 36, marginTop: 20, color: C.cyan, fontFamily: display }}>github.com/abdulrahman826/aquascope</div></Reveal>
    </AbsoluteFill>
  </Scene>
);
