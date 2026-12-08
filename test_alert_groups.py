import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from alert_groups import AlertGroups, Notification


class AlertTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'groups.sqlite'
        self.groups = AlertGroups(self.path, delay=5)

    def test_deadlines_coalesce_changes_and_survive_reopen(self):
        self.groups.update('a', 'x', True, 10)
        self.groups.update('a', 'y', True, 11)
        self.groups.update('a', 'x', False, 12)
        self.groups.update('b', 'z', True, 12)
        self.assertFalse(self.groups.update('b', 'z', True, 13))
        self.assertEqual(self.groups.flush(14), ())
        reopened = AlertGroups(self.path, delay=5)
        self.assertEqual(reopened.flush(15), (Notification(1, 'a', ('y',)),))
        self.assertEqual(self.groups.flush(17), (Notification(2, 'b', ('z',)),))
        self.assertEqual(reopened.pending(), (Notification(1, 'a', ('y',)), Notification(2, 'b', ('z',))))
        self.assertTrue(self.groups.acknowledge(1))
        self.assertFalse(reopened.acknowledge(1))
        self.assertEqual(reopened.pending(), (Notification(2, 'b', ('z',)),))

    def test_rejected_clock_keeps_state_and_resolution_has_empty_snapshot(self):
        self.groups.update('a', 'x', True, 10)
        self.assertEqual(self.groups.flush(15), (Notification(1, 'a', ('x',)),))
        with self.assertRaises(ValueError):
            self.groups.update('a', 'x', False, 14)
        self.assertEqual(self.groups.flush(20), ())
        self.assertTrue(self.groups.update('a', 'x', False, 20))
        self.assertEqual(self.groups.flush(25), (Notification(2, 'a', ()),))
