import tempfile,unittest
from pathlib import Path
from apex.execution.workspace import WorkspaceManager
from apex.intelligence.project_analyzer import ProjectAnalyzer

class ProjectAnalysisIntegrationTests(unittest.TestCase):
 def test_multi_file_project_analysis_and_cache(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); (root/'a.py').write_text('from b import run\ndef main(): return run()\n'); (root/'b.py').write_text('def run(): return 1\n')
   workspace=WorkspaceManager(root); analyzer=ProjectAnalyzer(workspace); report=analyzer.analyze('.')
   self.assertTrue(report['analyzed']); self.assertGreaterEqual(report['index']['total_symbols'],2); self.assertGreaterEqual(report['dependency_graph']['total_nodes'],1)
   self.assertTrue(analyzer.analyze('.')['cached'])
   (root/'b.py').write_text('def run(): return 2\n')
   self.assertFalse(analyzer.analyze('.') ['cached'])
