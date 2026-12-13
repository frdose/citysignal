"""Dubai and New York display times (storage stays UTC), including US daylight-saving changes."""
import unittest
from datetime import datetime, timedelta, timezone

from action_agent import timefmt

UTC = timezone.utc


class TimeZoneTests(unittest.TestCase):
    def test_dubai_is_utc_plus_four_all_year(self):
        for month in (1, 7):
            local, abbr = timefmt.to_zone(datetime(2026, month, 1, 12, tzinfo=UTC), 'Asia/Dubai')
            self.assertEqual((local.hour, abbr), (16, 'GST'))

    def test_new_york_daylight_saving_boundaries_2026(self):
        # DST starts 8 Mar 2026 02:00 EST (07:00 UTC); ends 1 Nov 2026 02:00 EDT (06:00 UTC).
        cases = [(datetime(2026, 3, 8, 6, 59, tzinfo=UTC), 'EST', 1), (datetime(2026, 3, 8, 7, 0, tzinfo=UTC), 'EDT', 3),
                 (datetime(2026, 11, 1, 5, 59, tzinfo=UTC), 'EDT', 1), (datetime(2026, 11, 1, 6, 0, tzinfo=UTC), 'EST', 1)]
        for instant, abbr, hour in cases:
            for builtin in (False, True):
                local, got = timefmt.to_zone(instant, 'America/New_York', use_builtin=builtin)
                self.assertEqual((got, local.hour), (abbr, hour), (instant, builtin))

    def test_builtin_rules_agree_with_the_iana_database(self):
        if timefmt.TZ_SOURCE != 'IANA time zone database':
            self.skipTest('IANA database not installed here (install tzdata to run this comparison)')
        instant = datetime(2025, 1, 1, tzinfo=UTC)
        while instant < datetime(2028, 1, 1, tzinfo=UTC):
            for _, key in timefmt.ZONES:
                a, abbr_a = timefmt.to_zone(instant, key)
                b, abbr_b = timefmt.to_zone(instant, key, use_builtin=True)
                self.assertEqual((a.replace(tzinfo=None), abbr_a), (b.replace(tzinfo=None), abbr_b), instant)
            instant += timedelta(hours=7)

    def test_stored_utc_timestamps_are_shown_in_both_zones(self):
        self.assertEqual(timefmt.timestamp('2026-10-31T15:40:00+00:00'),
                         '31 Oct 2026, 19:40 Dubai · 11:40 New York (EDT)')
        self.assertEqual(timefmt.timestamp('2026-11-02T02:30:00Z'),
                         '2 Nov 2026, 06:30 Dubai · 1 Nov 2026, 21:30 New York (EST)')
        both = timefmt.both('2026-10-31T15:40:00')  # naive values are UTC
        self.assertEqual(both, {'Dubai': '31 Oct 2026, 19:40 GST', 'New York': '31 Oct 2026, 11:40 EDT',
                                'UTC': '2026-10-31 15:40 UTC'})
        self.assertEqual(timefmt.timestamp(None), '—')

    def test_deadlines_are_end_of_day_dubai_with_new_york_equivalent(self):
        self.assertEqual(timefmt.deadline('2026-11-05'), '5 Nov 2026 · 23:59 Dubai / 14:59 New York (EST)')
        self.assertEqual(timefmt.deadline('2026-10-30'), '30 Oct 2026 · 23:59 Dubai / 15:59 New York (EDT)')
        self.assertEqual(timefmt.deadline_instant('2026-11-05'), datetime(2026, 11, 5, 19, 59, tzinfo=UTC))
        self.assertEqual(timefmt.deadline(None), '—')


if __name__ == '__main__':
    unittest.main()
