import tempfile,unittest
from pathlib import Path
from apex.execution.workspace import WorkspaceManager
from apex.core.errors import WorkspaceViolation
from apex.verification.test_runner import SafeTestRunner

class SecurityBoundaryTests(unittest.TestCase):
 def test_workspace_rejects_parent_traversal(self):
  with tempfile.TemporaryDirectory() as d:
   w=WorkspaceManager(Path(d)/'workspace')
   with self.assertRaises(WorkspaceViolation): w.resolve('../outside')
 def test_workspace_rejects_absolute_path(self):
  with tempfile.TemporaryDirectory() as d:
   w=WorkspaceManager(d)
   with self.assertRaises(WorkspaceViolation): w.resolve('/etc/passwd')
 def test_test_runner_rejects_arbitrary_target(self):
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(ValueError): SafeTestRunner(d).run('../../etc')
