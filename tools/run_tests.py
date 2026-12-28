"""Run offline tests, optionally requiring the complete set of build outputs."""

import argparse
import unittest
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-build", action="store_true", help="fail if any test is skipped")
    args = parser.parse_args()
    tests = unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parents[1] / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    if args.require_build and result.skipped:
        parser.error("missing artifacts: extract V0102 and build both variants")
    return 0 if result.testsRun and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
