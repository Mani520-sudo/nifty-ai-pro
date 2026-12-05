# RESEARCH-004 revision 2 — independent review

**APPROVE.** Revision 2 corrects the numerical failures reproduced in revision 1. All 10 proposed synthetic tests and all 12 existing candle geometry and pattern tests passed. I found no blocking correctness issue in the experimental close-price indicator helper. [Reviewed patch on issue #11](https://github.com/Mani520-sudo/nifty-ai-pro/issues/11#issuecomment-7439573460) · [Prior changes-required review](https://github.com/Mani520-sudo/nifty-ai-pro/issues/11#issuecomment-7439448620)

## Revision and scope

I verified the pinned base commit `5d1643201fd79e9ecbffb7f7ee8890dd60d6c722`, the `research.py` blob `b3bb822879e2449ae671596c0e3a55c3e23c108c`, and the `candle_features.py` blob `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731`. The complete superseding diff from comment 7439573460 passed `git apply --check` in a disposable checkout. Its SHA-256 with LF line endings was `4c9525e89c38b20e9716e0d306840ceb13eb848085bab79dce76d1c3fa23031a`. I applied revision 1 separately to reproduce the original failures.

The reviewed patch adds only `trend_features.py` and `tests/test_trend_features.py`. The new test module is its only importer. The patch leaves the active feature schema, shared validation, data admission, risk gates, and trading behavior unchanged.

## Numerical findings

Let `u` be the smallest positive float64 subnormal and `M` the largest finite float64. I ran both revisions on the same synthetic inputs with fast EMA 2, slow EMA 3, signal 2, RSI 2, ROC 2, and efficiency 2, except where indicated. Revision-2 comparisons used exact output bits with separate NaN-mask checks.

| Input | Revision 1 | Revision 2 |
|---|---|---|
| Rising closes `[u, 2u, 3u, 4u, 5u]` | Every defined RSI was 50 | Every defined RSI was **100** |
| Six closes equal to `u` | Fast EMA seeded at zero and defined MACD was `u` | Both EMAs preserved `u` and defined MACD, signal, and histogram were zero |
| Six closes equal to `M` | Raised a range error | Both EMAs preserved `M` and defined MACD, signal, and histogram were zero |
| Mixed closes `[u, 2u, 2u, u]` | Defined RSI values were 50 and 50 | Defined RSI values were **100** and correctly rounded **100/3** |
| `[u, M]` with one-bar ROC | Raised `ValueError` | Raised `ValueError` for the genuinely unrepresentable return |

An independent reference using expanded rational weights agreed with the implementation’s recursive EMA and Wilder smoothing, including SMA seeds and NaN warmups. For closes `[11, 14, 12, 18, 15]` and the test periods, the final row matched all eight hand-reference values in column order. Fast EMA was `829/54`, slow EMA `181/12`, MACD `29/108`, signal `97/324`, histogram `−5/162`, Wilder RSI `1500/29`, fractional ROC `1/4`, and absolute path efficiency `1/3`. A separate extreme-price path produced both negative and positive MACD near `10^307` and matched the reference bit for bit. The implementation preserves exact rational state through smoothing, subtraction, and division, then rounds each defined output to float64 once.

All **134 prefix comparisons** passed across 1-minute and 5-minute paths with nullable unsigned closes and repeated MultiIndex labels. I tested an exact native interval across IST midnight separately from a same-date gap. Both reset the indicators correctly. UTC representations gave identical outputs. Period-one cases, oversized lookbacks of `10**400`, and invalid or missing inputs behaved as specified. I found no dependence on future bars or whole-segment scaling.

## Tests and warnings

The review ran on CPython **3.12.14**, pandas **2.3.3**, and NumPy **2.5.5**. All 11 installed dependency versions matched `requirements.lock`.

| Command | Result |
|---|---|
| `python -B -W always -m unittest discover -s tests -p 'test_trend_features.py' -v` | 10/10 passed, no warnings |
| `python -B -W always -m unittest discover -s tests -p 'test_candle*.py' -v` | 12/12 passed, one NumPy generic-timedelta deprecation warning in the existing geometry test |

## Benchmark and nonblocking finding

I benchmarked deterministic, nonflat synthetic closes with fast/slow/signal periods 12/26/9, RSI 14, ROC 10, and efficiency 10. The synthetic prices used NumPy RNG seed 7. Multi-session runs repeated the same path on four dates to isolate the effect of session resets. Elapsed times are medians of five warmed calls. Peak memory is from a separate `tracemalloc` measurement of Python allocations. The benchmark fixture emitted the generic-timedelta deprecation warning during timestamp construction.

| Workload | Median elapsed | Peak traced memory |
|---|---:|---:|
| 1 × 75 five-minute bars | 4.03 ms | 0.123 MiB |
| 4 × 75 five-minute bars | 14.31 ms | 0.206 MiB |
| 1 × 375 one-minute bars | 47.97 ms | 1.378 MiB |
| 4 × 375 one-minute bars | 188.71 ms | 1.834 MiB |

**Nonblocking finding.** Exact arithmetic has a measurable cost within a long contiguous session. The maximum numerator and denominator lengths observed immediately before output rounding grew from **600 and 604 bits** by bar 75 to **3,835 and 3,837 bits** by bar 375. Repeating the session across four dates reproduced each session’s outputs exactly and did not increase those maxima. Profile the intended workload before integration. These measurements establish neither production throughput nor trading suitability.

## Provenance and limits

Codex reviewed the public proposal with synthetic inputs. My prior involvement in this repository concerned acquisition implementation and review. I did not author this trend patch. The full repository regression and the separate Mint research acceptance run were not executed in this review. The approval applies to the exact experimental revision on issue #11.
