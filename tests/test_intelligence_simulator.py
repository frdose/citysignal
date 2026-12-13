"""What-If Scenario Simulator: defensible arithmetic, labelled assumptions, honest about what it cannot do."""
import unittest

from intelligence import citydata as cd
from intelligence import scenario as sc
from tests.data_support import needs_city_data


@needs_city_data
class SimulatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.city = cd.load_city('nyc')

    def run_sim(self, service='DAMAGED TREE', areas=None, horizon=6, **params):
        return sc.simulate(self.city, service, areas, horizon, params)

    def test_queue_arithmetic_holds_every_month(self):
        r = self.run_sim(demand_change_pct=30, capacity_change_pct=10)
        for area, a in r['per_area'].items():
            for key in ('baseline', 'scenario'):
                previous = a['base']['open_start']
                for row in a[key]:
                    self.assertLessEqual(row['closed'], row['capacity'] + 1e-9)
                    self.assertAlmostEqual(row['open_end'], previous + row['demand'] - row['closed'], places=6)
                    self.assertGreaterEqual(row['open_end'], 0)
                    previous = row['open_end']

    def test_starting_point_is_the_actual_open_count(self):
        r = self.run_sim(areas=['QUEENS'])
        self.assertEqual(r['per_area']['QUEENS']['base']['open_start'], 8250)   # end of September 2026, actual
        self.assertEqual(r['start_from'], '2026-09')
        self.assertEqual(r['months'][0], '2026-10')

    def test_baseline_demand_is_last_year_times_the_recent_ratio(self):
        base = self.run_sim(areas=['QUEENS'])['per_area']['QUEENS']['base']
        flow = self.city.flow_series('DAMAGED TREE', 'QUEENS')
        recent = ['2026-04', '2026-05', '2026-06', '2026-07', '2026-08', '2026-09']
        earlier = ['2025-04', '2025-05', '2025-06', '2025-07', '2025-08', '2025-09']
        ratio = sum(flow[m]['opened'] for m in recent) / sum(flow[m]['opened'] for m in earlier)
        self.assertAlmostEqual(base['yoy_ratio'], ratio)
        self.assertAlmostEqual(base['demand'][0], flow['2025-10']['opened'] * min(ratio, sc.GROWTH_LIMITS[1]))
        self.assertGreaterEqual(base['backtest']['n'], 8)

    def test_no_change_equals_the_baseline(self):
        r = self.run_sim()
        self.assertEqual([x['open_end'] for x in r['total']['scenario']], [x['open_end'] for x in r['total']['baseline']])
        self.assertEqual(r['name'], 'Baseline (no change)')

    def test_capacity_up_never_increases_the_queue_and_demand_up_never_reduces_it(self):
        for service in self.city.services():
            base = self.run_sim(service)
            up = self.run_sim(service, capacity_change_pct=20)
            more = self.run_sim(service, demand_change_pct=30)
            for k in range(6):
                self.assertLessEqual(up['total']['scenario'][k]['open_end'], base['total']['baseline'][k]['open_end'] + 1e-6)
                self.assertGreaterEqual(more['total']['scenario'][k]['open_end'],
                                        base['total']['baseline'][k]['open_end'] - 1e-6)

    def test_capacity_change_is_applied_exactly(self):
        r = self.run_sim(areas=['BROOKLYN'], capacity_change_pct=20)
        a = r['per_area']['BROOKLYN']
        for k, row in enumerate(a['scenario']):
            self.assertAlmostEqual(row['capacity'], a['base']['capacity'][k] * 1.2)

    def test_reallocation_moves_capacity_without_creating_it(self):
        r = self.run_sim(reallocate='auto', reallocate_pct=10)
        x = r['reallocation']
        self.assertNotEqual(x['from'], x['to'])
        self.assertGreater(x['pressure_to'], x['pressure_from'])
        for k in range(6):
            scenario = sum(r['per_area'][a]['scenario'][k]['capacity'] for a in r['per_area'])
            baseline = sum(r['per_area'][a]['base']['capacity'][k] for a in r['per_area'])
            self.assertAlmostEqual(scenario, baseline, places=6)
        manual = self.run_sim(reallocate=('QUEENS', 'BRONX'), reallocate_pct=20)
        self.assertEqual((manual['reallocation']['from'], manual['reallocation']['to']), ('QUEENS', 'BRONX'))

    def test_changes_can_start_later(self):
        r = self.run_sim(areas=['QUEENS'], capacity_change_pct=50, start_month=4)
        rows, base = r['per_area']['QUEENS']['scenario'], r['per_area']['QUEENS']['base']
        self.assertEqual([row['capacity'] for row in rows[:3]], base['capacity'][:3])
        self.assertAlmostEqual(rows[3]['capacity'], base['capacity'][3] * 1.5)

    def test_uncertainty_band_comes_from_the_backtest(self):
        r = self.run_sim(demand_change_pct=10)
        for area, a in r['per_area'].items():
            bt = a['base']['backtest']
            for lo, hi in zip(a['band']['low'], a['band']['high']):
                self.assertLessEqual(lo, hi)
            if bt['low'] is not None and bt['low'] <= 1 <= bt['high']:
                for k in range(6):
                    self.assertLessEqual(a['band']['low'][k], a['scenario'][k]['open_end'] + 1e-6)
                    self.assertGreaterEqual(a['band']['high'][k], a['scenario'][k]['open_end'] - 1e-6)

    def test_unobservable_capacity_is_flagged(self):
        r = self.run_sim('ILLEGAL PARKING', demand_change_pct=30)
        self.assertEqual(sorted(r['capacity_not_observable']), sorted(self.city.areas()))
        self.assertEqual(r['confidence'], 'low')
        self.assertIn('closures show demand, not the maximum capacity', r['limitations'][0])

    def test_results_are_labelled_as_simulated(self):
        r = self.run_sim(capacity_change_pct=20)
        self.assertIn('not a forecast or a validated prediction', r['label'])
        self.assertTrue(sc.headline(r).startswith('Simulated:'))
        self.assertTrue(any('Closures stand in for inspection' in a for a in r['assumptions']))
        self.assertIn('+20%', r['name'])

    def test_priority_scenario_is_explained_not_simulated(self):
        self.assertIsNone(sc.TEMPLATES['priority_first']['params'])
        info = sc.UNSUPPORTED['priority_first']
        self.assertTrue(any('priority or severity' in x for x in info['needed']))
        self.assertTrue(any('no priority' in x for x in info['why']))

    def test_comparison_rows(self):
        results = [self.run_sim(capacity_change_pct=20), self.run_sim(demand_change_pct=30)]
        rows = sc.compare(results)
        self.assertEqual(len(rows), 2)
        self.assertLess(rows[0]['difference'], 0)
        self.assertGreater(rows[1]['difference'], 0)


if __name__ == '__main__':
    unittest.main()
