"""The script gives Bend a true record. LAWS.bend covers what that record can prove."""

import os
import shlex
import shutil
import subprocess
import tempfile
import time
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

    def test_settle_rechecks_the_handoff_after_the_last_counterexample(self):
        body = TOTALS_60 + '\nif test "$1" = proof/promises/total/counterexample; then cp "$1" deliverable; fi'
        self.assertEqual(self.predict(body).returncode, 0)
        result = self.settle()
        self.assertEqual(result.returncode, 2)
        self.assertIn("deliverable changed", result.stdout)
        self.assertNotIn("PROVED:", result.stdout)

    def test_settle_does_not_record_an_answer_for_changed_input(self):
        body = TOTALS_60 + '\nif test "$1" = deliverable; then echo changed > "$1"; fi'
        self.assertEqual(self.predict(body).returncode, 0)
        self.assertEqual(self.settle().returncode, 2)
        self.assertFalse((self.work / "proof/answers").exists())

    def predict_two_checks(self):
        body = 'if test -r /dev/fd/3; then cat <&3 >/dev/null; fi\n' + TOTALS_60
        self.assertEqual(self.predict(body).returncode, 0)
        second = self.write("second", "#!/bin/sh\necho false\n")
        second.chmod(0o755)
        result = self.run_prove("predict", "proof", "other", "Another promise.", second, "near-miss")
        self.assertEqual(result.returncode, 0)

    def test_settle_isolates_the_promise_list_from_checks(self):
        self.predict_two_checks()
        self.assert_refused(self.settle())
        answers = (self.work / "proof/answers").read_text().splitlines()
        self.assertEqual([row.split()[0] for row in answers], ["total", "total", "other", "other"])

    def test_try_isolates_the_promise_list_from_checks(self):
        self.predict_two_checks()
        result = self.run_prove("try", "proof", "deliverable")
        self.assertEqual(result.returncode, 0)
        self.assertIn("stopped by other", result.stdout)

    def overlap(self, *, terminate_parent):
        self.assertEqual(self.predict().returncode, 0)
        self.write("wrong", "total: 40\n")
        commands = self.work / "pause"
        commands.mkdir()
        wrapper = self.write(
            "pause/bend",
            '#!/bin/sh\necho ready\nread -r signal\nexec ' + shlex.quote(str(BEND)) + ' "$@"\n',
        )
        wrapper.chmod(0o755)
        environment = os.environ | {"PATH": str(commands) + os.pathsep + os.environ["PATH"]}
        with subprocess.Popen(
            [str(PROVE), "settle", "proof", "wrong"], cwd=self.work, env=environment,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ) as first:
            try:
                log = self.work / "proof/bend.log"
                deadline = time.monotonic() + 20
                while not log.exists() or "ready" not in log.read_text():
                    self.assertIsNone(first.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.02)
                if terminate_parent:
                    first.terminate()
                    first.wait(timeout=10)
                overlapping = self.settle()
            finally:
                output, errors = first.communicate("resume\n", timeout=60)
        return first.returncode, output, errors, overlapping

    def test_overlapping_settlements_cannot_exchange_proofs(self):
        status, output, errors, overlapping = self.overlap(terminate_parent=False)
        self.assertEqual(status, 1, output + errors)
        self.assertIn("NOT PROVED", output)
        self.assertEqual(overlapping.returncode, 2)
        self.assertIn("busy", overlapping.stderr)
        self.assertEqual(self.settle().returncode, 0)

    def test_cancelled_parent_does_not_unlock_a_running_settlement(self):
        status, output, errors, overlapping = self.overlap(terminate_parent=True)
        self.assertNotEqual(status, 0, output + errors)
        self.assertNotIn("PROVED: the promises", output)
        self.assertEqual(overlapping.returncode, 2)
        self.assertIn("busy", overlapping.stderr)
        self.assertEqual(self.settle().returncode, 0)

    def test_a_nested_link_cannot_make_the_verdict_depend_on_the_answer_log(self):
        body = 'if test -d "$1" && test ! -e "$1/item"; then echo true; else echo false; fi'
        self.assertEqual(self.predict(body).returncode, 0)
        (self.work / "project").mkdir()
        (self.work / "project/item").symlink_to("../proof/answers")
        result = self.settle("project")
        self.assertEqual(result.returncode, 2)
        self.assertIn("link", result.stdout)
        self.assertFalse((self.work / "proof/answers").exists())

    def test_a_link_inside_the_delivery_can_reference_another_delivered_file(self):
        self.assertEqual(self.predict('test -f "$1/item" && echo true || echo false').returncode, 0)
        (self.work / "project").mkdir()
        self.write("project/data", "value")
        (self.work / "project/item").symlink_to("data")
        self.assertEqual(self.settle("project").returncode, 0)

    def test_a_trailing_slash_does_not_discard_a_rejection_for_a_directory_link(self):
        self.assertEqual(self.predict('test -d "$1" && test -e again && echo true || echo false').returncode, 0)
        (self.work / "project").mkdir()
        (self.work / "link").symlink_to("project", target_is_directory=True)
        self.assert_refused(self.settle("link"))
        self.write("again", "")
        self.assert_refused(self.settle("link/."))

    def test_permission_only_counterexamples_keep_their_mode(self):
        self.write("near-miss", "total: 60\n").chmod(0o644)
        (self.work / "deliverable").chmod(0o600)
        check = """python3 -c 'import os,sys; print(str(os.stat(sys.argv[1]).st_mode & 0o777 == 0o600).lower())' "$1" """
        self.assertEqual(self.predict(check).returncode, 0)
        self.assertEqual(self.kept.joinpath("counterexample").stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.settle().returncode, 0)

    def test_a_change_to_group_execute_permission_invalidates_the_handoff(self):
        (self.work / "deliverable").chmod(0o755)
        body = TOTALS_60 + '\nif test "$1" = proof/promises/total/counterexample; then chmod 700 deliverable; fi'
        self.assertEqual(self.predict(body).returncode, 0)
        result = self.settle()
        self.assertEqual(result.returncode, 2)
        self.assertIn("deliverable changed", result.stdout)

    def test_a_link_created_during_a_check_cannot_redirect_the_generated_proof(self):
        body = TOTALS_60 + '\nif test "$1" = deliverable; then ln -s ../deliverable proof/proof.bend; fi'
        self.assertEqual(self.predict(body).returncode, 0)
        self.assertEqual(self.settle().returncode, 2)
        self.assertEqual((self.work / "deliverable").read_text(), "total: 60\n")

    def test_an_incomplete_last_promise_cannot_be_silently_dropped(self):
        self.predict_two_checks()
        registry = self.work / "proof/promised"
        registry.write_bytes(registry.read_bytes()[:-1])
        result = self.settle()
        self.assertEqual(result.returncode, 2)
        self.assertIn("promised", result.stderr)
        self.assertFalse((self.work / "proof/answers").exists())

    def test_nested_proof_folder_is_refused_before_any_log_write(self):
        self.assertEqual(self.predict("test -d \"$1\" && echo true || echo false").returncode, 0)
        (self.work / "project").symlink_to(self.work, target_is_directory=True)
        result = self.settle("project")
        self.assertEqual(result.returncode, 2)
        self.assertIn("outside", result.stderr)
        self.assertFalse((self.work / "proof/attempts.log").exists())

    def test_executable_and_nonexecutable_counterexample_are_distinct(self):
        self.write("near-miss", "total: 60\n")
        self.assertEqual(self.predict('test -x "$1" && echo true || echo false').returncode, 0)
        (self.work / "deliverable").chmod(0o755)
        self.assertEqual(self.settle().returncode, 0)

    def test_changing_only_execute_permission_repairs_a_directory_delivery(self):
        self.assertEqual(self.predict('test -x "$1/cli" && echo true || echo false').returncode, 0)
        (self.work / "project").mkdir()
        script = self.write("project/cli", "#!/bin/sh\n")
        self.assert_refused(self.settle("project"))
        script.chmod(0o755)
        self.assertEqual(self.settle("project").returncode, 0)

    def test_a_binary_response_cannot_supply_a_fresh_yes(self):
        body = r"""if grep -q 50 "$1"; then echo false; else printf 'tr\000ue\n'; fi"""
        self.assertEqual(self.predict(body).returncode, 0)
        self.assert_refused(self.settle())
        self.assertEqual((self.work / "proof/answers").read_text().split()[-1:], ["False"])

    def test_a_trailing_blank_line_is_not_a_rejection(self):
        result = self.predict(r"printf 'false\n\n'")
        self.assertEqual(result.returncode, 2)

    def test_a_retargeted_alias_cannot_switch_between_delivered_files(self):
        (self.work / "project").mkdir()
        self.write("project/a", "good\n")
        self.write("project/b", "wrong\n")
        (self.work / "alias").symlink_to("project/a")
        (self.work / "project/item").symlink_to("../alias")
        body = (
            'test -d "$1" && grep -qx good "$1/item" && echo true || echo false\n'
            'if test "$1" = proof/promises/total/counterexample; then ln -sf project/b alias; fi'
        )
        self.assertEqual(self.predict(body).returncode, 0)
        result = self.settle("project")
        self.assertEqual(result.returncode, 2)
        self.assertIn("deliverable changed", result.stdout)

    def test_v2_rejection_recorded_with_a_trailing_slash_still_counts(self):
        self.assertEqual(self.predict('test -d "$1" && echo true || echo false').returncode, 0)
        (self.work / "project").mkdir()
        (self.work / "link").symlink_to("project", target_is_directory=True)
        question = "total v2-d-093fd7c1952ce3237caa3da7153d939e33dbf239"
        self.write("proof/promised", question + " v2-f-0f523443b7588a899b5f81892b7dffd6c03a2f1b\n")
        self.assertEqual(self.settle("link/").returncode, 0)
        self.write("proof/answers", question + " v2-d-e69de29bb2d1d6434b8b29ae775ad8c2e48c5391 False\n")
        self.assert_refused(self.settle("link/"))

    def test_v2_rejections_still_count_after_the_mode_format_change(self):
        self.assertEqual(self.predict().returncode, 0)
        question = "total v2-d-d6a2103e5af48cfd942ffe3c34b85b3c8d16771d"
        self.write("proof/promised", question + " v2-f-0f523443b7588a899b5f81892b7dffd6c03a2f1b\n")
        self.assertEqual(self.settle().returncode, 0)
        rejected = question + " v2-f-81c16c0baf1968ec82c14e69a6d737a2329a081e False\n"
        self.write("proof/answers", rejected)
        self.assert_refused(self.settle())
        self.assertTrue((self.work / "proof/answers").read_text().startswith(rejected))

    def test_an_incomplete_answer_log_is_preserved_for_recovery(self):
        self.assertEqual(self.predict().returncode, 0)
        history = self.write("proof/answers", "total interrupted")
        result = self.settle()
        self.assertEqual(result.returncode, 2)
        self.assertIn("answers", result.stderr)
        self.assertEqual(history.read_text(), "total interrupted")

    def test_old_promises_still_detect_execute_permission_changes_during_settlement(self):
        body = (
            'test -x "$1" && echo true || echo false\n'
            'if test "$1" = proof/promises/total/counterexample; then chmod 0644 deliverable; fi'
        )
        self.assertEqual(self.predict(body).returncode, 0)
        # This is the row that the original content-only writer saved.
        self.write("proof/promised", "total 9cdeb555ab6ec60413246fc6a331326569c7a3c7 "
                   "0f523443b7588a899b5f81892b7dffd6c03a2f1b\n")
        (self.work / "deliverable").chmod(0o755)
        result = self.settle()
        self.assertEqual(result.returncode, 2)
        self.assertIn("deliverable changed", result.stdout)

    def test_existing_rejections_are_not_lost_when_reading_old_folders(self):
        self.assertEqual(self.predict().returncode, 0)
        question = "total f92edb99c021a100e3265eeac72cb24e773ae3d4"
        self.write("proof/promised", question + " 0f523443b7588a899b5f81892b7dffd6c03a2f1b\n")
        self.assertEqual(self.settle().returncode, 0)
        rejected = question + " 81c16c0baf1968ec82c14e69a6d737a2329a081e False\n"
        self.write("proof/answers", rejected)
        self.assert_refused(self.settle())
        self.assertTrue((self.work / "proof/answers").read_text().startswith(rejected))

    def test_settlement_detects_a_missing_empty_subdirectory(self):
        body = (
            'test -d "$1/required" && echo true || echo false\n'
            'if test "$1" = proof/promises/total/counterexample; then rmdir project/required; fi'
        )
        self.assertEqual(self.predict(body).returncode, 0)
        (self.work / "project/required").mkdir(parents=True)
        self.assertEqual(self.settle("project").returncode, 2)

    def test_replacing_a_link_with_identical_file_contents_changes_the_delivery(self):
        body = (
            'test -L "$1" && echo true || echo false\n'
            'if test "$1" = proof/promises/total/counterexample; then cp -f deliverable copy; mv copy link; fi'
        )
        self.assertEqual(self.predict(body).returncode, 0)
        (self.work / "link").symlink_to("deliverable")
        self.assertEqual(self.settle("link").returncode, 2)

    def test_settle_refuses_linked_proof_outputs_before_writing(self):
        self.assertEqual(self.predict().returncode, 0)
        (self.work / "proof/proof.bend").symlink_to("../deliverable")
        self.assertEqual(self.settle().returncode, 2)
        self.assertEqual((self.work / "deliverable").read_text(), "total: 60\n")
        self.assertFalse((self.work / "proof/answers").exists())

    def test_settle_cannot_overwrite_a_hard_link_to_the_delivery(self):
        self.assertEqual(self.predict().returncode, 0)
        os.link(self.work / "deliverable", self.work / "proof/proof.bend")
        self.assertEqual(self.settle().returncode, 2)
        self.assertEqual((self.work / "deliverable").read_text(), "total: 60\n")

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
