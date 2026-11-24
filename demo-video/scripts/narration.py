"""Generate the voiceover clips with Microsoft neural TTS (edge-tts; sends only this script text to the TTS service).
Writes public/vo/<id>.mp3 and public/vo/durations.json. Usage: python scripts/narration.py [voice]"""
import asyncio
import json
import subprocess
import sys
from pathlib import Path

import edge_tts

VOICE = sys.argv[1] if len(sys.argv) > 1 else "en-US-AndrewNeural"
OUT = Path(__file__).resolve().parents[1] / "public" / "vo"

LINES = {
    "hook": "Every year, water utilities around the world lose about a hundred and twenty-six billion cubic metres of treated water, "
            "to leaks, theft and metering errors. That's roughly thirty-nine billion dollars. Gone.",
    "india": "Closer to home, a national pilot study of twenty-eight Indian cities found that about thirty-nine percent of water "
             "never earns revenue. The target is twenty.",
    "hard": "When a pressure alarm goes off, the control room has to guess. Is it a leak? A broken sensor? A pump? Or just unusual demand? "
            "And where? A wrong guess sends a crew to dig up the wrong street, while the real leak keeps running.",
    "solution": "AquaScope fixes this in four steps. It diagnoses with physics and machine learning, and admits when it's unsure. "
                "It picks the one spot where an extra pressure reading settles the question. It acts only on a confirmed fault, "
                "after simulating every option. And then it verifies the result.",
    "b1": "Let's see it live. We simulate a burst pipe. AquaScope isn't told where it is.",
    "b2": "It's sure there's a leak, but it can't yet tell which pipe. So it says so, instead of guessing.",
    "b3": "It picks junction thirty-two: the one spot where a pressure gauge best tells pipe thirty-one from pipe one-twenty-one.",
    "b4": "The reading points clearly to pipe one-twenty-one.",
    "b5": "Now that it's confirmed, AquaScope recommends closing off pipe one-twenty-one. That saves about eight hundred and sixty "
          "cubic metres of water over the next day, and every customer keeps their pressure.",
    "b6": "Checked against the hidden truth: right pipe, and the leak has stopped.",
    "s1": "Next, a pressure sensor starts giving wrong readings.",
    "s2": "AquaScope is ninety-nine percent sure the fault is sensor twenty-two, not the pipes.",
    "s3": "So there's no digging, and no valve changes. Just recalibrate the sensor.",
    "s4": "And yes, it really was the sensor.",
    "n1": "And on a normal day? No false alarm, and no action.",
    "proof": "Does it work? On six hundred scenarios it had never seen, it diagnoses with a macro F1 score of zero point nine two. "
             "Its chosen extra reading finds the right answer ninety-eight and a half percent of the time, versus eighty-two for a random spot. "
             "And it took zero harmful actions, where simply acting on the top guess went wrong one time in three.",
    "stats": "It detects ninety-six percent of faults, with just zero point two false alarms a day, and each diagnosis takes under sixty milliseconds.",
    "research": "And it stands on peer-reviewed research, and on EPANET, the industry-standard hydraulic model.",
    "limits": "We're honest about the limits. Today it's tested in simulation, and it only advises: it never touches a real valve. "
              "Next, we want to calibrate it on a real city network, and pilot it with a water board.",
    "outro": "AquaScope. Find the leak, not the wrong street.",
}


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    durs = {}
    for k, text in LINES.items():
        p = OUT / f"{k}.mp3"
        for attempt in range(5):  # the TTS service occasionally returns nothing; retry
            try:
                await edge_tts.Communicate(text, VOICE, rate="+4%").save(str(p))
                break
            except edge_tts.exceptions.NoAudioReceived:
                await asyncio.sleep(2 + attempt * 2)
        else:
            raise SystemExit(f"TTS failed for {k}")
        d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                           capture_output=True, text=True, check=True).stdout
        durs[k] = round(float(d), 3)
        print(k, durs[k])
    (OUT / "durations.json").write_text(json.dumps(durs, indent=1))


asyncio.run(main())
