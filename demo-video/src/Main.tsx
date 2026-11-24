import React from "react";
import { AbsoluteFill, staticFile } from "remotion";
import { Audio } from "@remotion/media";
import { linearTiming, TransitionSeries } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { slide } from "@remotion/transitions/slide";
import { body } from "./ui";
import { BURST_FOCUS, NORMAL_FOCUS, SENSOR_FOCUS, BURST_CAPS, Demo, Hard, Hook, India, Limits, NORMAL_CAPS, Outro, Proof, Research, SENSOR_CAPS, Solution, Stats } from "./scenes";

const T = 15; // transition length (frames)
// Demo durations = recording length minus the 3 s trimmed at the start (recordings: 37.1 s, 24.3 s, 9.3 s).
const SCENES: { d: number; el: React.ReactNode }[] = [
  { d: 300, el: <Hook /> },
  { d: 330, el: <India /> },
  { d: 330, el: <Hard /> },
  { d: 480, el: <Solution /> },
  { d: 1022, el: <Demo src="capture/burst.mp4" label="Demo 1 · A burst pipe" caps={BURST_CAPS} focus={BURST_FOCUS} clicks={[4.0, 11.3, 16.7, 22.1, 30.1]} /> },
  { d: 637, el: <Demo src="capture/sensor.mp4" label="Demo 2 · A broken sensor" caps={SENSOR_CAPS} focus={SENSOR_FOCUS} clicks={[3.9, 11.2, 18.9]} /> },
  { d: 186, el: <Demo src="capture/normal.mp4" label="Demo 3 · A normal day" caps={NORMAL_CAPS} focus={NORMAL_FOCUS} clicks={[3.9]} /> },
  { d: 600, el: <Proof /> },
  { d: 240, el: <Stats /> },
  { d: 300, el: <Research /> },
  { d: 300, el: <Limits /> },
  { d: 240, el: <Outro /> },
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
    <Audio src={staticFile("music.wav")} volume={0.55} />
  </AbsoluteFill>
);
