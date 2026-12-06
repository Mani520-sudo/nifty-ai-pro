# Consolidated independent technical review — owner-attested private inspection

Date: 2026-12-06. This replaces the earlier inaccessible-private-store review request. Review public code and generated fixtures only, in an authorized personal workspace. No private warehouse, account screenshots, market-data API, credentials, evaluator privileges, acquisition, spending, fitting, validation or sealed payload access. Preserve R1/R2 BLOCKED and lifetime accounting UNKNOWN. Do not claim independent private custody authentication.

## Exact candidate
https://github.com/Mani520-sudo/nifty-ai-pro/tree/517ea61cdd17b6eeb61df8e9f9c48f2ac5d81fd1

Review the proposed governance change (architecture/proposals/ADR-OWNER-ATTESTED-PRIVATE-RESEARCH-2026-12-06.md, blob 7d4c629e8bd528fe48b9ce10d772c842e697dfb3), previous R2 report at 593d327e0ff1a0b6d7c2300af7549a21921b4a03, and RETROSPECTIVE_PRODUCTION_INSPECTION_STATUS.md. Owner accepted preparation of the revised approach in chat; local rights attestation has not been given. Review whether the narrower private-inspection evidence standard is appropriate without pretending original custody passed. No provider/legal certification or waiver.

Inspect exact candidate code: retrospective_inspection.py (5a3f5c3b66388be0b1ab2163d9be8d7ba1ca849a), retrospective_storage.py (54436340605c465c3df91350a767e0d100f909f3), retrospective_full_inspection.py (ceda6d759bf233cb60d0d216689dc47af93b1e6d), retrospective_production_inspection.py (66d006ccf2c1f1a6040d7fd11194441ad8bae419), corresponding tests, original warehouse_plan.py/warehouse_fetch.py/warehouse_store.py/pilot_budget.py and pinned reference requirements. Verify exact detached candidate and hashes. Run only the 38 parser/storage/full/production generated-fixture methods once, for example from the candidate root with Python 3.11+:
```
PYTHONPATH=.:tests python -m unittest -v test_retrospective_inspection test_retrospective_storage test_retrospective_full_inspection test_retrospective_production_inspection
```
Do not rerun unrelated previously approved suites solely for this review.

## Technical acceptance checks
Check fixed original fingerprint, exact 120-entry journal and 68 allowed receipts, preflight raw bytes before parse, whole mixed-probe months and validation/sealed/NSE payload exclusion, original schema and temporal checks, exact-price parsing, calendar denominators, local-only counts, reference pins and manifest traversal, root/lock/descriptor ownership and race assumptions, SQLite resource/adversarial risks, failure behavior, and no acquisition/training. Assess the disabled RELEASE_REVIEW_SHA256 gate and explicit future activation, including actual reviewer provenance, exact reviewed code pinning, local owner attestation, secure launcher, and risks of calling private helpers directly. The disabled gate must remain unchanged during review. The real reference directory/permissions are unverified; do not request privilege expansion. Test meaningful adversarial cases with generated data only. Distinguish design acceptance from runtime local evidence.

Return separate dated decisions: AMENDED_GOVERNANCE_DESIGN ACCEPT/CHANGES_REQUIRED/BLOCKED; PRODUCTION_READER ACCEPT/CHANGES_REQUIRED/BLOCKED; synthetic test results with actual commands and environment; exact findings/reproductions and necessary fixes; explicit proposed conditions for local activation. AUTHENTIC_ASOF BLOCKED; INDEPENDENT_CUSTODY UNVERIFIED; LIFETIME_ACCOUNTING UNKNOWN; real inspection and training NOT AUTHORIZED. If any material issue remains, do not approve. Do not assert access to or authenticity of private records. No auto-activation or changes to candidate.

Publish only sanitized technical verdict to review/cts-results as reviews/RETROSPECTIVE-READER-r1.md, with exact candidate commit, date and evidence actually inspected. Verify remote bytes. No private data, secrets or protected digests in report.
