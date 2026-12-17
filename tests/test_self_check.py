from datetime import datetime, timedelta, timezone
import unittest

from focuspet.domain import FocusMode, FocusSession
from focuspet.self_check import WorkSelfCheck


class SelfCheckTests(unittest.TestCase):
    def test_cooldown_dismiss_and_suppression(self):
        now = datetime(2026, 12, 17, tzinfo=timezone.utc)
        interval = timedelta(minutes=10)
        session = FocusSession.begin(FocusMode.WORK, now, 60)
        check = WorkSelfCheck()
        self.assertFalse(check.update(now, session, True))
        now += interval
        self.assertTrue(check.update(now, session, True))
        check.dismiss(now)
        self.assertFalse(check.update(now, session, True))
        now += interval
        self.assertTrue(check.update(now, session, True))
        self.assertFalse(check.update(now, session, False))
        self.assertFalse(check.update(now, session, True))
        for inactive in (None, session.pause(now), FocusSession.begin(FocusMode.BREAK, now, 10)):
            self.assertFalse(check.update(now + interval, inactive, True))
