# RESEARCH-007 revision 1 · Independent review

**CHANGES REQUIRED.** The helper correctly aggregated the synthetic sessions, enforced constituent availability and produced the expected directional agreements. One boundary case requires a correction. Adding the decision delay in Asia/Kolkata rejects valid absolute cutoffs during the final 5½ hours of the UTC nanosecond timestamp range. All 50 repository tests passed. The defect surfaced in an independent one-row test. [Exact proposal, issue #14](https://github.com/Mani520-sudo/nifty-ai-pro/issues/14)

## Required correction · Calculate the decision cutoff on an absolute timeline

At `multiframe_features.py:148`, `stamp + delay` operates on a stamp already converted to IST. pandas can represent the resulting instant in UTC while failing to construct its local IST wall time. The helper then raises `ValueError('decision cutoff outside supported range')` before checking availability. Only the session grid and reported bar close require local time.

This reproducer uses a single regular-session close, constant OHLC of 100 and a version available exactly at the cutoff.

```python
import pandas as pd
from multiframe_features import multiframe

t = pd.Timestamp("2024-04-09 03:46:00", tz="UTC")  # 09:16 IST
seconds = 7_510_717_877
cutoff = t + pd.Timedelta(seconds, unit="s")
frame = pd.DataFrame({
    "timestamp": [t], "available_at": [cutoff],
    "open": [100], "high": [100], "low": [100], "close": [100],
})
multiframe(frame, minutes=1, lookback=1, decision_delay_seconds=seconds)
```

The absolute cutoff is 2262-04-11 18:17:17 UTC, or 9,223,352,237,000,000,000 ns since epoch. That is below the signed nanosecond maximum of 9,223,372,036,854,775,807. The expected one-minute close is 100. The call instead raises the cutoff error, including when the version was already available at the original 2024 close. Moving availability to one nanosecond after the cutoff should give a missing bar and also raises. The dates in this test are synthetic availability and decision times for a registered 2024 bar.

| Delay in seconds from the same close | Observed behavior |
|---:|---|
| 7,510,717,876 | Exact cutoff admitted 100. Availability one ns later yielded a missing close. |
| 7,510,717,877 | Both cases raised, although their absolute timestamps fit. |
| 7,510,737,676 | The last whole-second cutoff within the UTC limit also raised. |
| 7,510,737,677 | The cutoff exceeded the UTC nanosecond limit and raised as expected. |

Compute the cutoff and compare availability on the UTC timeline or with checked integer epoch arithmetic. Retain IST for registered windows and bar-close output. Add regression cases for the four rows above, including equality and one-nanosecond lateness. This affects extreme supported delays. The review found no evidence of future-price leakage in the tested sessions.

## Revision and execution

Reviewed the public issue body updated at `2026-12-05T15:37:33Z`, following `prompts/CTS_CODEX.md` on `review/cts-codex`. Fetched the pinned commit into a disposable detached checkout and verified these objects with `git rev-parse HEAD` and `git ls-tree HEAD`.

| Object | Verified Git ID |
|---|---|
| Base | `980d0e7673df51566096db4e4c5a9990ba556db8` |
| candle_features.py | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| trend_features.py | `25eece4643918df19182c8c35277b412cb6fdde9` |
| warehouse_plan.py | `3b8647e36ac4bf0eae234dc7906e92a0272a9eb1` |

Extracted the single complete fenced diff, excluding fences and keeping its final LF. The issue body contained zero CRs, so CRLF-to-LF normalization left the bytes intact. The 17,120-byte UTF-8 diff had SHA-256 `a74cc6e6d2622e3b12e104b7a159295f96bf537538e56b00c7a13528c1212cc3`. Both `git apply --check ../issue.diff` and `git apply ../issue.diff` succeeded. After testing, the reverse applicability check passed. `git diff --exit-code HEAD` and `git status --short` established that the only changes were the added `multiframe_features.py` and `tests/test_multiframe_features.py`. The active model schema, previous feature modules, risk rules and admission code were untouched.

Ran CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. Used the following command for each pattern.

```sh
python -B -W default -m unittest discover -s tests -p 'test_multiframe_features.py' -v
```

| Pattern | Passed |
|---|---:|
| test_multiframe_features.py | 8 |
| test_candle_features.py | 8 |
| test_candle_patterns.py | 4 |
| test_trend_features.py | 10 |
| test_volatility_features.py | 12 |
| test_regime_features.py | 8 |

The new module emitted NumPy generic-timedelta deprecation warnings at lines 80, 106, 133 and 155. The new test also emitted one at line 135. Existing warnings occurred in candle geometry test line 103 and volatility test lines 75 and 77. They did not fail these tests. Explicit timedelta units would avoid the new warnings on this stack.

## Independent aggregation and causality checks

A separate synthetic harness pre-grouped native rows into scheduled target bins by ordinal position from a specified window open. For each complete bin it recorded the first open, maximum high, minimum low, last close, scheduled end and maximum constituent availability. It compared this table with the decision cutoff using integer epoch nanoseconds. For returns it required all lookback bins plus the current bin and divided exact rational endpoint closes before comparing rounded float64 values. Expected agreement was calculated independently from the available directions.

Across **3,083 evaluated rows**, all 89,407 output cells agreed in the ordinary-range reconstruction, comprising 44,688 numeric values, 16,612 timestamps or labels and 28,107 missing cells. The separate extreme-cutoff probes above qualify this result. Commands for the disposable harness and benchmark were `PYTHONPATH=review python -B -W ignore::DeprecationWarning independent.py` and the same invocation with `bench.py`. Warnings were recorded separately in the unsuppressed suite.

- **Geometry and availability.** Compared all four target widths on native one-minute bars and 5/15/30 on native five-minute bars. Every one-minute field stayed missing on five-minute input. Varying opens, highs and lows exercised extrema away from the closing price. A missing or late constituent suppressed the latest scheduled bin without substituting the previous bin. An out-of-order version released exactly at the cutoff became usable. Moving it one ns later made the current decision missing, and the next decision recovered the same completed bin. A two-day delay admitted eligible older versions but never selected a later-closing bar.
- **Lookback and agreement.** Both endpoints and every intervening target bin had to be present and released. In a three-bin five-minute fixture, removing one native bar from the middle bin preserved the latest OHLC and suppressed the two-bin return. At both cadences independently constructed paths gave all_up, all_down, all_flat, mixed, conflict and missing agreement. Supported axes alone participated. A lookback of 10⁴⁰⁰ preserved eligible OHLC while keeping returns, directions and agreement missing.
- **Window origins.** Verified the regular 375-minute window at both cadences. The final 30-minute selection ended at 15:15 IST through the 15:30 close. Tested the split 2024-03-02 windows (09:15 and 11:30 origins), the 18:00 opening on 2024-11-01 and the 13:45 opening on 2025-10-21. Each opening restarted warmup. Availability crossing windows and dates could not splice their price paths. Tested weekend, holiday, exceptional closure, break time, opening tick, off-grid native and subsecond close, outside-register date and the first unresolved CAS date. These checks use the pinned calendar conventions.
- **Precision and validation.** A mixed nullable UInt64/Int64/Float32/Float64 fixture with closes 2⁵³ and 2⁵³+1 retained an exact up direction and return 2⁻⁵³ despite equal displayed closes. Lowering the high by one represented price unit violated the true bound and was rejected. Minimum subnormal, maximum finite and adjacent floats, halfway rounding of large integer net returns and numeric overflow were exercised. The harness observed 44 expected ValueError rejections, including missing or unsupported prices, invalid bounds, bad timestamps, malformed parameters, duration overflow and actual cutoff overflow. A far-future availability timestamp at second resolution (year 2500) correctly kept a current decision missing.
- **Alignment and future independence.** All 87 prefix comparisons and 87 valid suffix price/availability perturbations passed across both cadences with missing and late data, including empty and full prefixes. Repeated MultiIndex labels retained positional alignment. Deep copies matched after evaluation. Empty output preserved its index and 29 columns, including IST nanosecond datetime columns, nullable Python-backed strings and float64 measurements. Inputs represented in New York and UTC at s/ms/µs/ns resolutions gave the same aligned output on representable instants.
- **Batch validation.** The helper validates the supplied OHLC values, timestamps, availability and registered grids for the full frame. An invalid suffix or later output overflow can reject the entire call. The causal guarantee checked above concerns values on valid inputs. The caller must establish one instrument, source rights, the actual availability of the specific version and admission.

## Synthetic benchmark

Each regular session used a seeded integer random walk with independently varying opens and wicks. The 1-minute and 5-minute cases used 375 and 75 scheduled bars per day. One-session cases were complete. Three-session cases used April 8–10, 2024, omitted positions 19 modulo 47 per session and delayed positions 7 modulo 23 by two native steps plus 60 seconds. The explicit decision delay was 60 seconds throughout. Each measurement used one warmup and three timed whole-function calls, with garbage collection before timing. Memory came from a separate tracemalloc run and excludes prepared input allocation.

| Native minutes | Sessions | Observed rows | Lookback | Median ms | Range ms | Peak KiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 375 | 1 | 246.9 | 239.0–256.9 | 947 |
| 1 | 1 | 375 | 5 | 520.6 | 513.0–546.2 | 942 |
| 1 | 3 | 1,101 | 1 | 476.8 | 452.1–494.4 | 2,322 |
| 1 | 3 | 1,101 | 5 | 573.9 | 571.3–640.6 | 2,301 |
| 5 | 1 | 75 | 1 | 18.7 | 18.7–19.0 | 223 |
| 5 | 1 | 75 | 5 | 33.4 | 32.7–35.1 | 220 |
| 5 | 3 | 219 | 1 | 44.1 | 43.2–44.2 | 508 |
| 5 | 3 | 219 | 5 | 70.0 | 69.8–70.4 | 504 |

For N observed rows, G scheduled native slots across observed dates, native cadence m, lookback L and supported widths w, the fully warmed upper bound on constituent visits and grid setup is O(G + N(L+1) Σ(w/m)). Missing constituents can end a scan early, and oversized lookbacks skip history scans during warmup. The helper stores the grid, source mapping and row-aligned outputs, plus a temporary list for one target bin. These timings describe this synthetic runtime only.

This review covers the proposed helper and 42 related regression tests. The broader repository suite, independent certification of exchange hours, real source-version availability and predictive performance were outside scope. Full Mint acceptance remains separate.
