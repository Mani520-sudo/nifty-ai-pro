# Original evidence absent from this checkout

The paths below are relative to the repository root. They were identified from tracked runner/test references, the frozen architecture and full discovery. Restore original files from the project custodian's trusted checkpoint.

| Missing path | Consumer and purpose |
|---|---|
| `requirements-warehouse.lock` | `warehouse_fetch.engine_identity` hashes the original lock into warehouse registration. The research adapter also records this identity. |
| `architecture/phase2b_reference/fee_reference.py` | Independent arithmetic oracle imported by the fee and Phase 2C repair tests. |
| `architecture/phase2b_reference/SHA256SUMS.txt` | Frozen reference manifest checked against the digest in `tests/test_phase2c_review_evidence.py`. |
| `architecture/v1.1/SHA256SUMS.txt` | Frozen architecture manifest checked by the same test. |
| `PHASE_2C_WAREHOUSE_REPORT.md` | Historical warehouse report, pinned SHA-256. |
| `PHASE_2C_WAREHOUSE_OPUS_REVIEW.md` | Independent historical review, pinned SHA-256. |
| `PHASE_2C_WAREHOUSE_FIX_REPORT.md` | Historical repair report, pinned SHA-256. |
| `PHASE_2C_FINAL_REVIEW.md` | Final disposition required by the evidence test. |

Earlier findings also cite `PHASE_0_REPORT.md`, `PHASE_1_REPORT.md` and `PHASE_2A_REPORT.md`. Those historical reports are absent. The architecture mentions DATA_ACCESS and HANDOFF by title without supplying a verifiable path. They are documentary leads for the custodian.

**Fixture completeness is BLOCKED.** The synthetic tests build their own fixtures. No additional missing standalone fixture path is named by the failing tests. The two unavailable manifests enumerate child files relative to their own directories. Only their original contents can identify any further missing fixture or evidence paths. Verify each manifest's pinned hash first, then verify every child at its listed relative path. A replacement manifest, newly generated fee implementation or current dependency freeze would break this chain of evidence.

**Cloud validation** runs the acquisition tests against synthetic payloads and temporary stores. **Full private regression** requires restoration and integrity verification of the original evidence, the original warehouse dependency environment and a run of `python -m unittest discover -s tests -v`. Keep restricted originals, credentials, private market history and the sealed partition under local custody. Compare the resulting test names/counts with the historical report before attributing a previous pass count to this version.

## Local restoration and retest

1. On the custodian's personal machine, use an isolated checkout of the PR revision. Restore the exact paths above from the trusted original checkpoint. Keep the original warehouse, sealed partition and restricted data outside the checkout.
2. Verify the two manifest digests against FROZEN_MANIFESTS in tests/test_phase2c_review_evidence.py. Restore every child named in the verified manifests at its exact relative path. Verify the original fee implementation and the private warehouse lock against the custodian's original checkpoint. Keep a record of the checkpoint identity. Stop on any mismatch.
3. From the repository root, run the evidence tests first. They check both manifests, their children, the historical report digests and the final review text.

```sh
python3.12 -m unittest discover -s tests -p 'test_phase2c_review_evidence.py' -v
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-warehouse.lock -r requirements-acquisition.txt
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -s tests -v
```

4. If the resolver reports conflicting pins, record the names and original versions for independent review. Preserve both locks and the original evidence. Record the tested PR commit, Python version, environment, exit code, test names and counts. A green run applies only to that restored revision.
