"""Generate a copyright-free ambient background track and a UI click sound (public/music.wav, public/click.wav).
Usage: python scripts/music.py [seconds]"""
import sys
import wave
import numpy as np

SR = 44100
DUR = float(sys.argv[1]) if len(sys.argv) > 1 else 180
t = np.arange(int(SR * DUR)) / SR
note = lambda n: 440 * 2 ** ((n - 69) / 12)  # MIDI -> Hz

# Am - F - C - G, 8 s per chord
chords = [[57, 60, 64, 69], [53, 57, 60, 65], [48, 55, 60, 64], [55, 59, 62, 67]]
bar = 8.0
out = np.zeros_like(t)
for i in range(int(DUR // bar) + 1):
    ch = chords[i % 4]
    s, e = int(i * bar * SR), min(len(t), int((i + 1) * bar * SR + SR * 1.5))
    if s >= len(t):
        break
    tt = t[s:e] - i * bar
    env = np.minimum(1, tt / 2.0) * np.exp(-np.maximum(0, tt - bar) * 2.5)
    pad = sum(np.sin(2 * np.pi * note(n) * tt + 0.3 * np.sin(2 * np.pi * 0.2 * tt)) +
              0.5 * np.sin(2 * np.pi * note(n) * 1.003 * tt) for n in ch)
    out[s:e] += 0.05 * env * pad
    bass = np.sin(2 * np.pi * note(ch[0] - 12) * tt) * np.minimum(1, tt / 0.5) * np.exp(-tt * 0.25)
    out[s:e] += 0.08 * bass
    # soft arpeggio plucks, 8 per bar
    for k in range(8):
        n = ch[[0, 1, 2, 3, 2, 1, 2, 3][k]] + 12
        ps = s + int(k * bar / 8 * SR)
        pe = min(len(t), ps + int(SR * 1.2))
        if ps >= len(t):
            break
        pt = np.arange(pe - ps) / SR
        out[ps:pe] += 0.035 * np.sin(2 * np.pi * note(n) * pt) * np.exp(-pt * 4) * min(1, i / 2 + 0.2)

# gentle low-pass (moving average) + fades
k = 24
out = np.convolve(out, np.ones(k) / k, mode="same")
fade = np.minimum(1, np.minimum(t / 3, (DUR - t) / 4))
out = out * fade
out = out / np.max(np.abs(out)) * 0.5


def save(path, x):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


save("public/music.wav", out)
ct = np.arange(int(SR * 0.08)) / SR
save("public/click.wav", 0.6 * np.sin(2 * np.pi * 1800 * ct) * np.exp(-ct * 90) + 0.3 * np.random.default_rng(0).normal(0, 1, len(ct)) * np.exp(-ct * 200))
print("ok", DUR)
