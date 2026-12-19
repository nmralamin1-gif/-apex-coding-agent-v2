import os
import signal
import tempfile
import time
import unittest
from pathlib import Path

from apex.verification.test_runner import SafeTestRunner


class SafeTestRunnerTests(unittest.TestCase):
    def test_not_configured_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            result = SafeTestRunner(directory).run("integration")
            self.assertEqual(result["status"], "not_configured")

    def test_runs_only_allowlisted_unit_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            test_dir = Path(directory, "tests", "unit")
            test_dir.mkdir(parents=True)
            (test_dir / "test_x.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n"
                " def test_ok(self): self.assertTrue(True)\n"
            )
            result = SafeTestRunner(directory, timeout=10).run("unit")
            self.assertEqual(result["status"], "passed")
            self.assertEqual(result["exit_code"], 0)
            self.assertEqual(result["isolation"], "process_group_and_resource_limits_only")

    def test_timeout_kills_child_process_group(self):
        with tempfile.TemporaryDirectory() as directory:
            test_dir = Path(directory, "tests", "unit")
            test_dir.mkdir(parents=True)
            pid_file = Path(directory, "child.pid")
            (test_dir / "test_hang.py").write_text(
                "import subprocess, sys, time\n"
                "p=subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                f"open({str(pid_file)!r}, 'w').write(str(p.pid))\n"
                "time.sleep(30)\n"
            )
            result = SafeTestRunner(directory, timeout=1).run("unit")
            self.assertEqual(result["status"], "timeout")
            self.assertTrue(pid_file.exists())
            child_pid = int(pid_file.read_text())
            # A killed orphan may briefly remain as a zombie until init reaps it.
            proc_stat = Path(f"/proc/{child_pid}/stat")
            if proc_stat.exists():
                state = proc_stat.read_text().split()[2]
                self.assertEqual(state, "Z", "child process is still running")
            else:
                with self.assertRaises(ProcessLookupError):
                    os.kill(child_pid, 0)

    def test_output_is_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            test_dir = Path(directory, "tests", "unit")
            test_dir.mkdir(parents=True)
            (test_dir / "test_output.py").write_text(
                "import unittest\n"
                "class OutputTest(unittest.TestCase):\n"
                " def test_output(self): print('X' * 50000)\n"
            )
            result = SafeTestRunner(directory, timeout=10, max_output=1000).run("unit")
            self.assertEqual(result["status"], "passed")
            self.assertLessEqual(len(result["stdout"]), 1000)

    def test_runs_unit_suite_inside_validated_project_subdirectory(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory, "apex-live-test")
            test_dir = project / "tests" / "unit"
            test_dir.mkdir(parents=True)
            (test_dir / "test_nested.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n"
                " def test_ok(self): self.assertEqual(2 + 2, 4)\n"
            )
            result = SafeTestRunner(directory, timeout=10).run("unit", project_root=project)
            self.assertEqual(result["status"], "passed")

    def test_rejects_project_root_outside_workspace(self):
        with tempfile.TemporaryDirectory() as workspace, tempfile.TemporaryDirectory() as outside:
            with self.assertRaises(ValueError):
                SafeTestRunner(workspace).run("unit", project_root=outside)

    def test_rejects_arbitrary_target(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                SafeTestRunner(directory).run("../../etc")
