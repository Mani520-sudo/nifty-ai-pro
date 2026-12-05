# RESEARCH-009 revision 1 · Independent review

**CHANGES REQUIRED.** The selector chose the correct observation version, state, provenance and ages in all 8,569 independently evaluated decision rows. One value-conversion defect remains. An eligible source value of `-0.0` is emitted as `+0.0` for every supported floating dtype. All seven proposed tests and 59 related regression tests passed. [Reviewed proposal, issue #16](https://github.com/Mani520-sudo/nifty-ai-pro/issues/16)

## Required correction · Preserve the sign of a selected floating zero

At `external_context_features.py:72`, the selector calls `float(exact_price(x, kind))`. For floating inputs the dependency converts the scalar to a Fraction, which has a single representation of zero. Converting back to float64 therefore drops the sign bit. Negative zero is already exactly representable in float64. Selecting it requires no arithmetic on the source value.

```python
import numpy as np
import pandas as pd
from external_context_features import external_asof

t = pd.Series(pd.to_datetime([0], unit="s", utc=True))
o = pd.DataFrame({"observation_time": t, "available_at": t, "value": [-0.0]})
out = external_asof(t, o, max_age_seconds=0)

assert out.context_state.iat[0] == "ready"
assert np.signbit(o.value.iat[0])
assert np.signbit(out.context_value.iat[0])  # fails on revision 1
```

I reproduced the change from `-0x0.0p+0` to `0x0.0p+0` for NumPy float16/32/64 and pandas nullable Float32/Float64. Numeric equality hides this difference. The selected source row, both ages and all three states remain correct. Preserve the source scalar’s sign during float64 conversion and retain the existing dtype, missing-value and finiteness checks. Add a regression that tests the sign bit of both zeros for all five floating dtypes. The public numeric selector can make this correction locally without changing the shared OHLC helper.

## Revision and scope

Fetched the current CTS assignment and the public issue body updated at `2026-12-05T16:04:05Z`. Extracted exactly one fenced UTF-8 diff, excluding the fences and retaining the final LF. The decoded body contained zero CR characters, so CRLF-to-LF normalization left the bytes unchanged.

| Verified artifact | Value |
|---|---|
| Detached base | `264a63e10ae6bf389abc321235b15819ef58afe6` |
| candle_features.py blob | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| Issue diff | 11,830 bytes, SHA-256 `b4440b02cc3f2732107792af8998e48a1d94cb5ea8c338c1e0fcf337b71b5b5d` |

Verified the base and blob with `git rev-parse HEAD` and `git ls-tree HEAD` in a disposable checkout. Both `git apply --check ../issue.diff` and `git apply ../issue.diff` succeeded. After testing, `git apply --reverse --check ../issue.diff` and `git diff --exit-code HEAD` passed. Status showed exactly two additions, `external_context_features.py` and `tests/test_external_context_features.py`. Only the new test imports the selector. Existing features, active model schema, risk and admission code have no changes.

## Independent reconstruction and causality

The oracle retained the raw fixture times as Python integers. For each decision it scanned every source row, required both observation and release times to be at or before the cutoff, and took the maximum (observation time, release time) pair. It compared observation age with the exact integer limit before converting either age to seconds. It computed expected ages from rational differences and compared emitted binary64 values by their hexadecimal representations. This independently checks the implementation’s sorted, incremental selection.

Across **326 scan calls and 8,569 decision rows**, the expected states were 4,457 ready, 2,985 stale and 1,127 not yet available. All states, positions, age values and missing masks agreed. The five source-value sign changes above were the only mismatches.

- **Version ranking.** Tested shuffled releases, a newer revision of the same observation, ties in release time across observations, and a late revision of an older period. The newer period retained precedence. Before the first eligible release all four payload fields were missing. After expiry those fields were also missing and the state was stale, including when an older observation had been revised recently. Future observations could never enter a decision. Inputs that claimed availability before observation were rejected.
- **Cutoff precision.** A version qualified at exact release equality and remained usable at exact maximum age. Moving the release or the age across its boundary by one ns changed the result. Maximum age zero required zero observation age. At observation time −(2⁶³−1) seconds and release time zero, decisions at 0 and +1 ns produced ready and stale at the age limit of 2⁶³−1 seconds. With a larger limit, both were ready and their displayed ages rounded to the same float64. Eligibility therefore survived a distinction the displayed ages could not express.
- **Times and scalar types.** Crossed s/ms/µs/ns independently for decision, observation and release (64 unit combinations), rotating UTC, Kolkata and New York across the three inputs. Exercised negative epoch times, the earliest valid and latest signed ticks in each unit, gaps spanning both endpoints and mixed-unit ages outside int64 nanoseconds. A maximum age of 10⁴⁰⁰ worked. Tested signed and unsigned integer dtypes at 8/16/32/64 bits including nullable forms, large-integer halfway rounding, UInt64 maximum, positive/negative subnormals and maximum floats. Both zero signs were tested separately.
- **Provenance and alignment.** Twenty-four seeded randomized streams contained repeated observations and irregular releases. Reshuffling each source frame preserved the states, ages and values. Every ready position mapped back through the permutation to the same original version. Duplicate decisions and repeated MultiIndex labels retained their order. Empty decisions, empty sources and both empty preserved the declared schema, including nullable Int64 positions and Python-backed string states. Deep copies of both inputs remained equal after selection.
- **Future independence.** Across all 43 cuts of an adversarial decision sequence, each prefix matched the corresponding full result. At every cut I appended two future releases, including an older-period revision, and separately changed values and release times of future versions while preserving existing row positions. All 43 append and 43 perturbation checks preserved the earlier outputs, including the numeric bits.
- **Whole-input validation.** Observed 45 expected ValueError rejections, including duplicate version pairs with equal and conflicting values, malformed or unordered decisions, missing/naive timestamps, duplicate/missing columns, Boolean, object, complex or nonfinite values, unsupported types and invalid age limits. Appending an invalid future observation rejected the whole call, even for an empty decision series. Valid-input prefix causality applies after batch validation.

## Test execution and warnings

Linux x86-64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. For each filename below, I ran `python -B -W default -m unittest discover -s tests -p '<filename>' -v` in the patched checkout.

| Filename | Passed |
|---|---:|
| test_external_context_features.py | 7 |
| test_candle_features.py | 8 |
| test_candle_patterns.py | 4 |
| test_trend_features.py | 10 |
| test_volatility_features.py | 12 |
| test_regime_features.py | 8 |
| test_multiframe_features.py | 9 |
| test_level_features.py | 8 |

The proposed tests emitted no warnings. Existing NumPy generic-timedelta deprecations appeared in `test_candle_features.py` line 103, `test_volatility_features.py` lines 75 and 77, `multiframe_features.py` lines 80, 106, 133 and 156, and `test_multiframe_features.py` lines 123 and 156. The independent scan and benchmark used `PYTHONPATH=review python -B -W default audit.py` and `PYTHONPATH=review python -B -W default bench.py` from the disposable workspace.

## Synthetic benchmark

Timed the entire selector on shuffled observations with three versions per synthetic period (the final period could be partial). Observation periods were 60 seconds apart. Version releases occurred at 0, 30 or 60 seconds after observation plus seeded integer jitter of 0–8 seconds. Decisions spanned 30 seconds before the first period through 180 seconds after the last, with maximum age 30 seconds. All configurations produced all three states. Seeds were 16 plus the two input counts. Each configuration had one warmup, five timed calls with garbage collection before timing, and a separate tracemalloc peak measurement excluding prepared inputs.

| Source versions | Decisions | Median ms | Peak KiB | Ready | Stale | Not yet available |
|---:|---:|---:|---:|---:|---:|---:|
| 75 | 375 | 1.83 | 85.5 | 155 | 212 | 8 |
| 375 | 75 | 2.19 | 97.7 | 34 | 40 | 1 |
| 375 | 375 | 2.50 | 144.0 | 168 | 205 | 2 |
| 4,000 | 20,000 | 32.73 | 3,870.7 | 9,014 | 10,978 | 8 |
| 20,000 | 4,000 | 63.43 | 5,553.8 | 1,775 | 2,224 | 1 |
| 20,000 | 20,000 | 94.04 | 6,407.0 | 8,937 | 11,061 | 2 |

For M source versions and D decisions, sorting costs O(M log M). The cursor visits each released version once, and the decision loop costs O(M+D) after sorting. The arrays, duplicate-pair set, sort order and outputs use O(M+D) entries. These measurements describe one synthetic runtime.

This review used public source and synthetic inputs. The broader repository suite, source identity and rights, actual version availability, caller-provided decision cutoffs, real-data admission and predictive performance were outside scope. Full Mint acceptance remains separate.
