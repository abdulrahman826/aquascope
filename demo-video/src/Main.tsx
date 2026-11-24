import React from "react";
import { AbsoluteFill, interpolate, staticFile } from "remotion";
import { Audio } from "@remotion/media";
import { linearTiming, TransitionSeries } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { slide } from "@remotion/transitions/slide";
import { body } from "./ui";
import burstEv from "../public/capture/burst.json";
import sensorEv from "../public/capture/sensor.json";
import normalEv from "../public/capture/normal.json";
import clips from "../public/capture/clips.json";
import {
  BURST_CAPS, BURST_FOCUS, Demo, demoFrames, Hard, Hook, India, Limits, NORMAL_CAPS, NORMAL_FOCUS, Outro, Proof, Research,
  SENSOR_CAPS, SENSOR_FOCUS, Solution, Stats, Voice, voiceFrames,
} from "./scenes";

const T = 15; // transition length (frames)
const SCENES: { d: number; el: React.ReactNode }[] = [
  { d: voiceFrames("hook", 300), el: <><Hook /><Voice id="hook" /></> },
  { d: voiceFrames("india", 330), el: <><India /><Voice id="india" /></> },
  { d: voiceFrames("hard", 330), el: <><Hard /><Voice id="hard" /></> },
  { d: voiceFrames("solution", 480), el: <><Solution /><Voice id="solution" /></> },
  { d: demoFrames(burstEv, clips.burst), el: <Demo src="capture/burst.mp4" label="Demo 1 · A burst pipe" ev={burstEv} caps={BURST_CAPS} focus={BURST_FOCUS} /> },
  { d: demoFrames(sensorEv, clips.sensor), el: <Demo src="capture/sensor.mp4" label="Demo 2 · A broken sensor" ev={sensorEv} caps={SENSOR_CAPS} focus={SENSOR_FOCUS} /> },
  { d: demoFrames(normalEv, clips.normal), el: <Demo src="capture/normal.mp4" label="Demo 3 · A normal day" ev={normalEv} caps={NORMAL_CAPS} focus={NORMAL_FOCUS} /> },
  { d: voiceFrames("proof", 600), el: <><Proof /><Voice id="proof" /></> },
  { d: voiceFrames("stats", 240), el: <><Stats /><Voice id="stats" /></> },
  { d: voiceFrames("research", 300), el: <><Research /><Voice id="research" /></> },
  { d: voiceFrames("limits", 300), el: <><Limits /><Voice id="limits" /></> },
  { d: voiceFrames("outro", 240), el: <><Outro /><Voice id="outro" /></> },
];
export const TOTAL = SCENES.reduce((s, x) => s + x.d, 0) - T * (SCENES.length - 1);

export const Main: React.FC = () => (
  <AbsoluteFill style={{ fontFamily: body, background: "#050a14" }}>
    <TransitionSeries>
      {SCENES.flatMap((s, i) => [
        ...(i > 0 ? [<TransitionSeries.Transition key={`t${i}`} presentation={i === 4 || i === 7 ? slide({ direction: "from-right" }) : fade()} timing={linearTiming({ durationInFrames: T })} />] : []),
        <TransitionSeries.Sequence key={`s${i}`} durationInFrames={s.d}>{s.el}</TransitionSeries.Sequence>,
      ])}
    </TransitionSeries>
    {/* music sits under the voice; fades out over the last 3 s */}
    <Audio src={staticFile("music.wav")} volume={(f) => 0.22 * interpolate(f, [TOTAL - 90, TOTAL], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })} />
  </AbsoluteFill>
);
