"""Apex-safe test execution facade.

This intentionally reuses SafeTestRunner's allowlisted targets and bounded
process handling. It is defense-in-depth, NOT a filesystem/OS sandbox: tests
still run with the Apex process user's permissions.
"""
from apex.verification.test_runner import SafeTestRunner

class ExecutionSandbox:
    ALLOWED_TARGETS = frozenset(SafeTestRunner.ALLOWED_TARGETS)

    def __init__(self, workspace, **limits):
        self.runner = SafeTestRunner(workspace, **limits)

    def run_tests(self, target="unit", project_root=None):
        if target not in self.ALLOWED_TARGETS:
            raise ValueError("unsupported sandbox test target")
        return self.runner.run(target, project_root=project_root)
