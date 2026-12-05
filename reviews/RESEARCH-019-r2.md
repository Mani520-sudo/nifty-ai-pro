# RESEARCH-019 revision 2 — synthetic dataset contract

**APPROVE** for the exact synthetic dataset patch in issue #26. I reproduced both revision 1 defects on the original bytes, then verified their corrections on revision 2. Distinct valid Unicode keys kept distinct fingerprints, surrogate code points in serialized fields were rejected, and empty opportunity and label indexes retained their populated key types. All **125** requested regression tests passed. I found no remaining blocking defect within the synthetic contract.

## Disposition of the revision 1 findings

| Finding | Reproduction on revision 1 | Independent result on revision 2 |
| --- | --- | --- |
| Unicode fingerprint collision | Two distinct accepted snapshot IDs ending in U+1F600 and the explicit surrogate pair U+D83D U+DE00 yielded the same six feature-side hashes and label hash. Their opportunity keys were disjoint. The X digest was `02800980dc82fda0a6a45cb384265a68f765ff886591745f19958042655fcd23`. | **Closed.** The populated builder accepts the single supplementary character and rejects the surrogate pair. Across 21 pairs of valid snapshot strings, all seven fingerprints differed for each pair. The inputs included composed and decomposed accents, distinct supplementary characters and embedded NUL. The encoder preserved their distinctions. |
| Empty composite-key type drift | On all seven tables, a zero-decision build inferred object levels for the integer keys. Its digest matched an empty slice with the correct integer schema. | **Closed.** Five text key levels have object dtype. Cadence, UTC close ticks, cutoff ticks and, on labels, elapsed horizon have int64 dtype. All 312 typed table comparisons passed, including after `reset_index()`. Each of 630 individual empty key-level dtype substitutions changed the digest. |

I compared zero-, one-, three- and six-row results with the corresponding slices of a six-row build, removing unused MultiIndex levels on the reference slice. This covered 1m and 5m cadences, context disabled, populated or typed empty, and labels enabled or absent. Each comparison checked ordered keys, names, all level and payload dtypes, values, reset-index schema and recomputed digest. [Revision 1 findings](https://github.com/Mani520-sudo/nifty-ai-pro/blob/1597c623979a941df5a7ad54f60cd7c888f91b51/reviews/RESEARCH-019-r1.md)

### Fingerprint encoding and its limits

I constructed the following version-2 byte stream independently of the implementation. Each line is strict UTF-8, terminated by one LF, including the last line. It exercises non-ASCII header and key text, two index-level dtypes, signed zero and nested, typed values.

```jsonl
["synthetic-window-dataset-v2",["clé","n"],["dtype('O')","dtype('int64')"],[["f","dtype('float64')"],["v","dtype('O')"]]]
[["tuple",[["str","😀"],["int","7"]]],[["float64","-0x0.0p+0"],["tuple",[["str","𐐀"],["bool",true],["int","1"],["missing"]]]]]
```

SHA-256 of those bytes matched `table_digest` at `1e4da33462fc3d467f76254dfba3bbca2cf8c6113a9759d30f9d150eaaf6d294`. The header alone, including its LF, matched the corresponding empty-table digest at `05d5bae8ef2fe6c9b7390311fb8d974317e84f8b6875eb2a3bb229cc458568ac`.

- All 32 direct invalid-text cases rejected lone high or low surrogates, paired surrogates and malformed sequences in serialized keys, cells, nested tuples, column names and index names. These included malformed headers on empty tables. Ten further public-builder cases rejected invalid serialized snapshot/source/instrument keys, version IDs and local decision IDs. Ordinary supplementary text survived both entry points.
- Six scalar distinction checks covered positive/negative zero, bool/integer, string/integer, float/integer and tuple contents or order. Five further changes to row order, column order, column name, dtype or index name changed the digest. None, pandas NA/NaT and numeric NaN normalized in an object column. Equal aware instants expressed in different time zones produced the same scalar encoding. All seven fingerprints reproduced in separate interpreter processes with hash seeds 7 and 991.
- **An empty hash identifies its serialized header.** An empty build with a different snapshot declaration, source and outcome horizon produced the same per-table hashes when its headers matched. The retained envelope can even contain a surrogate in a declared snapshot string if no row serializes it. This is consistent with strict UTF-8 for *serialized* strings. The header covers version, index names and level dtypes, and ordered payload names and dtypes. It does not encode unused level values, absent row keys, caller index labels or every declaration in the envelope. Compare those separately when interpreting empty batches.
- Stored hashes describe build-time contents. Editing a decision-provenance cell changed its recomputed hash while the stored value and the unrelated X and label hashes stayed intact. Binding specs, eligibility, source evidence and label evaluation vintage requires a separate run manifest. A caller-declared namespace and SHA-256 table fingerprints confer no signature, source authentication or admission authority.

## Dataset seam

I reused the independent revision 1 seam and boundary drivers, updating the expected dataset version to v2. They call the public feature and P2 builders separately for reference, reconstruct keys from fixture inputs, and check a separately enumerated ordered predictor allowlist. This targets the new boundary without repeating feature-formula reviews.

| Check | Observed result |
| --- | --- |
| Feature and outcome parity | Across **136 builds**, all **816 feature-side table comparisons** (1,620 opportunity rows) and **64 P2 table comparisons** (984 label rows) matched. The six feature-side tables were X, decisions, trend, volatility, regime and multiframe provenance. Optional outcomes stayed in their separate ledger. |
| Opportunity and label keys | Recovered snapshot, source, instrument, session day, registered opening, cadence and exact UTC nanosecond close/cutoff from the original inputs. Only label keys appended elapsed horizon. Changing the cutoff by one nanosecond changed identity. Eight datasets using repeated local IDs yielded 28 disjoint namespace-pair checks and a checked concatenation of 48 rows. Distinct horizons separated label keys while preserving feature hashes. |
| Schedules, missingness and context | Both cadences covered a regular prefix, both full March 2 split windows and the November 1 evening window on generated 2024 fixtures. Partial and empty decisions retained the full registered opportunity count. Disabled context yielded 68 predictors (51 float64, 8 nullable boolean, 9 Python-backed nullable string). Enabled context, including typed-empty context, added three float64 predictors. Gaps, unavailable bars, staleness and revised context preserved their typed values and provenance. No timestamps, IDs, availability labels or outcome fields entered predictor columns. |
| Causality | All 64 six-table prefix/future comparisons matched on keys and payloads. They covered empty and full prefixes, dropping unseen inputs, changing future prices or IDs, and context revision/reordering. Moving a bar release one nanosecond past equality removed its ID from the applicable cutoff's history. Across eight window/cadence combinations, earlier, later and omitted P2 evaluation preserved all six feature-side hashes while later evaluation changed label contents and their hash. |
| Decimal and input contract | Six exact Decimal cases round-tripped without rescaling, including a fraction, a large representable integer, maximum finite binary64 and minimum positive subnormal. All 84 invalid or mixed-scalar cases rejected across the four OHLC fields, including inexact decimals, underflow to zero, overflow, nonfinite and nonpositive values, and malformed future rows with empty decisions. Exact Decimal and equivalent represented-numeric inputs produced the same tables. Already-rounded numeric inputs cannot disclose distinctions lost before entry. |
| Rejections and ownership | Five invalid representation modes, five invalid schema mode flags, two lossy numeric closes and 22 admission cases rejected. Cases included missing or impossible releases, bad synthetic declarations, wrong partition, duplicate versions or decisions, invalid grid and unpaired context. Seven independent index renames and 21 pairs of level arrays confirmed isolation on populated results. Input frames and original local labels were preserved. Renaming local IDs changed only the decisions hash. |

The builder handles one window/configuration per call. Relabelling local decisions, changing the levels lookback or changing the fold can leave identical opportunity keys. All three overlap cases rejected under checked concatenation. For disjoint windows, any future combiner must also verify compatible predictor schema, units, representation, family parameters, partition and outcome conventions. The same horizon does not identify a deadline or evaluation vintage.

## Exact artifacts and execution

The inbox commit was `e757c34fae6e58b8e91a5e520232d84fd2716d06`. I extracted the sole fenced diff from issue #26 (updated 2026-12-05 at 18:03:12 UTC), normalized CRLF to LF and retained the final LF. The **22,410 UTF-8 bytes** have SHA-256 `88f652b5f63e567a947d3721664783ba548e0616c31b4f869bab330dbe3bc87d`. On a disposable detached checkout of the base, `git apply --check ../issue.diff`, `git apply ../issue.diff` and the reverse applicability check succeeded. Only the two proposed additions appeared in the working tree. [Issue and patch](https://github.com/Mani520-sudo/nifty-ai-pro/issues/26)

| Verified object | Git identity |
| --- | --- |
| Research base | `1d321f4a3382dd94b2c1af982bd9fe6c4e23664f` |
| `research_multiframe_integration.py` | `57fcae7ca6b3eb32d973ffaeacc8cdabf0ae1ec4` |
| `research_outcomes.py` | `cb5ccbaac17c80e060dcc56d94e3c99fa4bf17de` |
| `research_integration.py` | `7f54e3dd2f306118ccb07fbee4df9b74033234f3` |
| `candle_features.py` | `dbe9bd3feb15762c8fdc5f0cedd0c024e438f731` |
| `requirements.lock` | `60ad86b4a02427ba2c27d26e69b9c079164d7caa` |
| RESEARCH-018 / RESEARCH-019 r1 report blobs | `f3c9113a2d2b8edb1f04a7f313e4a849788e4ec5` / `cb49d58c31dc145c780830e767cd273afc03f83d` |
| Added `research_dataset.py` | `1863417bf8cd3ee3db9b297e3291d0550613335f` |
| Added `tests/test_research_dataset.py` | `72e5398546b74681c2bb08531fb3bb6fb61eb400` |

For the revision comparison I verified the original patch SHA-256 `c6585934ed27b60fb22d73de289a1c45239c6ea493c3f94384a8a8fa19df2bdb` and its implementation/test blobs `8986030e0691f68052d0f413187f50075c3ab4c6` and `0b484a54e1b0d295ed8058dc6842d674b8608c49`. Direct diff showed changes confined to the dataset version, typed index construction at the two call sites, fingerprint text encoding, header schema, documentation and two added tests. The original six proposed tests were retained. I found no unrelated change.

With the locked interpreter, I ran the requested suite **once on revision 2**:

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

**125 passed in 12.715 seconds** (8 proposed and 117 prior), zero failures, errors or skips. With repeated warnings enabled, there were 17,740 NumPy generic-timedelta deprecations. Of these, 17,733 came from the inherited multiframe helper at lines 86, 113, 161 and 187. Existing tests emitted the other seven. Neither proposed file originated a warning. Runtime was Linux 6.18.64, CPython 3.12.14, pandas 2.3.3 and NumPy 2.5.5. All eleven installed distributions matched the research lock.

The independent driver commands were `PYTHONPATH=audit:audit/tests python hash19.py` against revision 1, then `PYTHONPATH=audit:audit/tests python <driver>` for `seam.py`, `boundary19.py`, `targets.py` and `extra19.py` against revision 2. I ran `extra19.py` in separate processes with the two hash seeds. Only this Markdown report is part of publication.

**Scope of approval.** The evidence supports the synthetic dataset contract at the listed blobs. Real-data training and source admission remain blocked on the missing original artifacts, authenticated historical version releases, rights and custodial evidence identified in RESEARCH-018. [Consolidated readiness audit](https://github.com/Mani520-sudo/nifty-ai-pro/blob/330a834bd1fa23b541dcc0d1c0474e9a4c03616d/reviews/RESEARCH-018-r1.md)
