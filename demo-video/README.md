# AquaScope demo video (Remotion)

Renders `out/AquaScope_demo.mp4` (1920x1080, ~3:04, with voiceover) from real recordings of the app plus animated scenes.

1. Start the AquaScope backend (:8077) and frontend (:3000).
2. `npm i`, then `python scripts/narration.py` (voiceover via Microsoft neural TTS with edge-tts; the app recording is paced to these clips, so run it first)
3. `node scripts/capture.mjs` records the three demos (`public/capture/*.mp4`); `node scripts/capture.mjs shots` saves the PDF screenshots.
4. `python scripts/music.py 190` generates the background music and click sound.
5. `npx remotion render AquaScope out/AquaScope_demo.mp4 --port=3123 --crf=20` (port 3000 is taken by the app).

Preview/edit: `npx remotion studio --port=3123`.
