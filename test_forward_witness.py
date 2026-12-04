import unittest

from forward_budget import Blocked, RESERVATION
from forward_witness import line, replay, transition_event

TRANSITION = 'a'*64
HEADER = line({'version':2,'transition':TRANSITION})
RESERVE = dict(event='reserve',id=1,day='2024-04-08',minutes=1)
FINISH = dict(event='finish',id=1,outcome='success',bytes=128)


class WitnessHistoryTests(unittest.TestCase):
    def test_replay_and_transition(self):
        pending = [(1,'2024-04-08',1,RESERVATION,'pending')]
        finished = [(1,'2024-04-08',1,128,'success')]
        self.assertEqual(replay(HEADER,TRANSITION),[])
        self.assertEqual(replay(HEADER+line(RESERVE),TRANSITION),pending)
        self.assertEqual(transition_event([],pending),RESERVE)
        self.assertEqual(transition_event(pending,finished),FINISH)
        self.assertEqual(replay(HEADER+line(RESERVE)+line(FINISH),TRANSITION),finished)

    def test_reject_appended_reset(self):
        with self.assertRaises(Blocked):
            replay(HEADER+line(RESERVE)+line(FINISH)+HEADER,TRANSITION)
        with self.assertRaises(Blocked):
            transition_event(replay(HEADER+line(RESERVE)+line(FINISH),TRANSITION),[])

    def test_reject_duplicate_reservation_and_settlement(self):
        for extra in (RESERVE,FINISH,dict(RESERVE,id=2)):
            with self.subTest(extra=extra),self.assertRaises(Blocked):
                replay(HEADER+line(RESERVE)+line(FINISH)+line(extra),TRANSITION)

    def test_pending_or_denied_blocks_next_attempt(self):
        second = line(dict(RESERVE,id=2,day='2024-04-12'))
        for text in (HEADER+line(RESERVE),HEADER+line(RESERVE)+line(dict(FINISH,outcome='blocked'))):
            with self.assertRaises(Blocked): replay(text+second,TRANSITION)

    def test_byte_cap_and_invalid_settlement(self):
        with self.assertRaises(Blocked):
            replay(HEADER+line(RESERVE)+line(dict(FINISH,bytes=RESERVATION+1)),TRANSITION)
        text = HEADER
        for ident in (1,2):
            text += line(dict(RESERVE,id=ident))+line(dict(FINISH,id=ident,outcome='failed',bytes=RESERVATION))
        with self.assertRaises(Blocked):
            replay(text+line(dict(RESERVE,id=3)),TRANSITION)

    def test_incomplete_or_wrong_registration(self):
        for text in (HEADER[:-1],HEADER+line(RESERVE)[:-1],line({'version':2,'transition':'b'*64})):
            with self.assertRaises(Blocked): replay(text,TRANSITION)

    def test_provision_rejects_nonroot(self):
        from unittest.mock import patch
        from forward_provision import provision
        with patch('forward_provision.os.geteuid',return_value=1000),patch('forward_provision.write_new') as write:
            with self.assertRaises(Blocked): provision()
            write.assert_not_called()


if __name__=='__main__': unittest.main()
