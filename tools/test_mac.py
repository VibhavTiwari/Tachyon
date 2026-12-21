"""Run the full local test suite and verify both Apple Silicon build modes."""

import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CODESIGN = "/usr/bin/codesign"
EXAMPLES = {
    "factorial": b"120\n",
    "sum": b"5000050000\n",
    "orders": b"300\n",
    "tensor": b"130\n140\n",
    "typed_tensors": b"9\n22.0\n",
    "ownership": b"1\n100\n7\n",
}


def check_host():
    if sys.version_info < (3, 9):
        raise SystemExit("Use Python 3.9 or newer for Apple Silicon.")
    if platform.system() != "Darwin":
        raise SystemExit("Run these tests on an Apple Silicon Mac. They need macOS.")
    if platform.machine() != "arm64":
        raise SystemExit("Python is running in Intel mode. Use ARM64 Python outside Rosetta.")
    if not os.access(CODESIGN, os.X_OK):
        raise SystemExit(f"Cannot verify Mac signatures. Check that {CODESIGN} is available.")


def run_suite():
    # The test suite also starts Python subprocesses. Use this checkout in both.
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSAFEPATH"):
        os.environ.pop(key, None)
    for package in ("tachyon", "tests"):
        if not (ROOT / package / "__init__.py").is_file():
            raise SystemExit(f"Missing {package}/__init__.py. Check your copy of Tachyon.")
    suite = unittest.defaultTestLoader.discover(".")
    print(f"Running {suite.countTestCases()} tests. Each dot is a pass.", flush=True)
    result = unittest.TextTestRunner().run(suite)
    if not result.testsRun:
        raise SystemExit("No tests ran. Check the tests folder.")
    if result.skipped:
        for test, reason in result.skipped:
            print(f"Skipped {test}. {reason}", file=sys.stderr)
        raise SystemExit("All Mac tests must run. Check the skipped tests above.")
    if not result.wasSuccessful():
        raise SystemExit("Tests failed. Check the errors above.")


def run_examples():
    with tempfile.TemporaryDirectory(prefix="tachyon-") as folder:
        for mode in ("dev", "production"):
            for name, expected in EXAMPLES.items():
                print(f"Checking {name}.ty in {mode} mode.", flush=True)
                binary = Path(folder) / f"{name}-{mode}"
                subprocess.run([sys.executable, "-E", "-s", "-B", "bin/tachyon",
                                f"examples/{name}.ty", f"--{mode}", "-o", binary, "--stats"],
                               cwd=ROOT, check=True, timeout=45)
                subprocess.run([CODESIGN, "--verify", "--strict", binary], check=True, timeout=15)
                result = subprocess.run([binary], capture_output=True, timeout=30)
                if result.returncode or result.stdout != expected or result.stderr:
                    raise SystemExit(f"Expected {expected!r} and a clean exit. Got {result.stdout!r}, "
                                     f"exit code {result.returncode} and errors {result.stderr!r}.")


def main():
    parser = argparse.ArgumentParser(prog="tachyon test", description=__doc__)
    parser.add_argument("--check", action="store_true", help="only check the Mac prerequisites")
    args = parser.parse_args()
    check_host()
    print(f"Apple Silicon · Python {platform.python_version()} · {CODESIGN}", flush=True)
    if not args.check:
        run_suite()
        run_examples()
        print(f"All tests and {2 * len(EXAMPLES)} native builds passed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
