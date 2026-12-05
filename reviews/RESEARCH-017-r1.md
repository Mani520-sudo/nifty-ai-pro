# RESEARCH-017 revision 1 — scheduled multi-timeframe integration

**APPROVE for synthetic feature-family integration.** I found no defect requiring a change to this patch. All 117 requested tests passed. An independent oracle reproduced all 25 descriptors and all 12 per-axis metadata fields across 2,510 synthetic decisions, including which native versions contributed at each original decision cutoff. This establishes point-in-time behavior on the reviewed synthetic fixtures. Predictive accuracy and profitability are untested.

## Exact candidate

I fetched review inbox commit `ffe052efad922c0227fbf60e0481bce686534380` and used issue #24, updated 2026-12-05 at 17:38:36 UTC. I extracted its sole fenced diff, converted CRLF to LF and retained the final LF. The resulting 17,576 UTF-8 bytes have SHA-256 `561db8715359092ac7182a59887c27cb7e9251f70befe1d078fda8b250a545c8`. I verified all five dependency blobs in a disposable checkout detached at `481b2b132f3e837dc1642548afaf640cbbcdbb34`. Both `git apply --check ../issue.diff` and `git apply ../issue.diff` succeeded on those bytes. [Issue and patch](https://github.com/Mani520-sudo/nifty-ai-pro/issues/24) · [Approved regime review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/3be77de438399311a08897a6ae536a0419916218/reviews/RESEARCH-016-r1.md)

| Path | Base Git blob | Reviewed Git blob |
| --- | --- | --- |
| `multiframe_features.py` | `a2896e72330857ef982c4f5ac390bd170f03888e` | `fd5c2ca79b81d374d61cc9f4a1c3e8f6a6bc8ac4` |
| `research_multiframe_integration.py` | Added | `57fcae7ca6b3eb32d973ffaeacc8cdabf0ae1ec4` |
| `tests/test_research_multiframe_integration.py` | Added | `77fa9a7a8dc110c24bec6152decccc3f6a83dd0f` |
| `tests/test_multiframe_features.py` | `7543247f375f0bced2bee3cb8f9c42a5d4eba539` | Same |
| `research_integration.py` | `7f54e3dd2f306118ccb07fbee4df9b74033234f3` | Same |
| `research_regime_integration.py` | `67989f0e943df1c02f065587a246f409484a5012` | Same |
| `tests/test_research_regime_integration.py` | `01e9e4b51b311a0fb34e01946d6b72622ed4331c` | Same |

Only the first three paths changed. The helper diff factors out registered-grid lookup and adds explicit decision validation, iteration, cutoffs and output indexing. The bin aggregation, exact return, direction and agreement formulas are intact. The wrapper adds an opt-in build entry point. Its only caller found in the candidate's Python source was its synthetic test module.

## Independent schedule and price oracle

For each decision I enumerated native slots forward from a separately supplied window opening, up to the observed decision close. I accepted each source row only if its release was at or before that decision's exact cutoff. For each supported width I grouped those slots into nonoverlapping whole bins, discarded the trailing partial group and inspected the latest scheduled group. A missing constituent disqualified its group. I aggregated first open, maximum high, minimum low and last close directly from source values. I computed close ratios with exact fractions, rounded once for float64 comparison, and derived direction from the two represented closes before rounding. Return required every constituent of all lookback bins, including intervening bins. The oracle used neither candidate multiframe implementation.

I compared all values, masks, finite sign bits, IST bin-close timestamps, readiness strings and ordered version-ID tuples. Complete return history contributed IDs for all required bins in chronological order. A complete latest bin without return history contributed only its own IDs. An unavailable or unsupported bin had no IDs or timestamp.

The randomized runs used 30 builds and 1,536 decisions. They covered 1- and 5-minute cadences in an ordinary development session (2024-04-09), both registered windows of the 2024-03-02 split session, an ordinary validation session (2025-02-01), and the 18:00–19:00 evening session on 2024-11-01. Each combination used complete, delayed and missing-plus-delayed fixtures with lookbacks 1, 2 and 3 respectively. The regular sessions used at most 82 decisions per build here. I generated signed and unsigned OHLC fields, repeated source and decision labels, mixed time zones and resolutions, shuffled context, and cutoffs ranging from the native close to one nanosecond before the next slot. Seed formula was `11911 + 103 * window_index + 7 * cadence_minutes + pattern_index`, in the window and pattern order above.

| Oracle readiness across the 6,144 randomized axis observations | Count |
| --- | ---: |
| Unsupported finer axis | 549 |
| No complete bin due | 810 |
| Latest scheduled bin unavailable | 2,001 |
| Latest bin visible, insufficient scheduled lookback | 705 |
| Latest bin visible, required prior constituent unavailable | 305 |
| Ready | 1,774 |

Another 34 directed builds compared 524 decisions. Directed rising, falling, constant, flat-plus-rising and opposing paths produced `all_up`, `all_down`, `all_flat`, `mixed` and `conflict` on each cadence. Missing supported directions left agreement missing. The unavailable 1-minute axis on a native 5-minute feed did not participate in agreement.

- A delayed constituent of an intervening bin left the latest OHLC visible, with `history_unavailable`, no return and IDs for the latest bin alone. At equality with a subsequent cutoff, the full return and its ordered IDs appeared despite a missing current native bar. Releasing the constituent one nanosecond later preserved the earlier, shorter provenance. When a newer full bin fell due with a missing constituent, all its price fields and its timestamp became missing, even though an older bin had been ready.
- The standalone helper distinguished adjacent integer closes above `2**53` even where the emitted float64 prices coincided. Their signed return and direction matched represented integer arithmetic. The wrapper retained the upstream exact-close admission rule. I also tested nullable integer highs beyond `2**53`, typed empty inputs, and a positive lookback of `10**240`.
- With closes `[2**-600, 2**-200, 2**200, 2**600]` and lookback 3, the prior regime candidate succeeded at both cadences. Requesting the fourth native multiframe return raised its finite-output error. A prefix ending one slot earlier succeeded. When a required intervening bar was unavailable, the fourth row returned its current OHLC with missing return and `history_unavailable`.

Two further oracle builds covered all 375 one-minute and 75 five-minute opportunities in a regular session with a sparse opening and uninterrupted closing history. At the final 15:30 decision, the most recent complete 30-minute bin still ended at 15:15 while the 15-minute bin ended at 15:30. These 450 decisions bring the independent oracle total to 66 builds and 10,040 axis observations.

## API and backward compatibility

I loaded the standalone helper from its pinned blob in a separate module. All 120 legacy full-frame comparisons matched, including dtypes, indexes and signs. Fixtures included empty frames, gaps, repeated labels, multiple windows and dates, lookbacks through `10**200`, and fixed delays of 0 s, 2 s, 1 h and 8 days. Sixty comparisons mapped a sparse explicit decision subset with its own repeated labels to the corresponding rows of the pinned output. Four joined-versus-separate comparisons confirmed resets at window and date boundaries.

I computed the greatest whole-second delay that left each first test close representable in nanoseconds. In 36 comparisons, source releases one nanosecond before, exactly at, and one nanosecond after cutoffs near that limit matched both the pinned helper and the expected availability across two zones and cadences. Twelve invalid or overflowing legacy delay cases preserved the pinned exceptions.

Explicit decisions accepted the native close and the final nanosecond of its half-open interval. Sixty-two invalid helper cases rejected malformed columns, ordering, duplicates, naive or missing times, off-grid closes, cutoffs outside the interval, simultaneous fixed delay, and invalid lookbacks. Ten more cases confirmed whole-source validation even for empty explicit decisions. The standalone explicit API accepts a sorted sparse decision frame. The integration inherits the contiguous scheduled-prefix and one-window requirements. All 26 invalid wrapper-specification cases and 12 inherited admission checks rejected, including skipped decisions, duplicate IDs and source rows from a different window or date. The wrapper used actual decisions after source gaps. Inspection found no placeholder OHLC construction.

## Candidate schema, ownership and causal independence

The wrapper preserved the prior 43 or 46 predictors and appended 20 float64 fields (OHLC and return per axis), four nullable direction strings and one nullable agreement string, yielding 68 or 71 columns. The four selected bin timestamps, four readiness fields and four dependency tuples appeared only in multiframe history. No new predictor carried a timestamp, availability flag, source ID or outcome label. Raw price descriptors and categorical states would require a separate training-only selection and encoding decision.

I compared prior X and all four prior metadata tables with a separately built regime candidate, including dtypes and missingness. The results retained the original decision labels, schedule count, specs, lineage, decision IDs and helper-version chain. The new schema was `synthetic-candidate-frame-multiframe-v1` with helper `registered-close-multiframe-v1`. Inputs matched deep copies after each oracle build. With absent, populated and typed-empty context, empty source and empty decisions retained their output schemas. Pairwise index-array memory checks and 24 independent index renames verified isolation across all six populated and empty output tables at both cadences.

I checked all six tables in 348 prefix, append and future-perturbation comparisons at 87 cutoff boundaries across regular, split and evening sessions. These varied future OHLC, releases and version IDs, added previously missing bars after cutoff, and reordered or revised context. Eight release-equality/one-nanosecond pairs checked delayed recovery and missing/unreleased equivalence. Eight context revisions preserved earlier rows. In eight P2 cases changing a future close flipped the outcome label while all six feature-side tables matched through the label origin. Eight deliberately malformed future OHLC batches rejected. At another 18 cuts just before, at and after the 30-, 60- and 90-minute boundaries, I checked both a truncated build and a build with future perturbations using lookback 2. All six tables matched at each cut, including after the 30-minute return first became available. Causal prefix equivalence applies to valid inputs.

## Regression execution and warnings

Environment was Linux 6.18.64 x86_64, CPython 3.12.14, NumPy 2.5.5 and pandas 2.3.3. All eleven installed package versions matched `requirements.lock`. I ran the complete requested suite once from the patched checkout:

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v \
  test_research_multiframe_integration test_research_regime_integration \
  test_research_volatility_integration test_research_trend_integration \
  test_research_shape_integration test_research_outcomes test_research_integration \
  test_candle_features test_candle_patterns test_trend_features \
  test_volatility_features test_regime_features test_multiframe_features \
  test_level_features test_external_context_features
```

**117 passed in 9.452 seconds** (6 new and 111 prior), with zero failures, errors or skips. With repeated warnings enabled, the suite emitted 16,756 NumPy generic-timedelta deprecations. Of these, 16,749 originated in inherited helper operations at candidate lines 86 (66), 113 (88), 161 (9,542) and 187 (7,053). Existing candle, volatility and multiframe tests emitted the other seven. This is a future dependency-compatibility risk. The randomized review driver also emitted the generic-timedelta warning while creating its independent schedule. I used the locked versions for the verdict.

I ran the independent drivers from the disposable review directory with the same interpreter. The commands below identify the runs used for the reported counts. Only the review Markdown was designated for publication.

```sh
for script in check17.py edges17.py standalone17.py causal17.py mature17.py; do
  PYTHONPATH=audit python "$script"
done
for m in 5 1; do
  for pattern in 0 1 2; do
    PYTHONPATH=audit:audit/tests python bench17.py "$m" "$pattern"
  done
done
```

## Synthetic benchmarks and cost

Single timed end-to-end wrapper build per fresh process, measured with `perf_counter_ns`. Peak resident memory includes interpreter imports and fixture construction. Each case used the test fixture's regular 375-minute session, lookback 4 for P1, multiframe lookback 1, the proposed integration tests' other feature specs, and disabled context. Bars ordinarily released one second after close, with cutoff two seconds after close. For impaired cases I delayed zero-based positions congruent to 2 modulo 17 by three native intervals, or removed those positions. The last column counts ordered version-ID references in the four new metadata columns.

| Opportunities | Native cadence | Source | Wall ms | Peak MiB | Ready axis rows | ID references |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 75 | 5 min | Complete | 639.10 | 71.0 | 208 | 1,382 |
| 75 | 5 min | Delayed | 564.34 | 70.2 | 185 | 1,250 |
| 75 | 5 min | Missing | 423.73 | 71.8 | 127 | 803 |
| 375 | 1 min | Complete | 7,368.35 | 72.8 | 1,402 | 34,899 |
| 375 | 1 min | Delayed | 6,198.91 | 72.5 | 1,317 | 34,018 |
| 375 | 1 min | Missing | 1,889.80 | 71.2 | 481 | 3,208 |

The helper validates and indexes the source and builds the registered grids. At each decision it scans up to `(lookback + 1) * width / native_minutes` constituent rows per supported axis when a return is due. Missing constituents can terminate the scan early. The wrapper also materializes each emitted dependency tuple, so its metadata space grows with the total ID references plus the number of decision rows. At fixed widths and lookback the added layer scales linearly with decisions after indexing. The inherited trend, volatility and regime wrappers replay contiguous suffixes and the trend history stores their IDs, giving quadratic dense-session growth in the whole stack. Exact arithmetic cost also varies with operand size. These one-run measurements establish neither production latency nor throughput.

## Admission limits

The verdict covers the exact synthetic P3 feature-family patch. Full Mint acceptance, the missing original warehouse and fee artifacts, source rights and admission, real-data training and profitability remain separate pending or blocked gates. Review inputs consisted of public code and generated synthetic fixtures. No sealed holdout, real market data, broker activity, fitting or live signals were involved.
