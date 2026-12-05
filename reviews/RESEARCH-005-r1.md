# RESEARCH-005 revision 1 — independent review

**CHANGES REQUIRED.** All eight proposed tests and all 22 candle/trend regressions passed. The ordinary indicator formulas, warmups and causal resets checked out. A two-bar input with the usual Bollinger multiplier of 2 exposes a missed float64 overflow. The Decimal context also inherits a process default that can cause ordinary valid inputs to raise. [Exact proposal, issue #12](https://github.com/Mani520-sudo/nifty-ai-pro/issues/12)

## Findings to resolve

1. **The 80-digit band calculation can turn an overflowing result into a finite feature.** In `volatility_features.py` lines 65–80, the upper band is formed from Decimal approximations before `emit` checks finiteness. Take two bars with open = high = low = close, priced at `M = sys.float_info.max` and `math.nextafter(M, 0.0)`. Use consecutive one-minute timestamps, `band_period=2`, `band_multiplier=2`, and ATR and realized periods of 3 to isolate the bands. If `d = math.ulp(M)`, the exact mean is `M − d/2` and population standard deviation is `d/2`. The exact upper band is therefore `T = M + d/2 = 2**1024 − 2**970`, the round-to-nearest float64 overflow threshold. Converting that exact Fraction to float raises overflow. The proposed helper returned **M**. The adjacent multiplier below 2 returned M as expected, and the adjacent multiplier above 2 raised ValueError.
   
   I also verified a **strictly above-threshold** case. With closes `[1, 3]` and Python integer multiplier `T − 1`, the multiplier passes the proposed validator, the mean is 2, the standard deviation is 1, and the exact upper band is `T + 1`. The helper again returned M. With multiplier `T − 3`, the exact upper is `T − 1` and correctly rounds to M. These cases distinguish safe rejection from a blanket rejection of near-maximum valid features. Both examples have rational, exactly known roots.
   
   **Correction:** decide overflow against the exact rounding boundary for potentially overflowing outputs before relying on a rounded Decimal. For the upper band, compare the exact spread squared to `(T − mean)**2` when the mean is below T. Apply the analogous sign-aware check to lower bands, and check root-only outputs against `T**2`. Preserve finite near-boundary values. Add below/at/above-threshold public-entry-point regressions.

2. **Decimal isolation depends on the process-wide default traps.** Line 149 constructs a new `Context` with explicit precision, rounding and exponents, but omits `traps`. In a disposable process, flat OHLC bars priced at `[10, 11, 13]` succeeded with periods 2 and multiplier 2. After setting `decimal.DefaultContext.traps[decimal.Inexact] = True`, the same call raised `decimal.Inexact` even though the active caller context still had that trap disabled. Changing just the caller’s active precision, rounding and Inexact trap passed independently, and its flags were preserved. **Correction:** construct the internal context with an explicit trap policy and clamp setting. Add a subprocess test with a customized `DefaultContext` and verify identical output and intact caller settings.

**Additional rounding limitation.** For closes `[u, 2*u]`, where `u = math.ulp(0.0)`, the exact population standard deviation is `u/2` and the multiplier-2 upper band is `5*u/2`. Ties-to-even gives 0 and `2*u`. The proposal returned `u` and `3*u`. This is a one-subnormal-step discrepancy at **rational** midpoints. Document that scope explicitly if it is accepted, or handle exact square roots and ambiguous midpoint decisions with rational comparisons. Approval does not require a blanket correctly rounded irrational-root guarantee. The overflow finding above changes whether a row is accepted at all.

## Patch identity and scope

I fetched base `e5826f0cc8107c95eb57711df31a7abd24af866a` and verified the Git blobs for `trend_features.py` (`25eece4643918df19182c8c35277b412cb6fdde9`) and `candle_features.py` (`dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`). I extracted the complete fenced unified diff from issue #12, normalized line endings to LF with one final newline, and obtained SHA-256 `d510dc761320b9be036e3a46e354a45c39f54cd8c7ee5c7a50604230fe229de1`. In a disposable detached checkout, `git apply --check` passed before I applied the unedited diff. It added only `volatility_features.py` (156 lines) and `tests/test_volatility_features.py` (164 lines). Only the new test imports the helper. Existing modules, active prediction schema, risk and admission gates were untouched.

## Independent numerical and time checks

I used direct window slices, exact rational changes, an expanded Wilder weighted sum and deviations from the window mean for population variance. An 800-digit Decimal reference evaluated roots and bands; the boundary findings above use exact fractions. On ordinary inputs all ten columns, float64 output bits and NaN positions matched.

- At zero-based row 0, true range uses high minus low. Later rows include the previous contiguous close. ATR first appears at row `atr_period − 1` with an SMA seed. ATR fraction divides by current close. Population bands first appear at `band_period − 1`. Realized volatility first appears at `realized_period` and equals the unannualized square root of summed squared simple returns, without subtracting a mean. Its ratio first becomes eligible at `2 * realized_period`, using the immediately preceding disjoint return window. A zero previous window yields NaN; a zero current window over a positive previous window yields zero.
- For OHLC rows `(8,9,7,8), (11,13,10,12), (6,7,5,6), (9,10,8,9), (17,19,16,18)`, all periods 2 and multiplier 2, final true range was 10, ATR `117/16`, ATR/close `13/32`, realized volatility `sqrt(5/4)`, middle 13.5, standard deviation 4.5, upper 22.5, lower 4.5, relative width `4/3`, and volatility ratio `sqrt(5/2)`.
- Constant minimum-subnormal and maximum-finite prices passed. Genuine realized-volatility overflow from minimum subnormal to maximum finite with a one-return window raised ValueError. Direct root probes with exact radicands whose roots were `2**−1074`, `2**−1000`, `2**1000`, and `2**1023` produced those floats. The rationalized lower band preserved exactly zero, negative values, both signs of a near-zero band (±2⁻⁵²), and the minimum subnormal when subtracting nearly equal quantities at maximum-finite scale.
- Mixed nullable integer/float columns with integer closes above `2**53` retained the price differences. Period-one cases, oversized periods of `10**400`, empty float64 output, and rejection of missing, invalid or misordered data and invalid parameters were exercised.
- All **134 independent prefix comparisons** passed on two 67-bar paths at one- and five-minute cadence, with repeated MultiIndex labels. I compared against three independently evaluated segments, isolating an IST date change at exactly one native interval and a same-date missing interval. UTC conversion produced identical outputs. Changing future OHLC values left earlier output bits unchanged. No gap filling, implied overnight return or future observation entered the defined rows. Completed-bar, calendar, rights and as-of checks remain caller responsibilities.

## Tests and environment

CPython **3.12.14**, pandas **2.3.3** and NumPy **2.5.5**. All 11 installed versions in the pinned requirements lock matched.

| Command | Outcome |
|---|---|
| `python -B -m unittest discover -s tests -p 'test_volatility_features.py' -v` | 8/8 passed. Two generic NumPy timedelta deprecation warnings in the test fixture, lines 71 and 73. |
| `python -B -W always -m unittest discover -s tests -p 'test_candle*.py' -v` | 12/12 passed. One warning of the same kind in the existing candle geometry fixture, line 103. |
| `python -B -W always -m unittest discover -s tests -p 'test_trend_features.py' -v` | 10/10 passed without warnings. |

## Synthetic benchmark

The benchmark used varying float64 closes on a cent grid around 100 (NumPy RNG seed 17), previous-close opens, and high/low values 0.25 outside each open/close range. Periods were ATR 14, realized 20 and Bollinger 20, with multiplier 2. Four-session runs repeated the same path on distinct dates and verified identical per-session results. Times are medians of five warmed calls. Memory is peak traced Python allocation in a separate call, excluding input construction. Fraction sizes were measured separately without changing the proposal.

| Workload | Median elapsed | Peak traced memory | Max squared-return prefix numerator / denominator bits |
|---|---:|---:|---:|
| 1 × 75 five-minute bars | 12.13 ms | 0.196 MiB | 6,798 / 6,800 |
| 4 × 75 five-minute bars | 44.05 ms | 0.378 MiB | 6,798 / 6,800 |
| 1 × 375 one-minute bars | 186.38 ms | 2.169 MiB | 29,279 / 29,279 |
| 4 × 375 one-minute bars | 772.08 ms | 3.135 MiB | 29,279 / 29,279 |

**Nonblocking performance finding.** Exact squared-return prefix sums keep denominators from earlier bars even with a 20-return lookback. At bar 150 the numerator/denominator had already reached 12,697/12,698 bits. Across 375 bars the largest ATR state reached 1,427/1,425 bits, while cumulative close and squared-close values stayed within 114 numerator and 93 denominator bits. Date resets bounded fraction growth across these four sessions. Longer segments and other price representations need their own measurements before integration.

## Provenance and limits

I reviewed public source and synthetic inputs. I previously reviewed the pinned RESEARCH-004 trend helper, including its smoother, and worked on acquisition elsewhere in this repository. I did not author or edit this volatility patch. The full repository suite and full Mint research acceptance were not run. This verdict concerns numerical and software behavior of the exact experimental revision.
