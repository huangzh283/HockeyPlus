#!/usr/bin/env python3
"""Run the HOCKEY+ rules-engine tests: desktop (Python) and browser (Node).

    python tests/run_tests.py                 # both suites
    python tests/run_tests.py --py            # desktop engine tests only
    python tests/run_tests.py --js            # browser engine tests only (Node 18+)
    python tests/run_tests.py antidote buffs  # only matching test files

Desktop tests use headless pygame (`SDL_VIDEODRIVER=dummy`) and load `hockey.py`
from the project root. Browser tests run the pure-JS engine files in
`web/tests/` with no npm packages.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
WEB_RUNNER = os.path.join(ROOT, "web", "tests", "run_all.mjs")


def run_python_tests(filters):
    files = sorted(
        name
        for name in os.listdir(TESTS)
        if name.startswith("test_") and name.endswith(".py")
        and (not filters or any(bit in name.lower() for bit in filters))
    )
    if not files:
        print("No desktop test files matched.")
        return 1, 1
    passed = failed = 0
    for name in files:
        t0 = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, os.path.join(TESTS, name)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        ms = (time.perf_counter() - t0) * 1000.0
        output = proc.stdout.strip()
        if proc.returncode == 0:
            passed += 1
            last = output.splitlines()[-1] if output else ""
            print(f"PASS tests/{name} ({ms:.0f} ms) — {last}")
        else:
            failed += 1
            print(f"FAIL tests/{name} ({ms:.0f} ms)")
            if output:
                print(output)
    return passed, failed


def run_js_tests(filters):
    node = shutil.which("node")
    if not node:
        print("SKIP browser engine tests (node not found; Node 18+ required)")
        return 0, 1
    t0 = time.perf_counter()
    proc = subprocess.run([node, WEB_RUNNER, *filters], cwd=ROOT)
    ms = (time.perf_counter() - t0) * 1000.0
    if proc.returncode == 0:
        print(f"PASS web/tests (browser engine suite, {ms:.0f} ms)")
        return 1, 0
    print(f"FAIL web/tests (browser engine suite, {ms:.0f} ms)")
    return 0, 1


def main(argv):
    mode = "all"
    filters = []
    for arg in argv:
        if arg == "--py":
            mode = "py"
        elif arg == "--js":
            mode = "js"
        elif arg in ("-h", "--help"):
            print(__doc__)
            return 0
        elif arg.startswith("-"):
            print(__doc__)
            return 2
        else:
            filters.append(arg.lower())

    passed = failed = 0
    if mode in ("all", "py"):
        p, f = run_python_tests(filters)
        passed += p
        failed += f
    if mode in ("all", "js"):
        p, f = run_js_tests(filters)
        passed += p
        failed += f

    print()
    if failed:
        print(f"FAILED: {failed} of {passed + failed} test groups failed")
        return 1
    print(f"ALL ENGINE TESTS PASSED ({passed} test groups)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
