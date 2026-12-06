# Independent R4 technical review of the retrospective reader

**CHANGES_REQUIRED.** R4 fixes both false acceptances reported in R3. The fixture permission change and the release manifest also verified. One material issue remains in the count-report validator. It accepted seven generated summaries that contradict the reader's rules. For example, it accepted 702 fully consistent sessions and one disagreement session while claiming that **all 52,428 comparisons disagreed**. The parent and child both use this validator. The finding concerns the integrity of accepted reports. No reader run on candle data was observed to produce these contradictions.

Reviewer: OpenAI Codex, 7 December 2026 IST. I compared detached candidate `74a48035465bf0f957597847589b7c83143bf604` with R3 source `2ffb51135a3c51c9578e36db3cf5ba07b23f5117`, using the R4 instructions at `8088724bd904e84075add4f1fc8fa803ad2d40d0` and the published R3 review at `008f6bc21dde67bf1c8ea1ddeff461073b7a7732`. The diff contains five files: the launcher, its tests, the manifest, the generated fixture builder in the production-inspection test module, and the reader R2 tests. [Exact diff](https://github.com/Mani520-sudo/nifty-ai-pro/compare/2ffb51135a3c51c9578e36db3cf5ba07b23f5117..74a48035465bf0f957597847589b7c83143bf604) · [R4 instructions](https://github.com/Mani520-sudo/nifty-ai-pro/blob/8088724bd904e84075add4f1fc8fa803ad2d40d0/prompts/RETROSPECTIVE_CONSOLIDATED_REVIEW_R4.md) · [R3 review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/008f6bc21dde67bf1c8ea1ddeff461073b7a7732/reviews/RETROSPECTIVE-CONSOLIDATED-r3.md)

| Decision | Verdict | Scope |
|---|---|---|
| PUBLIC_READER_AND_ACTIVATION_CANDIDATE | **CHANGES_REQUIRED** | Remaining contradictions in count-report acceptance |
| INSTALLATION_AND_FINAL_ACTIVATION | **NOT_APPROVED** | Final installed bootstrap and approval, local custody checks and evaluator-specific rehearsal remain outstanding |
| SYNTHETIC_EXECUTION | **FAIL** | Repository regressions passed with the skips below. The independent count checks detected seven false acceptances. |
| Full-size generated rehearsal | **Operator PASS / independent NOT_RUN in R4** | The operator supplied a Mint run on the exact candidate |
| OWNER_RIGHTS | **UNKNOWN** | No account-specific evidence reviewed |
| REAL_INSPECTION | **NOT_AUTHORIZED** | Original data remained outside scope |
| FITTING | **NOT_AUTHORIZED** | No study or training authorization |
| AUTHENTIC_ASOF | **BLOCKED** | Historical authenticity remains unestablished |
| INDEPENDENT_CUSTODY | **UNVERIFIED** | No original custody inspection. Lifetime acquisition accounting remains unknown. |

## What the correction establishes

I loaded each revision's exact launcher and passed identical generated JSON through its `validate_report`. The starting fixture from `tests/test_retrospective_launcher.py` has 703 complete, consistent sessions, 262,140 one-minute slots, 52,428 five-minute slots, all five-minute slots compared, and zero anomalies. Each case starts fresh. All omitted fields retain their starting values.

| Change to the fixture | R3 | R4 | Expected |
|---|---|---|---|
| Compare only 703 five-minute slots with all sessions complete | Accepted | Rejected | Reject |
| Remove one observed one-minute slot and record one missing, with all sessions complete | Accepted | Rejected | Reject |
| Apply the preceding change at five-minute resolution | Accepted | Rejected | Reject |
| Baseline unchanged | Accepted | Accepted | Accept |
| Assign one complete session to disagreement and one differing comparison | Accepted | Accepted | Accept |
| Add one observed, unexpected one-minute candle and one affected closed day | Accepted | Accepted | Accept |
| Assign one session to incomplete, remove one observed minute, record one missing minute and reduce comparisons by 75 | Accepted | Accepted | Accept |

The correction properly counts disagreement sessions as complete for coverage purposes. A candle on a closed day can increase the unexpected count while every scheduled session remains complete. A genuinely incomplete full-length session can remove 75 comparisons even if just one expected minute is missing.

## Remaining count contradictions

For the following seven cases, **both launchers accepted every row**. I also repeated all seven on R4 with the fixed dispatch value of 15 reference children. All seven still passed the validator. The expected outcome was rejection. These examples require only published counts and the reader's definitions. They apply regardless of which eligible dates are short sessions. [Reader's per-session calculation](https://github.com/Mani520-sudo/nifty-ai-pro/blob/74a48035465bf0f957597847589b7c83143bf604/retrospective_inspection.py#L198-L225) · [Candidate validator](https://github.com/Mani520-sudo/nifty-ai-pro/blob/74a48035465bf0f957597847589b7c83143bf604/retrospective_launcher.py#L94-L128)

| Changes from the same baseline | Why the report is impossible |
|---|---|
| Set `closed_days_with_candles=1` alone | Every candle on a closed day is unexpected at its resolution. Both unexpected totals are zero. |
| Add one observed, unexpected one-minute candle alone | There is neither an incomplete scheduled session nor an affected closed day to contain it. |
| Move one consistent session to incomplete and set `compared_5m=52353` | There is no missing or unexpected slot at either resolution to make that session incomplete. |
| Move one consistent session to incomplete, remove one observed minute, record one missing minute, and leave `compared_5m=52428` | The incomplete session has at least one scheduled five-minute slot. None of its slots can be compared. |
| Mark all 703 sessions incomplete, record 703 missing five-minute slots and 51,725 observed, and set `compared_5m=1` | Comparisons occur only on complete sessions. There are none. |
| Move one consistent session to incomplete, record two missing five-minute slots and 52,426 observed, and set `compared_5m=52427` | The comparison count exceeds the number of observed scheduled five-minute slots. |
| Mark 702 sessions consistent and one in disagreement, with `different_5m=52428` | Every consistent session contributes at least one agreement. The report has zero agreements. |

**Required correction.** Enforce the implications available from the existing fields and add negative regressions alongside the valid controls. Specifically:

- Each affected closed day consumes at least one unexpected candle. Each incomplete scheduled session consumes at least one missing or unexpected slot. Those dates are disjoint. The total number of affected dates cannot exceed the combined anomaly counts. Any unexpected candle requires at least one affected date.
- With zero complete sessions, comparisons must be zero. Each incomplete scheduled session excludes at least one five-minute slot from comparison. Each comparison consumes one observed scheduled five-minute bar and five observed scheduled one-minute bars. At each resolution, observed scheduled bars equal scheduled minus missing.
- Each consistent session contributes at least one agreement. Require `compared_5m - different_5m >= complete_consistent_sessions`, alongside the existing check that each disagreement session contributes a difference.

The exact number of comparisons lost to a particular incomplete session depends on its registered windows. The aggregate fields do not identify the date or assign anomalous candles to sessions. A universal deduction of 75 comparisons per incomplete session would reject valid short-session reports. The checks above need neither original observations nor an expanded report schema.

## Independent execution evidence

Linux 6.18.64 x86_64, UID 1000, CPython 3.12.14 (Clang 22.1.3), SQLite 3.53.1. The following commands ran on the pinned R4 checkout with ambient umask 002. Test selections overlap.

```sh
umask 002
PYTHONPATH=.:tests python -B -m unittest -v test_retrospective_launcher test_retrospective_reader_r2
PYTHONPATH=.:tests python -B -m unittest -v test_retrospective_activation_gate test_retrospective_release_preflight test_retrospective_mount_core test_retrospective_projection_plan test_retrospective_reader_r2 test_retrospective_launcher test_retrospective_journal_stderr test_retrospective_qodo_fixes
PYTHONPATH=.:tests python -B -m unittest -v test_retrospective_production_inspection
```

| Run | Actual result | Exit |
|---|---|---:|
| Targeted launcher and reader R2 | 26 run in 1.461 s, 25 passed, 1 skipped | 0 |
| Eight-module regression | 70 run in 2.875 s, 64 passed, 6 skipped | 0 |
| Tests using the changed production-layout fixture | 8 run in 1.277 s, 8 passed | 0 |
| Independent comparison of R3 and R4 validators | 14 paired cases in 0.000973 s, 7 R4 outcomes matched the expected result and 7 failed | 1 |

The targeted skip was the root-owned launcher bundle fixture. The eight-module regression also skipped five root-owned release bundle tests. No disposable root run was performed. To reproduce the independent comparison, load `git show 2ffb51135a3c51c9578e36db3cf5ba07b23f5117:retrospective_launcher.py` as a separate module. From the candidate checkout, use `PYTHONPATH=.:tests python -B` and import `report, enc` from `test_retrospective_launcher`. For each table row apply only the listed changes to a fresh `report()`, then call each revision's `validate_report(enc(d))`. The diagnostic exits 1 for an R4 mismatch with the expected outcomes.

**Fixture permissions.** Under umask 002, the changed setup produced 15 directories at 0700 and 160 regular files at 0600, including the generated fixture root in the directory count. An independent Python fixture check observed umask 002 after successful construction. In a second call I injected an exception into the test builder, observed umask 077 inside it, and verified restoration to 002 on exit. The check exited 0. The repository's new test also ran the generated reader and checked 68 verified receipts and 34 complete, consistent fixture sessions. Only test setup changes the umask. The production custody code is byte-identical to R3.

**Operator evidence.** For this exact candidate, the supplied Mint excerpt reports `SHARED_CORE_GENERATED_ONLY`, `PASS`, 314,568 artificial candles, 703 sessions, unchanged source files, and both inspection and training authorization false. The excerpt includes the final verification marker of a script using `set -euo pipefail`. It omits the full unittest output and exact Mint pass/skip counts. The earlier 69-test attempt with one failure and six skips is distinct from this run. In the independent environment both fixed runtime binaries appeared as UID 65534, mode 0755. R3 had already demonstrated rejection at that guard. I did not repeat the full-size rehearsal or alter the ownership check. [Mint evidence](https://github.com/Mani520-sudo/nifty-ai-pro/blob/8088724bd904e84075add4f1fc8fa803ad2d40d0/RETROSPECTIVE_RELEASE_R4_MINT_EVIDENCE.md)

## Release identity and disabled gates

I independently serialized the exact ten-file inventory and SHA-256 hashes in canonical JSON and compared the result byte for byte with the committed manifest and with `manifest_for_code`. The bootstrap and mount core agreed on the inventory. All ten individual hashes matched. The 1,025-byte manifest SHA-256 is **`bfcb9dc4459ebaae8af58c748ae44708f98284652ef9f3ef905bf63d4f31046b`**. Only the launcher changed among the ten modules. Its SHA-256 is `e50cd395e35496f01054e43cf09f833d1ec9f335adbe39f54bb3dc3ecdbcd59e`. [Candidate manifest](https://github.com/Mani520-sudo/nifty-ai-pro/blob/74a48035465bf0f957597847589b7c83143bf604/architecture/proposals/RETROSPECTIVE_RELEASE_CANDIDATE_MANIFEST.json)

The external bootstrap is byte-identical to R3, Git blob `d9e3bab6e3f7c90dadafe77d25595bf8277244ad`, SHA-256 `e71dc3c44dee0ec490cf9cdf4b73109d5c26867ca626efe71bb6aa0630669f9c`. Its release-manifest and activation pins are both `None`. The legacy unsandboxed inspection path still rejects before I/O with its separate review pin unset. The launcher’s legacy entry also remains disabled. Recompute the manifest after correcting the validator. Final installation review, outstanding root-only tests, generated verification as the intended evaluator, and fresh private owner authorization remain separate gates. This review used only public code and generated fixtures.
