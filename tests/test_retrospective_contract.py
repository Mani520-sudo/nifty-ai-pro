from dataclasses import replace
from hashlib import sha256
import json
import unittest

from retrospective_contract import CLASS, FixtureManifest, fixture_clocks, manifest_digest


def fixture(stamps=('2024-05-02T03:46:00Z',), **changes):
    raw = json.dumps({'evidence_class': CLASS, 'bar_closes_utc': list(stamps)}).encode()
    m = FixtureManifest('synthetic:clock', '2024-05-01', '2024-05-31', 1,
                        '2026-12-03T00:00:00Z', 'a'*64, sha256(raw).hexdigest())
    return replace(m, **changes), raw


def run(m, raw, delay=0, **changes):
    args = dict(expected_registration_sha256=m.registration_sha256,
                expected_manifest_sha256=manifest_digest(m), delay_native_bars=delay)
    args.update(changes)
    return fixture_clocks(m, raw, **args)


class ContractTests(unittest.TestCase):
    def test_scenarios_and_unknown_release(self):
        m, raw = fixture()
        for d in range(3):
            c, = run(m, raw, d)
            self.assertEqual(c.hypothetical_first_use_utc, f'2024-05-02T03:{46+d}:00Z')
            self.assertEqual(c.retrieved_utc, m.retrieved_utc)
            self.assertIsNone(c.historical_release_utc)
            self.assertFalse(c.real_training_authorized)
            self.assertEqual(c.evidence_class, CLASS)
            self.assertFalse(hasattr(c, 'available_at'))

    def test_five_minutes(self):
        m, raw = fixture(('2024-05-02T03:50:00Z',), minutes=5)
        self.assertEqual(run(m, raw, 2)[0].hypothetical_first_use_utc, '2024-05-02T04:00:00Z')

    def test_scope_rejects_probes_and_non_development_before_payload(self):
        for a, b in [('2022-01-01','2022-01-31'), ('2024-04-01','2024-04-30'),
                     ('2025-01-01','2025-01-31'), ('2026-01-01','2026-01-31'),
                     ('2024-05-02','2024-05-31'), ('2024-05-01','2024-06-30')]:
            m, _ = fixture(start=a, end=b)
            with self.assertRaisesRegex(ValueError, 'scope'):
                fixture_clocks(m, object(), expected_registration_sha256='a'*64,
                               expected_manifest_sha256='b'*64, delay_native_bars=0)

    def test_identity_and_payload_tampering(self):
        m, raw = fixture()
        for kwargs in ({'expected_registration_sha256':'b'*64}, {'expected_manifest_sha256':'b'*64}):
            with self.assertRaisesRegex(ValueError, 'identity'):
                run(m, raw, **kwargs)
        with self.assertRaisesRegex(ValueError, 'payload digest'):
            run(m, raw+b' ')

    def test_wrong_class_or_namespace(self):
        for changes in ({'evidence_class':'AUTHENTIC_ASOF'}, {'fixture_id':'real'}, {'minutes':True}):
            m, raw = fixture(**changes)
            with self.assertRaises(ValueError):
                run(m, raw)

    def test_no_release_injection_or_duplicate_fields(self):
        m, _ = fixture()
        for raw in (b'{"evidence_class":"SYNTHETIC_RETROSPECTIVE_ARCHIVE_V1","bar_closes_utc":[],"available_at":"2024-05-01"}',
                    b'{"evidence_class":"SYNTHETIC_RETROSPECTIVE_ARCHIVE_V1","bar_closes_utc":[],"bar_closes_utc":[]}'):
            with self.assertRaises(ValueError):
                run(replace(m, payload_sha256=sha256(raw).hexdigest()), raw)

    def test_clock_order_alignment_and_scope(self):
        for stamps in [('2024-05-02T03:46:00Z',)*2, ('2024-05-02T03:47:00Z','2024-05-02T03:46:00Z'),
                       ('2024-06-02T03:46:00Z',), ('2024-05-02T03:45:00Z',),
                       ('2024-05-02T03:46:01Z',), ('2024-05-02T03:46:00+00:00',)]:
            m, raw = fixture(stamps)
            with self.assertRaises(ValueError):
                run(m, raw)
        m, raw = fixture(minutes=5)
        with self.assertRaises(ValueError):
            run(m, raw)

    def test_delay_and_retrieval(self):
        m, raw = fixture()
        for d in (-1, 3, True, 1.0):
            with self.assertRaises(ValueError):
                run(m, raw, d)
        with self.assertRaises(ValueError):
            run(replace(m, retrieved_utc='2024-05-02T00:00:00Z'), raw)

    def test_empty_and_gap_not_fabricated(self):
        m, raw = fixture(())
        self.assertEqual(run(m, raw), ())
        m, raw = fixture(('2024-05-02T03:46:00Z','2024-05-02T03:49:00Z'))
        self.assertEqual(len(run(m, raw)), 2)


if __name__ == '__main__':
    unittest.main()
