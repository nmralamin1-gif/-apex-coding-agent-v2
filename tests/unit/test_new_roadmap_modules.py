import tempfile,unittest
from pathlib import Path
from apex.intelligence.context_packer import ContextPacker
from apex.intelligence.code_quality import CodeQualityAnalyzer
from apex.core.planning import TaskPlanner
from apex.core.coding_workflow import CodingWorkflow,WorkflowState
from apex.verification.benchmark import benchmark_callable
from apex.verification.security_checks import provider_url_findings, audit_settings
from apex.core.config import Settings

class RoadmapModuleTests(unittest.TestCase):
 def test_context_packer_budget_and_dedup(self):
  p=ContextPacker(max_chars=80,max_chunks=4); x={'path':'a.py','start_line':1,'end_line':2,'text':'x'*100,'score':1}
  r=p.pack([x,x]); self.assertLessEqual(r['total_chars'],80); self.assertEqual(r['included'],1); self.assertTrue(r['truncated'])
 def test_context_packer_ranks_query(self):
  r=ContextPacker().pack([{'path':'a.py','start_line':1,'end_line':1,'text':'other'},{'path':'b.py','start_line':1,'end_line':1,'text':'needle here'}],query='needle'); self.assertEqual(r['chunks'][0]['path'],'b.py')
 def test_quality_reports_syntax_error(self):
  with tempfile.TemporaryDirectory() as d:
   Path(d,'bad.py').write_text('def broken(:\n')
   r=CodeQualityAnalyzer().analyze(d); self.assertEqual(r['findings'][0]['code'],'syntax_error')
 def test_quality_metrics(self):
  with tempfile.TemporaryDirectory() as d:
   Path(d,'ok.py').write_text('class A:\n def f(self):\n  if True: return 1\n')
   r=CodeQualityAnalyzer().analyze(d); self.assertEqual(r['files_analyzed'],1); self.assertEqual(r['metrics'][0]['classes'],1)
 def test_planner_criteria_and_dependency_order(self):
  p=TaskPlanner().create_plan('Refactor module'); self.assertEqual(len(p['steps']),5); self.assertEqual(p['steps'][1]['depends_on'],[p['steps'][0]['id']])
 def test_planner_flags_destructive(self): self.assertTrue(TaskPlanner().create_plan('delete production data')['requires_approval'])
 def test_workflow_transition(self):
  w=CodingWorkflow(); w.transition('planned'); w.transition('editing'); w.transition('review'); w.transition('verify'); self.assertEqual(w.transition('completed')['state'],'completed')
 def test_workflow_rejects_invalid_transition(self):
  with self.assertRaises(ValueError): CodingWorkflow().transition('editing')
 def test_benchmark_metrics(self):
  r=benchmark_callable(lambda: sum(range(10)),3); self.assertEqual(r['iterations'],3); self.assertGreaterEqual(r['p95_ms'],0)
 def test_security_checks_private_ip(self): self.assertIn('non_public_ip',[x['code'] for x in provider_url_findings('https://127.0.0.1/v1')])
 def test_security_checks_https(self): self.assertIn('https_required',[x['code'] for x in provider_url_findings('http://example.com')])
 def test_settings_warn_on_non_loopback(self):
  cfg=Settings(host='0.0.0.0',api_token='x'*40); self.assertIn('non_loopback_bind',[x['code'] for x in audit_settings(cfg)])
