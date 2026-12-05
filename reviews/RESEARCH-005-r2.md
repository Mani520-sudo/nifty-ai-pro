# RESEARCH-005 revision 2 — independent review

**APPROVE** for the exact experimental volatility helper. I reproduced the two blocking defects and the subnormal midpoint discrepancy on revision 1, then verified the corrections on revision 2. All 12 proposed tests and all 22 candle/trend regressions passed. I found no remaining blocker in the public entry point. [Revision 2 patch](https://github.com/Mani520-sudo/nifty-ai-pro/issues/12#issuecomment-7440049724) · [Revision 1 review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/cb8395b02f6d1e9e9d19cf9606c1e177e7587a9d/reviews/RESEARCH-005-r1.md)

## Artifact verified

I fetched base `e5826f0cc8107c95eb57711df31a7abd24af866a` and verified `trend_features.py` blob `25eece4643918df19182c8c35277b412cb6fdde9` and `candle_features.py` blob `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`. The complete fenced diff from comment 7440049724 had SHA-256 `11847de3230b3aa6ce9086874806bc2f2126c3b2b728e917fc93c9b8030b5957` with LF line endings and one final newline. In a disposable detached checkout, `git apply --check` passed before I applied the diff unedited. The only additions were `volatility_features.py` (240 lines) and `tests/test_volatility_features.py` (244 lines). The new tests are the helper’s sole importer. The active prediction schema, existing modules, data-admission rules, risk gates and trading behavior are unchanged.

## Earlier findings and independent rounding checks

Let M be the largest finite binary64, T = 2¹⁰²⁴ − 2⁹⁷⁰ its overflow midpoint, and u = 2⁻¹⁰⁷⁴ the minimum subnormal.

| Public-entry-point reproduction | Revision 1 | Revision 2 |
|---|---|---|
| Two bars at M and its immediate predecessor, band period 2 | Multiplier 2 returned M although the exact upper band equals T. | The multiplier immediately below 2 returned M. Multiplier 2 and its immediate successor both raised ValueError. |
| Closes 1 and 3, integer multipliers T−3, T−2, T−1 | Returned M for all three. | Returned M for exact upper T−1 and rejected exact uppers T and T+1. |
| Closes u and 2u, multiplier 2 | Returned standard deviation u and upper band 3u. | Correct ties-to-even outputs were 0 and 2u. The lower band also rounded to zero. |
| Ordinary prices with the process-wide Decimal Inexact trap enabled | Raised decimal.Inexact. | Completed successfully. The caller’s active and default Decimal settings, traps and flags were preserved. |

I checked **634** helper cases against an independent exact reference, including 500 seeded varied offsets, signs and radicands. For a perfect square I converted the exact rational result. For other roots I bounded the root between adjacent dyadic rationals using integer square root, tightened the bounds until both endpoints rounded to the same binary64 result, and compared output bits or overflow. The reference resolved every case. This exercises below/at/above overflow for positive and negative roots and shifted bands, normal and subnormal midpoint neighbors, exponent transitions, negative zero and cancellation. Irrational radicands on opposite sides of a boundary were distinguished even when a Decimal estimate could not distinguish them. Both signs of underflowed zero matched the independent reference bit for bit.

The implementation checks the estimated candidate against the exact midpoint interval using rational comparisons and parity. I also observed the fallback search execute for the expression 1 − √(1 + 2⁻¹⁰⁰⁰). The returned binary64 was exactly −2⁻¹⁰⁰¹, in agreement with the independent enclosure. The positive sign transform also passed.

**Nonblocking helper limitation.** The public `volatility()` constructs an explicit Decimal context with its own traps, empty initial flags and clamp setting. The internal `round_surd()`, when called directly on √2 under an active Inexact trap, can still raise during the candidate calculation. All public calls reviewed enter the isolated context first. If the helper is exposed for direct use, document this precondition or move context ownership into its interface.

## Indicator semantics and causality

A separate reference used direct return-window slices, exact rational changes, expanded Wilder weights, and population variance computed from deviations from the mean. It agreed on ordinary output bits and NaN positions. For OHLC rows (8,9,7,8), (11,13,10,12), (6,7,5,6), (9,10,8,9), (17,19,16,18), with all periods 2 and multiplier 2, the last row gave true range 10, ATR 117/16, ATR/close 13/32, realized volatility √(5/4), band middle 13.5, population standard deviation 4.5, upper 22.5, lower 4.5, relative width 4/3 and volatility ratio √(5/2).

True range resets to high minus low on a new segment. ATR starts at its SMA seed, bands start at the first full price window, and realized volatility starts after a full window of simple returns. The ratio uses the preceding equal, disjoint return window. A zero previous window gives NaN; zero current volatility over a positive previous window gives zero. I checked constant maximum-finite and subnormal prices, tiny varying prices, signed and exactly zero lower bands, mixed nullable columns with integers above 2⁵³, huge periods, empty frames, and missing or invalid inputs. A genuinely overflowing one-bar realized return raised ValueError.

All **134 prefix comparisons** passed across one- and five-minute paths with repeated MultiIndex labels. I checked a same-date gap and an IST date change separated by exactly one native interval against independently computed segments. UTC conversion preserved every output. Perturbing later OHLC values left earlier output bits unchanged. Completed-bar, calendar, rights and as-of eligibility remain caller responsibilities.

## Test evidence

CPython **3.12.14**, pandas **2.3.3**, NumPy **2.5.5**. All 11 installed versions in the project requirements lock matched.

| Command | Result |
|---|---|
| `python -B -m unittest discover -s tests -p 'test_volatility_features.py' -v` | 12/12 passed. Two NumPy generic-timedelta deprecation warnings in the test fixture, lines 75 and 77. |
| `python -B -W always -m unittest discover -s tests -p 'test_candle*.py' -v` | 12/12 passed. One warning of the same kind in the existing candle fixture, line 103. |
| `python -B -W always -m unittest discover -s tests -p 'test_trend_features.py' -v` | 10/10 passed without warnings. |

I repeated the 12 volatility tests with a process-inherited Linux seccomp filter denying socket creation, socket pairs and connects. I verified socket creation was denied before executing unittest. The suite and its Decimal-context child process passed under that restriction, with the same two fixture warnings.

## Synthetic benchmark

Varying cent-grid float64 closes around 100 used NumPy seed 17 and the same input recipe as revision 1. ATR was 14, realized and band periods were 20, and the multiplier was 2. Times are medians of five warmed calls. Peak Python allocations came from a separate tracemalloc run. Candidate and fallback counts came from untimed tracing. Repeating the path on four dates reproduced the same per-session features exactly.

| Workload | Revision 2 median | Revision 1 median | Peak traced memory, revision 2 | Verified Decimal candidates / fallback searches |
|---|---:|---:|---:|---:|
| 75 five-minute bars | 20.67 ms | 12.13 ms | 0.195 MiB | 314 / 0 |
| 4 × 75 bars | 82.19 ms | 44.05 ms | 0.378 MiB | 1,256 / 0 |
| 375 one-minute bars | 255.64 ms | 186.38 ms | 2.168 MiB | 2,114 / 0 |
| 4 × 375 bars | 1,048.97 ms | 772.08 ms | 3.135 MiB | 8,456 / 0 |

These workloads incurred exact interval verification without entering fallback. Squared-return prefix numerator/denominator sizes reached 6,798/6,800 bits at bar 75, 12,697/12,698 at bar 150 and 29,279/29,279 at bar 375. The largest ATR state at 375 bars was 1,427/1,425 bits. The four-date repeat reset those sizes each session. Growing fractions and exact interval verification carry a measurable runtime cost; the benchmark does not establish production throughput.

## Provenance and limits

Codex independently reviewed public source and synthetic inputs. I reviewed RESEARCH-005 revision 1 and the pinned trend smoother previously and did not author either volatility proposal. The full repository suite and the separate Mint acceptance environment were not exercised. Approval covers this exact experimental software revision.
