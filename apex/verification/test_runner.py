"""Bounded test runner with POSIX process-group and resource controls.

This is defense in depth, not an OS security sandbox: child code still runs
with the Apex process user's filesystem permissions.
"""
import os
import signal
import subprocess
import sys
import time
import tempfile
from pathlib import Path

try:  # POSIX resource limits are unavailable on some platforms.
    import resource
except ImportError:  # pragma: no cover - platform dependent
    resource = None


class SafeTestRunner:
    ALLOWED_TARGETS = {
        "unit": ["-m", "unittest", "discover", "-s", "tests/unit"],
        "integration": ["-m", "unittest", "discover", "-s", "tests/integration"],
        "security": ["-m", "unittest", "discover", "-s", "tests/security"],
    }

    def __init__(
        self, workspace, timeout=120, max_output=20000,
        max_memory_mb=1024, max_processes=32, max_file_mb=10,
    ):
        self.workspace = Path(workspace).resolve()
        self.timeout = max(1, min(int(timeout), 600))
        self.max_output = max(1000, min(int(max_output), 100000))
        self.max_memory_mb = max(128, min(int(max_memory_mb), 4096))
        self.max_processes = max(4, min(int(max_processes), 128))
        self.max_file_mb = max(1, min(int(max_file_mb), 100))

    def _apply_resource_limits(self):
        """Called in the child immediately before exec; best effort per OS."""
        if resource is None:
            return
        limits = (
            ("RLIMIT_CORE", 0),
            ("RLIMIT_CPU", self.timeout + 1),
            ("RLIMIT_FSIZE", self.max_file_mb * 1024 * 1024),
            ("RLIMIT_NOFILE", 64),
            ("RLIMIT_AS", self.max_memory_mb * 1024 * 1024),
            ("RLIMIT_NPROC", self.max_processes),
        )
        is_android = (
            hasattr(sys, "getandroidapilevel")
            or bool(os.environ.get("ANDROID_ROOT"))
        )

        for name, value in limits:
            # RLIMIT_AS can abort Python on Android/Bionic.
            # Keep the other resource limits enabled.
            if is_android and name in {"RLIMIT_AS", "RLIMIT_NPROC"}:
                continue

            limit_id = getattr(resource, name, None)
            if limit_id is None:
                continue
            try:
                hard = resource.getrlimit(limit_id)[1]
                bounded = value if hard == resource.RLIM_INFINITY else min(value, hard)
                resource.setrlimit(limit_id, (bounded, bounded))
            except (OSError, ValueError):
                # Unsupported limits must not prevent tests from running.
                continue

    @staticmethod
    def _decode_tail(value, limit):
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value[-limit:].decode("utf-8", errors="replace")
        return str(value)[-limit:]

    @staticmethod
    def _terminate_process_tree(process):
        if process.poll() is not None:
            return
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:  # pragma: no cover - non-POSIX fallback
                process.kill()
        except ProcessLookupError:
            pass
        except OSError:
            try:
                process.kill()
            except OSError:
                pass

    def run(self, target="unit", project_root=None):
        is_android = (
            hasattr(sys, "getandroidapilevel")
            or bool(os.environ.get("ANDROID_ROOT"))
        )
        if target not in self.ALLOWED_TARGETS:
            raise ValueError("unsupported test target")

        project = self.workspace if project_root is None else Path(project_root).resolve()
        try:
            project.relative_to(self.workspace)
        except ValueError:
            raise ValueError("project_root must remain inside the configured workspace")
        test_dir = project / "tests" / target
        if not test_dir.is_dir():
            return {
                "status": "not_configured", "target": target,
                "exit_code": None, "stdout": "", "stderr": "",
                "duration_seconds": 0.0,
            }

        command = [sys.executable, "-m", "unittest", "discover", "-s", str(test_dir)]
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(self.workspace),
            "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
            "LANG": os.environ.get("LANG", "C.UTF-8"),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        started = time.monotonic()
        process = None
        try:
            # File-backed output avoids unbounded in-memory PIPE buffering.
            # RLIMIT_FSIZE bounds each output file on supported POSIX systems.
            with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
                process = subprocess.Popen(
                    command, cwd=self.workspace, stdin=subprocess.DEVNULL,
                    stdout=stdout_file, stderr=stderr_file, env=env,
                    shell=False, close_fds=True,
                    start_new_session=(os.name == "posix"),
                    preexec_fn=self._apply_resource_limits if os.name == "posix" and resource else None,
                )
                try:
                    process.wait(timeout=self.timeout)
                    status = "passed" if process.returncode == 0 else "failed"
                except subprocess.TimeoutExpired:
                    self._terminate_process_tree(process)
                    process.wait()
                    status = "timeout"

                def read_tail(handle):
                    handle.flush()
                    handle.seek(0, os.SEEK_END)
                    size = handle.tell()
                    handle.seek(max(0, size - self.max_output))
                    return handle.read(self.max_output).decode("utf-8", errors="replace")

                stdout = read_tail(stdout_file)
                stderr = read_tail(stderr_file)

            return {
                "status": status, "target": target,
                "exit_code": process.returncode if status != "timeout" else None,
                "stdout": stdout, "stderr": stderr,
                "duration_seconds": round(time.monotonic() - started, 3),
                "resource_limits": {
                    "available": resource is not None,
                    "memory_mb": self.max_memory_mb,
                    "processes": None if is_android else self.max_processes,
                    "file_mb": self.max_file_mb,
                    "cpu_seconds": self.timeout + 1,
                },
                "isolation": "process_group_and_resource_limits_only",
            }

        except OSError as exc:
            return {
                "status": "failed", "target": target, "exit_code": None,
                "stdout": "", "stderr": str(exc)[-self.max_output:],
                "duration_seconds": round(time.monotonic() - started, 3),
            }
