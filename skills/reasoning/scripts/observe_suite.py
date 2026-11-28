"""Observe a discovered suite or a supplied premise in the current checkout."""
import ast
import contextlib
import sys
import unittest
from pathlib import Path
from uuid import uuid4


class SuiteResult(unittest.TextTestResult):
    any_passed = False

    def addSuccess(self, test):
        super().addSuccess(test)
        self.any_passed = True


def stdin_test(premise_file):
    module = ast.parse(Path(premise_file).read_bytes(), filename="<stdin>")
    if not module.body or not isinstance(module.body[-1], ast.Assert):
        raise ValueError("stdin check must end with an assert statement")
    program = compile(module, "<stdin>", "exec", dont_inherit=True, optimize=0)

    def check_premise():
        exec(program, {"__name__": "__main__", "__file__": "<stdin>"})

    return unittest.FunctionTestCase(check_premise)


def load_suite(target, pattern, premise_file):
    if premise_file is None:
        return unittest.defaultTestLoader.discover(str(target), pattern=pattern)
    return stdin_test(premise_file)


def main(directory, pattern, premise_file=None):
    root = Path.cwd()
    target = (root / directory).resolve()
    if not target.is_relative_to(root) or not target.is_dir():
        print("test directory must exist inside the checkout", file=sys.stderr)
        return 2
    sys.path.insert(0, str(root))
    with contextlib.redirect_stdout(sys.stderr):
        suite = load_suite(target, pattern, premise_file)
        result = unittest.TextTestRunner(resultclass=SuiteResult).run(suite)
    # Reusing a result keeps its run ID. A fresh run gets a new one.
    print(uuid4().hex)
    return 0 if result.wasSuccessful() and result.any_passed else 1


if __name__ == "__main__":
    try:
        status = main(*sys.argv[1:])
    except (Exception, SystemExit) as error:
        print(f"unittest did not produce a result: {error}", file=sys.stderr)
        status = 2
    sys.exit(status)
