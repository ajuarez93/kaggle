# Research notes: where a gain could come from (2026-12-19)

Goal of this pass: a verified gain of at least +0.3% on the geometric mean (GM) over v1 (local GM 33.63072, public files only), in about 3 hours. This file lists the published methods for each task, what one unit of each lever is worth, and what fits a short search.

## What one unit is worth

A relative change x of one task cost moves the GM by a factor (1 + x)^(-1/3). For +0.3% GM, one task cost must fall by about 0.9%.

| Task | Cost now (v1) | One unit | Task cost | GM |
|---|---|---|---:|---:|
| invsqrt | Q 36 × 1,668.78 Toffoli-eq | 1 qubit fewer | -2.78% | +0.94% |
| invsqrt | | 1 Toffoli-eq fewer | -0.06% | +0.02% |
| dqi | R × 900² × 316,057 | 1 qubit fewer | -0.22% | +0.07% |
| dqi | | 1 failed shot fewer per salt (from 1 to 0) | -0.46% | +0.15% |
| dfthcsos | 46.862 × 12,862 × 405 | 1 table copy fewer (C 45 to 44, 80 Toffolis) | -0.62% | +0.21% |
| dfthcsos | | 1 Toffoli fewer per loader pass | -0.016% | +0.005% |

The DQI repetition factor R comes from a Clopper-Pearson bound at confidence 1 - 2^-128 on 102,400 shots. Even with 0 failed shots R = 1.19126. Each failed shot raises the cost by: 1 shot +0.459%, 2 shots +0.850%, 3 shots +1.202% (computed with the verifier's own functions). The expected cost over unseen salts, for a decoder that fails f shots per salt on average (Poisson):

| f (failed shots per salt) | Expected DQI cost | Expected GM factor |
|---:|---:|---:|
| 0.10 | ×1.00046 | ×0.99985 |
| 0.25 (v1 file, 2 in 8 salts) | ×1.00113 | ×0.99962 |
| 0.55 | ×1.00243 | ×0.99919 |
| 0.83 | ×1.00360 | ×0.99880 |

So a perfect DQI decoder (f = 0) is worth at most about +0.04% GM over the v1 file. Choosing the most robust public DQI file cannot reach +0.3%.

## dfthcsos: the cost model leaves no free parameter

Breakdown of the best public file (computed from `scoreinfra/costs_prepare.py` with R, B, C = 9, 127, 45, brot 7, J 5):

- T = 6,440 (15 loaders, both passes, simulated) + 335 (outer prep) + 4,137 (inner prep) + 1,950 (Givens rotations) = 12,862.
- Q = 83 persistent prep qubits + 35 word qubits (J × brot) + 287 shared temporary qubits = 405. The 287 are the inner-prep QROAM workspace; the loaders need at most 82.
- The QROAM block size k is chosen by the cost model, not by the submission: the largest k whose workspace stays below brot × (N - 1) = 525 qubits. Here k = 4 (282 + 5 qubits). The submission controls only R, B, C and brot (from the circuit register widths).

Parameters that do not change the loaders:

- **C (table copies).** Each copy costs about 80 Toffolis (0.62% of cost). C = 44 would be worth +0.21% GM, C = 42 about +0.6%. Public audits found it impossible at the current words: minimising error_2 alone over the weights, from an eigen-truncated start, reaches 20.55 mHa with 44 copies against 19.58 mHa with 45, and the gate is 20 mHa (goodpjw2008, "QCC past the one-norm kink", Apache-2.0; jinusun, "Slack Step + Kink Audit"). Removing a copy therefore needs new words, which means new loaders.
- **Weights W, H2_I (refit at fixed words).** Five public refits moved the board by less than one chemistry Toffoli (goodpjw2008). The best public table (3bff55d0c621) is 6.6e-8 below v1 in relative cost.
- **brot, B, R.** Each changes the words or the row count (76 + R × B = 1,219 addresses), so each needs a new factorization fit and 15 new loaders. Lower brot also tightens the error gates, which are already at the edge (error_1 = error_2 = 0.019999999997 Ha, E_gap at its floor).

Conclusion: within the gates and the fixed loaders there is no parameter sweep left. The only dfthcsos levers are shorter loaders (about 58 Toffolis per pass for +0.3% GM) or a new (R, B, C, brot) shape with new words and new loaders. Both are multi-day projects.

## Published methods per task

### DQI: Reed-Solomon decoding over GF(2^12)

- Competition paper (arXiv 2610.23832, section III): extended Euclid with 222 steps, 63-Toffoli Karatsuba multiplier, Itoh-Tsujii inversion; 1,893 qubits, 5.73M Toffolis. Products are erased by X-basis measurement plus classically controlled CZ.
- Khattar et al., arXiv 2510.10967: 51-Toffoli GF(2^12) multiplier, about 5.2M Toffolis, measurement-based uncomputation with error-register reuse.
- Best published multiplier: 42 Toffolis (t^12 + t^3 + 1), by flip-graph search on the bilinear tensor (arXiv 2602.15285; method of Kauers and Moosbauer, arXiv 2502.06264). Toffoli count = bilinear rank; plain Karatsuba gives 54. Code: nasir26/vqcc-kaggle `tasks/dqi/scheme42.py` (Apache-2.0).
- Gu, Kemeny, Yelin, Lukin, arXiv 2610.22367 (paper CC BY-NC-SA, no code): Berlekamp-Massey instead of extended Euclid (about 140k instead of 1.9M Toffolis for the key equation); a 1-entry history stack (19 qubits instead of 665) at a failure rate of about 1e-4.
- Public 900-qubit line (Syed Asad Ali generator, then many authors): register freezing, flag removal, measure-and-recompute of rare flags, flip-graph multipliers. The best files differ by less than 0.003% in zero-failure cost. The 52c16613d889 file has one known latent value error, "about +0.17% expected on unseen draws" (manifest of manwithacat/vqcc-apache-public-circuits).
- Realistic in 3 h: no. One qubit is +0.07% GM; the decoder is a 600 MB circuit from a generator we do not have. Removing 4 qubits or fixing the latent error needs the generator and days of verifier-in-the-loop work.

### dfthcsos: QROM, select-swap and DF-THC

- Unary-iteration QROM: L - 1 Toffolis, about log L ancilla (Babbush et al., arXiv 1805.03662).
- Select-swap (QROAM): ceil(L / λ) + b(λ - 1) Toffolis and about bλ + log L qubits, best at λ ≈ sqrt(L / b) (Low, Kliuchnikov, Schaeffer, arXiv 1812.00954; Berry et al., arXiv 1902.02134). The scored cost model already applies this to the state preparations (the `QR`/`QI` functions); the submission cannot choose λ.
- Measurement-based uncomputation of a lookup: about ceil(L / λ) + λ Toffolis, independent of the output width (Berry et al. 2019, appendix C).
- THC block encoding (Lee et al., arXiv 2011.03494) and spectrum amplification with a sum-of-squares shift, which gives λ_eff = sqrt(E_gap (2Λ - E_gap)) (arXiv 2502.15882).
- Public loader work: GF(2) polynomial form of each output bit over the 11 address bits, one Toffoli for two mixed terms, linear relations between rows (wahyurahmaniar repo: 4,748 to 4,503 Toffolis per pass; maoxin123 line to about 3,220 per pass in the current files). The current loaders are the product of many rounds of this search.
- Realistic in 3 h: no (see the cost-model section).

### invsqrt: phase by 1/sqrt(x)

- Competition reference (paper section III.A): normalise, QROM-seeded polynomial, one Newton-Raphson step, phase kickback; 260 qubits, 7,735 Toffolis.
- Piecewise polynomial evaluation with register reuse (Häner, Roetteler, Svore, arXiv 1805.12445). Windowed lookups (Gidney, arXiv 1905.07682). Gu et al. use many linear intervals with a measurement-erased lookup (142 qubits, 1,140 Toffolis on a different spec).
- Public 36-qubit line: the newest file 6b4fea0dd9f2 (Roman M, "Two Adders Earlier", 2026-12-19) is 0.03% cheaper than v1's f926b359206a. Other teams report that cutting any register breaks the 2^-24 tolerance.
- Realistic in 3 h: no. One qubit (35) would be +0.94% GM, but it needs a new architecture.

## Verdict

No published method gives +0.3% GM in a 3-hour search. Every public lever is either exhausted (weight refits, DQI file choice) or needs a new generator (loaders, DQI qubits, invsqrt below 36 qubits). The public frontier moves in steps of 1e-5 to 1e-4 GM per day.

## Sources

- Competition paper: https://arxiv.org/abs/2610.23832
- Google blog: https://opensource.googleblog.com/2026/10/announcing-verifiable-quantum-circuit-compilation-competition-on-kaggle.html
- Jordan et al., DQI: https://arxiv.org/abs/2408.08292
- Khattar et al., DQI circuits: https://arxiv.org/abs/2510.10967
- Gu, Kemeny, Yelin, Lukin: https://arxiv.org/abs/2610.22367
- 42-Toffoli GF(2^12) multiplier: https://arxiv.org/abs/2602.15285
- Flip graphs for polynomial multiplication: https://arxiv.org/abs/2502.06264
- Babbush et al. 2018: https://arxiv.org/abs/1805.03662
- Low, Kliuchnikov, Schaeffer: https://arxiv.org/abs/1812.00954
- Berry et al. 2019: https://arxiv.org/abs/1902.02134
- Lee et al., THC: https://arxiv.org/abs/2011.03494
- Spectrum amplification: https://arxiv.org/abs/2502.15882
- Häner, Roetteler, Svore: https://arxiv.org/abs/1805.12445
- Gidney, windowed arithmetic: https://arxiv.org/abs/1905.07682
- goodpjw2008, "QCC past the one-norm kink" (Apache-2.0): https://www.kaggle.com/code/goodpjw2008/qcc-past-the-one-norm-kink-lb-33-6436
- manwithacat, VQCC public circuits dataset and manifest (Apache-2.0): https://www.kaggle.com/datasets/manwithacat/vqcc-apache-public-circuits
- nasir26/vqcc-kaggle (Apache-2.0): https://github.com/nasir26/vqcc-kaggle
- wahyurahmaniar/Verifiable-Quantum-Circuit-Compilation (licence not stated; read only): https://github.com/wahyurahmaniar/Verifiable-Quantum-Circuit-Compilation
