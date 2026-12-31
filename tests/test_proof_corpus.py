import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEND = os.environ.get("BEND_BIN") or shutil.which("bend")


MISMATCHES = {
    "opinion_as_observation": ('T.Observation<T.ParserCase{"v1", "[1,]"}>', "String"),
    "prediction_as_phase_observation": ("T.Observation<source>", "T.Hypothesis<source>"),
    "action_as_probe_output": ("T.LoopOutput", "T.Subject"),
    "without_recorded_observation": ("False{}", "True{}"),
    "without_norm": ("Empty", "Unit"),
    "relabelled_premise": (
        'T.Dependency{T.Action{1n}, T.Premise{T.Claim{2n, T.ParserCase{"v1", "[1,]"}, T.Predict{T.Accepted{}}}}}',
        'T.Dependency{T.Action{1n}, T.Premise{T.Claim{2n, T.ParserCase{"v1", "[1,]"}, T.Predict{T.Rejected{}}}}}',
    ),
    "without_a_matching_reading_before_action": ("False{}", "True{}"),
    "without_full_enforcement_effects": (
        "@_:Spec.Predicates.Enforcement(ctx) -> Spec.Predicates.EnforcementEffects<ctx>",
        "@_:Spec.Predicates.Enforcement(ctx) -> Spec.Predicates.ValidatedAfter(ctx)",
    ),
    "without_classical_principle": ("Validated", "@_:(@_:Validated -> Empty) -> Empty"),
    "prediction_as_evidence": ("T.Observation<source>", "T.Hypothesis<source>"),
    "observation_from_another_run": (
        'T.Observation<T.TestSuite{"run-2", ".", "asked.py"}>',
        'T.Observation<T.TestSuite{"run-1", ".", "asked.py"}>',
    ),
}


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix="Bend proofs ")
        cls.addClassCleanup(temporary.cleanup)
        cls.modules = Path(temporary.name)
        for module in (ROOT / "docs/proofs").iterdir():
            if module.suffix == ".bend" and module.name[:3].isdigit():
                shutil.copy(module, cls.modules / f"GNS{module.name[:3]}.bend")
            # Bend validates resolved imports, including any dots in a symlink's target path.
            elif module.is_dir():
                shutil.copytree(module, cls.modules / module.name)
            elif module.suffix == ".bend":
                shutil.copy(module, cls.modules)

    def test_fixture_imports_resolve_inside_the_temporary_module_tree(self):
        for module in self.modules.rglob("*.bend"):
            with self.subTest(module=module.name):
                self.assertTrue(module.resolve().is_relative_to(self.modules.resolve()))

    def test_each_source_has_a_bend_counterpart(self):
        sources = [
            *ROOT.glob("docs/postulates/[0-9][0-9][0-9]-*.md"),
            *ROOT.glob("docs/proofs/[0-9][0-9][0-9]-*.md"),
        ]
        self.assertTrue(sources)
        for source in sources:
            with self.subTest(source=source.name):
                self.assertTrue(source.with_suffix(".bend").is_file())

    def test_numbered_proofs_export_only_theorem(self):
        proofs = sorted(ROOT.glob("docs/proofs/[0-9][0-9][0-9]-*.bend"))
        self.assertTrue(proofs)
        for proof in proofs:
            with self.subTest(proof=proof.name):
                names = re.findall(
                    r"^[ \t]*(?:@unsafe[ \t]+)?(?:def\??|law|type)[ \t]+([^\s(<:]+)",
                    proof.read_text(), re.MULTILINE,
                )
                self.assertEqual(set(names), {"theorem"})

    @unittest.skipUnless(
        BEND, "Bend 2 is required for real proof checking; set BEND_BIN"
    )
    def test_all_real_proofs_pass_kernel(self):
        version = subprocess.run(
            [BEND, "version"], check=True, capture_output=True, text=True, timeout=10
        ).stdout.strip()
        self.assertRegex(version, r"^(?:bend\s+)?2\.")
        sources = sorted(
            [*ROOT.glob("docs/postulates/*.bend"), *ROOT.glob("docs/proofs/*.bend")]
        )
        self.assertTrue(sources)
        sources.append(ROOT / "docs/proofs/reasoning/example.bend")
        sources.append(ROOT / "skills/prove-it/scripts/PROOF.bend")
        sources.append(ROOT / "tests/fixtures/proofs/trace.bend")
        sources.append(ROOT / "tests/fixtures/proofs/ranked_lookup.bend")
        sources.append(ROOT / "tests/fixtures/proofs/external_output.bend")
        sources.append(Path(shutil.copy(ROOT / "tests/fixtures/proofs/iteration.bend", self.modules)))
        for source in sources:
            with self.subTest(source=source.name):
                result = subprocess.run(
                    [BEND, str(source), "--verdict"],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    env=dict(os.environ, BEND_NO_TELEMETRY="1"),
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("ALL PROOFS CHECK", result.stdout)

    @unittest.skipUnless(
        BEND, "Bend 2 is required for invalid-proof checks; set BEND_BIN"
    )
    def test_invalid_derivations_are_rejected_for_the_expected_type_mismatch(self):
        for name, (expected, observed) in MISMATCHES.items():
            fixture = ROOT / "tests/fixtures/proofs/invalid" / f"{name}.bend"
            with self.subTest(fixture=fixture.stem):
                source = shutil.copy(fixture, self.modules)
                result = subprocess.run(
                    [BEND, source, "--check-only"],
                    capture_output=True, text=True, timeout=30,
                )
                self.assertNotEqual(result.returncode, 0)
                output = result.stdout + result.stderr
                self.assertIn(f"- expected : {expected}\n", output)
                self.assertIn(f"- observed : {observed}\n", output)


if __name__ == "__main__":
    unittest.main()
