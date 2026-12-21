# Google Quantum AI: Verifiable Quantum Circuit Compilation

Competition: https://www.kaggle.com/competitions/google-verifiable-quantum-circuit-compilation (entry deadline 2027-01-13, closes 2027-01-20)

## Task

Submit three quantum circuits in the kickmix format. Each circuit must pass the official verifier, which simulates it on many random inputs. A lower cost is better.

| Task | What the circuit does | Cost |
|---|---|---|
| `invsqrt` | Phase `exp(2πi/√x)` for every 22-bit input `x` (200 million shots) | qubits × Toffoli-equivalents |
| `dqi` | Reed–Solomon syndrome decoder over GF(2^12) for DQI (102,400 shots) | R(ε) × qubits² × Toffolis; each failed shot raises R |
| `dfthcsos` | DF-THC block encoding of FeMoCo: 15 ANGLE_k loader circuits + `submission.npz` | λ_eff × Toffolis × qubits; errors ≤ 20 mHa, E_gap > 3.9149 Ha |

Submission: `submission.zip` with `invsqrt.kmb`, `dqi.kmb`, `dfthcsos/angle_k_0..14.kmb` and `dfthcsos/submission.npz` (npz ≤ 64 MiB, regular files only).

## Metric

Score = geometric mean over the three tasks of `reference_cost / cost`. Each leaderboard split runs the verifiers with its own secret salt (≥ 32 characters). The salt and the SHA-256 of the circuit seed the random inputs, so the same bytes always see the same inputs on one split.

Local estimate: the official verifiers from the competition data, run on 8 fixed 64-character salts. Reference costs (hosts' baseline at the empty salt, from a public notebook): invsqrt 2,076,774.23; dqi 24,439,463,583,672.93; dfthcsos 3,355,599,588.32.

kickmix only runs on Linux x86-64, so all verification runs in a Kaggle CPU notebook, not on the Mac.

## Approach

### v1: public ensemble, verified with 8 salts ([notebook](v1-public-ensemble-verified.ipynb))

- Kaggle kernel: https://www.kaggle.com/code/ajuarez93/qcc-v1-public-ensemble-verified (private, run 2026-12-18, 164 minutes on CPU).
- Inputs: the outputs of four public notebooks (Apache-2.0), attached as kernel sources.
- The notebook opens every attached `submission.zip`, groups the files per task by SHA-256, and extracts each unique file once.
- Every file passes the competition metric's reader checks (allowed gates, ID limits, register count, npz header and size, no links) before a verifier sees it.
- `dfthcsos`: every candidate on 8 salts. `dqi`: screened on one salt, best 3 on all 8. `invsqrt`: screened on one salt, winner on all 8.
- Selection: the lowest mean cost over the 8 salts per task. Only candidates that passed all 8 salts can be selected.
- The notebook writes `submission.zip` (deflate, fixed timestamps, no links), unpacks it again, applies the metric's file rules, and checks that every member has the SHA-256 of the verified file.
- No circuit byte is changed. This version adds no new optimisation.

## Sources and licences

All circuit files come from public Kaggle notebook outputs released under the Apache License 2.0. The upstream lineage notice requires naming the original builder, **Syed Asad Ali** (Kaggle `syed3000`), first; the notebook writes that NOTICE to `/kaggle/working/NOTICE`, outside `submission.zip`.

| Task | Selected file (SHA-256 prefix) | Found in (Apache-2.0 notebook outputs) |
|---|---|---|
| invsqrt | `f926b359206a` (36 qubits) | all four sources; credited upstream to Atakan Aldemir's inverse V26 |
| dqi | `52c16613d889` (900 qubits) | `kozykappa/vqcc-33-6437204459-lb-third-eigenvector-swap`, `manwithacat/the-real-150k-was-the-friends-we-made`; credited upstream to Youich Wada's V6 decoder |
| dfthcsos | unit `4dad446494b4` (15 loaders + npz, 405 qubits) | the same two sources; Kydyrbek Kozykorpesh's chemistry refit on maoxin123's loaders |

Other candidates seen: dqi `3792b58e1a6c` and dfthcsos `97dfde92f587` (from `areebbb/qai-beyond-the-quantum-frontier-33-64356` and `goodpjw2008/qcc-past-the-one-norm-kink-lb-33-6436`). Both passed but cost more.

kickmix and the verifiers come from the competition data (Apache-2.0). The reader checks are copied from the public metric notebook `metric/google-quantum-ai-metric`.

## Results

| Version | Task | Qubits | Mean cost (8 salts) | Min | Max | Ratio (mean) | Ratio (worst salt) |
|---|---|---:|---:|---:|---:|---:|---:|
| v1 | invsqrt | 36 | 60,076.03 | 60,075.99 | 60,076.08 | 34.56910 | 34.56907 |
| v1 | dqi | 900 | 305,320,384,278 | 304,968,875,055 | 306,370,652,458 | 80.04531 | 79.77090 |
| v1 | dfthcsos | 405 | 244,110,067.18 | 244,110,067.18 | 244,110,067.18 | 13.74626 | 13.74626 |
| v1 | **geometric mean** | | | | | **33.63072** | 33.59223 |

- All 24 verifier runs of the selected files passed (8 salts × 3 tasks).
- DQI failed shots per salt: 0, 0, 0, 1, 1, 0, 0, 0. With 0 failed shots the geometric mean is about 33.6436; with 1 failed shot it is 33.5923.
- dfthcsos accuracy: error_1 = error_2 = 0.01999999997 Ha, E_gap = 3.914898000039 Ha (both at the gate edge, as in the source).
- Archive: `submission.zip`, 151,367,250 bytes, SHA-256 `5688b7b3146441539886a8b0694e89c384baa63c636d7233ab6f4714568fc96b`.
- Public LB: not submitted yet.

| Version | What changed | Local metric (GM, mean of 8 salts) | Public LB | Date |
|---|---|---|---|---|
| v1 | Best public Apache-2.0 files per task, verified with 8 salts | 33.63072 | not submitted | 2026-12-18 |
| v2 | Newer public invsqrt `6b4fea0dd9f2` and chemistry `3bff55d0c621`; DQI unchanged | 33.63408 (same basis as v1); 33.61724 with the 22-salt DQI mean | not submitted | 2026-12-19 |

### v2: newer public files, DQI robustness check (2026-12-19)

Source of the candidates: the manifest of `manwithacat/vqcc-apache-public-circuits` (Apache-2.0, 1,048 files). Research and the cost-model analysis are in [NOTES.md](NOTES.md); attribution in [NOTICE](NOTICE).

| Kernel (private) | What it ran | Result |
|---|---|---|
| [qcc-v2-assemble](https://www.kaggle.com/code/ajuarez93/qcc-v2-assemble) ([notebook](v2-assemble-verified.ipynb)) | chemistry `3bff55d0c621` on 8 salts, invsqrt `6b4fea0dd9f2` on 4 salts, then `submission.zip` with DQI `52c16613d889` | all PASS; chemistry 244,110,051.09 (λ_eff 46.86214, -6.6e-8); invsqrt mean 60,058.02 (min 60,058.00, max 60,058.04; -0.030%) |
| [qcc-v2-dqi-a](https://www.kaggle.com/code/ajuarez93/qcc-v2-dqi-a) ([notebook](v2-dqi-robustness.ipynb)) | DQI `52c16613d889`, 14 new salts | all PASS; 11 failed shots; mean 3.06042e11 |
| [qcc-v2-dqi-b](https://www.kaggle.com/code/ajuarez93/qcc-v2-dqi-b) | DQI `d692a63ab7bd`, same 14 salts | all PASS; 14 failed shots; mean 3.06291e11 |
| [qcc-v2-dqi-c](https://www.kaggle.com/code/ajuarez93/qcc-v2-dqi-c) | DQI `480869d9e6ed`, same 14 salts | all PASS; 15 failed shots; mean 3.06424e11 |

- v2 gain over v1: +0.010% GM (invsqrt ×1.00030, chemistry ×1.00000007, DQI same file). Far below the +0.3% target.
- DQI: `52c16613d889` stays the most robust public file. Over 22 salts (8 from v1, 14 new) it failed 13 shots (0.59 per salt), so its expected DQI ratio is about 79.93, not 80.05. Every failed shot raises the DQI cost by 0.46%.
- Archive: `/Volumes/PortableSSD/dev/kaggle-data/quantum-circuit-compilation/v2-output/assemble/submission.zip`, 151,371,837 bytes, SHA-256 `2443cf3fa73093ec62962f723e0b2d0ada6afda40b9332319c644d32d2b1be4d`. Not submitted.
- The invsqrt and DQI files are already public as a pair (helloromiro "Two Adders Earlier", badge 33.64708, per the manifest). v2 therefore lands at about the public frontier, not above it.

## Limitations

- v1 adds no new circuit. The selected set is byte-identical to the output of `kozykappa/vqcc-33-6437204459-lb-third-eigenvector-swap` (public badge 33.6437). Same bytes give the same leaderboard draw, so v1 can at best tie that notebook.
- The DQI decoder fails about 2 shots in 8 salts (1 shot each in 2 salts). Each failed shot costs about 0.05 of score. The final (private) split is a new draw.
- The reference costs come from a public notebook at the empty salt. The leaderboard uses the baseline cost under each secret salt, so the local ratio can differ slightly.
- The attached notebook outputs change when their authors rerun them. The SHA-256 of every selected file is in `receipts/summary.json`; a rerun can select different files.
- A medal needs a gain over the shared public files. The brief's best next step is a verifier-in-the-loop search on the DQI decoder (fewer qubits, fewer failed shots).

## Files

- Notebook: `v1-public-ensemble-verified.ipynb`.
- Local copy of the run output (not in git): `/Volumes/PortableSSD/dev/kaggle-data/quantum-circuit-compilation/v1-output/` (`submission.zip`, `NOTICE`, `receipts/summary.json`, `receipts/runs.json`, kernel log).
- Competition docs and verifiers (not in git): `/Volumes/PortableSSD/dev/kaggle-data/quantum-circuit-compilation/data/`.
