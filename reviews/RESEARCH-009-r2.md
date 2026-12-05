# RESEARCH-009 revision 2 · Independent review

**APPROVE** the exact revision 2 patch for the experimental external scalar context selector. The selected value now retains the sign of zero for all five supported floating dtypes, including when a newer revision switches the sign. All 67 targeted repository tests passed. An independent scan agreed on the value, observation age, release age, source position, state and missing payloads across 8,569 decisions. I found no remaining correction in scope. [Issue #16](https://github.com/Mani520-sudo/nifty-ai-pro/issues/16) · [Revision 1 finding](https://github.com/Mani520-sudo/nifty-ai-pro/blob/0338ca64f8daa61460d158795cce67572d91b1d0/reviews/RESEARCH-009-r1.md)

## Exact revision and scope

I fetched the current CTS assignment and used the public issue body updated at `2026-12-05T16:09:10Z`. I extracted its single fenced UTF-8 diff, excluding the fences and retaining the final LF. The decoded body contained zero CR characters, so CRLF-to-LF normalization preserved every byte.

| Verified object | Value |
|---|---|
| Detached base | `264a63e10ae6bf389abc321235b15819ef58afe6` |
| candle_features.py blob | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| Revision 2 diff | 13,260 bytes, SHA-256 `ba61e1ec0d17946379264703107a9458b5293f055920589b2b6dbee16b809781` |
| Archived revision 1 diff | SHA-256 `b4440b02cc3f2732107792af8998e48a1d94cb5ea8c338c1e0fcf337b71b5b5d` |

Verified the Git objects with `git rev-parse HEAD` and `git ls-tree HEAD` in a disposable checkout. Both `git apply --check ../issue.diff` and `git apply ../issue.diff` succeeded unedited. The reverse applicability check passed after testing. `git diff --exit-code HEAD` and `git status --short` confirmed exactly two additions, `external_context_features.py` and `tests/test_external_context_features.py`. Only the new test imports the module. The active model schema, existing features, risk and admission code are unchanged.

I compared both applied files with revision 1. The sole implementation change widens an allowed floating scalar directly to binary64. Integer values still follow the exact-integer conversion path. The dtype allowlist, missing-value check, finite-output check, version selection, timestamps and provenance logic are unchanged. The docstring describes the sign guarantee. The test file retains the seven revision 1 methods and adds one sign-bit regression.

## Signed-zero correction

An independent fixture alternated −0.0 and +0.0 across revisions, including an older observation revised after a newer observation had become eligible. The first version was available at one second and a sign-changing revision arrived one nanosecond later. The expected value at each eligible decision was checked against the literal binary64 bit pattern for the selected zero.

- All **180 decision rows** across NumPy float16/32/64, pandas nullable Float32/Float64 and three source orderings had the expected state. Every ready row had the expected zero bits and remapped source position. Decisions at exact release, repeated decisions, the inclusive age limit, and one ns beyond it behaved correctly. Before release and after expiry all four payload fields were missing.
- All **195 prefix comparisons** passed after flipping future values’ zero signs and delaying those releases while preserving their source positions. Earlier values and ages matched bit-for-bit.
- As a separate exhaustive check, all **63,488 finite binary16 encodings** selected at their exact observation/release time matched the binary64 bits obtained by widening with NumPy. Directed cases also covered positive/negative subnormals and maximum finite values in every supported floating dtype. All 15 NaN and positive/negative infinity fixtures across those five dtypes were rejected.
- Signed and unsigned integer limits, UInt64 maximum and halfway cases above 2⁵³ retained their expected round-to-nearest-even outputs. For example, 2⁵³+1 rounded to 2⁵³ and 2⁵³+3 rounded to 2⁵³+4.

## Point-in-time reconstruction and causality

I reran the independent revision 1 scan with a strict zero-mismatch assertion. At each decision it considered every source row whose event and release were both eligible. It ranked the candidates by observation time, then release time. It compared age to the limit using raw Python integer fixture timestamps before computing expected rounded ages from rational differences. It checked the three numeric payloads by their binary64 hexadecimal representations, along with the state, position, missing mask, output schema and decision index.

All **326 calls covering 8,569 decision rows** agreed, comprising 4,457 ready, 2,985 stale and 1,127 not yet available.

- **Version order and cutoff.** Cases included out-of-order releases, tied releases across observations, newer revisions of the same observation and a late revision of an older period. The newest eligible observation kept precedence. An exact-cutoff release was eligible. Moving a release one ns later deferred it. At exact maximum observation age the row was ready, and one ns later it was stale with a missing payload. There was no older-version fallback or selection of a future observation.
- **Time representation.** Crossed s/ms/µs/ns independently for decisions, events and releases, with three rotations of UTC, Kolkata and New York. Tested negative epochs, both ends of the valid signed tick range at all four resolutions, mixed-unit times outside int64 nanoseconds, and maximum ages of zero and 10⁴⁰⁰ seconds. For an event at −(2⁶³−1) seconds released at zero, decisions at zero and +1 ns straddled the age limit despite identical displayed ages when both rows were made eligible.
- **Alignment and validation.** Shuffled 24 seeded randomized streams. Each ready position identified the same original version through the permutation. Duplicate decision times and repeated MultiIndex labels retained their order. Empty decisions and/or sources gave the expected schema. Both inputs compared equal with deep copies. The general harness observed 45 expected rejections, including duplicate event/release pairs with equal or conflicting values, availability before observation, missing or naive timestamps, unordered decisions, bad columns or dtypes, nonfinite values and malformed age limits.
- **Causality and batch behavior.** All 43 decision prefixes matched the full result. At each cut, appending strictly future versions or perturbing future releases and values preserved all earlier outputs, including provenance and numeric bits. An invalid appended version rejected the entire call, even with empty decisions. Prefix invariance was tested on valid inputs.

## Test execution and warnings

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. For each filename below I ran `python -B -W default -m unittest discover -s tests -p '<filename>' -v` from the patched checkout.

| Filename | Passed |
|---|---:|
| test_external_context_features.py | 8 |
| test_candle_features.py | 8 |
| test_candle_patterns.py | 4 |
| test_trend_features.py | 10 |
| test_volatility_features.py | 12 |
| test_regime_features.py | 8 |
| test_multiframe_features.py | 9 |
| test_level_features.py | 8 |

The eight proposed tests emitted no warnings. Existing generic-timedelta deprecations appeared in `test_candle_features.py` line 103, `test_volatility_features.py` lines 75 and 77, `multiframe_features.py` lines 80, 106, 133 and 156, and `test_multiframe_features.py` lines 123 and 156. Independent runs used `PYTHONPATH=review python -B -W default` with `audit.py`, `signed.py` and `bench.py`.

## Synthetic benchmark

The benchmark shuffled source rows from one synthetic series with three versions per period (the final period could be partial). Events occurred every 60 seconds, with releases at offsets of 0, 30 or 60 seconds plus 0–8 seconds of seeded jitter. The age limit was 30 seconds. Decisions spanned 30 seconds before the first event through 180 seconds after the last. Seeds were 16 plus the source and decision counts. The table gives the median of five whole-function calls after one warmup, with garbage collection before timing. Peak traced allocations came from a separate tracemalloc call and exclude prepared input.

| Source versions | Decisions | Median ms | Peak KiB | Ready | Stale | Not yet available |
|---:|---:|---:|---:|---:|---:|---:|
| 75 | 375 | 1.45 | 85.4 | 155 | 212 | 8 |
| 375 | 75 | 1.59 | 97.7 | 34 | 40 | 1 |
| 375 | 375 | 2.42 | 144.0 | 168 | 205 | 2 |
| 4,000 | 20,000 | 27.13 | 3,870.7 | 9,014 | 10,978 | 8 |
| 20,000 | 4,000 | 39.85 | 5,553.8 | 1,775 | 2,224 | 1 |
| 20,000 | 20,000 | 55.21 | 6,406.9 | 8,937 | 11,061 | 2 |

For M versions and D decisions, sorting costs O(M log M), and the subsequent scan takes O(M+D) because each released version advances the cursor once. Total storage is O(M+D) entries for normalized inputs, validation, ordering and outputs. These measurements cover synthetic calls on one runtime.

The review used public source and synthetic inputs. The broader repository suite, real source identity and rights, actual version availability, caller-defined decision cutoffs, real-data admission and empirical predictive usefulness were outside scope. Full Mint acceptance remains separate.
