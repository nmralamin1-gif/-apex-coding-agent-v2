import sys
import pathlib
import subprocess
import importlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

results = []

def check(name, command):
    print(f"\n=== {name} ===")
    p = subprocess.run(
        command, cwd=ROOT, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    print(p.stdout)
    if p.returncode == 0:
        print(f"[PASS] {name}")
        results.append("PASS")
    else:
        print(f"[FAIL] {name}")
        results.append("FAIL")

def main():
    check("DATABASE INITIALIZATION", [
        sys.executable, "-c", "from apex.memory.database import initialize_database; initialize_database()"
    ])

    check("COMPILE", [
        sys.executable, "-m", "compileall", "-q", "apex", "tests"
    ])

    check("UNIT TESTS", [
        sys.executable, "-m", "unittest",
        "discover", "-s", "tests/unit", "-v"
    ])

    integration = ROOT / "tests/integration"
    files = list(integration.rglob("test_*.py"))

    if files:
        check("INTEGRATION TESTS", [
            sys.executable, "-m", "unittest",
            "discover", "-s", "tests/integration", "-v"
        ])
    else:
        print("[NOT CONFIGURED] INTEGRATION TESTS")
        results.append("NOT CONFIGURED")

    for suite in ("security", "benchmarks"):
        suite_dir = ROOT / "tests" / suite
        files = list(suite_dir.rglob("test_*.py"))
        if files:
            check(f"{suite.upper()} TESTS", [sys.executable, "-m", "unittest", "discover", "-s", str(suite_dir), "-v"])
        else:
            print(f"[NOT CONFIGURED] {suite.upper()} TESTS")
            results.append("NOT CONFIGURED")

    modules = [
        "apex.core.config",
        "apex.core.orchestrator",
        "apex.providers.router",
        "apex.execution.factory",
        "apex.execution.file_editing_tools",
        "apex.intelligence.project_scanner",
        "apex.intelligence.context_packer",
        "apex.intelligence.code_quality",
        "apex.intelligence.project_analyzer",
        "apex.core.planning",
        "apex.core.coding_workflow",
        "apex.core.autonomous_workflow",
        "apex.core.e2e_pipeline",
        "apex.memory.knowledge",
        "apex.memory.workflow_repository",
        "apex.memory.plan_repository",
        "apex.verification.test_runner",
        "apex.verification.sandbox",
        "apex.verification.security_checks",
        "apex.intelligence.symbol_indexer",
        "apex.intelligence.context_retriever",
        "apex.intelligence.dependency_graph",
        "apex.intelligence.impact_analyzer",
        "apex.intelligence.semantic_index",
        "apex.intelligence.symbol_relationship_analyzer",
        "apex.api.workflow_routes",
        "apex.api.server",
    ]

    print("\n=== MODULE IMPORTS ===")
    failed = []

    for module in modules:
        try:
            importlib.import_module(module)
            print(f"[PASS] {module}")
        except Exception as exc:
            failed.append(module)
            print(f"[FAIL] {module}: {exc}")

    results.append("FAIL" if failed else "PASS")

    print("\n=== FINAL SUMMARY ===")
    print("PASS:", results.count("PASS"))
    print("FAIL:", results.count("FAIL"))
    print("NOT CONFIGURED:", results.count("NOT CONFIGURED"))

    if "FAIL" in results:
        print("OVERALL: FAILED")
        return 1

    if "NOT CONFIGURED" in results:
        print("OVERALL: PASS WITH WARNINGS")
    else:
        print("OVERALL: ALL CHECKS PASSED")

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
