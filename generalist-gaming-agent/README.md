# Generalist Gaming Agent (GARC)

Kaggle code competition [generalist-gaming-agent](https://www.kaggle.com/competitions/generalist-gaming-agent)
(medals, $50k, final submission 2027-03-01, entry deadline 2027-02-22).

## Competition

- One offline agent plays 32 browser games of 10 genres, 10 minutes each, at 20 fps. The agent decides on a
  grid point every 4 frames (200 ms). The game does not pause while the agent thinks.
- The agent sees JPEG frames and a brief (`description`, `controls`) and acts with the mouse and keyboard.
  One `Agent` instance plays all games in sequence, so memory can persist between games.
- Score per game: 0 (do nothing) to 1 (human baseline), capped. Public LB = mean of 16 games, including the
  4 published sample games. Private LB = the other 16 hidden games.
- Hardware: 1 x RTX Pro 6000 (96 GB), no internet. Public models are allowed.

## Interface (from the data kit)

- The notebook makes `/kaggle/working/agent.py` with `class Agent: def step(self, obs, tools) -> Action`.
  The last cell runs `GGAInferenceServer().run()`.
- `obs`: `image` (JPEG), `frames`, `history` (up to 8), `info` (`description`, `controls`, `remaining_s`,
  `width`, `height`, `fps`, ...; `game_id` only for the sample games), `last_action`, `elapsed_s`, `held`,
  `program`, `program_left_s`. A new game shows as `elapsed_s` starting again near 0.
- 11 tools: `click`, `move`, `drag`, `scroll`, `press_key`, `hold_keys`, `key_down`, `key_up`, `wait`,
  `sequence` (up to 200 timed steps), `skip`.
- Limits: startup (including the model server) under 15 min; each decision under 90 s or the game ends;
  an exception in `step` plays `skip`; a refused reply changes nothing.
- In a normal "Save & Run" (not a rerun) the server only writes a placeholder `submission.parquet`. Games are
  played and scored only in the rerun that Kaggle starts when a version is submitted.

## What v1 does

`v1-actor-coach-fork.ipynb` = the best public notebook, unchanged, plus a small robustness layer.

1. **Upstream agent (forked):** Qwen3.8-Flash-Next (125B MoE, 6B active, W4A16 AutoRound) served by SGLang
   (Pennyroyal v2.5.3 fork) with an MTP drafter. A fast "actor" (one image, short reply) acts every step, and
   a background "coach" (thinking, up to 2,000 tokens) writes notes, plans and optional Python controllers for
   real-time games. A start step clicks through title screens. The 4 sample games go to scripted pixel solvers.
2. **Robustness layer (ours, `src/robust_layer.py`):** wraps only the agent for non-sample games.
   - (a) Watchdog: the inner step runs on one worker thread. After 60 s with no reply, the layer answers with a
     fallback, and keeps answering fallbacks until that call returns (its late reply is dropped).
   - (b) Start screen: if the screen has not changed at all since the game started (6 s, within the first
     30 s), it sends Enter, Space, a centre click, a lower-centre click, Escape, one every 2 s.
   - (c) Stuck: if the screen has not changed for 25 s, it sends the controls named in the brief (arrow keys,
     WASD, Space, Enter, single letters, mouse), up to 6 probes, then waits another 25 s.
   - (d) Valid replies: every reply is checked with `gga.protocol.validate` (the harness's own arrival check).
     An exception, a non-`Action` or an invalid reply becomes `skip` or a probe.

   Screen change = mean absolute difference of a 32x18 grey thumbnail (threshold 0.004). Nothing in the layer
   runs at startup or touches the GPU.

## Provenance of forked parts

| Part | Source | Author | Licence |
|---|---|---|---|
| Whole notebook (all upstream cells, verbatim) | [ozertuu/gga-agent-0-429](https://www.kaggle.com/code/ozertuu/gga-agent-0-429), version pulled 2026-12-18, public LB 0.429 | Ertuğrul Özer (ozertuu) | Kaggle public notebook; the platform default for public notebooks is Apache 2.0. The notebook has no licence text of its own. |
| Backbone it builds on (turn mode, coach/actor) | kindasomethin, kozykappa, nihilisticneuralnet (QwenFN agent), lightningv08 (background coach) | as credited in the upstream cells | Kaggle public notebooks |
| Sample-game solvers | [huikang/gga-public-solver](https://www.kaggle.com/code/huikang/gga-public-solver) | Tong Hui Kang | Kaggle public notebook |
| Serving stack, quantized weights, drafter, SGLang wheelhouse | ARC-AGI-3 milestone-2 solution | dfranzen (Daniel Franzen), on Tufa Labs' Duck harness and John Pezzulli's Pennyroyal SGLang fork | Models: "Other (specified in description)"; dataset: "unknown" on Kaggle |
| Prebuilt SGLang + SM120 cache | [ozertuu/gga-0-397-sglang-cache-builder](https://www.kaggle.com/code/ozertuu/gga-0-397-sglang-cache-builder) (kernel output) | ozertuu | Kaggle public notebook |
| Robustness layer, build script, this README | this folder | ajuarez93 | ours |

`upstream/` holds the pulled notebook and its `kernel-metadata.json`, unchanged, for diffing.

## Attached sources (same as upstream)

- Competition: `generalist-gaming-agent`
- Models: `dfranzen/intel-qwen3.8-flash-next-w4a16-autoround/Transformers/default/1`,
  `dfranzen/albucino-qwen3-8-flash-next-drafter/Transformers/default/1`
- Dataset: `dfranzen/pennyroyal-v253` (offline SGLang wheelhouse, cp312)
- Kernel output: `ozertuu/gga-0-397-sglang-cache-builder` (prebuilt SGLang + SM120 cache: about 6.5 min startup
  instead of about 44 min without it)
- Accelerator: `NvidiaRtxPro6000`, internet off

## How to run

```bash
# rebuild the notebook after editing src/robust_layer.py
python3 -I generalist-gaming-agent/build_notebook.py

# push a new private version (needs Kaggle CLI >= 2.x for machine_shape; 1.7 ignores it)
kaggle kernels push -p generalist-gaming-agent
kaggle kernels status ajuarez93/gga-v1-actor-coach-fork
```

Then submit the version from the Kaggle UI (Submit to competition). The scored rerun takes about 6 h.
Local test of the layer only (no model): fake observations against `gga.protocol` from the data kit.
Full local games need Playwright + Chromium (`python -m gga.runner --game off_line --agent ...`), and are
unscored.

## Why v1 scored 0.346 (investigation, 2026-12-19)

**The scored rerun logs are not available.** `kaggle kernels output` returns only the commit run's files. In that
run the server writes a placeholder parquet and plays no games, so `serve.log` holds only the startup and 3 warmup
calls. It has 0 `[robust]` lines and is the same size (36,846 bytes) for v1 and the control. A log diff of real play
must come from our own run of the games.

**Diagnostic A/B kernel** ([ajuarez93/gga-diag-ab](https://www.kaggle.com/code/ajuarez93/gga-diag-ab) v1). It is the
commit run of the same notebook, with the model server up. It plays the 4 sample games with the local gateway from
the data kit (Chromium + Xvfb). Each game runs 5 minutes per arm, through the **model path**: `game_id` is removed
and the scripted solvers are not used, so the sample games stand in for hidden games. There are 3 arms: control
(upstream start step + Qwen, unchanged), the v1 layer, and the v2 layer (escape memory r1). Every decision is logged
in `diag/<arm>/<game>/steps.jsonl` (kernel output), and the per-episode summary is copied to
`results/diag-ab-2026-12-19-summary.json`. The kit has no score readers, so this measures behaviour, not score.

How often each v1 guard fired, out of 4,421 v1 decisions:

| v1 guard | blarglike | cavebots | off_line | asteroid_capitalist | Phase |
|---|---|---|---|---|---|
| (a) watchdog 60 s | 0 | 0 | 0 | 0 | slowest step 3.0 s (6.5 s over all arms) |
| (b) start screen | 0 | 0 | 0 | 0 | |
| (c) stuck probes | 27 | 9 | 0 | 0 | 1 in 0-30 s, 12 in 30-120 s, 23 after 120 s |
| (d) invalid reply | 0 | 0 | 0 | 0 | |

What the stuck probes did:
- **blarglike** (turn-based): 27 probes. The keys were the arrows plus `0` and `r` taken from the brief, and `r`
  restarts the run. They came in bursts of 3-6 at t = 28, 127, 189, 226 and 288 s. In those periods upstream was
  in `turn-wait`: the screen was still on purpose while the coach planned. Each arrow press costs battery and
  makes the coach's plan stale.
- **cavebots** (strategy): 9 probes, including the keys `q w e r` (build hotkeys) and a centre click.
- In the real-time games (off_line, asteroid_capitalist) the screen never stays still, so nothing fired.

Upstream already covers what (b) and (c) were for:
- The start step plays menu candidates for the first 15 s and again whenever the coach reads a menu.
- Upstream has its own unstick: `FROZEN_EPS 0.004` and `UNSTICK_AFTER 6`. It probes only on a menu, or after
  60 frozen replies.
- Its `commit` mode answers `skip` on purpose, so that running programs are not cut.

v1's (c) fired after 25 s of a still screen, whatever upstream was doing. Its probes also replaced running
programs, because `press_key` replaces a program and `skip` does not. v1 (b) also included `Escape`, which upstream
never sends.

**Conclusion.** The v1 layer hurts in turn-based and strategy games, and those make up much of the 28 hidden
games. (a), (b) and (d) never fired, so they cost nothing but add nothing either. The gap to 0.429 is also partly
noise: copies score 0.358-0.409, one team reports 0.358 for a straight copy, and the diag shows large differences
between arms on the same game when no layer fired. For example, asteroid_capitalist was played in controller mode
in one arm and in act mode in another, with 550 to 1,417 steps. The control submission measures this noise.

## v2 (changelog)

`src/robust_layer_v2.py`, built into two notebooks:

- **v2-clean-layer.ipynb** (`ESCAPE_MEMORY = False`): upstream + a thin safety layer.
  - Removed v1 (b), the start-screen probes, and v1 (c), the stuck probes.
  - Watchdog 60 s -> 75 s, and it answers only `skip`, so a running program plays on. It is a net for a hung call
    only.
  - Kept (d): invalid replies and exceptions become `skip`.
  - Logs a `[robust] game N summary` line per game.
  - In the diag, the v2 layer with escape memory off fired 0 times in 4 games, so this version should play like
    the control.
- **v2-escape-memory.ipynb** (`ESCAPE_MEMORY = True`): improvement 1, inspired by the "escape memory" of
  phucthaiv02 and AshishGautamX on GitHub. It remembers the input that took the game off a still menu or
  game-over screen, and replays it when the same still screen comes back in the same game. Limits: at most 2
  tries per still period, 3 s apart, and no replay while a program is running.
  - **r1 failed in the diag.** In blarglike it learned a centre click from upstream's unstick on the still game
    board, then replayed it 7 times while the agent waited in turn mode. It was harmless there, but the match
    was a false positive.
  - **r2, the current version:** learns only from the start step's menu inputs, never replays in the upstream
    modes `turn`, `turn-wait`, `commit` or `ctl`, and uses a match eps of 0.003 instead of 0.006. Unit-tested
    locally with fake observations (no replay in turn-wait, nothing learned from unstick). Not yet measured in a
    diag run.
- Improvement 2 was not shipped. The research found no source with scores for per-genre macros, frame-diff
  rewards or multi-frame actors. Two candidates had weak or conflicting evidence: `ACT_SECONDS = 0` was the best
  of one repo at LB 0.400 and conflicts with the 0.429 setup, and warmup of 4:3 and 1:1 frames does little,
  because the actor crops the game area to arbitrary shapes. A second change in the same submission would also
  hide the effect of the first under about ±0.03 of run noise.

Startup is unchanged: the layer only runs inside `step`.

## Own SGLang cache builder

[ajuarez93/gga-sglang-cache-builder](https://www.kaggle.com/code/ajuarez93/gga-sglang-cache-builder) v1
(`kernels/cache-builder/`, target `cache` in `build_notebook.py`):
- It is the upstream notebook with no prebuilt cache attached. Its sources are only the dfranzen models and the
  `pennyroyal-v253` dataset, so it does not use `ozertuu/gga-sglang-jit-cache`.
- It is pinned to the same Docker image as ozertuu's builder (`sha256:9a6bcf...`), which has `/usr/bin/python3.12`.
- The last cell waits for the server, then packs `/tmp/sgl-intel/{venv,cache}`. That image has no zstd, so the
  output is `.tar.gz`.
- Result (2026-12-20): cold build, model ready at 887 s, packed `sgl-intel-prebuilt.tar.gz` (6.71 GB) in 432 s.

This matters because the upstream dependency moves: ozertuu's builder output was rebuilt on 2026-12-19 17:50 UTC
from a newer notebook. Every kernel that lists it gets the newest output, so the control is not byte-identical to
the run that scored 0.429 on Dec 8. Validation kernel: [ajuarez93/gga-v2-own-cache](https://www.kaggle.com/code/ajuarez93/gga-v2-own-cache)
(v2-clean with our cache instead of ozertuu's), see Results.

## Results

| Version | Kernel | Commit run | Public LB |
|---|---|---|---|
| v1 | [ajuarez93/gga-v1-actor-coach-fork](https://www.kaggle.com/code/ajuarez93/gga-v1-actor-coach-fork) v1 | COMPLETE (2026-12-18): model ready at 399 s | **0.346** (sub 60081382) |
| control | [ajuarez93/gga-control-upstream-0-429](https://www.kaggle.com/code/ajuarez93/gga-control-upstream-0-429) v1 | COMPLETE (2026-12-19): byte-identical upstream notebook; model ready at 396 s | not submitted |
| v2 clean | [ajuarez93/gga-v2-clean-layer](https://www.kaggle.com/code/ajuarez93/gga-v2-clean-layer) v1 | COMPLETE: model ready at 406 s, agent loaded, no errors (layer r1 code, escape off: same behaviour as r2) | not submitted |
| v2 escape | [ajuarez93/gga-v2-escape-memory](https://www.kaggle.com/code/ajuarez93/gga-v2-escape-memory) v2 (r2) | QUEUED since 2026-12-20 (v1 of this kernel, layer r1: COMPLETE, ready at 397 s) | not submitted |
| v2 own cache | [ajuarez93/gga-v2-own-cache](https://www.kaggle.com/code/ajuarez93/gga-v2-own-cache) v1 | QUEUED since 2026-12-20: check "Flash-Next ready at" in its log (< 840 s needed) | not submitted |

## Next steps

1. Submit the control and v2-clean on the same day. Control vs 0.346 measures noise plus layer damage, and
   v2-clean vs control should be within noise.
2. If v2-clean holds against the control, A/B v2-escape-memory (r2) alone. Run the diag again first, with
   `kernels/diag` rebuilt (`python3 -I build_notebook.py diag`).
3. Switch to our own cache when the own-cache kernel starts within the 15-minute limit with margin.
4. Hidden-game work, one change per submission: a "score stopped rising" coach trigger, and
   frozen-screen throttling of actor calls.
