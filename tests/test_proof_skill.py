"""The script gives Bend a true record. LAWS.bend covers what that record can prove."""

import os
import shlex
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
        path = os.pathsep.join([str(self.work / "commands"), str(Path(BEND).parent), os.environ["PATH"]])
        return subprocess.run(
            [str(PROVE), *map(str, arguments)], cwd=self.work, env=os.environ | {"PATH": path},
            check=False, capture_output=True, text=True, timeout=60,
        )

    def predict(self, body=TOTALS_60):
        check = self.write("check", f"#!/bin/sh\n{body}\n")
        check.chmod(0o755)
        result = self.run_prove("predict", "proof", "total", "The total is 60.", check, "near-miss")
        if result.returncode == 0:
            self.run_prove("cover", "proof", "the total", "promised", "total")
        return result

    def settle(self, deliverable="deliverable"):
        return self.run_prove("settle", "proof", deliverable)

    def assert_refused(self, result):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("NOT PROVED", result.stdout)
        # Bend compared the answers and got False, so the library itself still checks.
        self.assertIn("- expected : False{}\n- observed : True{}\n", (self.work / "proof/bend.log").read_text())

    def test_predict_refuses_an_unreadable_file_in_the_question(self):
        (self.work / "commands").mkdir()
        git = self.write(
            "commands/git",
            '#!/bin/sh\ncase "$*" in *./sentence) exit 1 ;; esac\n'
            f'exec {shlex.quote(shutil.which("git"))} "$@"\n',
        )
        git.chmod(0o755)
        result = self.predict()
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot hash", result.stderr)
        self.assertFalse((self.work / "proof/promised").exists())

    def test_settle_refuses_a_filename_that_spans_digest_lines(self):
        self.assertEqual(self.predict('test -d "$1" && echo true || echo false').returncode, 0)
        (self.work / "folder").mkdir()
        self.write("folder/first\nsecond", "contents")
        result = self.settle("folder")
        self.assertEqual(result.returncode, 2)
        self.assertIn("newline", result.stdout)
        self.assertFalse((self.work / "proof/answers").exists())

    def test_settle_refuses_an_artifact_that_disappears_during_a_check(self):
        check = 'if grep -q 50 "$1"; then echo false; else rm "$1"; echo true; fi'
        self.assertEqual(self.predict(check).returncode, 0)
        result = self.settle()
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot hash deliverable", result.stdout)
        self.assertFalse((self.work / "proof/answers").exists())

    def test_settle_stops_when_an_answer_cannot_be_saved(self):
        self.assertEqual(self.predict().returncode, 0)
        (self.work / "proof/answers").mkdir()
        result = self.settle()
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot append to proof/answers", result.stdout)
        self.assertFalse((self.work / "proof/proof.bend").exists())

    def test_a_kept_promise_is_proved(self):
        self.assertEqual(self.predict().returncode, 0)
        result = self.settle()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PROVED: the promises above", result.stdout)

    def test_the_request_must_be_accounted_for(self):
        self.predict()
        (self.work / "proof/request").unlink()
        self.assertEqual(self.settle().returncode, 2)
        self.assertEqual(self.run_prove("cover", "proof", "the total", "promised", "missing").returncode, 2)

    def test_cover_requires_a_recorded_promise_name(self):
        self.assertEqual(self.predict().returncode, 0)
        (self.kept.parent / "unfinished").mkdir()
        request = self.work / "proof/request"
        for name in ("..", "total/asked", "unfinished"):
            with self.subTest(name=name):
                result = self.run_prove("cover", "proof", "extra", "promised", name)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(request.read_text(), "  promised: the total (total)\n")

    def test_the_verdict_says_what_is_missing_and_what_was_tried(self):
        self.predict()
        self.assertIn("NOT TESTED", self.settle().stdout)
        self.run_prove("cover", "proof", "last year's total", "impossible", "the file is gone")
        self.write("padded", "total: 60\ntotal: 50\n")
        self.run_prove("try", "proof", "near-miss")
        self.run_prove("try", "proof", "padded")
        result = self.settle()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("impossible: last year's total (the file is gone)", result.stdout)
        self.assertIn("BUT NOT EVERYTHING ASKED FOR: 1 part", result.stdout)
        self.assertIn("near-miss: stopped by total\n", result.stdout)
        self.assertIn("padded: GOT THROUGH\n", result.stdout)
        self.assertNotIn("NOT TESTED", result.stdout)

    def test_try_requires_an_answer_before_reporting_a_fake_as_stopped(self):
        check = 'if grep -q 50 "$1"; then echo false; else cat "$1"; fi'
        self.assertEqual(self.predict(check).returncode, 0)
        self.write("fake", "maybe\n")
        result = self.run_prove("try", "proof", "fake")
        self.assertEqual(result.returncode, 2)
        self.assertIn("total", result.stderr)
        self.assertFalse((self.work / "proof/fakes").exists())

    def test_try_does_not_count_a_crash_as_a_rejection(self):
        check = 'echo false; grep -q 50 "$1"'
        self.assertEqual(self.predict(check).returncode, 0)
        result = self.run_prove("try", "proof", "deliverable")
        self.assertEqual(result.returncode, 2)
        self.assertIn("total", result.stderr)
        self.assertFalse((self.work / "proof/fakes").exists())

    def test_try_names_only_checks_that_rejected_the_fake(self):
        self.assertEqual(self.predict().returncode, 0)
        check = self.write("second", '#!/bin/sh\necho false\ntest "$1" = near-miss\n')
        check.chmod(0o755)
        second = self.run_prove("predict", "proof", "other", "Another promise.", check, "near-miss")
        self.assertEqual(second.returncode, 0)
        self.write("fake", "total: 40\n")
        result = self.run_prove("try", "proof", "fake")
        self.assertEqual(result.returncode, 0)
        self.assertIn("no answer for fake from: other", result.stderr)
        self.assertEqual((self.work / "proof/fakes").read_text(), "  fake: stopped by total\n")

    def test_a_wrong_deliverable_is_refused(self):
        self.predict()
        self.assert_refused(self.settle("near-miss"))

    def test_a_check_must_reject_the_counterexample(self):
        for body in ("echo true", "exit 1", "echo false; exit 1", "echo maybe"):
            with self.subTest(body=body):
                self.assertEqual(self.predict(body).returncode, 2)
                self.assertFalse(self.kept.exists())

    def test_settle_preserves_an_unowned_import_directory(self):
        self.assertEqual(self.predict().returncode, 0)
        library = self.work / "proof/genius"
        docs = library / "docs"
        docs.mkdir(parents=True)
        original = self.write("proof/genius/docs/keep", "user data")
        result = self.settle()
        self.assertEqual(result.returncode, 2)
        self.assertIn("proof/genius", result.stdout)
        self.assertEqual(list(library.iterdir()), [docs])
        self.assertEqual(original.read_text(), "user data")
        self.assertFalse((self.work / "proof/answers").exists())

    def test_settle_preserves_a_file_at_the_import_path(self):
        self.assertEqual(self.predict().returncode, 0)
        original = self.write("proof/genius", "user data")
        self.assertEqual(self.settle().returncode, 2)
        self.assertEqual(original.read_text(), "user data")

    def test_settle_refuses_a_link_even_to_a_managed_import_directory(self):
        self.assertEqual(self.predict().returncode, 0)
        self.assertEqual(self.settle().returncode, 0)
        library = self.work / "proof/genius"
        moved = library.rename(self.work / "elsewhere")
        library.symlink_to(moved, target_is_directory=True)
        self.assertEqual(self.settle().returncode, 2)
        self.assertEqual(library.readlink(), moved)

    def test_settle_requires_a_regular_matching_import_marker(self):
        self.assertEqual(self.predict().returncode, 0)
        self.assertEqual(self.settle().returncode, 0)
        marker = self.work / "proof/genius/.prove-it-imports"
        saved = marker.rename(self.work / "original")
        marker.symlink_to(saved)
        self.assertEqual(self.settle().returncode, 2)
        self.assertTrue(marker.is_symlink())
        marker.unlink()
        marker.write_text("unrelated")
        self.assertEqual(self.settle().returncode, 2)
        self.assertEqual(marker.read_text(), "unrelated")

    def test_settle_refreshes_its_own_imports(self):
        self.assertEqual(self.predict().returncode, 0)
        self.assertEqual(self.settle().returncode, 0)
        imported = self.work / "proof/genius/docs/proofs/types.bend"
        imported.write_text("stale copy")
        self.assertEqual(self.settle().returncode, 0)
        self.assertEqual(imported.read_bytes(), (PROVE.parents[3] / "docs/proofs/types.bend").read_bytes())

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


    def test_the_record_names_exactly_what_ran(self):
        for changed in ("asked/sentence", "asked/check", "counterexample"):
            with self.subTest(changed=changed):
                shutil.rmtree(self.work / "proof", ignore_errors=True)
                self.predict()
                with (self.kept / changed).open("a") as file:
                    file.write("\n")
                self.assert_refused(self.settle())

    def test_a_previous_success_cannot_replace_a_crashed_deliverable_check(self):
        check = 'if test -e crash && test "$1" = deliverable; then exit 1; fi\n' + TOTALS_60
        self.assertEqual(self.predict(check).returncode, 0)
        self.assertEqual(self.settle().returncode, 0)
        self.write("crash", "")
        self.assert_refused(self.settle())
        answers = (self.work / "proof/answers").read_text().splitlines()
        self.assertEqual([row.split()[-1] for row in answers], ["True", "False", "False"])

    def test_a_previous_rejection_cannot_replace_a_missing_counterexample_answer(self):
        check = 'if test -e invalid && test "$1" != deliverable; then echo maybe; exit 0; fi\n' + TOTALS_60
        self.assertEqual(self.predict(check).returncode, 0)
        self.assertEqual(self.settle().returncode, 0)
        self.write("invalid", "")
        self.assert_refused(self.settle())

    def test_fresh_answers_must_match_the_original_question(self):
        self.assertEqual(self.predict().returncode, 0)
        self.assertEqual(self.settle().returncode, 0)
        (self.kept / "asked/sentence").write_text("A different question.\n")
        self.assert_refused(self.settle())

    def test_the_record_keeps_every_answer(self):
        self.predict('grep -q 50 "$1" && echo false || { test -e again && echo true || echo false; }')
        self.assert_refused(self.settle())
        self.write("again", "")
        self.assert_refused(self.settle())


if __name__ == "__main__":
    unittest.main()
