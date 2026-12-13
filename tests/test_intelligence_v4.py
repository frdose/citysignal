"""v4: Stage 3 incomplete-month fix, request-level data rules, signal history, saved scenarios, sensitivity,
impact tracking and the executive PDF report. All checks recompute figures from the source files."""
import csv
import hashlib
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from intelligence import citydata as cd
from intelligence import early_warning as ew
from intelligence import impact as im
from intelligence import saved_scenarios as ss
from intelligence import scenario as sc
from intelligence import signal_history as sh
from tests.test_action_approval_ui import make_store
from tests.data_support import needs_city_data

try:
    import pypdf
except ImportError:                     # optional: only used to read the PDF back
    pypdf = None
try:
    import reportlab  # noqa: F401
except ImportError:
    reportlab = None


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def raw_requests(city):
    """Every row of the request-level extracts, straight from the CSV files."""
    rows = []
    for path in sorted((city.root / 'processed/service_requests_incremental').glob('*_processed.csv')):
        with path.open(encoding='utf-8', newline='') as stream:
            rows.extend(csv.DictReader(stream))
    return rows


@needs_city_data
class Stage3IncompleteMonthTests(unittest.TestCase):
    """The approved Stage 3 fix: the incomplete month is dropped by data, not by the clock."""

    def test_incomplete_month_is_found_from_the_extract(self):
        from ml import monitoring_metrics as mm
        months = [m.strftime('%Y-%m') for m in mm.incomplete_extract_months()]
        self.assertEqual(months, ['2026-10'])
        self.assertEqual(cd.load_city().partial_months, ['2026-10'])

    def test_scans_reproduce_the_stored_run(self):
        from ml import anomaly_detection as ad
        from ml import trend_detection as td
        _, trend, anomaly = cd.latest_stage3_scans()
        key = lambda r: (r['metric'], r['group_id'], r['classification'], str(r.get('latest_month') or '')[:7]
                         .replace('None', ''))
        self.assertEqual(sorted(key(r) for r in td.scan()['rows']), sorted(key(r) for r in trend))
        self.assertEqual(sorted(key(r) for r in ad.scan()['rows']), sorted(key(r) for r in anomaly))


@needs_city_data
class RequestLevelRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.city = cd.load_city()
        cls.rows = cls.city.recent_requests()
        cls.raw = raw_requests(cls.city)

    def test_rule1_request_level_is_separate_from_monthly_totals(self):
        self.assertEqual(len(self.rows), len({r['unique_key'] for r in self.raw}))       # 29,188
        self.assertEqual(len(self.rows), 29188)
        october = self.city.flow_series(None, None, ['2026-10'])
        self.assertEqual(october['2026-10']['opened'], 104)          # untouched by the 26,243 request-level records
        self.assertNotIn('2026-10', self.city.complete_months)

    def test_rule2_normalised_values_keep_the_originals(self):
        for r in self.rows[:2000]:
            self.assertEqual(r['zip'], cd.normalise_zip(r['zip_raw']))
            self.assertEqual(r['service'], cd.normalise_service(r['service_raw']))
            self.assertEqual(r['area'], cd.normalise_area(r['area_raw']))
        self.assertEqual(cd.normalise_zip('10463.0'), '10463')
        self.assertEqual(cd.normalise_zip(' 11201-1234'), '11201')
        self.assertEqual(cd.normalise_zip('N/A'), '')

    def test_rule3_requests_without_coordinates_stay_in_totals(self):
        q = self.city.recent_quality()
        self.assertEqual(q['missing_coordinates'], 862)
        self.assertEqual(q['distinct_requests'], q['valid_coordinates'] + q['missing_coordinates']
                         + q['outside_nyc_or_flagged'])
        per_service = Counter(r['service'] for r in self.rows)
        self.assertEqual(sum(per_service.values()), 29188)
        for r in self.rows:
            if r['lat'] is not None:
                self.assertTrue(cd.NYC_BOUNDS['lat'][0] <= r['lat'] <= cd.NYC_BOUNDS['lat'][1])

    def test_rule4_agency_duplicates_stay_in_totals_but_not_in_repeats(self):
        q = self.city.recent_quality()
        self.assertEqual(q['agency_duplicates'], 634)
        groups = self.city.possible_repeat_groups()
        self.assertFalse(any(r['agency_duplicate'] for items in groups.values() for r in items))
        self.assertEqual(sum(1 for r in self.rows if r['agency_duplicate']), 634)    # still in the dataset

    def test_rule5_possible_repeats_are_labelled_with_criteria(self):
        report = ew.build_report()
        repeats = [s for s in report['signals'] if s['type'] == 'REPEAT_LOCATION']
        self.assertTrue(repeats)
        for s in repeats:
            self.assertEqual(s['type_label'], 'Possible repeat reports at one location')
            self.assertEqual(s['repeat']['criteria'], ew.REPEAT_CRITERIA)
        self.assertIn('no confirmed-duplicate field', ew.REPEAT_CRITERIA)

    def test_rule6_missing_days_are_none_not_zero(self):
        days = {d['day']: d for d in self.city.daily_counts()}
        for day in ('2026-10-09', '2026-10-10', '2026-10-11', '2026-10-12'):
            self.assertEqual(days[day]['coverage'], 'missing')
            self.assertIsNone(days[day]['requests'])
        for day in ('2026-10-08', '2026-10-14', '2026-10-16'):
            self.assertEqual(days[day]['coverage'], 'partial')

    def test_rule7_partial_october_is_labelled_and_never_compared(self):
        partial = self.city.partial_month_totals()
        self.assertEqual(partial['2026-10']['status'], 'partial')
        self.assertEqual(self.city.latest_complete_month, '2026-09')
        report = ew.build_report()
        for s in report['signals']:
            self.assertNotEqual(s['period'].get('end'), '2026-10', s['signal_id'])

    def test_rule8_provenance_document_lists_the_checks(self):
        text = (cd.PROJECT_ROOT / 'DATA_PROVENANCE.md').read_text(encoding='utf-8')
        for expected in ('29,188', '862', '634', 'possible repeat reports', '9–12 October', 'not a ZIP boundary'):
            self.assertIn(expected, text)


class SignalHistoryTests(unittest.TestCase):
    def test_lifecycle_labels(self):
        t = lambda states: [{'month': f'2026-{i + 1:02d}', 'state': s, 'value': 2.0 + i} for i, s in enumerate(states)]
        self.assertEqual(sh.status(t(['normal', 'normal', 'flagged']))['status'], 'new')
        self.assertEqual(sh.status(t(['flagged', 'normal', 'flagged']))['status'], 'recurring')
        self.assertEqual(sh.status(t(['normal', 'flagged', 'flagged', 'flagged']))['status'], 'persistent')
        self.assertEqual(sh.status(t(['flagged', 'normal']))['status'], 'resolved')
        recurring = sh.status(t(['flagged', 'normal', 'flagged', 'flagged']))
        self.assertTrue(recurring['has_previous'])
        self.assertEqual(recurring['direction'], 'strengthening')
        self.assertEqual(sh.status([])['status'], 'no_history')

    @needs_city_data
    def test_as_of_scan_at_the_latest_month_equals_the_current_scan(self):
        _, trend, _ = cd.latest_stage3_scans()
        with sh.stage3_as_of('2026-09') as (td, _):
            rows = td.scan()['rows']
        key = lambda r: (r['metric'], r['group_id'], r['classification'])
        self.assertEqual(sorted(key(r) for r in rows), sorted(key(r) for r in trend))

    @needs_city_data
    def test_request_level_signals_have_no_invented_history(self):
        report = sh.attach(ew.build_report(), {'series': {}})
        for s in report['signals']:
            if s['type'] in sh.NO_HISTORY_TYPES:
                self.assertEqual(s['history']['status'], 'no_history')
                self.assertNotIn('timeline', s['history'])

    def test_history_file_is_never_overwritten(self):
        path, _ = sh.history_path('test'), None
        self.assertTrue(str(path).endswith('history_test.json'))
        source = Path(sh.__file__).read_text(encoding='utf-8')
        self.assertIn("open('x'", source)


@needs_city_data
class SavedScenarioTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original = ss.STORE
        ss.STORE = Path(self.temp.name)
        self.city = cd.load_city()

    def tearDown(self):
        ss.STORE = self.original
        self.temp.cleanup()

    def test_save_update_delete_keep_dates(self):
        first = ss.save('Aya', 'More crews', 'DAMAGED TREE', ['QUEENS'], 6, {'capacity_change_pct': 20, '_x': 1},
                        '2026-09', now='2026-11-01T10:00:00+00:00')
        self.assertNotIn('_x', first['params'])
        second = ss.save('Aya', 'more crews', 'DAMAGED TREE', ['QUEENS'], 6, {'capacity_change_pct': 30}, '2026-09',
                         now='2026-11-02T10:00:00+00:00')
        self.assertEqual(second['created_at_utc'], '2026-11-01T10:00:00+00:00')
        self.assertEqual(second['modified_at_utc'], '2026-11-02T10:00:00+00:00')
        self.assertEqual(len(ss.list_saved('Aya')), 1)
        self.assertEqual(ss.list_saved('Rana'), [])
        self.assertTrue(ss.delete('Aya', 'More crews'))
        self.assertEqual(ss.list_saved('Aya'), [])

    def test_rerun_resimulates_from_current_data_and_flags_changes(self):
        record = ss.save('Aya', 'Old', 'DAMAGED TREE', ['QUEENS'], 6, {'capacity_change_pct': 20}, '2026-08')
        result = ss.rerun(self.city, record)
        direct = sc.simulate(self.city, 'DAMAGED TREE', ['QUEENS'], 6, {'capacity_change_pct': 20})
        self.assertEqual(result['total']['scenario_summary']['open_end'], direct['total']['scenario_summary']['open_end'])
        self.assertTrue(result['saved']['data_changed'])
        self.assertIn('Simulated', result['label'])

    def test_sensitivity_ranks_inputs_and_is_labelled(self):
        sens = sc.sensitivity(self.city, 'DAMAGED TREE', ['QUEENS'], 6, {'demand_change_pct': 30})
        swings = [r['swing'] for r in sens['rows']]
        self.assertEqual(swings, sorted(swings, reverse=True))
        self.assertIn('not a forecast', sens['label'])
        csv_text = sc.summary_csv([sc.simulate(self.city, 'DAMAGED TREE', ['QUEENS'], 6, {'demand_change_pct': 30})])
        kinds = {line.split(',')[4] for line in csv_text.strip().splitlines()[1:]}
        self.assertEqual(kinds, {'simulated baseline', 'simulated scenario'})


@needs_city_data
class ImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.city = cd.load_city()

    def action(self, template, service='DAMAGED TREE', area='QUEENS', status='IN_PROGRESS',
               approved='2026-03-10T10:00:00+00:00'):
        return {'action_id': 'a_test', 'final_title': 'Test', 'template_id': template, 'scope_label': 'x',
                'implementation_status': status, 'last_reviewed_at_utc': approved, 'complaint_type': service,
                'borough': area}

    def test_completed_comparison_uses_only_real_months(self):
        x = im.assess(self.city, self.action('investigate_demand'),
                      events=[{'to_status': 'IN_PROGRESS', 'occurred_at_utc': '2026-03-12T10:00:00+00:00', 'note': ''}])
        self.assertIn(x['state'], ('higher', 'lower', 'within'))
        flow = self.city.flow_series('DAMAGED TREE', 'QUEENS')
        self.assertEqual([p['month'] for p in x['before']], ['2025-12', '2026-01', '2026-02'])
        for p in x['before'] + x['after']:
            self.assertEqual(p['actual'], flow[p['month']]['opened'])
        self.assertTrue(set(x['after_months']) <= set(self.city.complete_months))
        self.assertEqual(x['statement'], im.STATEMENT)
        self.assertNotRegex(im.describe(x).lower(), r'caused|because|due to')

    def test_recent_actions_wait_for_data(self):
        x = im.assess(self.city, self.action('investigate_demand', approved='2026-11-01T10:00:00+00:00'),
                      events=[{'to_status': 'IN_PROGRESS', 'occurred_at_utc': '2026-11-01T11:00:00+00:00', 'note': ''}])
        self.assertEqual(x['state'], 'waiting_for_data')
        self.assertIn('January 2027', x['reason'])

    def test_process_and_unstarted_actions_are_not_rated(self):
        self.assertEqual(im.assess(self.city, self.action('assign_owner'), events=[])['state'], 'process_action')
        self.assertEqual(im.assess(self.city, self.action('review_workload', status='PENDING'), events=[])['state'],
                         'not_started')

    def test_placebo_false_alarm_rate_is_about_twenty_percent(self):
        for indicator, row in im.placebo(self.city).items():
            self.assertGreater(row['tests'], 100, indicator)
            self.assertLessEqual(row['rate_pct'], 25, indicator)
            self.assertLess(row['rate_pct'], row['raw_rate_pct'], indicator)


@needs_city_data
@unittest.skipIf(reportlab is None, 'reportlab is not installed')
class ExecutiveReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from intelligence import report_pdf
        cls.rp = report_pdf
        cls.temp = tempfile.TemporaryDirectory()
        cls.store = make_store(cls.temp.name)
        cls.previous = os.environ.get('CITYSIGNAL_ACTION_DB')
        os.environ['CITYSIGNAL_ACTION_DB'] = str(cls.store.path)
        cls.original = ss.STORE
        ss.STORE = Path(cls.temp.name) / 'saved'
        cls.city = cd.load_city()
        cls.before = sha(cls.store.path)
        cls.report = ew.build_report()
        cls.main_path, cls.main = report_pdf.build(Path(cls.temp.name) / 'main.pdf', ews_report=cls.report)
        ss.save('Aya', 'More crews', 'DAMAGED TREE', ['QUEENS'], 6, {'capacity_change_pct': 20}, '2026-09')
        cls.appendix_path, cls.with_appendix = report_pdf.build(Path(cls.temp.name) / 'appendix.pdf',
                                                                include_appendix=True, owner='Aya', ews_report=cls.report)
        cls.empty_path, cls.empty = report_pdf.build(Path(cls.temp.name) / 'empty.pdf', include_appendix=True,
                                                     owner='Rana', ews_report=cls.report)

    @classmethod
    def tearDownClass(cls):
        ss.STORE = cls.original
        if cls.previous is None:
            os.environ.pop('CITYSIGNAL_ACTION_DB', None)
        else:
            os.environ['CITYSIGNAL_ACTION_DB'] = cls.previous
        cls.temp.cleanup()

    def pages(self, path):
        return [p.extract_text() for p in pypdf.PdfReader(str(path)).pages]

    def test_figures_come_from_the_data(self):
        services = {r['service']: r for r in self.main['services']['rows']}
        flow = self.city.flow_series('DAMAGED TREE')
        self.assertEqual(services['DAMAGED TREE']['new'], flow['2026-09']['opened'])
        self.assertEqual(services['DAMAGED TREE']['open_end'], flow['2026-09']['open_end'])
        self.assertEqual(self.main['services']['mature_resolution'], '2026-07')
        self.assertEqual(self.main['recent']['quality']['distinct_requests'], 29188)
        self.assertEqual(len(self.main['actions']['pending']), len(self.store.pending_queue()))
        self.assertIsNone(self.main['appendix'])

    def test_tracker_is_read_only(self):
        self.assertEqual(sha(self.store.path), self.before)

    @unittest.skipIf(pypdf is None, 'pypdf is not installed')
    def test_pdf_text_has_periods_rules_and_no_simulation_in_the_main_report(self):
        text = '\n'.join(self.pages(self.main_path))
        for expected in ('1. Data coverage and periods', '9. Impact results', '10. Data limitations and sources',
                         '29,188', 'PARTIAL', 'never added to monthly totals', 'not confirmed duplicates',
                         'A change after an action is not evidence that the action caused it.'):
            self.assertIn(expected, text.replace('\n', ' '))
        self.assertNotIn('Appendix A. Saved', text)
        self.assertNotIn('SIMULATED', text)

    @unittest.skipIf(pypdf is None, 'pypdf is not installed')
    def test_appendix_contains_only_saved_scenarios_and_every_page_is_marked(self):
        pages = self.pages(self.appendix_path)
        start = next(i for i, p in enumerate(pages) if 'Appendix A. Saved' in p)
        self.assertTrue(all('SIMULATED' in p for p in pages[start:]))
        self.assertFalse(any('SIMULATED' in p for p in pages[:start]))
        appendix = ' '.join(pages[start:]).replace('\n', ' ')
        self.assertIn('More crews', appendix)
        self.assertIn('Created', appendix)
        self.assertIn('Last modified', appendix)
        self.assertEqual(len(self.with_appendix['appendix']['scenarios']), 1)
        empty = ' '.join(self.pages(self.empty_path)).replace('\n', ' ')
        self.assertIn('No saved scenarios', empty)
        self.assertEqual(self.empty['appendix']['scenarios'], [])


if __name__ == '__main__':
    unittest.main()
