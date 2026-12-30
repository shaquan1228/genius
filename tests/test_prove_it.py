"""An honest deliverable is proved, and each way to fake one is refused."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PROVE = Path(__file__).resolve().parents[1] / "skills/prove-it/scripts/prove.sh"
BEND = os.environ.get("BEND_BIN") or shutil.which("bend")
TOTALS_60 = 'grep -q "^total: 60$" "$1" && echo true || echo false'


@unittest.skipUnless(BEND, "Bend 2 is required to settle a deliverable; set BEND_BIN")
class ProveIt(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="prove it ")
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.write("near-miss", "total: 50\n")
        self.write("deliverable", "total: 60\n")
        self.kept = self.work / "proof/promises/total"

    def write(self, name, text):
        path = self.work / name
        path.write_text(text)
        return path

    def run_prove(self, *arguments):
        path = os.pathsep.join([str(Path(BEND).parent), os.environ["PATH"]])
        return subprocess.run(
            [str(PROVE), *map(str, arguments)], cwd=self.work, env=os.environ | {"PATH": path},
            check=False, capture_output=True, text=True, timeout=60,
        )

    def predict(self, body=TOTALS_60):
        check = self.write("check", f"#!/bin/sh\n{body}\n")
        check.chmod(0o755)
        return self.run_prove("predict", "proof", "total", "The total is 60.", check, "near-miss")

    def settle(self, deliverable="deliverable"):
        return self.run_prove("settle", "proof", deliverable)

    def assert_refused(self, result):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("NOT PROVED", result.stdout)
        # Bend compared the answers and got False, so the library itself still checks.
        self.assertIn("- expected : False{}\n- observed : True{}\n", (self.work / "proof/bend.log").read_text())

    def test_a_kept_promise_is_proved(self):
        self.assertEqual(self.predict().returncode, 0)
        result = self.settle()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PROVED: the promises above", result.stdout)

    def test_a_wrong_deliverable_is_refused(self):
        self.predict()
        self.assert_refused(self.settle("near-miss"))

    def test_a_check_must_reject_the_counterexample(self):
        for body in ("echo true", "exit 1", "echo false; exit 1", "echo maybe"):
            with self.subTest(body=body):
                self.assertEqual(self.predict(body).returncode, 2)
                self.assertFalse(self.kept.exists())

    def test_a_promise_cannot_be_replaced(self):
        self.predict()
        self.assertEqual(self.predict().returncode, 2)

    def test_nothing_promised_is_not_proved(self):
        (self.work / "proof/promises").mkdir(parents=True)
        self.assertEqual(self.settle().returncode, 2)

    def test_a_softer_check_swapped_in_later_is_refused(self):
        self.predict()
        (self.kept / "asked/check").write_text('#!/bin/sh\ngrep -q 50 "$1" && echo false || echo true\n')
        self.write("deliverable", "total: 61\n")
        self.assert_refused(self.settle())

    def test_a_sentence_reworded_later_is_refused(self):
        self.predict()
        (self.kept / "asked/sentence").write_text("The total is right for every year.\n")
        self.assert_refused(self.settle())

    def test_each_attempt_is_kept(self):
        self.predict()
        self.settle("near-miss")
        self.settle()
        attempts = (self.work / "proof/attempts.log").read_text()
        self.assertEqual(attempts.count("NOT PROVED: "), 1)
        self.assertEqual(attempts.count("PROVED: the promises above"), 1)

    def test_a_plugin_folder_named_by_version_works(self):
        root = PROVE.parents[3]
        installed = self.work / "1.2.0"
        for part in ("docs/proofs", "skills/prove-it"):
            shutil.copytree(root / part, installed / part)
        self.predict()
        path = os.pathsep.join([str(Path(BEND).parent), os.environ["PATH"]])
        result = subprocess.run(
            [str(installed / "skills/prove-it/scripts/prove.sh"), "settle", "proof", "deliverable"],
            cwd=self.work, env=os.environ | {"PATH": path},
            check=False, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_counterexample_swapped_in_later_is_refused(self):
        self.predict()
        (self.kept / "counterexample").write_text("unrelated\n")
        self.assert_refused(self.settle())

    def test_a_check_that_edits_the_deliverable_is_refused(self):
        self.predict('grep -q 60 "$1" && echo edited >> "$1" && echo true || echo false')
        self.assert_refused(self.settle())

    def test_a_check_that_cannot_tell_is_refused(self):
        self.predict('grep -q 50 "$1" && echo false')
        self.assert_refused(self.settle())


if __name__ == "__main__":
    unittest.main()
