# R8 root-only fixture methods — supplementary disposable execution

Source: exact accepted disabled candidate 8b09e3aeae27b43c69114dcd60fffa855a187fcb. GitHub Actions run 47899787089 was queued without assigned jobs at last retrieval. Direct git ls-remote in the disposable local container failed with DNS resolution error. To avoid blocking on the queue, retrieved the public source via the GitHub connector, extracted the complete relevant verification functions and original six test bodies, transferred those excerpts into a fresh root-owned temporary directory, and checked their SHA-256 before importing. No source modification in the repository, no originals, credentials or evaluator access.

The extracts retain the original imports and definitions through _verify (bootstrap) and verify_bundle (launcher); retain the five BundleTests and launcher test_bundle_pins_and_files. For the latter test excerpt the unused imports of omitted launcher functions were removed. Unrelated functions and tests were omitted. All four excerpt hashes matched:
- retrospective_release_preflight.py: 250d5da97e3009727a296606af13555af7ad2d970219ee01606aa608b319d365
- retrospective_launcher.py: 26e71421a355cc16b27933295d12fe4d4fe192ad70be11e99a596edcf1dc2e85
- test_retrospective_release_preflight.py: 27382f708e62f442b60e3d69d9b2b962dee6afd82ed8daafa6bdb6d93c61718c
- test_retrospective_launcher.py: 7abeefd1c8f322075b1bc6cbd432354c809cd4680f19a3e936232b0c4b1e070f

Linux 6.18.64 x86_64, UID/GID 0, CPython 3.13.5, umask 077, python3 -I -S -B with exact private excerpt directory on sys.path. unittest loaded test_retrospective_release_preflight.BundleTests and test_retrospective_launcher.LauncherTests.test_bundle_pins_and_files; assertions required six executed tests, no skips and successful result. Actual output:
```
test_duplicate_and_missing_manifest_keys ... ok
test_exact_bytes ... ok
test_extra_entries_and_untrusted_mode ... ok
test_symlink_and_hardlink ... ok
test_wrong_pin_and_changed_code ... ok
test_bundle_pins_and_files ... ok
Ran 6 tests in 0.024s
OK
EXTRACTED ROOT FIXTURE METHODS: 6/6 PASS
```
Exit 0. Temporary directory removed on exit. This establishes supplementary root filesystem test evidence for the exact relevant function and test bodies, not a full-module checkout run, installed-bundle verification, or target evaluator rehearsal. Do not silently equate these: full-file GitHub workflow remains pending until verified or an independent reviewer explicitly accepts this alternative evidence scope. No installation or activation approval, original inspection, fitting or spending.
