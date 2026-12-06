# Selective projection candidate R1 — generated fixtures only

Owner policy adoption is recorded at 5c645deef152d90cace034decfff280a53708854; no account-rights attestation or real inspection authorization.

PinnedFiles holds read-only non-inheritable file descriptors with descriptor-relative no-follow opens, owner/mode/type/link/size checks, duplicate destination and inode/path alias rejection, fixed file/byte caps, before/after source identity checks and cleanup. Caller must retain trusted stable root descriptors and cooperating lock. Does not defend against hostile same-UID or privileged mount races.

Actual local execution: CPython 3.13.5, container effective UID 0, generated temp files only, `python3 -B -m unittest -v test_retrospective_projection`: 7 passed in 0.006 s. Tested blobs d7e1096003f1db08d62379069649251a1cf63a36 and 17cfb6ff14dbe2c6dd37c986d06ed71cb37b915a. Root-mode unit tests are not evidence of evaluator UID or namespace behavior.

The new generated-only planner reuses fixed inventory, reference, journal and receipt validators, pins the same lock inode, validates all allowed receipts before selecting raw descriptors, and never reads raw price bytes. No excluded payload path selection. Four proposed integration tests are NOT RUN here: full repo download fails DNS and dependencies are not available. No actual selective mount or child reader execution in this candidate; descriptor-to-mount identity and full-size limits remain open. Production entry fails before I/O. No original store access, acquisition, costs, training, rights attestation or activation.
