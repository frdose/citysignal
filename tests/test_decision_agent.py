import copy
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from decision_agent.decision_agent import DecisionSession, LocalOllama, run_case, rules_only_case
from decision_agent.decision_agent import ContractError, select_phase4, validate_phase4, verify_sources
from decision_agent.decision_agent import assess, load_policy

NOW=datetime(2026,10,27,tzinfo=timezone.utc)
POLICY_PATH=Path(__file__).resolve().parents[1]/'decision_agent/decision_config.json'

class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        source=self.root/'source.csv';source.write_text('value\n1\n');self.source=source
        def entry(eid,kind,value):return {'evidence_id':eid,'source_id':'s1','locator':{'csv_line':2},'kind':kind,'value':value}
        self.case={'problem_id':'p1','group_id':'complaint_type=ILLEGAL PARKING | borough_analysis=BRONX','scope':{'complaint_type':'ILLEGAL PARKING','borough_analysis':'BRONX'},
            'signals':[{'metric':'resolution_time','classification':'worsening_delay','period':'2026-10-01','evidence_ids':['e1','e2','e3']},
                       {'metric':'resolution_satisfaction','classification':'sustained_decline','period':'2026-10-01','evidence_ids':['e4','e2','e3']}],
            'evidence_ids':['e1','e2','e3','e4'],'limitations':['Cause unknown.'],'verified_explanation':'Delay and satisfaction signals.'}
        self.report={'schema_version':'1.0','phase':4,'run_id':'r4','generated_at_utc':'2026-10-26T12:00:00+00:00','status':'completed',
            'problems':[self.case],'sources':[{'source_id':'s1','path':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}],
            'evidence':[entry('e1','ml_trend',{'recent_values':'[2,3,4]'}),entry('e2','operational',{'scope':self.case['scope'],'summary':[]}),
                        entry('e3','resolution_experience',{'scope':self.case['scope'],'summary':[]}),entry('e4','ml_trend',{'recent_responses':'[100,120,150]'})]}
        self.policy=load_policy(POLICY_PATH);self.evidence={e['evidence_id']:e for e in self.report['evidence']}
        self.checks=verify_sources(self.report,[self.root]);self.trace=[]
    def tearDown(self):self.temp.cleanup()
    def assessment(self):return assess(self.case,self.evidence,self.checks,self.policy,NOW,self.report['status'])
    def session(self):return DecisionSession(self.case,self.report,self.checks,self.policy,NOW,self.trace.append)
    def test_fresh_combined_signals_high_risk(self):
        a=self.assessment();self.assertEqual(a['risk_level'],'HIGH');self.assertIn('ESCALATE_FOR_REVIEW',a['allowed_decisions']);self.assertFalse(a['risk_is_calibrated_probability'])
    def test_stale_signal_cannot_be_escalated(self):
        self.case['signals'][0]['period']='2026-07-01';a=self.assessment()
        self.assertEqual(a['quality'],'historical_only');self.assertEqual(a['allowed_decisions'],['REFRESH_EVIDENCE'])
        s=self.session();s.dispatch('inspect_case',{});s.dispatch('assess_risk',{})
        with self.assertRaises(ContractError):s.dispatch('record_decision',{'decision':'ESCALATE_FOR_REVIEW','evidence_ids':['e1','e2','e3','e4'],'rationale':'Escalate.','uncertainties':['Cause unknown.']})
    def test_changed_source_blocks_current_risk(self):
        self.source.write_text('changed');self.checks=verify_sources(self.report,[self.root]);a=self.assessment()
        self.assertEqual(a['risk_level'],'UNASSESSED');self.assertEqual(a['allowed_decisions'],['REVIEW_EVIDENCE'])
    def test_untrusted_source_not_read(self):
        self.assertEqual(verify_sources(self.report,[self.root/'different'])['s1']['status'],'outside_trusted_roots')
    def test_survey_sample_guard(self):
        self.evidence['e4']['value']['recent_responses']='[100,2,150]';self.assertEqual(self.assessment()['risk_level'],'UNASSESSED')
    def test_citywide_evidence_cannot_be_attributed_to_borough(self):
        self.evidence['e3']['kind']='call_center_experience';self.evidence['e3']['value']['scope']={}
        self.assertIn('Citywide call-center evidence cannot support a subgroup decision',self.assessment()['blocking_reasons'])
    def test_contract_rejects_unknown_and_duplicate_ids(self):
        validate_phase4(self.report);self.report['evidence'].append(copy.deepcopy(self.report['evidence'][0]))
        with self.assertRaises(ContractError):validate_phase4(self.report)
        self.report['evidence'].pop();self.case['evidence_ids'].append('invented')
        with self.assertRaises(ContractError):validate_phase4(self.report)
    def test_newest_valid_selection_uses_metadata_not_folder_name(self):
        for name,stamp in (('zz_old','2026-10-25T00:00:00Z'),('aa_new','2026-10-26T00:00:00Z')):
            d=copy.deepcopy(self.report);d['generated_at_utc']=stamp;folder=self.root/name;folder.mkdir();(folder/'problems.json').write_text(json.dumps(d))
        p,_,_,_=select_phase4(self.root);self.assertEqual(p.parent.name,'aa_new')
        (self.root/'aa_new/problems.json').write_text('invalid');p,_,_,warnings=select_phase4(self.root);self.assertEqual(p.parent.name,'zz_old');self.assertTrue(warnings)
    def test_partial_requires_explicit_opt_in(self):
        self.report['status']='partial'
        with self.assertRaises(ContractError):validate_phase4(self.report)
        validate_phase4(self.report,True);self.assertEqual(self.assessment()['allowed_decisions'],['REVIEW_EVIDENCE'])
    def test_tools_require_inspection_and_assessment(self):
        s=self.session()
        with self.assertRaises(ContractError):s.dispatch('assess_risk',{})
        with self.assertRaises(ContractError):s.dispatch('send_message',{})
        with self.assertRaises(ContractError):s.dispatch('inspect_evidence',{'evidence_ids':['not_in_case']})
    def test_agent_controls_actual_tool_loop_and_cannot_execute(self):
        class FakeAgent:
            def turn(inner,messages):
                n=sum(m.get('role')=='assistant' for m in messages)
                if n==0:name='inspect_case';args={}
                elif n==1:name='assess_risk';args={}
                else:
                    a=json.loads(messages[-1]['content']);name='record_decision';args={'decision':a['allowed_decisions'][-1],'evidence_ids':a['required_evidence_ids'],'rationale':'Review corroborated delay and survey evidence.','uncertainties':['Cause unknown.']}
                return {'role':'assistant','content':'','tool_calls':[{'function':{'name':name,'arguments':args}}]}
        result=run_case(self.case,self.report,self.checks,self.policy,NOW,FakeAgent(),self.trace.append)
        self.assertEqual(result['agent_status'],'completed');self.assertEqual(result['decision'],'ESCALATE_FOR_REVIEW')
        self.assertEqual([x['tool'] for x in self.trace if x['event']=='tool_call'],['inspect_case','assess_risk','record_decision'])
        self.assertEqual(result['execution'],{'status':'not_configured','enabled':False,'action':None});self.assertFalse(result['agent_reasoning']['verified'])
    def test_free_text_does_not_count_as_agent_decision(self):
        class TextOnly:
            def turn(self,messages):return {'role':'assistant','content':'A decision without tools.'}
        with self.assertRaises(RuntimeError):run_case(self.case,self.report,self.checks,self.policy,NOW,TextOnly(),self.trace.append,3)
    def test_local_endpoint_restrictions(self):
        for url in ('https://localhost:11434','http://example.com','http://localhost:11434/api','http://user@127.0.0.1'):
            with self.assertRaises(ValueError):LocalOllama(url)
    def test_diagnostics_are_not_completed_agent_decisions(self):
        result=rules_only_case(self.case,self.report,self.checks,self.policy,NOW);self.assertEqual(result['agent_status'],'not_run');self.assertNotIn('decision',result)
    def test_required_support_citations_cannot_be_omitted(self):
        s=self.session();s.dispatch('inspect_case',{});s.dispatch('assess_risk',{})
        with self.assertRaises(ContractError):s.dispatch('record_decision',{'decision':'INVESTIGATE','evidence_ids':['e1'],'rationale':'Investigate.','uncertainties':['Unknown cause.']})
    def test_optional_case_and_scope_are_validated(self):
        s=self.session()
        result=s.dispatch('inspect_case',{'case_id':'p1','scope':self.case['scope']})
        self.assertEqual(result['problem_id'],'p1')
        s.dispatch('assess_risk',{'case_id':'p1'})
        with self.assertRaises(ContractError):s.dispatch('inspect_case',{'case_id':'another-case'})
        with self.assertRaises(ContractError):s.dispatch('inspect_case',{'scope':{'agency':'DOT'}})
    def test_policy_cannot_disable_minimum_sample_guard(self):
        p=self.root/'bad.json';bad=copy.deepcopy(self.policy);bad['minimum_survey_responses']=1;p.write_text(json.dumps(bad))
        with self.assertRaises(ContractError):load_policy(p)
    def test_inputs_remain_unchanged(self):
        before=self.source.read_bytes();original=copy.deepcopy(self.report);self.assessment();rules_only_case(self.case,self.report,self.checks,self.policy,NOW)
        self.assertEqual(before,self.source.read_bytes());self.assertEqual(original,self.report)

if __name__=='__main__':unittest.main()
