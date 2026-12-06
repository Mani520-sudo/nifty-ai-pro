# Production activation specification — private count-only inspection

Status: DESIGN ONLY / NOT EFFECTIVE. 2026-12-06.
Review baseline: 7a277c81213e74c3f3e88b7091416b7dfa950bb7. Prior successful integrated fixture: 964025e7a4d1bf30573a7c61647fa8554469ea7c. No executable production release is created here.

## 1. Evidence and decision boundaries

The 40-test synthetic integration run and later 16-test reader regression run are operator-reported; the latter's full generated reader namespace rehearsal reported 13 checks true, 34 synthetic sessions and no fixture file changes. See RETROSPECTIVE_MINT_R3_PASS.md. These are not independent execution evidence or real data coverage. Qodo resolved tracked findings in PRs 29–31; it has not issued a production acceptance.

The independent R1 reader report (1699afed4830d9ab4569036e9b66bfc0036ef317, reviews/RETROSPECTIVE-READER-r1.md) conditionally accepted the governance design, required three reader corrections, and explicitly required separate reviewed activation. R2 corrections and subsequent integration need independent acceptance at the exact revised code. Keep earlier custody holds and accounting floor unchanged. No authorization by mere digest, Qodo resolution, or fixture result.

Official policy rechecked 2026-12-06: https://upstox.com/developer/api-documentation/api-usage-policy/ supports private local retention and private ML/backtesting and prohibits giving third parties access. Account-specific and historical entitlement still require owner confirmation. The exact amendment architecture/proposals/ADR-OWNER-ATTESTED-PRIVATE-RESEARCH-2026-12-06.md (blob 7d4c629e8bd528fe48b9ce10d772c842e697dfb3) is pending explicit adoption. No automatic attestation; no private records in GitHub, AI chats or remote review. A yes to proposal preparation does not assert account facts.

## 2. Fixed scope and trusted boundary

- Original evaluator identity (expected UID 997; verify actual account locally), fixed app /var/lib/nifty-evaluator/warehouse-app and existing warehouse-v1 registration, anchor and shared lock. Preserve permissions, original files, and cooperating writer assumptions. No root reader execution, new sudo privileges or general command bridge.
- Fixed 120 Upstox-job metadata inventory; exactly 68 allowed receipt/raw job pairs over 34 ordinary development months, excluding entire Jan 2022 and Apr 2024. No validation, sealed or direct NSE price payload access. Registered denominators 703 retained sessions, 262140 1-minute and 52428 5-minute slots; not observed coverage. Excluded: 40 sessions, 15000 and 3000 slots.
- Fixed root-owned code/bootstrap and interpreter, dependency identity, non-writable ancestors and reviewed SHA-256 release manifest. The root-owned installation location, original reference root and exact runtime identity are unresolved local metadata, not configurable user-supplied overrides. Never use a mutable git checkout as production code. Do not treat Git SHA-1 pins alone as signatures or authorization.
- Owner attestation privately binds exact adoption, plan and reviewed release; owner identity is documentary, not cryptographically established. Validate independent reviewer identity/authority and actual verdict through a separate trusted release process. Bind review bytes, acceptance record, code, runtime and scope. Avoid a circular review/code hash: independent review of disabled core and activation mechanism, then separate review of the final exact activation configuration with approval pins. Nothing in the public repository may activate a local release by itself.

## 3. Proposed selective projection and launch sequence

Do not recursively bind the actual APP directory, warehouse root, sealed/raw tree or development directory. Current _bound() expects a normal app/data/warehouse-v1 and references layout; provide only an exact read-only projection at those fixed child paths, or revise the reader to accept a reviewed descriptor-based narrow interface. Prefer a narrow projection over reimplementing receipt parsing. No code yet implements this projection; review feasibility under actual Bubblewrap/user namespace behavior.

1. A trusted non-root evaluator preflight takes the existing shared lock, verifies original stable ancestor/owner/mode conditions, rejects journal sidecars, checks registration, anchor, fixed engine/reference controls and bounded journal metadata. Rights and review checks happen before opening the protected store. Preflight may read only eligible receipt metadata after the allowed job set is proven. Derive raw object names from validated receipt/index links, not directory enumeration of protected payloads. Do not parse prices on host.
2. Resolve file sources descriptor-relatively, validate regular single-link owner/mode/identity and size with existing read helpers. Pin source descriptors and/or verify mount identity against stable original descriptors; prove actual Bubblewrap source handling and absence of check/use substitution. Retain the shared original lock and descriptors for the entire child run and final recheck. Never stage copies of original prices outside evaluator custody.
3. Construct a fresh mount namespace containing the exact trusted interpreter/stdlib runtime (no unexpected nested mounts), read-only verified code, and only individual required original files: registration, anchor, lock, journal, 12 engine files, pinned reference manifests/reports and validated manifest children, eligible receipts and deduplicated eligible raw objects. Historical final-review text is a presence check only unless separately authenticated. Empty child directories must satisfy the existing reader's effective-owner/mode rules, including 0700 warehouse root. Every mount is accounted for; reject extras, writable mounts, symlinks, ambiguous paths or changed sources. The original lock projection must preserve the same lock inode. No full private tree, account files, home, network, token, device tree or broker order endpoints.
4. Start a fixed reviewed child entry with isolated interpreter, sanitized env, no privileges or capabilities, exact namespaces and mount tree. Perform checks before opening payloads. Existing 13 fixture checks are the baseline, not proof that this new mount topology works. The journal's bounded stderr pipe needs no /dev/null. Ensure actual reference ownership and effective UID semantics hold in the namespace. No fallback to unsandboxed execution.
5. Apply an explicit finite whole-reader memory/CPU/wall/FD/output budget and descendant cleanup, separate from the nested journal limits. The 256 MiB / 4s fixture budget is NOT validated for 68 real batches (raw input total alone can be substantial). Benchmark a generated full-size worst-case fixture first; freeze reviewed caps and verify fail-closed timeout, oversize and process cleanup. No silent resource-limit increases on real observations.
6. Child validates fixed scope and all 68 raw hashes before parsing any prices. Preserve exact integer micro-point representation and source-internal rollup/missing/unexpected classifications. Return only the fixed aggregate count schema through bounded output, no raw exceptions, receipt IDs, paths or prices. Parent validates the report using the production denominator oracle, rechecks original control bytes, lock/source identities and unchanged original custody; withhold all results if any check fails. Private output outside the public repo, restrictive ownership and permissions; aggregate disclosure only where provider terms permit.
7. Even a successful authorized local inspection establishes LOCAL_INTEGRITY and source-internal quality diagnostics, not independent custody, authentic-as-of, lifetime accounting, or permission to fit. Fail closed on unresolved rights or mismatch. No new acquisition allowance, no training, no orders.

## 4. Acceptance tests before activation

Generated fixtures only: verify individual source mount scope and no protected payload path, correct private directory ownership, original lock contention and identity, stable source/path substitution rejection, duplicate raw-object handling, extra mounts, runtime source pin/namespace checks before payload access, exact aggregate report, unchanged originals, worker stderr/output/time caps, full-size resource limits, cleanup after signals, and disabled gate before I/O. Exercise actual target host/evaluator namespace behavior using generated files, without touching originals. Test invalid/expired/missing attestation, wrong review pin or verdict, untrusted runtime and incorrect UID. Independent reviewer must identify remaining limitations and approve exact implemented activation separately. Existing tests need not be rerun repeatedly without changes; one consolidated acceptance run suffices.

## 5. Separate study release

Current study draft is design-only. It has 36 proposed baseline dispatches; existing synthetic row/window caps do not accommodate the proposed chronological study. Before real fitting freeze exact recipe, reviewed price representation, morning mask, budget, lineage, selection, missingness thresholds and calibration, test actual full runner and obtain separate authorization. Historical archive direction scores are not option execution profitability. Keep 2025 validation and 2026 sealed payloads untouched. No investment execution recommendation or profit claim.

## Decision register

- Exact governance adoption: PENDING OWNER DECISION
- Owner rights attestation: UNKNOWN
- Independent reader release acceptance: PENDING
- Production selective projection, trusted bootstrap and activation implementation: NOT IMPLEMENTED
- Full-size generated activation tests: NOT RUN
- Local integrity on originals under new policy: NOT RUN
- Actual historical inspection: NOT AUTHORIZED
- Actual fitting: NOT AUTHORIZED
- Additional acquisitions: 0; incremental spending: INR 0
