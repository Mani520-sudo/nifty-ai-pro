# RESEARCH-019 revision 1 — synthetic dataset contract

**CHANGES REQUIRED.** Two defects affect the new dataset boundary. Distinct accepted snapshot IDs can produce identical fingerprints for every feature, provenance and label table. Empty results also lose the integer types of their composite key fields. All 123 proposed and prior regression tests passed. Independent comparisons found no discrepancy in the feature payloads or P2 outcomes after rekeying.

## Findings and acceptance criteria

### 1. Distinct admitted strings serialize to identical fingerprint bytes

`research_dataset.py:133–139` encodes each record with `json.dumps(..., ensure_ascii=True)`. Python accepts both one supplementary Unicode code point and a string containing its two surrogate code points. The JSON encoder escapes both as the same pair. The synthetic ID validator admits both. This happens before hashing.

I built two ordinary two-decision datasets with the same bars, specifications, cutoff and one-minute outcome. The only change was the snapshot ID. The two input expressions were:

```python
"synthetic:" + chr(0x1F600)
"synthetic:" + chr(0xD83D) + chr(0xDE00)
```

Their opportunity-key sets were disjoint. Concatenation with `verify_integrity=True` retained all four rows. Nevertheless, all **six feature-side hashes and the label hash matched**. Both X digests were `02800980dc82fda0a6a45cb384265a68f765ff886591745f19958042655fcd23`, and both label digests were `06ba73762151524edf207a9cdb817fa00296c699b2a2ff0f7df6be95e5181b1f`. Changing a provenance cell between the same two strings also went undetected on recomputation. Neither the key comparison nor SHA-256 caused this failure.

**Correction.** Define the supported text domain and enforce it consistently for keys, text payloads, nested dependency tuples and header strings. One small fix is to require strictly UTF-8-encodable text and reject surrogate code points before fingerprinting. Keep ordinary supplementary characters valid. Alternatively, use an encoding that preserves every admitted Python code point distinctly. Add regression cases through the public builder and digest function for both snapshot keys and an ID in provenance. Success means different accepted values produce different canonical bytes, or the unsupported representation fails clearly. Retain existing distinctions for signed zero, scalar type and order.

### 2. An empty prefix changes the composite-key schema

`research_dataset.py:194–197` and `:220–222` infer the opportunity and label indexes from lists of tuples. Given an empty list, pandas creates every level as `object`. In a populated dataset, `native_minutes`, `bar_close_ns`, `cutoff_ns` and the label's `horizon_minutes` are `int64`.

I compared a zero-decision build with the zero-row slice of an otherwise identical labelled two-decision build. **All seven tables had different index-level dtypes**. The difference persisted after removing unused levels and when exposing keys via `reset_index()`. Predictor and payload column dtypes were correct. The empty frames had identical digests because the header records index names and column dtypes but omits index-level dtypes. A downstream schema check or writer inferring its schema from the first empty batch therefore sees the wrong key types.

**Correction.** Construct both kinds of index from explicitly typed arrays for all cardinalities. Test empty, prefix and populated outputs with and without context and labels. Compare index names, ordered level dtypes, key values and `reset_index()` dtypes across the six feature-side tables and the label ledger. Validate the key schema before computing a fingerprint, or encode its dtypes in a versioned digest format if the fingerprint is intended to cover it.

## Exact artifacts and execution

I fetched the review inbox at `9561f62c44031dd4b1cf9182fe87961592302663` and read issue #26, updated 2026-12-05 at 17:54:46 UTC. I extracted the sole fenced diff, normalized CRLF to LF, retained the terminating LF and encoded as UTF-8. It measured **17,657 bytes**, SHA-256 `c6585934ed27b60fb22d73de289a1c45239c6ea493c3f94384a8a8fa19df2bdb`. In a disposable detached checkout, `git apply --check ../issue.diff` and `git apply ../issue.diff` succeeded without edits. The reverse applicability check also passed. The only working-tree additions were the two candidate files listed below. [Issue and patch](https://github.com/Mani520-sudo/nifty-ai-pro/issues/26) · [Consolidated engine audit](https://github.com/Mani520-sudo/nifty-ai-pro/blob/330a834bd1fa23b541dcc0d1c0474e9a4c03616d/reviews/RESEARCH-018-r1.md)

| Object | Verified Git identity |
| --- | --- |
| Research base commit | `1d321f4a3382dd94b2c1af982bd9fe6c4e23664f` |
| `research_multiframe_integration.py` | `57fcae7ca6b3eb32d973ffaeacc8cdabf0ae1ec4` |
| `research_outcomes.py` | `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| `research_integration.py` | `7f54e3dd2f306118ccb07fbee4df9b74033234f3` |
| `candle_features.py` | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| `requirements.lock` | `60ad86b4a02427ba2c27d26e69b9c079164d7caa` |
| RESEARCH-018 report blob | `f3c9113a2d2b8edb1f04a7f313e4a849788e4ec5` |
| Added `research_dataset.py` | `8986030e0691f68052d0f413187f50075c3ab4c6` |
| Added `tests/test_research_dataset.py` | `0b484a54e1b0d295ed8058dc6842d674b8608c49` |

The environment was Linux 6.18.64 x86_64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All eleven installed dependency versions matched the research lock. I ran the complete regression suite **once**, from the patched checkout with the locked interpreter:

```sh
PYTHONPATH=.:tests PYTHONWARNINGS=always python -m unittest -v \
  test_research_dataset test_research_multiframe_integration \
  test_research_regime_integration test_research_volatility_integration \
  test_research_trend_integration test_research_shape_integration \
  test_research_outcomes test_research_integration test_candle_features \
  test_candle_patterns test_trend_features test_volatility_features \
  test_regime_features test_multiframe_features test_level_features \
  test_external_context_features
```

**123 passed in 10.569 s** (6 proposed and 117 prior), zero failures, errors or skips. With repeated warnings enabled, there were 17,226 NumPy generic-timedelta deprecations. Of these, 17,219 arose in the inherited multiframe helper at lines 86, 113, 161 and 187. Seven came from existing candle, volatility and multiframe tests. Neither proposed file originated a warning.

## Independent contract checks

The independent drivers used generated fixtures only. From the parent of the disposable checkout I ran `PYTHONPATH=audit:audit/tests python <driver>` for `seam19.py`, `boundary19.py`, `hash19.py` and `extra19.py`. I ran the last small fingerprint probe under `PYTHONHASHSEED=7` and `991`. All counts below are from the completed checks. I separately assessed typed indexes and logical key/value parity so that the empty-index failure remained visible.

- **Parity and denominator.** Across 136 builds, 1,620 feature rows and 984 label rows, I compared 816 feature-side tables and 64 label tables to independently invoked multiframe and P2 builders on the same inputs. I constructed expected keys from original UTC ticks and the supplied namespace, source, instrument, session date, registered opening and native cadence, appending elapsed horizon only for labels. The ordered keys, original local labels, payload values, dtypes, parameters and schedule counts matched. Empty and partial prefixes retained the full registered window's scheduled count. Input frames matched retained copies.
- **Coverage and schema.** Fixtures used both cadences, an ordinary 2024-04-09 prefix, both full 2024-03-02 split windows and the full 2024-11-01 evening window. They included a gap, delayed bar, equality/one-nanosecond-late release, mixed timezone and timestamp resolutions, repeated caller index labels, and optional context disabled, enabled, stale, revised or typed empty. I compared the actual ordered predictor names with a separately written allowlist. Disabled context yielded 51 float64, 8 nullable boolean and 9 Python-backed nullable string columns (68 total). Enabled context added three float64 columns (71 total). All-missing bars preserved missing numeric, boolean and string values. Market descriptors stayed in X, and release/availability states, IDs, timestamps and outcomes stayed in their own tables or key index.
- **Causality.** In 64 six-table comparisons, feature keys and payloads through a cutoff matched after dropping unseen data, perturbing future prices and IDs, and reordering or revising context. Corresponding prefix fingerprints matched between truncated and perturbed inputs. At each of eight window/cadence combinations, switching among no P2, earlier evaluation and later evaluation preserved all six feature-side hashes while later evaluation changed the label hash. The no-outcome result returned both label fields as absent. Moving one release one nanosecond past equality removed that bar from the applicable trend history. The approved builders supplied all formula values in these parity checks.
- **Key namespaces and aggregation.** Eight synthetic datasets with reused local IDs yielded 28 pairwise-disjoint key-set comparisons across namespace, source, instrument, cutoff shifted by one nanosecond, cadence and registered window. Checked concatenation retained 48 rows. Changing horizon separated label keys and preserved feature hashes. Renaming local decision IDs changed only the decision-provenance fingerprint. Repeated original caller index labels survived separately. Changing only local IDs, lookback or fold left opportunity keys overlapping and checked concatenation rejected all three overlaps. The API produces one window at a time. A future combiner must explicitly reject duplicate keys and verify compatible context, units, feature/helper specs, release and outcome conventions even for disjoint keys. A horizon alone does not identify an evaluation vintage or deadline.
- **Admission and Decimal boundaries.** Six exact Decimal cases round-tripped to the same represented values, including 0.125, a large exact integer, maximum finite binary64, minimum normal and minimum positive subnormal. I rejected 84 inexact, mixed-scalar, nonfinite or nonpositive cases across the four OHLC columns, including on unrequested future rows. These covered overflow, positive underflow to zero, 0.1, adjacent warehouse-style decimals and an integer just above the exact binary64 boundary. Exact fractional Decimal and equivalent represented-numeric inputs produced identical feature and label hashes while preserving their distinct representation declarations. Two unequal Decimals already rounded to the same float before entry yielded indistinguishable numeric-mode data. The API cannot recover precision already lost. Two inherited lossy numeric-close probes, five invalid representation modes, five invalid context-mode flags and 22 invalid admission cases rejected. The latter included missing or impossible releases, duplicate version IDs, invalid scheduled decisions, non-synthetic identifiers, wrong release basis or partition, and unpaired context.
- **Fingerprint and ownership controls.** A hand-constructed canonical byte stream covering nested tuples, integer, boolean, string, missingness and signed zero matched SHA-256 `e1838cff916a7fdba1dfb5c8acc9aa83afdff8a12ef39879a6c3da69c82eb5b1`. Thirteen positive distinction checks covered signed zero, row/column order, column dtype, key naming and typed values. Five missing-value probes normalized as documented; equivalent aware instants matched and a one-nanosecond change differed. Unsupported list, naive timestamp and infinite float rejected. All seven fingerprints reproduced across both process seeds. Seven independent index renames and 21 pairwise index-level storage checks showed isolation on populated output. Renaming the retained original index left the caller's index intact. After an ordinary X value edit, recomputing its digest detected the change while the stored hash stayed at its build-time value. The two findings above identify exceptions to the intended integrity and schema guarantees.

**Scope.** A `synthetic:` prefix is a caller declaration. A table hash covers the table's encoded contents and logical keys under this schema. It does not bind every parameter, fold, original caller index, price representation or evaluation policy, and it cannot establish signer identity, rights, original release evidence or current immutability. A future run manifest must bind those facts separately. Actual training and source admission remain blocked on the custodial, original-artifact and release-evidence gates recorded in RESEARCH-018. Only review Markdown was prepared for publication.
