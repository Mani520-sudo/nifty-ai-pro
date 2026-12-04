"""Local integrity checks for the Phase 2C files needed for independent review.

The finding-by-finding disposition is in PHASE_2C_FINAL_REVIEW.md under
"Findings and regression evidence". B1/B2 are acquisition recovery and custody.
M1/M2 are the unverified tier and research adapter. m1–m8 are byte charging,
Retry-After, exact-limit reads, approval lifetime, publication timing, terminal
body failures, durable snapshot publication and embargo.
"""
from hashlib import sha256
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
FROZEN_MANIFESTS = {
    'architecture/v1.1/SHA256SUMS.txt':
        '7dbd8d4fd76ce00f5783a2496fc09b485376a2c0e8d8f61fdcf68a72811ba0b4',
    'architecture/phase2b_reference/SHA256SUMS.txt':
        'f18e5b9455e562889d7695aee5d842dfa7fe3029aa80cabcccba0242f5d97532',
}
HISTORICAL_REPORTS = {
    'PHASE_2C_WAREHOUSE_REPORT.md':
        '54c132dfb31985c3c22f535e5e7c0d8754fa2c940166d7f18dd7c10b2b6c7247',
    'PHASE_2C_WAREHOUSE_OPUS_REVIEW.md':
        '31089d40986d011f67a522c49e275f0f4a9b015ed118792dc9b2d9cec9184d1b',
    'PHASE_2C_WAREHOUSE_FIX_REPORT.md':
        '78097b55761a5fb3deac4b5da50dd21a4e542ed51a6327997b972c2935faa845',
}


class Phase2CReviewEvidenceTests(unittest.TestCase):
    def test_frozen_manifest_and_every_listed_file_match(self):
        for relative, digest in FROZEN_MANIFESTS.items():
            path = ROOT / relative
            with self.subTest(path=relative):
                contents = path.read_bytes()
                self.assertEqual(sha256(contents).hexdigest(), digest)
            for line in contents.decode('utf-8').splitlines():
                expected, name = line.split(maxsplit=1)
                child = path.parent / name
                with self.subTest(path=child.relative_to(ROOT)):
                    self.assertEqual(sha256(child.read_bytes()).hexdigest(), expected)

    def test_historical_reports_are_readable_and_unchanged(self):
        for relative, digest in HISTORICAL_REPORTS.items():
            with self.subTest(path=relative):
                self.assertEqual(sha256((ROOT / relative).read_bytes()).hexdigest(), digest)
        self.assertTrue((ROOT / 'PHASE_2C_FINAL_REVIEW.md').read_text(encoding='utf-8').strip())
