import json
from agent import run_case
cases=json.load(open('cases.json'))
def test_v2_all_correct(): assert all(run_case(c,'v2')['correct'] for c in cases)
def test_v1_stale_fee_fails(): assert sum(run_case(c,'v1')['correct'] for c in cases)==8
def test_span_tree():
 r=run_case(cases[0],'v2'); ops=[s['op'] for s in r['spans']]
 assert ops[0]=='gen_ai.chat' and 'gen_ai.execute_tool' in ops and r['spans'][-1]['op']=='gen_ai.invoke_agent'
def test_no_sentry_claim_without_dsn():
 import os; assert not os.environ.get('SENTRY_DSN')
