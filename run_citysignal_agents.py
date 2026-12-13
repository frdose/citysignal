"""Run only the Phase 4 and Phase 5 agents against saved ML outputs."""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path


def run_agents(project_root, diagnostics=False, ollama_url=None, timeout=None, runner=None, with_actions=False,
               answer_requests=False, verify=False, with_operations=False, with_early_warning=False):
    """Run Phase 4 -> 5 (-> 5b). Optionally answer agent requests first and verify everything last."""
    root=Path(project_root).resolve()
    invoke=runner or subprocess.run
    if answer_requests and not diagnostics:
        print('[agents] Answering open agent requests (forecast refreshes, trend re-scans) before Phase 4.',flush=True)
        answered=invoke([sys.executable,'-u',str(root/'run_citysignal_agent_requests.py')],cwd=root,check=False)
        if answered.returncode!=0:
            print('[agents] Some requests could not be answered; their requesters were told. Continuing.',flush=True)
    code=_run_chain(root,invoke,diagnostics,ollama_url,timeout,with_actions or with_operations)
    if with_operations and code==0 and not diagnostics:
        print('[agents] Intelligence Operations: verifying budget, facilities and resources and routing approvals.',flush=True)
        code=invoke([sys.executable,'-u',str(root/'run_citysignal_operations.py'),'assess'],cwd=root,check=False).returncode
    if with_early_warning and code==0 and not diagnostics:
        run_early_warning(root,invoke)
    if not verify:
        return code
    print('[agents] Verification agent: checking every stage of the pipeline.',flush=True)
    verified=invoke([sys.executable,'-u',str(root/'run_citysignal_verification.py')],cwd=root,check=False)
    return code or verified.returncode


def _run_chain(root, invoke, diagnostics, ollama_url, timeout, with_actions):
    output=root/'problem_detection/problem_detection_outputs'
    before=set(output.glob('*/problems.json'))
    shared=[]
    if ollama_url: shared.extend(['--ollama-url',ollama_url])
    if timeout is not None: shared.extend(['--timeout',str(timeout)])
    phase4=[sys.executable,'-u',str(root/'run_citysignal_problem_detection.py'),'--output-dir',str(output),*shared]
    if diagnostics: phase4.append('--evidence-only')
    print('[agents] Phase 4: reading saved ML artifacts; ML pipelines will not run.',flush=True)
    result=invoke(phase4,cwd=root,check=False)
    expected=2 if diagnostics else 0
    if result.returncode!=expected:
        print('[agents] Stopped: Phase 4 did not complete in the requested mode.',flush=True)
        return result.returncode or 1
    created=set(output.glob('*/problems.json'))-before
    if len(created)!=1:
        print('[agents] Stopped: cannot identify exactly one new Phase 4 report. Avoid concurrent runs or pass --phase4-file to Phase 5 directly.',flush=True)
        return 1
    path=created.pop()
    try:
        report=json.loads(path.read_text(encoding='utf-8'))
        if report.get('phase')!=4 or report.get('status')!=('partial' if diagnostics else 'completed'):
            raise ValueError('Unexpected Phase 4 report status')
        if not diagnostics:
            checks=json.loads(path.with_name('acceptance.json').read_text(encoding='utf-8'))
            if checks.get('status')!='pass': raise ValueError('Phase 4 acceptance checks did not pass')
    except (OSError,ValueError,TypeError,AttributeError) as error:
        print('[agents] Stopped: invalid Phase 4 handoff: '+str(error),flush=True)
        return 1
    phase5=[sys.executable,'-u',str(root/'run_citysignal_decision_agent.py'),'--phase4-file',str(path),*shared]
    if diagnostics: phase5.extend(['--rules-only','--allow-partial-input'])
    print('[agents] Phase 5: using the exact Phase 4 report '+str(path),flush=True)
    decision_output=root/'decision_agent/decision_outputs'
    decisions_before=set(decision_output.glob('*/decisions.json'))
    result=invoke(phase5,cwd=root,check=False)
    print('[agents] Finished. '+('Diagnostic mode is partial; no AI decisions were executed.' if diagnostics else 'Review the final Phase 5 report and acceptance checks.'),flush=True)
    if not with_actions:
        return result.returncode
    return run_action_agent(root,invoke,result.returncode,decisions_before,diagnostics)


def run_action_agent(root,invoke,phase5_returncode,decisions_before,diagnostics):
    """Optional Phase 5b: propose actions from the exact Phase 5 report just published. Nothing is executed."""
    if diagnostics or phase5_returncode!=0:
        print('[agents] Phase 5b skipped: it needs a completed Phase 5 run (not diagnostics).',flush=True)
        return phase5_returncode
    created=set((root/'decision_agent/decision_outputs').glob('*/decisions.json'))-decisions_before
    if len(created)!=1:
        print('[agents] Stopped: cannot identify exactly one new Phase 5 report for Phase 5b.',flush=True)
        return 1
    path=created.pop()
    phase5b=[sys.executable,'-u',str(root/'run_citysignal_action_agent.py'),'--phase5-file',str(path)]
    print('[agents] Phase 5b: proposing actions from '+str(path)+'. Actions await human approval; nothing is executed.',flush=True)
    result=invoke(phase5b,cwd=root,check=False)
    print('[agents] Phase 5b finished. Review proposed actions in CitySignal (Decision Case page).',flush=True)
    return result.returncode


def run_early_warning(root,invoke):
    """Re-check early-warning signals against the decisions just published and save them (read-only on all inputs).
    A failure here is reported but does not change the result of the agent run."""
    print('[agents] Early Warning: checking for emerging problems and which of them the new decisions cover.',flush=True)
    result=invoke([sys.executable,'-u','-m','intelligence.early_warning'],cwd=root,check=False)
    if result.returncode!=0:
        print('[agents] Early Warning could not be saved; the app still computes it from the current data.',flush=True)
    return result.returncode


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--diagnostics',action='store_true',help='Evidence-only Phase 4 plus rules-only Phase 5; does not call Qwen or any ML pipeline')
    parser.add_argument('--ollama-url')
    parser.add_argument('--timeout',type=int)
    parser.add_argument('--with-actions',action='store_true',help='After a completed Phase 5 run, run the Phase 5b Action Agent (proposals only; human approval required)')
    parser.add_argument('--with-operations',action='store_true',help='Also assess feasibility, apply the risk-based approval policy and email managers (implies --with-actions)')
    parser.add_argument('--answer-requests',action='store_true',help='First answer open agent requests on the message board (forecast refreshes and trend re-scans; runs ML, no LLM)')
    parser.add_argument('--with-early-warning',action='store_true',help='After a completed run, save the Early Warning report (signals checked against the new decisions)')
    parser.add_argument('--verify',action='store_true',help='Finally run the Verification agent over every pipeline stage')
    args=parser.parse_args(argv)
    if args.timeout is not None and args.timeout<=0: parser.error('Timeout must be positive')
    return run_agents(Path(__file__).resolve().parent,args.diagnostics,args.ollama_url,args.timeout,with_actions=args.with_actions,
                      answer_requests=args.answer_requests,verify=args.verify,with_operations=args.with_operations,
                      with_early_warning=args.with_early_warning)


if __name__=='__main__':raise SystemExit(main())
