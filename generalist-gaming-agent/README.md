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

## Results

| Version | Kernel | Commit run | Public LB |
|---|---|---|---|
| v1 | [ajuarez93/gga-v1-actor-coach-fork](https://www.kaggle.com/code/ajuarez93/gga-v1-actor-coach-fork) v1 | COMPLETE on RTX PRO 6000 Blackwell (2026-12-18): model ready at 399 s, server at 401 s, agent loaded, placeholder parquet written, no errors | not submitted yet |

## Next steps

1. Submit v1 and compare with 0.429 (expected range 0.36-0.43; reruns vary 0.001-0.01).
2. Read the rerun logs (`[robust]` lines) to see how often each guard fires; tune `STUCK_STILL_S` and the probes.
3. Private LB has no sample games: the solvers add up to about 0.19 to the public score only. Work on the
   hidden-game path: faster actor cadence, genre macros, better use of the brief's controls.
4. Watch startup time: the cache comes from another user's kernel output. If it changes or disappears,
   startup can go over 15 min. Build our own cache kernel as a fallback.
