"""Builds the Level-1 project document (AquaScope_ZeroOne_HackWithAditya2026.pdf).
Charts are drawn from the evaluation files in backend/data; screenshots come from
demo-video/scripts/capture.mjs (run with `shots`). Usage: python submission/make_pdf.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (Image as RLImage, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

ROOT = Path(__file__).resolve().parents[1]
SUB, IMG = ROOT / "submission", ROOT / "submission" / "img"
DATA = ROOT / "backend" / "data"
OUT = SUB / "AquaScope_ZeroOne_HackWithAditya2026.pdf"

NAVY, CYAN, INK, DIM = colors.HexColor("#0b1f3a"), colors.HexColor("#0891b2"), colors.HexColor("#1e293b"), colors.HexColor("#64748b")
GREEN, RED, AMBER, LIGHT = colors.HexColor("#059669"), colors.HexColor("#dc2626"), colors.HexColor("#d97706"), colors.HexColor("#eef6f9")
W, H = A4
CW = W - 36 * mm  # content width

# ---------------------------------------------------------------- data
ev = json.loads((DATA / "artifacts" / "evaluation.json").read_text())
rem = json.loads((DATA / "remediation" / "fresh_test_evaluation.json").read_text())["hydraulic_fault_scenarios"]["all"]
inv = ev["investigation"]
appr = ev["approaches"]
det = ev["detection"]
f1 = appr["random_forest"]["overall"]["macro_f1"]

# ---------------------------------------------------------------- charts
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#94a3b8", "axes.labelcolor": "#334155", "xtick.color": "#334155", "ytick.color": "#334155"})


def hbar(path, labels, values, hi, fmt, title, xmax, note=None):
    fig, ax = plt.subplots(figsize=(5.6, 2.6), dpi=220)
    cols = ["#0891b2" if i == hi else "#cbd5e1" for i in range(len(values))]
    ax.barh(labels, values, color=cols, height=0.55)
    for i, v in enumerate(values):
        ax.text(v + xmax * 0.015, i, fmt(v), va="center", fontsize=11, fontweight="bold" if i == hi else "normal",
                color="#0e7490" if i == hi else "#475569")
    ax.set_xlim(0, xmax * 1.18)
    ax.invert_yaxis()
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    ax.set_title(title, loc="left", fontsize=12.5, fontweight="bold", color="#0b1f3a")
    if note:
        fig.text(0.01, 0.01, note, fontsize=8.5, color="#64748b")
    fig.tight_layout(rect=(0, 0.05 if note else 0, 1, 1))
    fig.savefig(path)
    plt.close(fig)


hbar(IMG / "chart_investigation.png", ["No extra reading", "Random junction", "AquaScope's chosen junction"],
     [100 * inv["accuracy_before_measurement"], 100 * inv["accuracy_random_eligible_node"], 100 * inv["accuracy_recommended_node"]], 2,
     lambda v: f"{v:.1f}%", "Extra reading accuracy", 100,
     f"{inv['n_with_recommendation_and_truth_in_pair']} test cases where two explanations competed")
hbar(IMG / "chart_actions.png", ["Random feasible action", "Act on the top guess", "AquaScope"],
     [100 * rem["random_feasible_mean"]["ineffective_or_harmful_rate"], 100 * rem["naive_top1"]["ineffective_or_harmful_rate"],
      100 * rem["engine_pipeline"]["ineffective_or_harmful_rate"]], 2,
     lambda v: f"{v:.1f}%", "Harmful or ineffective actions", 100,
     f"Lower is better. {rem['engine_pipeline']['n']} pipe, pump and valve faults in 600 fresh scenarios")

fig, ax = plt.subplots(figsize=(8, 3.3), dpi=220)
levels = ["0.0", "0.05", "0.15"]
names = [("physics", "Physics model only", "#cbd5e1"), ("random_forest", "AquaScope (ML, in use)", "#0891b2"), ("hybrid", "Hybrid variant", "#94a3b8")]
for j, (k, lab, col) in enumerate(names):
    vals = [appr[k]["by_mismatch"][m]["macro_f1"] for m in levels]
    xs = [i + (j - 1) * 0.26 for i in range(3)]
    ax.bar(xs, vals, width=0.24, color=col, label=lab)
    if k == "random_forest":
        for x, v in zip(xs, vals):
            ax.text(x, v + 0.01, f"{v:.2f}", ha="center", fontsize=9, color="#0e7490", fontweight="bold")
ax.set_xticks(range(3), ["0% model error", "5% model error", "15% model error"], fontsize=10)
ax.set_ylim(0.5, 1.04)
ax.set_ylabel("macro-F1")
ax.legend(fontsize=9, frameon=False, loc="upper left", ncol=3, bbox_to_anchor=(0, -0.12))
ax.set_title("Diagnosis accuracy on 600 unseen test scenarios", loc="left", fontsize=12.5, fontweight="bold", color="#0b1f3a")
fig.tight_layout()
fig.savefig(IMG / "chart_diagnosis.png")
plt.close(fig)

Image.open(IMG / "home.png").crop((0, 0, 3840, 1420)).save(IMG / "home_crop.png")

# ---------------------------------------------------------------- styles
S = lambda name, **k: ParagraphStyle(name, fontName=k.pop("font", "Helvetica"), **k)
H1 = S("h1", font="Helvetica-Bold", fontSize=17, leading=21, textColor=NAVY, spaceBefore=4, spaceAfter=6)
H2 = S("h2", font="Helvetica-Bold", fontSize=12.5, leading=16, textColor=CYAN, spaceBefore=8, spaceAfter=4)
P = S("p", fontSize=10.2, leading=14.6, textColor=INK, spaceAfter=5)
SMALL = S("s", fontSize=8.6, leading=11.5, textColor=DIM)
CAP = S("cap", fontSize=8.8, leading=11.5, textColor=DIM, alignment=TA_CENTER, spaceBefore=3, spaceAfter=8)
BUL = S("b", parent=P, leftIndent=12, bulletIndent=2, spaceAfter=3)


def bullets(items):
    return [Paragraph(i, BUL, bulletText="•") for i in items]


def pic(path, width):
    w, h = Image.open(path).size
    return RLImage(str(path), width=width, height=width * h / w)


def img(path, width, caption=None):
    w, h = Image.open(path).size
    out = [RLImage(str(path), width=width, height=width * h / w)]
    if caption:
        out.append(Paragraph(caption, CAP))
    return KeepTogether(out)


def tiles(items, color=CYAN):
    """Row of big-number tiles: (number, label)."""
    cells = [[Paragraph(f'<font size="21" color="{c.hexval().replace('0x', '#')}"><b>{n}</b></font>', S("t", alignment=TA_CENTER, leading=26)),
              ] for n, _, c in items]
    labels = [Paragraph(l, S("tl", fontSize=8.8, leading=11.2, textColor=INK, alignment=TA_CENTER)) for _, l, _ in items]
    t = Table([[c[0] for c in cells], labels], colWidths=[CW / len(items)] * len(items))
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("LINEAFTER", (0, 0), (-2, -1), 2, colors.white),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, 0), 9), ("BOTTOMPADDING", (0, -1), (-1, -1), 9)]))
    return t


def boxed(flowables, border=CYAN, bg=colors.white):
    t = Table([[flowables]], colWidths=[CW])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.2, border), ("BACKGROUND", (0, 0), (-1, -1), bg),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return t


# ---------------------------------------------------------------- page decorations
def cover(c, doc):
    c.saveState()
    c.setFillColor(colors.HexColor("#050a14"))
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#22d3ee"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(18 * mm, H - 22 * mm, "HACKWITHADITYA 2026  ·  LEVEL 1 PROJECT DOCUMENT  ·  THEME: INFRASTRUCTURE")
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 44)
    c.drawString(18 * mm, H - 45 * mm, "Aqua")
    c.setFillColor(colors.HexColor("#22d3ee"))
    c.drawString(18 * mm + c.stringWidth("Aqua", "Helvetica-Bold", 44), H - 45 * mm, "Scope")
    c.setFillColor(colors.HexColor("#cbd5e1"))
    c.setFont("Helvetica", 16)
    c.drawString(18 * mm, H - 56 * mm, "Evidence-driven leak and fault diagnosis for city water networks")
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(18 * mm, H - 72 * mm, "Find the leak. Not the wrong street.")
    iw = W - 36 * mm
    ih = iw * 1420 / 3840
    c.drawImage(str(IMG / "home_crop.png"), 18 * mm, H - 84 * mm - ih, iw, ih)
    c.setStrokeColor(colors.HexColor("#1c2a45"))
    c.rect(18 * mm, H - 84 * mm - ih, iw, ih, stroke=1, fill=0)
    para = Paragraph("When a pressure alarm fires, AquaScope works out <b>what</b> is wrong (leak, broken sensor, pump, valve or unusual "
                     "demand) and <b>where</b>. If it is unsure it says so, and asks for <b>one extra pressure reading</b> at the spot that best "
                     "settles the question. Only once a fault is confirmed does it recommend an action, which it first tests in a hydraulic "
                     "simulation against customer-pressure limits.", S("cv", fontSize=12.5, leading=18, textColor=colors.HexColor("#e2e8f0")))
    _, ph = para.wrapOn(c, iw, 200)
    para.drawOn(c, 18 * mm, H - 94 * mm - ih - ph)
    stats = [(f"{f1:.2f}", "diagnosis macro-F1\n(600 unseen scenarios)"), (f"{100 * inv['accuracy_recommended_node']:.1f}%", "extra reading settles it\n(random spot: 81.7%)"),
             ("0%", "harmful actions\n(top guess: 33.8%)"), ("59 ms", "per full diagnosis")]
    bw = iw / 4
    for i, (n, l) in enumerate(stats):
        x = 18 * mm + i * bw
        c.setFillColor(colors.HexColor("#0c1526"))
        c.roundRect(x + 3, 34 * mm, bw - 6, 34 * mm, 6, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#22d3ee"))
        c.setFont("Helvetica-Bold", 24)
        c.drawCentredString(x + bw / 2, 56 * mm, n)
        c.setFillColor(colors.HexColor("#cbd5e1"))
        c.setFont("Helvetica", 9.5)
        for k, ln in enumerate(l.split("\n")):
            c.drawCentredString(x + bw / 2, 47 * mm - k * 12, ln)
    c.setFillColor(colors.HexColor("#94a3b8"))
    c.setFont("Helvetica", 10.5)
    c.drawString(18 * mm, 16 * mm, "Team ZeroOne  ·  Lead: Abdul Rahman Shaikh  ·  github.com/abdulrahman826/aquascope")
    c.setFont("Helvetica", 8.5)
    c.drawString(18 * mm, 10 * mm, "All results are from EPANET hydraulic simulations of the Net1 benchmark network; not yet validated on real utility data.")
    c.restoreState()


def later(c, doc):
    c.saveState()
    c.setFillColor(NAVY)
    c.rect(0, H - 11 * mm, W, 11 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(18 * mm, H - 7.2 * mm, "AquaScope")
    c.setFont("Helvetica", 9)
    c.drawRightString(W - 18 * mm, H - 7.2 * mm, "Team ZeroOne  ·  HackWithAditya 2026")
    c.setFillColor(DIM)
    c.setFont("Helvetica", 8.5)
    c.drawRightString(W - 18 * mm, 9 * mm, f"Page {doc.page}")
    c.drawString(18 * mm, 9 * mm, "Simulation results on EPANET Net1; advisory prototype, not validated for real-world execution.")
    c.restoreState()


# ---------------------------------------------------------------- content
s = [PageBreak()]
s += [Paragraph("1. The problem", H1),
      tiles([("126 bn m³", "treated water that earns no revenue, worldwide, every year [1]", RED),
             ("US$ 39 bn", "value of that lost water per year [1]", RED),
             ("39%", "average non-revenue water in a 28-city Indian pilot study (benchmark: 20%) [2]", AMBER)]),
      Spacer(1, 8),
      Paragraph("Much of this loss is leakage from buried pipes. Utilities watch their networks through a handful of pressure and flow "
                "sensors, so when an alarm fires the control room faces a hard question: <b>is it a real leak, a faulty sensor, a pump or "
                "valve problem, or just unusual demand, and where is it?</b>", P),
      Paragraph("Getting this wrong is expensive. A crew is sent to dig up the wrong street, a broken sensor triggers a needless call-out, "
                "or a real leak keeps running for days. Research reviews note that the sensors utilities usually install were not designed "
                "for leak localisation [3], and typical alarm systems give one answer with no sense of how sure they are and no advice "
                "on what to check next.", P),
      Paragraph("Target users", H2),
      *bullets(["<b>Control-room operators and engineers</b> at municipal water utilities and water boards who monitor pressure and flow sensors.",
                "<b>Field and maintenance crews</b> who need to know where to measure and dig.",
                "<b>Smart-city and AMRUT programme teams</b> working to bring non-revenue water down to the 20% benchmark."]),
      Paragraph("2. Our solution", H1),
      Paragraph("AquaScope is a decision-support system that behaves like a careful engineer: it weighs every explanation, admits uncertainty, "
                "gathers the single most useful piece of evidence, and only then recommends an action that it has tested first.", P)]

flow = [("1  DIAGNOSE", "A physics model (EPANET residuals) and a calibrated machine-learning model weigh 10 possible explanations and give "
         "probabilities. If the evidence is weak, it abstains.", colors.HexColor("#0891b2")),
        ("2  MEASURE", "When two explanations compete, it simulates both and picks the one junction where a portable pressure gauge best "
         "tells them apart. The reading then updates the diagnosis.", colors.HexColor("#2563eb")),
        ("3  ACT SAFELY", "Pipe and pump actions unlock only after the fault is confirmed. Every candidate action is simulated; any that "
         "would drop customer pressure below limits is rejected.", GREEN),
        ("4  VERIFY", "The chosen action is applied to the hidden 'true' simulated network to check that it really worked.", AMBER)]
cells = [[Paragraph(f'<font color="white"><b>{t}</b></font>', S("ft", fontSize=11, leading=14, alignment=TA_CENTER)) for t, _, _ in flow],
         [Paragraph(d, S("fd", fontSize=8.9, leading=12, textColor=INK)) for _, d, _ in flow]]
ft = Table(cells, colWidths=[CW / 4] * 4)
st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
      ("LINEAFTER", (0, 0), (-2, -1), 3, colors.white)]
for i, (_, _, col) in enumerate(flow):
    st += [("BACKGROUND", (i, 0), (i, 0), col), ("BACKGROUND", (i, 1), (i, 1), LIGHT)]
ft.setStyle(TableStyle(st))
s += [ft, Spacer(1, 6),
      Paragraph("What makes it different", H2),
      *bullets(["<b>Honest uncertainty.</b> Probabilities are calibrated, and the system says “not sure” instead of bluffing.",
                "<b>Active investigation.</b> It recommends <i>where</i> to take the next measurement, which a portable gauge can do in minutes.",
                "<b>Safety-gated actions.</b> It never recommends a pipe or pump action on an unconfirmed guess, and it checks every action against hard engineering limits.",
                "<b>Physics plus machine learning.</b> It is grounded in the industry-standard EPANET hydraulic model [4, 5], not a black box alone."])]

s += [PageBreak(), Paragraph("3. Working prototype: a burst pipe, step by step", H1),
      Paragraph("A full web application (FastAPI backend, Next.js dashboard) running on the EPANET Net1 benchmark network with realistic "
                "model errors. These screenshots are the real app, operated through its plain-English <b>Start here</b> walkthrough.", P),
      img(IMG / "burst_step2.png", CW * 0.88, "Step 2: the diagnosis is honest. It is sure there is a leak, but pipes 31, 121 and 122 all fit, so it says so."),
      img(IMG / "burst_map_measure.png", CW * 0.56, "The live network map: suspect pipes are highlighted and the blue ring marks junction 32, where to measure."),
      img(IMG / "burst_step3.png", CW * 0.88, "Step 3: the gauge at junction 32 separates pipe 31 from pipe 121. The simulated reading (105.9 m) points to pipe 121."),
      PageBreak(),
      img(IMG / "burst_step4.png", CW * 0.9, "Step 4: now confirmed, it recommends closing off pipe 121, saving about 864 m³ of water over the next day, with every customer keeping enough pressure."),
      img(IMG / "burst_step5.png", CW * 0.9, "Step 5: checked against the hidden truth. Right pipe, and leak flow drops to zero after the action (blue) versus doing nothing (red).")]

s += [Paragraph("Two more situations the prototype handles", H2),
      img(IMG / "sensor_step2.png", CW * 0.7, "Broken sensor: 99% sure the fault is sensor 22, not the pipes."),
      img(IMG / "sensor_step4.png", CW * 0.7, "No pipe or pump action needed. Recalibrate the sensor, so no crew digs up a street for nothing."),
      img(IMG / "normal_step2.png", CW * 0.7, "Normal day: no false alarm and no action."),
      Paragraph("The app covers 10 situations: normal operation, sudden burst, slowly growing leak, four kinds of sensor fault (bias, drift, "
                "noise, stuck), pump problem, partly closed valve and demand spike. Expert views add the network map, live telemetry charts, "
                "evidence for and against every hypothesis, the investigation analysis, all ranked remediation options, and an experiments page.", P)]

s += [PageBreak(), Paragraph("4. Results: measured, not claimed", H1),
      Paragraph("All numbers come from held-out test scenarios the models never saw during training, including leak and valve locations "
                "that were not in the training set, under 0%, 5% and 15% model error. The model in use was chosen by a rule fixed before testing.", P),
      img(IMG / "chart_diagnosis.png", CW * 0.86),
      Table([[pic(IMG / "chart_investigation.png", CW * 0.49), pic(IMG / "chart_actions.png", CW * 0.49)]], colWidths=[CW * 0.5, CW * 0.5]),
      Spacer(1, 6),
      tiles([(f"{100 * det['event_detection_rate']:.0f}%", "of faults detected", CYAN),
             (f"{det['false_alarms_per_day']:.1f}", "false alarms per day on normal days", CYAN),
             (f"{det['median_detection_delay_h']:.1f} h", "median time to detect (bursts: 1 h)", CYAN),
             ("0", "actions that broke a pressure limit", GREEN)]),
      Spacer(1, 6),
      Paragraph(f"Locating leaks among 11 candidate pipes, the true pipe is in AquaScope's top 3 in {100 * ev['localization']['by_mismatch']['all']['top3']:.0f}% of cases "
                f"(random guessing: {100 * ev['localization']['random_baseline_top3']:.0f}%). Engineering quality: 181 automated tests pass, and 94 full end-to-end runs "
                "across every fault type finished with 0 errors and 0 actions taken on a wrong diagnosis.", P),
      boxed([Paragraph("<b>The trade-off, stated plainly:</b> because AquaScope only acts on confirmed faults, it acted on 35% of pipe, pump "
                       "and valve faults end to end. When the fault is correctly confirmed, it resolves 100% of them. A human-confirmed "
                       "reading unlocks the rest. We chose safety over speed.", P)], border=AMBER, bg=colors.HexColor("#fffbeb"))]

s += [PageBreak(), Paragraph("5. Feasibility and impact", H1),
      *bullets(["<b>Uses what utilities already have:</b> existing pressure and flow sensors, plus the EPANET model most utilities already maintain.",
                "<b>Cheap to act on:</b> the extra evidence is one reading with a portable pressure gauge, not new permanent hardware.",
                "<b>Fast:</b> a full diagnosis takes about 59 ms, so it can run on every new sensor reading.",
                "<b>Safe to adopt:</b> advisory only. It never controls valves or pumps; operators stay in charge."]),
      Paragraph("Next steps", H2),
      *bullets(["Calibrate on a real city's network model and its history of alarms and repairs.",
                "Test on larger benchmark networks (EPyT-Flow ships 16 networks [5]).",
                "Read-only integration with existing SCADA dashboards.",
                "A pilot with a municipal water board."]),
      Paragraph("6. Limitations", H1),
      *bullets(["All results are simulated on one small benchmark network (Net1). They have not been validated on real utility data.",
                "Every recommendation is labelled “passed configured simulation constraints, not validated for real-world execution”.",
                "Conservative by design: it acts only on confirmed faults (see the trade-off above)."]),
      Paragraph("7. Technology", H1),
      Table([[Paragraph(f"<b>{a}</b>", S("ta", fontSize=9.5, leading=12.5, textColor=NAVY)), Paragraph(b, S("tb", fontSize=9.5, leading=12.5, textColor=INK))] for a, b in [["Backend", "Python, FastAPI, EPyT-Flow / EPANET, scikit-learn (Random Forest + calibrated hybrid), NumPy, pandas, SciPy, NetworkX"],
             ["Frontend", "Next.js 16, React, TypeScript, Tailwind CSS, Recharts"],
             ["Quality", "181 automated tests, regression snapshot check, end-to-end journey sweep script"],
             ["Hardware", "None required. No external APIs or cloud services."],
             ["Code", "github.com/abdulrahman826/aquascope (setup steps in README.md, demo script in DEMO.md)"]]],
            colWidths=[26 * mm, CW - 26 * mm],
            style=[("ROWBACKGROUNDS", (0, 0), (-1, -1), [LIGHT, colors.white]),
                   ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]),
      Paragraph("References", H1),
      *[Paragraph(r, S("ref", fontSize=9, leading=12.5, textColor=INK, leftIndent=16, firstLineIndent=-16, spaceAfter=4)) for r in [
          "[1] Liemberger, R. &amp; Wyatt, A. (2019). Quantifying the global non-revenue water problem. <i>Water Supply</i>, 19(3), IWA Publishing.",
          "[2] Government of India, reply in the Lok Sabha: pilot study of non-revenue water in 28 cities (2008–09), average 39%; Ministry of Urban Development service-level benchmark for NRW: 20%.",
          "[3] Romero-Ben, L., Alves, D., Blesa, J., Cembrano, G., Puig, V. &amp; Duviella, E. (2023). Leak detection and localization in water distribution networks: review and perspective. <i>Annual Reviews in Control</i>, 55, 392–419.",
          "[4] Rossman, L. A. (2000). <i>EPANET 2 Users Manual</i>. U.S. Environmental Protection Agency.",
          "[5] Artelt, A., Kyriakou, M. S., Vrachimis, S. G., Eliades, D. G., Hammer, B. &amp; Polycarpou, M. M. (2024). EPyT-Flow: a toolkit for generating water distribution network data. <i>Journal of Open Source Software</i>, 9(103), 7104."]]]

doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=17 * mm, bottomMargin=16 * mm,
                        title="AquaScope - Team ZeroOne - HackWithAditya 2026", author="Team ZeroOne")
doc.build(s, onFirstPage=cover, onLaterPages=later)
print("wrote", OUT)
