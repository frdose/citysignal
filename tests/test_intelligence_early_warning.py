"""Early Warning System: every signal is supported by the actual data, labelled honestly, and read-only."""
import csv
import glob
import hashlib
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from intelligence import citydata as cd
from intelligence import early_warning as ew
from tests.data_support import needs_city_data

REQUIRED = ('signal_id', 'type', 'type_label', 'scope_label', 'period', 'what_changed', 'magnitude', 'why_it_matters',
            'trajectory', 'tier', 'evidence_strength', 'strength_reason', 'attention', 'steps', 'limitations',
            'decision_coverage', 'sources')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@needs_city_data
class EarlyWarningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.city = cd.load_city('nyc')
        cls.report = ew.build_report('nyc')
        cls.signals = cls.report['signals']
        cls.by_type = Counter(s['type'] for s in cls.signals)

    def test_every_signal_answers_the_nine_questions(self):
        self.assertGreater(len(self.signals), 10)
        for s in self.signals:
            for key in REQUIRED:
                self.assertIn(key, s, (s['type'], key))
            self.assertTrue(s['what_changed'] and s['why_it_matters'] and s['steps'] and s['limitations'])
            self.assertIn(s['tier'], ew.TIERS)
            self.assertIn(s['trajectory'], ew.TRAJECTORIES)
            self.assertIn(s['attention'], ew.ATTENTION)
            self.assertIn(s['evidence_strength'], ('strong', 'moderate', 'limited'))
            self.assertNotIn('risk_level', s)          # risk belongs to the Decision Agent only
            self.assertTrue(s['sources'])

    def test_only_complete_months_are_used(self):
        self.assertEqual(self.city.latest_complete_month, '2026-09')
        self.assertEqual(self.city.partial_months, ['2026-10'])
        for s in self.signals:
            if s['type'] not in ('REPEAT_LOCATION', 'LOCAL_CONCENTRATION'):
                self.assertLessEqual(s['period']['end'], '2026-09', s['signal_id'])

    def test_stage3_patterns_match_the_scan_exactly(self):
        run, trend, anomaly = cd.latest_stage3_scans()
        rows = {(r['metric'], r['group_id']): r for r in trend + anomaly
                if r['classification'] not in ('normal', 'insufficient_history', 'small_sample')}
        queens = next(s for s in self.signals if s['type'] == 'DEMAND_RISE' and s['service'] == 'DAMAGED TREE'
                      and s['area'] == 'QUEENS')
        scan = rows[('request_volume', 'complaint_type=DAMAGED TREE | borough_analysis=QUEENS')]
        self.assertEqual([r[1] for r in queens['measurements']['rows']],
                         [f'{int(v):,}' for v in json.loads(scan['recent_counts'])])
        self.assertEqual(queens['tier'], 'statistical_pattern')
        self.assertEqual(queens['trajectory'], 'emerging')          # one-month spike
        self.assertIn('117.3% above', queens['what_changed'])
        self.assertIn('within normal variation', queens['what_changed'])
        for s in self.signals:
            if s['tier'] == 'statistical_pattern':
                self.assertTrue(any('Stage 3' in src['label'] for src in s['sources']))

    def test_open_workload_signals_recompute_from_the_raw_file(self):
        flow = {}
        with open(self.city.root / self.city.config['sources']['monthly_flow'], encoding='utf-8') as stream:
            for r in csv.DictReader(stream):
                flow[(r['complaint_type'], r['borough_analysis'], r['year_month'])] = r
        growth = [s for s in self.signals if s['type'] == 'OPEN_WORKLOAD_GROWTH']
        self.assertTrue(growth)
        for s in growth:
            self.assertEqual(s['tier'], 'confirmed_observation')
            if s['area'] is None:
                continue
            for row in s['measurements']['rows']:
                month = {v: k for k, v in {m: cd.month_label(m) for m in self.city.months}.items()}[row[0]]
                raw = flow[(s['service'], s['area'], month)]
                self.assertEqual(row[1:4], [f'{int(raw["opened_requests"]):,}', f'{int(raw["closed_requests"]):,}',
                                            f'{int(raw["open_backlog_month_end"]):,}'])
        brooklyn = next(s for s in growth if s['service'] == 'STREET CONDITION' and s['area'] == 'BROOKLYN')
        self.assertIn('2,301', brooklyn['what_changed'])
        self.assertIn('3,194', brooklyn['what_changed'])

    def test_small_operational_changes_are_not_flagged(self):
        # Illegal parking citywide: open requests rose from 228 to 364, tiny against ~50,000 requests a month.
        self.assertFalse(any(s['type'] == 'OPEN_WORKLOAD_GROWTH' and s['service'] == 'ILLEGAL PARKING'
                             for s in self.signals))

    def test_repeat_locations_and_concentrations_count_real_records(self):
        rows = self.city.recent_requests()
        for s in self.signals:
            if s['type'] == 'REPEAT_LOCATION':
                lat, lon = (float(x) for x in s['local_area'].split(' (')[0].split(', '))
                here = [r for r in rows if r['service'] == s['service'] and r['lat'] is not None
                        and round(r['lat'], 4) == lat and round(r['lon'], 4) == lon]
                count = sum(1 for r in here if not r['agency_duplicate'])     # rule 4: left out of repeat counts
                self.assertEqual(s['magnitude']['value'], count)
                self.assertEqual(s['repeat']['agency_duplicates_excluded'], len(here) - count)
                self.assertNotIn('confirmed duplicate', s['what_changed'].lower())
                self.assertGreaterEqual(count, ew.REPEAT_MIN)
                self.assertEqual(s['trajectory'], 'not_established')
            if s['type'] == 'LOCAL_CONCENTRATION':
                zip_code = s['local_area'].split()[-1]
                count = sum(1 for r in rows if r['service'] == s['service'] and r['area'] == s['area']
                            and r['zip'] == zip_code)
                self.assertEqual(s['measurements']['rows'][0][:2], [zip_code, f'{count:,}'])
                self.assertTrue(any('population' in x for x in s['limitations']))

    def test_window_gaps_are_disclosed(self):
        window = self.report['data']['recent_window']
        self.assertEqual(window['gap_days'], ['2026-10-09', '2026-10-10', '2026-10-11', '2026-10-12'])
        local = [s for s in self.signals if s['type'] in ('REPEAT_LOCATION', 'LOCAL_CONCENTRATION')]
        self.assertTrue(local)
        for s in local:
            self.assertTrue(any('no records for 2026-10-09' in x for x in s['limitations']))

    def test_combined_signals_need_independent_components_in_the_same_scope(self):
        by_id = {s['signal_id']: s for s in self.signals}
        combined = [s for s in self.signals if s['type'] == 'COMBINED']
        self.assertTrue(combined)
        for s in combined:
            self.assertEqual(s['tier'], 'potential_emerging_problem')
            parts = [by_id[c] for c in s['components']]
            self.assertGreaterEqual(len({p['type'] for p in parts}), 2)
            self.assertTrue(all((p['service'], p['area']) == (s['service'], s['area']) for p in parts))
            self.assertIn('not a confirmed operational failure', s['why_it_matters'])

    def test_decision_coverage_reads_but_never_changes_phase5(self):
        path, report = cd.latest_phase5()
        before = sha(path)
        decisions = {((d['scope'] or {}).get('complaint_type'), (d['scope'] or {}).get('borough_analysis')): d
                     for d in report['decisions']}
        for s in ew.build_report('nyc')['signals']:
            d = decisions.get((s['service'], s['area']))
            self.assertEqual(s['decision_coverage']['covered'], d is not None)
            if d:
                self.assertEqual((s['decision_coverage']['decision'], s['decision_coverage']['risk_level']),
                                 (d['decision'], d['risk_level']))
        self.assertEqual(sha(path), before)

    def test_explanations_are_marked_unverified(self):
        explained = [s for s in self.signals if s['unverified_explanations']]
        self.assertTrue(explained)
        for s in explained:
            self.assertTrue(all(x['verified'] is False for x in s['unverified_explanations']))

    def test_data_folder_is_not_modified(self):
        files = sorted(glob.glob(str(self.city.root / 'processed/**/*.csv'), recursive=True))
        before = [sha(f) for f in files]
        ew.build_report('nyc')
        self.assertEqual([sha(f) for f in files], before)

    def test_publish_writes_a_new_folder_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = ew.publish(self.report, folder)
            for name in ('signals.json', 'signals.csv', 'report.md'):
                self.assertTrue((destination / name).exists())
            with open(destination / 'signals.csv', encoding='utf-8') as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), len(self.signals))
            with self.assertRaises(FileExistsError):
                ew.publish(self.report, folder)

    def test_only_new_york_is_configured(self):
        cities = cd.load_cities()
        self.assertEqual(list(cities['cities']), ['nyc'])
        self.assertEqual(cities['default_city'], 'nyc')
        with self.assertRaises(KeyError):          # no other city exists, so nothing can be invented for it
            ew.build_report('dubai')


if __name__ == '__main__':
    unittest.main()
