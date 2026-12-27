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
def test_tracing_signature_mismatch_never_crashes():
 # Regression: Sentry issue 7916890426, start_span() rejected op=
 # after attributes= was already rejected, crashing the run.
 import agent
 class Ctx:
  def __enter__(self): return self
  def __exit__(self,*a): pass
 class FakeSentry:
  def start_span(self,name=None,**kw):
   if kw: raise TypeError(f"start_span() got an unexpected keyword argument '{next(iter(kw))}'")
   return Ctx()
 old=(agent._SENTRY,agent._SENTRY_TRIED)
 agent._SENTRY,agent._SENTRY_TRIED=FakeSentry(),True
 try: assert run_case(cases[0],'v2')['correct']
 finally: agent._SENTRY,agent._SENTRY_TRIED=old
