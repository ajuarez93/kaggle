# PawTrust draft video (v1)

`pawtrust-draft-v1.mp4` — 2:54.9 (174.9 s), 1920×1080, 30 fps, H.264 (libx264, crf 18) + AAC 160 kb/s, 48 kHz. The mp4
is not committed (it lives in `~/Downloads/pawtrust-draft-v1.mp4` and in the session work dir); this folder keeps the
burned-in captions as `pawtrust-draft-v1.srt` and one review frame per shot in `frames/`.

Shot list and voice-over: `../video-script.md` (419 words). Shot 5 was changed from "cropped 60% and re-saved" to
"mirrored and recompressed" because the browser-only mock catches a mirror + JPEG q40 copy by perceptual hash but
cannot reproduce the 60% centre-crop case (that one needs the server-side multi-crop index); the README results are
unchanged.

## Shots

| # | Source | Length | What was recorded |
|---|---|---|---|
| 1 | HTML card | 12.7 s | Generic redacted social-media appeal; identical copy slides in with a different bank line; "Malaysia, January 2024 (The Star)" |
| 2 | Mock (`localhost:5178`) | 12.0 s | Home page, PawTrust mark overlay, then "appeal · signals · ledger" |
| 3 | Mock | 20.0 s | `/new`: three unused demo photos (`fe3a83fe5-*.jpg`) ranked by the photo coach, form, two cost items with range hints, verified clinic, publish → `pt-0013`. Real time 27.8 s, played at 1.39× to fit the voice-over. Overlay badge "RMSE 18.33 vs 20.6 baseline" |
| 4 | Mock | 29.0 s | Appeal page of `pt-0013`; the six trust rows are revealed one at a time in the voice-over order (injected CSS, data untouched) |
| 5 | Mock | 9.7 s | Left: still of the real appeal `pt-0001` (720 px). Right: new draft with Bandit's cover mirrored and re-saved at JPEG q40 → "Matches a published photo", trust panel Blocked (pHash distance 2, limit 9) |
| 6 | Remote (`localhost:5179` → API `jw85zfoas3…/v1`) | 12.4 s | Four hard cuts: pick "Dental scaling" (RM 50 + RM 3 tip) and "Pay RM 53 by card"; Stripe Checkout with the Sandbox badge, currency MYR, test card 4242…; receipt panel "RM 50 earmarked to Puchong Companion Animal Clinic"; ledger filtered to the receipt hash |
| 7 | HTML card | 42.9 s | Results table (README "Results so far"); rows highlight in sync with the voice-over |
| 8 | HTML card | 11.7 s | Architecture: static site + ONNX in the browser → one function → one table; Stripe test mode; "< 2 USD per 1,000 monthly users" |
| 9 | HTML card | 12.1 s | Two columns: simulated / real |
| 10 | HTML card | 12.5 s | Limits (three lines), then the URL and the data credits |

Voice-over per shot (Samantha, rate 185): 12.2, 11.5, 16.3, 28.5, 9.2, 11.9, 42.4, 11.2, 11.6, 12.0 s = 166.6 s. Each
clip is voice-over + 0.5 s (shot 3: 20 s), 0.2 s fade out / 0.2 s fade in at every cut (0.4 s dip to black), 0.6 s
fade in at the start and 0.9 s fade out at the end. No music.

Shot 6 note: Stripe's success URL is configured on the API side and points at the deployed site, so after paying the
browser lands on `https://d2d248a194qqsw.cloudfront.net/appeal/pt-0001?session=…` (same app, remote mode), not on the
local dev server. The receipt and ledger segments therefore come from the deployed site. One test-mode donation
(RM 50 + RM 3 tip, sponsor match RM 25) was recorded on the live ledger per run.

## Tools

- macOS, ffmpeg 9.0.2 (Homebrew; built without libass and drawtext), ffprobe, `say` (voice Samantha), Python 3 + Pillow 11.3
- Node 20.19, Playwright 1.49.1 with the cached Chromium 1148 (headless), Google Fonts Fraunces / Inter Tight / JetBrains Mono
- App: Vite dev servers; mock mode on 5178 (already running, data reset through `/admin` → "Reset demo data" before each
  recording), remote mode on 5179 started with `VITE_API_BASE=… VITE_DEMO_MODE=true npm run dev -- --port 5179 --strictPort`
  and stopped afterwards. No sign-in anywhere; the rescuer flow is mock-only.

## How it was produced

Work dir (session scratchpad): `…/scratchpad/pawtrust-video/` with `lib.mjs`, `shot2.mjs`, `shot34.mjs`, `shot5.mjs`,
`shot6.mjs`, `cards.mjs` + `cards/*.html`, `captions.mjs`, `rebuild.mjs`, `assemble.mjs`, `vo/*.txt`, `audio/*.wav`,
`clips/`, `captions/`, `seg/`.

1. Voice-over: one text file per shot from the script table → `say -v Samantha -r 185 -o shotNN.aiff -f shotNN.txt` →
   48 kHz stereo wav. Durations drive every other timing.
2. Recording: Playwright Chromium, viewport 1920×1080, DPR 1, `reducedMotion: 'no-preference'`, a 22-px fake cursor
   injected with an init script, mouse moves with `steps`, typing at 14–40 ms. Playwright's `recordVideo` was tried
   first and dropped: it gives every screencast frame a fixed interval, so clips with heavy repaints came out longer
   than wall-clock time (shot 3: 61 s of video for 24 s of activity) and the action marks did not map to video time.
   The clips are captured instead with CDP `Page.startScreencast` (JPEG q90, one frame per repaint, epoch
   timestamps), then sampled at exactly 30 fps (`rebuild.mjs`) and encoded to an intermediate mp4. Marks (`*.marks.json`)
   share the frame clock.
3. Cards: `cards/shot01|07|08|09|10.html` use the app tokens from `app/DESIGN.md`; CSS animations are paused until the
   recorder adds `body.go`, which is the clip's time zero.
4. Captions: `captions.mjs` splits each voice-over into cues (≤ 11 words, proportional timing), writes `srt/shotNN.srt`
   and renders one transparent PNG band per cue (Inter Tight 42 px, bottom-centred, translucent) with Playwright,
   because this ffmpeg has neither `subtitles` nor `drawtext`; `assemble.mjs` composites them with `overlay … enable=between(t,a,b)`.
5. Assembly (`assemble.mjs`): trim each clip from its mark (shot 6: four cuts), optional `setpts` (shot 3), `hstack`
   for shot 5, captions + the shot-3 badge, fades, voice-over peak-normalised to −3 dBFS with `volumedetect` + `volume`,
   `apad` to the clip length, libx264 crf 18 + AAC; concat demuxer with `-c copy`; combined SRT with offsets; one
   JPEG per shot ≤ 200 KB in `frames/`.

## Re-render

```bash
cd <work dir>/pawtrust-video            # npm i playwright@1.49 once
node captions.mjs                       # after changing vo/*.txt or audio/durations.txt
node shot2.mjs && node shot34.mjs && node shot5.mjs      # mock, needs localhost:5178
node shot6.mjs                          # remote, needs localhost:5179 (Stripe test mode)
node cards.mjs [01|07|08|09|10]         # cards and the shot-3 badge
node assemble.mjs                       # → pawtrust-draft-v1.mp4, .srt, frames/
```
