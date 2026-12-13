import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone
from problem_detection.problem_detection_agent import Detector, LocalQwen, enrich, timestamp

class Phase4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.project=self.root/'AI';self.data=self.root/'Data'
        self.project.mkdir();self.data.mkdir()
    def tearDown(self): self.tmp.cleanup()
    def scan(self,name,classification='worsening_delay',broken=False):
        p=self.project/'ml/ml_outputs/trends_anomalies'/name;p.mkdir(parents=True)
        (p/'findings.json').write_text(json.dumps({'run_id':name,'analyses':['trend'],'metrics':['resolution_time'],'findings':{}}))
        (p/'trend_scan.csv').write_text('invalid' if broken else 'analysis,metric,group_id,classification,latest_month,recent_values\ntrend,resolution_time,borough_analysis=BRONX,'+classification+',2026-07-01,"[1,2,3]"\n')
        return p
    def test_latest_invalid_falls_back_and_normal_is_authoritative(self):
        old=self.scan('2026-10-20_120000_old')
        self.scan('2026-10-21_120000_bad',broken=True)
        d=Detector(self.project,self.data);r=d.run()
        self.assertEqual(len(r['problems']),1)
        self.assertIn(str(old),r['coverage']['trend:resolution_time']['path'])
        self.scan('2026-10-22_120000_normal',classification='normal')
        self.assertEqual(Detector(self.project,self.data).run()['problems'],[])
    def test_evidence_integrity_and_staleness(self):
        p=self.scan('2026-10-20_120000_old');before=(p/'trend_scan.csv').read_bytes()
        r=Detector(self.project,self.data,datetime(2026,10,25,tzinfo=timezone.utc)).run()
        self.assertEqual(before,(p/'trend_scan.csv').read_bytes())
        self.assertTrue(any('days old' in x for x in r['problems'][0]['limitations']))
        self.assertEqual(len(r['sources'][0]['sha256']),64)
    def test_missing_evidence_does_not_invent_cases(self):
        r=Detector(self.project,self.data).run();self.assertEqual(r['problems'],[])
        self.assertEqual(r['coverage']['trend:request_volume']['status'],'missing')
    def test_forecast_latest_invalid_fallback_by_scope(self):
        base=self.project/'ml/ml_outputs/artifacts/runs'
        for day,valid in ((20,True),(21,False)):
            p=base/f'2026-10-{day}_120000_forecast';p.mkdir(parents=True)
            (p/'results.json').write_text(json.dumps({'reliable':True,'configuration':{'filters':{'agency':'DOT'},'target_column':'service_requests','frequency':'MS'}}))
            (p/'forecasts.csv').write_text('timestamp,prediction\n2026-10-01,'+('150' if valid else 'nan')+'\n')
            (p/'historical_actuals.csv').write_text('timestamp,actual\n2025-10-01,100\n2026-09-01,120\n')
        r=Detector(self.project,self.data).run()
        self.assertEqual(r['coverage']['forecasts']['selected_scopes'],1)
        self.assertEqual(r['problems'][0]['scope'],{'agency':'DOT'})
        self.assertEqual(r['problems'][0]['signals'][0]['classification'],'forecast_demand_pressure')
    def test_support_does_not_join_citywide_call_center_to_borough(self):
        self.scan('2026-10-20_120000_old')
        p=self.data/'processed/customer_satisfaction';p.mkdir(parents=True)
        (p/'customer_satisfaction_monthly_aggregate.csv').write_text('year_month,survey_responses,avg_overall_satisfaction\n2026-07,100,2.5\n')
        r=Detector(self.project,self.data).run()
        self.assertFalse(any(x['kind']=='call_center_experience' for x in r['evidence']))
    def test_small_survey_samples_do_not_create_problem(self):
        p=self.scan('2026-10-20_120000_old')
        (p/'findings.json').write_text(json.dumps({'analyses':['trend'],'metrics':['resolution_satisfaction'],'findings':{}}))
        (p/'trend_scan.csv').write_text('analysis,metric,group_id,classification,latest_month,recent_responses\ntrend,resolution_satisfaction,citywide,sustained_decline,2026-07-01,"[100,2,100]"\n')
        self.assertEqual(Detector(self.project,self.data).run()['problems'],[])
    def test_service_name_case_is_normalized_without_changing_source(self):
        p=self.data/'processed/resolution_satisfaction';p.mkdir(parents=True)
        f=p/'resolution_satisfaction_monthly_aggregate.csv'
        f.write_text('year_month,agency,complaint_type,borough_analysis,survey_responses,satisfied_responses,avg_satisfaction_score\n2026-07,NYPD,Illegal Parking,BRONX,100,30,2.5\n')
        before=f.read_bytes()
        d=Detector(self.project,self.data)
        ids,gaps=d.support('complaint_type=ILLEGAL PARKING | borough_analysis=BRONX','2026-07-01')
        self.assertTrue(any(e['kind']=='resolution_experience' for e in d.ev.items))
        self.assertEqual(f.read_bytes(),before)
        self.assertEqual(d.ev.items[0]['value']['summary'][0]['satisfaction_rate_pct'],30)
    def test_readable_report_cannot_claim_qwen_pass_in_evidence_mode(self):
        from problem_detection.problem_detection_agent import write_reports
        self.scan('2026-10-20_120000_old')
        r=Detector(self.project,self.data).run()
        r.update({'run_id':'test','status':'partial','agent':{'status':'not_run'}})
        checks=write_reports(r,self.root)
        qwen=next(c for c in checks['checks'] if c['requirement']=='Local Qwen3 8B explanations completed')
        self.assertEqual(qwen['status'],'pending_or_failed')
        self.assertTrue((self.root/'report.md').exists())
        self.assertTrue((self.root/'acceptance.json').exists())
    def test_local_only(self):
        for url in ('https://api.example.com','http://192.168.0.2:11434','http://user@localhost:11434'):
            with self.assertRaises(ValueError): LocalQwen(url)
    def test_qwen_failure_preserves_verified_evidence(self):
        self.scan('2026-10-20_120000_old');r=Detector(self.project,self.data).run()
        class Broken:
            def explain(self,*args): raise ValueError('bad reference')
        enrich(r,Broken());self.assertEqual(r['agent']['status'],'degraded')
        self.assertEqual(r['problems'][0]['explanation_status'],'qwen_failed')
        self.assertTrue(r['problems'][0]['evidence_ids'])
    def test_mock_ollama_transport_and_reference_validation(self):
        import threading
        from http.server import BaseHTTPRequestHandler,HTTPServer
        captured=[]
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                captured.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                self.send_response(200);self.end_headers()
                self.wfile.write(json.dumps({'done':True,'message':{'content':json.dumps({'evidence_ids':['e1'],'interpretation':'Observed delay warrants review.','uncertainties':['Cause unknown.']})}}).encode())
            def log_message(self,*args): pass
        server=HTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            client=LocalQwen('http://127.0.0.1:'+str(server.server_port))
            self.assertFalse(client.explain({'evidence_ids':['e1']},[])['verified'])
            with self.assertRaises(ValueError):client.explain({'evidence_ids':['e2']},[])
            self.assertEqual(captured[0]['model'],'qwen3:8b');self.assertFalse(captured[0]['stream'])
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
