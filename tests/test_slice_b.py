"""Slice B tests: SPEC presence, bench shape, CLI refusal/success paths.

A fake core is injected via PYTHONPATH in a temp dir so these tests are
deterministic both before Slice A lands (no phonograph/ package) and
after (real core present but shadowed by the explicit PYTHONPATH one).
No test writes bench/results.json in the repo.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "bin", "phonograph")
BENCH = os.path.join(ROOT, "bench", "bench.py")


def load_bench_module():
    spec = importlib.util.spec_from_file_location("bench_under_test", BENCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FAKE_CORE = '''
def run_simulation(policy, scenario, seed=1):
    base = {"disc": 0.8, "cylinder": 0.85, "digital": 0.99,
            "digital_replicated": 0.995}[policy]
    return {
        "mean_fidelity": base,          # alias -> fidelity_mean
        "final_fidelity": base - 0.01,  # alias -> fidelity_final
        "fidelity_min": base - 0.02,
        "plays_completed": 100 + seed,
        "skips": 0 if policy.startswith("digital") else seed,
        "segments_lost": 0 if policy.startswith("digital") else seed,
        "copies_made": 2,
        "generation_fidelity": base - 0.05,
        "silent_corruptions": seed if policy == "digital" else 0,
        "detected_corruptions": 0,
        "total_cost": 10.0,             # alias -> cost
    }
'''

BROKEN_CORE = "# package present, but no run_simulation: incompatible\n"

RAISING_CORE = '''
def run_simulation(policy, scenario, seed=1):
    raise RuntimeError("needle snapped")
'''


def make_core_dir(testcase, init_source):
    tmp = tempfile.mkdtemp()
    testcase.addCleanup(lambda: __import__("shutil").rmtree(tmp, True))
    pkg = os.path.join(tmp, "phonograph")
    os.makedirs(pkg)
    with open(os.path.join(pkg, "__init__.py"), "w") as fh:
        fh.write(init_source)
    return tmp


def run_cli(testcase, argv, core_source=None, extra_env=None):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    if core_source is not None:
        env["PYTHONPATH"] = make_core_dir(testcase, core_source)
    if extra_env:
        env.update(extra_env)
    return subprocess.run([sys.executable, CLI] + argv,
                          capture_output=True, text=True, env=env,
                          cwd=ROOT)


class SpecTest(unittest.TestCase):
    def test_spec_present_and_not_ietf(self):
        with open(os.path.join(ROOT, "SPEC.md")) as fh:
            spec = fh.read()
        self.assertIn("not an IETF", spec)
        for topic in ("Groove Format", "Wear", "Skip", "Cylinder",
                      "Copy", "Measurement", "groove flooding",
                      "needle sabotage", "copy laundering",
                      "Honest Limits"):
            self.assertIn(topic.lower(), spec.lower(), topic)


class RefusalTest(unittest.TestCase):
    """Core absent/incompatible: exit 2, nothing fabricated/written."""

    def test_bench_refuses_and_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "results.json")
            with open(out, "w") as fh:
                fh.write("sentinel")
            proc = run_cli(self, ["bench", "--output", out],
                           core_source=BROKEN_CORE)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            with open(out) as fh:
                self.assertEqual(fh.read(), "sentinel")

    def test_bench_script_refuses(self):
        core_dir = make_core_dir(self, BROKEN_CORE)
        env = dict(os.environ, PYTHONPATH=core_dir)
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "results.json")
            proc = subprocess.run(
                [sys.executable, BENCH, "--output", out],
                capture_output=True, text=True, env=env, cwd=ROOT)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertFalse(os.path.exists(out))

    def test_sim_and_demo_refuse(self):
        for argv in (["sim", "--policy", "disc",
                      "--scenario", "repeated_access"],
                     ["demo"]):
            proc = run_cli(self, argv, core_source=BROKEN_CORE)
            self.assertEqual(proc.returncode, 2, (argv, proc.stderr))
            self.assertNotIn("fidelity", proc.stdout)

    def test_invalid_usage_exits_2(self):
        for argv in ([], ["sim", "--policy", "vinyl",
                           "--scenario", "repeated_access"],
                     ["sim", "--policy", "disc",
                      "--scenario", "loud"],
                     ["frobnicate"]):
            proc = run_cli(self, argv, core_source=FAKE_CORE)
            self.assertEqual(proc.returncode, 2, (argv, proc.stderr))

    def test_help_exits_0(self):
        proc = run_cli(self, ["--help"], core_source=BROKEN_CORE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for word in ("demo", "bench", "sim"):
            self.assertIn(word, proc.stdout)


class SuccessTest(unittest.TestCase):
    def test_sim_json_with_canonical_aliases(self):
        proc = run_cli(self, ["sim", "--policy", "disc",
                              "--scenario", "dusty", "--seed", "3"],
                       core_source=FAKE_CORE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["policy"], "disc")
        self.assertEqual(data["seed"], 3)
        metrics = data["metrics"]
        self.assertEqual(metrics["fidelity_mean"], 0.8)   # from alias
        self.assertEqual(metrics["mean_fidelity"], 0.8)   # raw preserved
        self.assertEqual(metrics["cost"], 10.0)
        self.assertEqual(metrics["skips"], 3)

    def test_demo_runs_all_policies(self):
        proc = run_cli(self, ["demo", "--seed", "2"],
                       core_source=FAKE_CORE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for policy in ("disc", "cylinder", "digital",
                       "digital_replicated"):
            self.assertIn(policy, proc.stdout)

    def test_bench_writes_valid_shape(self):
        bench = load_bench_module()
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "results.json")
            proc = run_cli(self, ["bench", "--seeds", "1,2",
                                  "--output", out],
                           core_source=FAKE_CORE)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(out) as fh:
                data = json.load(fh)
        self.assertTrue(bench.validate_results(data))
        self.assertEqual(len(data["runs"]), 4 * 5 * 2)
        self.assertEqual(len(data["summary"]), 4 * 5)
        self.assertEqual(data["seeds"], [1, 2])
        row = next(r for r in data["summary"]
                   if r["policy"] == "disc"
                   and r["scenario"] == "repeated_access")
        self.assertEqual(row["n"], 2)
        self.assertAlmostEqual(
            row["metrics"]["plays_completed"]["mean"], 101.5)

    def test_runtime_failure_exits_1(self):
        proc = run_cli(self, ["sim", "--policy", "disc",
                              "--scenario", "archival"],
                       core_source=RAISING_CORE)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("needle snapped", proc.stderr)


class BenchUnitTest(unittest.TestCase):
    def setUp(self):
        self.bench = load_bench_module()

    def test_policies_and_scenarios_exact(self):
        self.assertEqual(self.bench.POLICIES,
                         ("disc", "cylinder", "digital",
                          "digital_replicated"))
        self.assertEqual(self.bench.SCENARIOS,
                         ("repeated_access", "archival", "dusty",
                          "copy_chain", "heavy_rotation"))

    def test_validate_results_rejects_incomplete(self):
        data = self.bench.run_benchmark(
            lambda p, s, seed=1: {"fidelity_mean": 0.5}, seeds=(1,))
        self.assertTrue(self.bench.validate_results(data))
        data["runs"] = data["runs"][:-1]
        with self.assertRaises(ValueError):
            self.bench.validate_results(data)

    def test_canonical_metrics_rejects_garbage(self):
        for bad in (None, [], {}, {"x": object()}):
            with self.assertRaises((ValueError, TypeError)):
                self.bench.canonical_metrics(bad)

    def test_committed_results_if_present_have_valid_shape(self):
        path = os.path.join(ROOT, "bench", "results.json")
        if not os.path.exists(path):
            self.skipTest("no committed results.json yet (integration)")
        with open(path) as fh:
            data = json.load(fh)
        self.assertTrue(self.bench.validate_results(data))
        # Committed results must cover the full contracted grid.
        self.assertEqual(set(data["policies"]), set(self.bench.POLICIES))
        self.assertEqual(set(data["scenarios"]),
                         set(self.bench.SCENARIOS))

    def test_cli_is_executable(self):
        self.assertTrue(os.access(CLI, os.X_OK),
                        "bin/phonograph must have the executable bit")


if __name__ == "__main__":
    unittest.main()
