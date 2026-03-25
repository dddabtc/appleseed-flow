import json, time, logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s: %(message)s')
from engine.autoresearch.evaluate_fn import make_evaluate_fn
from engine.autoresearch.llm_utils import LLMPricing
from engine.llm_openai_compat import wire_openai_compat
wire_openai_compat(model='gpt-5.4', api_base='https://www.right.codes/codex/v1', api_key='sk-5a01fc31c79e437c848992bf76951ad0', timeout=300)
eval_fn = make_evaluate_fn(llm_url='https://www.right.codes/codex/v1', llm_model='gpt-5.4', tasks_path='/home/ubuntu/clawd/atlas-flow/data/bank_tasks.json', project_dir='/home/ubuntu/clawd/atlas-flow', think=False, compile_mode='agent_loop', agent_max_steps=15, pricing=LLMPricing(input_per_m_tokens=0.0, output_per_m_tokens=0.0), api_key='sk-5a01fc31c79e437c848992bf76951ad0')

print('=== atlas-flow FULL 134 tasks — gpt-5.4 (post-bugfix 135bdba) ===')
t0 = time.time()
score, details = eval_fn(count=134, mode='full', hypothesis=None)
elapsed = time.time() - t0
print(f'Score: {score:.4f} ({details["passed"]}/{details["total_tasks"]}) Elapsed: {elapsed:.1f}s')
print(f'Completed: {details["completed"]}/{details["total_tasks"]}')
print(f'Errors: {details.get("error_breakdown", {})}')

from collections import defaultdict
by_type = defaultdict(lambda: {'pass':0,'fail':0,'reasons':defaultdict(int)})
for tr in details.get('task_results', []):
    tname = tr['label'].rsplit('_v',1)[0]
    if tr.get('passed'):
        by_type[tname]['pass'] += 1
    else:
        by_type[tname]['fail'] += 1
        r = tr.get('failure_reason','unknown')
        by_type[tname]['reasons'][r] += 1
print()
print('Per task type:')
for tname in sorted(by_type):
    d = by_type[tname]
    total = d['pass']+d['fail']
    pct = d['pass']/total*100
    reasons = ', '.join(f'{k}:{v}' for k,v in d['reasons'].items())
    print(f'  {tname}: {d["pass"]}/{total} ({pct:.0f}%) failures: {reasons}')

print()
print('Failed tasks:')
for tr in details.get('task_results', []):
    if not tr.get('passed'):
        o = tr.get('outcome', {})
        print(f'  ❌ {tr["label"]}: dirgraph={o.get("dirgraph_satisfied")} action={o.get("action_successfully_called")} db={o.get("database_match")} constraint={o.get("constraint_not_violated")} agent_completed={o.get("agent_completed")} reason={tr.get("failure_reason")}')

# Save full details to JSON
with open('/home/ubuntu/clawd/atlas-flow/full134_results.json', 'w') as f:
    json.dump(details, f, indent=2, default=str)
print('\nFull details saved to full134_results.json')
