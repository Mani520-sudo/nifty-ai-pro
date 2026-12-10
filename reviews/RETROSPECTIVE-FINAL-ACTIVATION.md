# R8 final activation review

**Final activation mechanism — ACCEPT, conditional on the local checks below.** The release administrator may bind this decision to the exact R8 bundle for private, local, counts-only historical inspection. Keep launches inhibited until every local condition passes. This review did not activate the evaluator or inspect original holdings.

| Decision | Finding |
|---|---|
| Actual Mint installed state | LOCAL CONFIRMATION REQUIRED. The operator reported a disabled installation. The reviewer has no independent observation of that filesystem. |
| Owner rights and permission | DOCUMENTARY, PRIVATE. A fresh, truthful, locally authenticated account-holder statement is required for this specific inspection. |
| Actual holdings integrity | NOT_RUN |
| Independent historical custody | UNVERIFIED |
| Authentic historical as-of use | BLOCKED |
| Lifetime acquisition accounting | UNKNOWN |
| Model fitting | SEPARATELY GATED by actual data admission and the study protocol. Even separate owner permission to fit gives this launcher no fitting authority. |

## What was verified

I read the exact external bootstrap and compared the ten release members, manifest and bootstrap as Git objects across R8 candidate `8b09e3aeae27b43c69114dcd60fffa855a187fcb`, preflight evidence `424f0a5289d74527640a14581d751fe2affe1cff` and instruction head `3ef830a67bff7d4c866fb995775d913967b41e53`. All twelve files were byte-identical across the three commits. The ten member hashes matched, canonical reserialization reproduced the 1,025-byte manifest, and static parsing confirmed one top-level assignment to None for each activation pin. The decision adopts governance blob `7d4c629e8bd528fe48b9ce10d772c842e697dfb3` with the historical limitations above.

The fixed entry requires the installed bootstrap pathname and no arguments. Authorization checks isolated interpreter flags, environment, evaluator UID, root-controlled approval and review, the separately provisioned fresh owner record, and the executable hashes. It verifies the exact installed release before importing the mount core and dispatching with fixed references, plan and charge inputs. The release directory must stay root-controlled and stable through import. The administrator must independently enforce the GID/group set and exact launcher environment. Hash equality establishes byte identity. The administrator authenticates the review decision and the rights statement separately. [Bootstrap at R8](https://github.com/Mani520-sudo/nifty-ai-pro/blob/8b09e3aeae27b43c69114dcd60fffa855a187fcb/retrospective_release_preflight.py)

I reused the independent disabled-reader ACCEPT at `f4a77e6bf26618c10a6b6cb6fd9ffd2ff56a6c31`, including its normal-umask 107 passes, six root-fixture skips, parsed-candle checks and documented fixture limitation. Supplementary evidence records six extracted root-fixture methods passing without skips in 0.024 s. They covered exact bytes, duplicate and missing keys, unexpected entries and unsafe modes, symlinks and hard links, wrong pins and changed code, and the launcher bundle verifier. Full-file Actions run 47899787089 was still queued with no conclusion when checked. The Mint operator separately reported a generated rehearsal under UID 997/GID 986 with 314,568 artificial candles, 703 sessions, unchanged sources and both authorization flags false. The operator also reported ten installed modules, the manifest and disabled bootstrap, 15 reference children and six documents, and no approval or owner record. I did not rerun research, training or fixtures. [Independent R8 review](https://github.com/Mani520-sudo/nifty-ai-pro/blob/f4a77e6bf26618c10a6b6cb6fd9ffd2ff56a6c31/reviews/RETROSPECTIVE-CONSOLIDATED-r8.md) · [Root excerpts](https://github.com/Mani520-sudo/nifty-ai-pro/blob/424f0a5289d74527640a14581d751fe2affe1cff/RETROSPECTIVE_R8_ROOT_FIXTURE_EXTRACT_EVIDENCE.md) · [CI run](https://github.com/Mani520-sudo/nifty-ai-pro/actions/runs/47899787089)

I accept this combined evidence for the mechanism. The outstanding deployment invariant is that the actual evaluator sees the accepted bytes, permissions, runtime and private controls at the fixed paths through launch. Full-file CI could not establish that invariant. The read-only checks below address it directly. I did not inspect the operator's installer, reported SHA-256 `0ff1c4c19d4ee415a79b580599246ef794de681e3dac378e8a858b9e3d688b33`. Its reported success is insufficient by itself. No repeat rehearsal or additional review round is required for this unchanged release when all local checks pass. [Disabled installation](https://github.com/Mani520-sudo/nifty-ai-pro/blob/424f0a5289d74527640a14581d751fe2affe1cff/RETROSPECTIVE_R8_DISABLED_INSTALLATION_RESULT.md) · [Evaluator rehearsal](https://github.com/Mani520-sudo/nifty-ai-pro/blob/424f0a5289d74527640a14581d751fe2affe1cff/RETROSPECTIVE_R8_EVALUATOR_REHEARSAL_RESULT.md)

## Reproduce the three public activation artifacts

As an unprivileged user, export these two blobs into a new private working directory. Use binary-safe Git output with no editor, filters, newline conversion or command substitution. Export `<authenticated-results-commit>:reviews/RETROSPECTIVE-FINAL-ACTIVATION.md` to `review.md` and `8b09e3aeae27b43c69114dcd60fffa855a187fcb:retrospective_release_preflight.py` to `bootstrap.disabled`, e.g. with `git -C "$repo" cat-file blob "$commit:$path" > "$output"`. Obtain the immutable results commit and the three public SHA-256 values from the authenticated release handoff. Verify the report is this accepted decision before proceeding. Using a commit outside the report avoids a circular self-hash.

Run the following recipe with a trusted ordinary-user Python interpreter using `-I -S -B` in that directory. It reads public artifacts as bytes and never imports the candidate. Keep the original report bytes as the third artifact alongside the two generated files. The three printed hashes are in report, approval and final-bootstrap order. Require equality to the handoff values.

```python
from hashlib import sha256
import json
import os
from pathlib import Path

def digest(data):
    return sha256(data).hexdigest()

os.umask(0o077)
review = Path("review.md").read_bytes()
disabled = Path("bootstrap.disabled").read_bytes()
if not review.strip() or len(review) > 128 * 1024:
    raise ValueError("review size")
if digest(disabled) != "e71dc3c44dee0ec490cf9cdf4b73109d5c26867ca626efe71bb6aa0630669f9c":
    raise ValueError("disabled bootstrap")
manifest = "b40954994d77da7db9fc5359e32b55f38a443836f978c9702674f1718d9d92fd"
decision = dict(
    schema="nifty-private-inspection-approval-v1",
    decision="ACCEPT_FOR_PRIVATE_INSPECTION",
    release_manifest_sha256=manifest,
    review_sha256=digest(review),
    plan_sha256="3342b5d4fed3e08187ec867e5587ca6a3d80f53b278554a8c451ae7bebe5b8da",
    governance_blob="7d4c629e8bd528fe48b9ce10d772c842e697dfb3",
    runtime_binaries={
        "/usr/bin/python3": "6aadb2fdb67d93edade833a074619e6be6b060d25ef47b0cebb6f0aa952bd410",
        "/usr/bin/bwrap": "e318903862396f96de3df57264e0158682b952fd3fb53ac23d876413e7b30f71",
    },
    runtime_dependency_policy="ROOT_ADMIN_REVIEWED_DISTRO_DEPENDENCIES_NO_UNREVIEWED_UPDATES",
)
approval = json.dumps(decision, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
pins = {"RELEASE_MANIFEST_SHA256": manifest, "ACTIVATION_SHA256": digest(approval)}
lines = disabled.splitlines(keepends=True)
for name, value in pins.items():
    old = f"{name} = None\n".encode("ascii")
    if lines.count(old) != 1:
        raise ValueError(name)
    lines[lines.index(old)] = f"{name} = '{value}'\n".encode("ascii")
final = b"".join(lines)
for filename, data in [("approval.json", approval), ("bootstrap.final", final)]:
    with open(filename, "xb") as output:
        output.write(data)
print(digest(review), digest(approval), digest(final))
```

Verify independently on the staged bytes. Parse approval JSON rejecting duplicate keys, compare the exact key/value mapping above and require byte equality with its compact sorted ASCII serialization, with no trailing newline. Hash the actual review bytes. For the final bootstrap replace the two exact, unique, complete pin lines back with their corresponding None lines and require byte-for-byte equality with the pinned disabled blob. Require the original final bytes to contain exactly the expected manifest and actual approval digests at those locations. Preserve every other byte, including the final newline. Do not edit the ten release members or their manifest.

## Local administrator acceptance and installation

1. **Start disabled.** Inhibit all evaluator launches, including scheduled jobs, and exclude concurrent administrators, package updates, mounts and evaluator writes during the transaction. Require a trusted host, clock, kernel, dedicated cooperating evaluator and stable local mounts. Verify real/effective UID 997 and real/effective GID 986 in the intended launch context, no other group than 986, no effective/permitted/ambient privilege or unexpected file capabilities, and no evaluator-controlled service or interpreter configuration. Use audited local OS tools for metadata and hashing. Never run repository or installer code as root. Do the read/access checks again under the actual evaluator with a trusted read-only verifier. Keep private evidence on the host.

2. **Check the installed release and bootstrap as data.** Starting from a trusted directory descriptor for `/`, open each deployment directory component with `O_DIRECTORY|O_NOFOLLOW`. Require UID 0 and no group/other write on all ancestors through `/opt/nifty-ai-pro` and `retrospective-release`. Exclude untrusted ACLs, overlays, mount or link substitutions. Open files relative to the held directory using `O_NOFOLLOW|O_NONBLOCK`. Require regular files, UID 0, one link, no special or group/other write bits, evaluator readability and size 1–131072 bytes. Compare device, inode, mode, UID, GID, link count, size, mtime and ctime before and after reading and against the final no-follow directory entry. Compare directory identity and exact inventories again after reads. Require the installed `retrospective-bootstrap.py` to equal the disabled blob byte for byte. Require exactly `release-manifest.json` and the ten names from the accepted manifest in the release directory. Match the installed manifest bytes to the canonical Git blob and its digest above, then hash all ten installed files and match every member. Both control directory names in step 5 must be absent, including dangling links. Stop on any mismatch. [Canonical manifest](https://github.com/Mani520-sudo/nifty-ai-pro/blob/8b09e3aeae27b43c69114dcd60fffa855a187fcb/architecture/proposals/RETROSPECTIVE_RELEASE_CANDIDATE_MANIFEST.json)

3. **Check the reference allowlist under UID 997.** Use only `/var/lib/nifty-evaluator/retrospective-references`. Require trusted stable ancestry, evaluator-owned reference directories and files, no group/other write, no symlinks or file hard links, and evaluator-readable regular files within the 16 MiB reference cap. Use descriptor-relative stable reads as above. Match the two manifests in `architecture/v1.1` and `architecture/phase2b_reference` (both `SHA256SUMS.txt`) and the three `PHASE_2C_WAREHOUSE_{REPORT,OPUS_REVIEW,FIX_REPORT}.md` documents to the five literal R8 production `PINS`. Resolve each child relative to its own manifest's directory. Reject duplicate, absolute, empty or traversal components and unexpected filesystem entries. Require exactly 15 distinct children with matching hashes, including the second manifest's `fee_reference.py`. The sixth document, `PHASE_2C_FINAL_REVIEW.md`, must be nonblank UTF-8 and match the selected operator reference copy at ORCHESTRATOR_WORK byte for byte locally. R8 provides no independent historical pin for that sixth document. Require just these 21 files and their required directories. For the fixed warehouse application, its data directory and `data/warehouse-v1` under `/var/lib/nifty-evaluator/warehouse-app`, verify only directory path, ancestry and metadata: evaluator-owned endpoints, no group/other write, warehouse-v1 mode 0700. Leave the warehouse closed throughout installation. [Fixed pins](https://github.com/Mani520-sudo/nifty-ai-pro/blob/8b09e3aeae27b43c69114dcd60fffa855a187fcb/retrospective_production_inspection.py)

4. **Accept the actual OS runtime.** Through trusted root-managed symlinks resolve the two absolute executables in the approval. Require stable root-controlled ancestry, regular 0:0 mode 0755 targets, no unexpected capabilities and exact hashes. Reconfirm the package owners and versions against the Mint evidence with the local package database, and verify file integrity and trusted signed distro origin. The baseline includes Bubblewrap 0.9.0-1ubuntu0.3, libc6 2.39-0ubuntu8.12, Python 3.12 and its stdlib 3.12.3-1ubuntu0.18, and python3 3.12.3-0ubuntu2.1. Inspect the actual loader and search configuration, resolved direct and transitive libraries, Python stdlib and dynamically loaded extensions including SQLite, and system library/interpreter trees visible in the namespace. Require expected distro-managed files and no unreviewed replacements, writable import paths or loader overrides. The operator reported 12 distinct packages checked without discrepancy and resolved direct dependencies. Those checks and two executable hashes do not pin the entire runtime. The trust policy accepts the reviewed local distro dependency set, kernel, namespace configuration and administrator. Inhibit launch before OS/package/configuration changes, recheck affected runtime components before reenabling, and stop if a fixed binary pin changes. A changed pin requires a newly bound decision. Apply security updates through that controlled process. [Runtime](https://github.com/Mani520-sudo/nifty-ai-pro/blob/424f0a5289d74527640a14581d751fe2affe1cff/RETROSPECTIVE_R8_RUNTIME_PREFLIGHT_EVIDENCE.md) · [Evaluator](https://github.com/Mani520-sudo/nifty-ai-pro/blob/424f0a5289d74527640a14581d751fe2affe1cff/RETROSPECTIVE_R8_EVALUATOR_RUNTIME_EVIDENCE.md) · [Libraries](https://github.com/Mani520-sudo/nifty-ai-pro/blob/424f0a5289d74527640a14581d751fe2affe1cff/RETROSPECTIVE_R8_SHARED_LIBRARY_EVIDENCE.md)

5. **Provision fresh controls privately.** Authenticate the account holder locally. Only the holder can truthfully supply the rights decision. Provision their statement through a private administrator-controlled handoff. Require an ASCII JSON object with unique keys and exactly the following bindings: `schema=nifty-private-inspection-owner-v1`, actual `approval_sha256`, `release_manifest_sha256`, `review_sha256`, `plan_sha256` and `governance_blob` as derived above, plus `attested_utc` and the six rights fields. Require the JSON boolean true for each of `own_account`, `applicable_terms_checked`, `private_use_permitted`, `no_unresolved_material_restriction`, `inspection_only` and `authorize_local_inspection`. Require a canonical UTC datetime string that round-trips through Python's `datetime.fromisoformat(s).isoformat() == s`, has zero offset, and lies in the inclusive preceding 24 hours through the current trusted UTC time. Reject future timestamps, missing fields, extras and stale or uncertain rights. Never publish or auto-generate the holder's statement.

6. **Stage and switch last.** Under the verified `/opt/nifty-ai-pro` directory, create an exclusive, root-owned mode 0700 staging directory on the same filesystem. Copy input bytes into fresh single-link files using trusted directory descriptors, create-exclusive and no-follow operations. Do not promote mutable input inodes. Stage `retrospective-approval/` as 0:986 mode 0750 containing only `approval.json` and `review.md`, each 0:986 mode 0440. Stage `retrospective-authorization/` as 0:986 mode 0750 containing only `owner.json`, 0:986 mode 0440. Stage a separate root-owned, evaluator-readable final bootstrap and an exact separate backup of the disabled bootstrap, preserving its verified safe ownership/mode. Check control file size 1–131072 bytes, stable identities, hashes and bindings after copying. Record transaction inode identities privately and fsync files and directories. Publish the two new control directories using same-filesystem no-replace renames, fsync the parent, and leave the bootstrap disabled. With launches still inhibited, verify both installed control inventories, modes, stable file bytes and all bindings as the evaluator, recheck owner freshness, and repeat release/runtime/disabled bootstrap checks. Recheck the final staged bytes and the unchanged disabled target identity. Atomically rename the staged final bootstrap over **only** that known disabled target, last, under exclusive maintenance. Fsync the parent and verify the fixed-path final file as data under UID 997, including its metadata, digest and the independent two-line reversal. Recheck control bindings and freshness immediately before any authorized launch.

7. **Fail closed and limit use.** A stale statement, unexpected byte, preexisting control, changed identity, failed read or incomplete transaction keeps launches inhibited. Never overwrite an unexpected object. If this transaction installed its exact final bootstrap, restore the verified disabled backup atomically first, fsync and verify its bytes. Remove only newly published controls or staging objects whose recorded identities and contents still match this transaction, using descriptor-relative operations. If identity or prior state is uncertain, retain the launch inhibit for local recovery. Never roll back by changing warehouse, references, release files or their permissions. Restrict the local evaluator to the authorized inspection window and revoke local authorization after use. The timestamp gate alone permits reuse during its freshness interval.

Only after all conditions pass may the authorized nonroot evaluator, already in the verified identity and trusted execution context, use this single command:

```sh
/usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C /usr/bin/python3 -I -S -B /opt/nifty-ai-pro/retrospective-bootstrap.py
```

Use the fixed isolated namespace, private local aggregate diagnostics and sanitized failure output. No direct helper calls, alternate roots, network, sealed/validation payload reads, new acquisition, fitting or paper/live trading are authorized. Keep owner records, credentials, private digests and operational output local. The administrator can complete these checks without opening original records. The first actual data-quality finding can only come from a later authorized local run.
