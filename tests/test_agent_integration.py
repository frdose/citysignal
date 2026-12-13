import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from run_citysignal_agents import run_agents


class AgentIntegrationTests(unittest.TestCase):
    def test_full_chain_pins_new_report_and_never_calls_ml(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);calls=[]
            def fake(command,**kwargs):
                calls.append(command)
                if len(calls)==1:
                    output=Path(command[command.index('--output-dir')+1])/'new_run';output.mkdir(parents=True)
                    (output/'problems.json').write_text(json.dumps({'phase':4,'status':'completed'}))
                    (output/'acceptance.json').write_text(json.dumps({'status':'pass'}))
                return subprocess.CompletedProcess(command,0)
            self.assertEqual(run_agents(root,runner=fake),0)
            self.assertEqual([Path(c[2]).name for c in calls],['run_citysignal_problem_detection.py','run_citysignal_decision_agent.py'])
            self.assertEqual(Path(calls[1][calls[1].index('--phase4-file')+1]).parent.name,'new_run')
    def test_partial_phase4_stops_full_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            calls=[]
            def fake(command,**kwargs):calls.append(command);return subprocess.CompletedProcess(command,2)
            self.assertEqual(run_agents(directory,runner=fake),2);self.assertEqual(len(calls),1)
    def test_diagnostics_explicitly_allow_partial_without_qwen(self):
        with tempfile.TemporaryDirectory() as directory:
            calls=[]
            def fake(command,**kwargs):
                calls.append(command)
                if len(calls)==1:
                    output=Path(command[command.index('--output-dir')+1])/'diagnostic';output.mkdir(parents=True)
                    (output/'problems.json').write_text(json.dumps({'phase':4,'status':'partial'}))
                return subprocess.CompletedProcess(command,2)
            self.assertEqual(run_agents(directory,diagnostics=True,runner=fake),2)
            self.assertIn('--evidence-only',calls[0]);self.assertIn('--rules-only',calls[1]);self.assertIn('--allow-partial-input',calls[1])

if __name__=='__main__':unittest.main()
