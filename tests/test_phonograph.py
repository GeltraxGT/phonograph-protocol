import json
import unittest

from phonograph import (
    POLICIES,
    SCENARIOS,
    generate_trace,
    run_simulation,
    run_trace,
)


def play_events(n, skip_roll=1.0):
    return [
        {"type": "play", "pressure": 1.0, "skip_roll": skip_roll,
         "skip_segment": i % 64}
        for i in range(n)
    ]


class DeterminismTest(unittest.TestCase):
    def test_same_seed_same_result(self):
        a = run_simulation("disc", "dusty", seed=7)
        b = run_simulation("disc", "dusty", seed=7)
        self.assertEqual(a, b)

    def test_different_seed_different_trace(self):
        a = run_simulation("disc", "dusty", seed=7)
        b = run_simulation("disc", "dusty", seed=8)
        self.assertNotEqual(a["trace_digest"], b["trace_digest"])

    def test_identical_trace_across_policies(self):
        digests = {
            run_simulation(policy, "archival", seed=3)["trace_digest"]
            for policy in POLICIES
        }
        self.assertEqual(len(digests), 1)
        self.assertEqual(
            generate_trace("archival", seed=3),
            generate_trace("archival", seed=3),
        )


class WearTest(unittest.TestCase):
    def test_wear_monotone_in_plays(self):
        fidelities = [
            run_trace("disc", play_events(n))["fidelity_final"]
            for n in (0, 10, 100, 1000)
        ]
        self.assertEqual(fidelities, sorted(fidelities, reverse=True))
        self.assertLess(fidelities[-1], fidelities[0])

    def test_cylinder_wears_slower_than_disc(self):
        trace = play_events(1000)
        self.assertGreater(
            run_trace("cylinder", trace)["fidelity_final"],
            run_trace("disc", trace)["fidelity_final"],
        )

    def test_digital_reads_do_not_wear(self):
        m = run_trace("digital", play_events(10000))
        self.assertEqual(m["fidelity_final"], 1.0)
        self.assertEqual(m["plays_completed"], 10000)


class CopyTest(unittest.TestCase):
    def test_analog_copy_chain_degrades_each_generation(self):
        for policy in ("disc", "cylinder"):
            m = run_simulation(policy, "copy_chain", seed=1)
            gens = m["generation_fidelity"]
            self.assertEqual(m["copies_made"], 20)
            self.assertEqual(m["generation"], 20)
            self.assertEqual(len(gens), 20)
            for earlier, later in zip(gens, gens[1:]):
                self.assertLess(later, earlier)

    def test_cylinder_copies_degrade_less_than_disc(self):
        disc = run_simulation("disc", "copy_chain", seed=1)
        cyl = run_simulation("cylinder", "copy_chain", seed=1)
        self.assertGreater(
            cyl["generation_fidelity"][-1], disc["generation_fidelity"][-1]
        )

    def test_digital_copy_exact(self):
        trace = [{"type": "copy", "mode": "chain"}] * 20
        for policy in ("digital", "digital_replicated"):
            m = run_trace(policy, trace)
            self.assertEqual(m["generation_fidelity"], [1.0] * 20)
            self.assertEqual(m["fidelity_final"], 1.0)

    def test_archive_copy_leaves_working_signal(self):
        trace = [{"type": "copy", "mode": "archive"}]
        m = run_trace("disc", trace)
        self.assertEqual(m["fidelity_final"], m["fidelity_initial"])
        self.assertLess(m["generation_fidelity"][0], m["fidelity_initial"])
        self.assertEqual(m["generation"], 0)


class SkipAccountingTest(unittest.TestCase):
    def test_play_accounting_balances(self):
        for policy in POLICIES:
            for scenario in SCENARIOS:
                m = run_simulation(policy, scenario, seed=2)
                self.assertEqual(
                    m["plays_attempted"],
                    m["plays_completed"] + m["skips"],
                    (policy, scenario),
                )
                self.assertEqual(
                    m["segments_lost"],
                    m["segments_lost_skip"] + m["segments_lost_corruption"],
                    (policy, scenario),
                )
                self.assertEqual(m["segments_lost_skip"], m["skips"])

    def test_dust_causes_skips_and_scratches_persist(self):
        clean = run_trace("disc", play_events(200, skip_roll=0.01))
        dusty = run_trace(
            "disc",
            [{"type": "dust", "amount": 2.0}] + play_events(200, skip_roll=0.01),
        )
        self.assertGreater(dusty["skips"], clean["skips"])
        self.assertEqual(dusty["scratches"], dusty["skips"])

    def test_dusty_scenario_skips_more_than_repeated(self):
        dusty = run_simulation("disc", "dusty", seed=1)
        repeated = run_simulation("disc", "repeated_access", seed=1)
        self.assertGreater(
            dusty["skips"] / dusty["plays_attempted"],
            repeated["skips"] / repeated["plays_attempted"],
        )
        # Cylinder resists skips on the identical dusty trace.
        cyl = run_simulation("cylinder", "dusty", seed=1)
        self.assertLess(cyl["skips"], dusty["skips"])

    def test_digital_never_skips(self):
        for scenario in SCENARIOS:
            m = run_simulation("digital", scenario, seed=1)
            self.assertEqual(m["skips"], 0)


class BitRotTest(unittest.TestCase):
    def test_silent_vs_detected_accounting(self):
        for policy in ("digital", "digital_replicated"):
            for scenario in SCENARIOS:
                for seed in range(5):
                    m = run_simulation(policy, scenario, seed=seed)
                    self.assertEqual(
                        m["silent_corruptions"],
                        m["detected_corruptions"]
                        + m["undetected_corruptions_at_end"],
                        (policy, scenario, seed),
                    )
                    self.assertEqual(
                        m["detected_corruptions"],
                        m["repaired_corruptions"]
                        + m["unrecoverable_corruptions"],
                        (policy, scenario, seed),
                    )

    def test_archival_rot_is_silent_then_detected_by_scrub(self):
        m = run_simulation("digital", "archival", seed=1)
        self.assertGreater(m["silent_corruptions"], 0)
        self.assertGreater(m["detected_corruptions"], 0)
        self.assertGreater(m["scrubs"], 0)
        # Single replica: detection cannot repair, segments stay lost.
        self.assertEqual(m["repaired_corruptions"], 0)
        self.assertGreater(m["segments_lost_corruption"], 0)
        self.assertLess(m["fidelity_final"], 1.0)

    def test_replication_repairs_what_single_copy_loses(self):
        single = run_simulation("digital", "archival", seed=1)
        replicated = run_simulation("digital_replicated", "archival", seed=1)
        self.assertGreater(replicated["repaired_corruptions"], 0)
        self.assertGreater(
            replicated["fidelity_final"], single["fidelity_final"]
        )
        self.assertGreater(replicated["cost"], single["cost"])

    def test_rot_before_first_scrub_is_undetected(self):
        trace = [{
            "type": "age", "days": 30.0,
            "rot_candidates": [[0, 0, 0.0]],  # roll 0 always rots
        }]
        m = run_trace("digital", trace)
        self.assertEqual(m["silent_corruptions"], 1)
        self.assertEqual(m["detected_corruptions"], 0)
        self.assertEqual(m["undetected_corruptions_at_end"], 1)
        self.assertAlmostEqual(m["fidelity_final"], 63 / 64, places=6)


class ScenarioSanityTest(unittest.TestCase):
    def test_all_combinations_json_serialisable_and_bounded(self):
        for policy in POLICIES:
            for scenario in SCENARIOS:
                m = run_simulation(policy, scenario, seed=1)
                json.dumps(m)  # must not raise
                for key in ("fidelity_mean", "fidelity_final", "fidelity_min"):
                    self.assertGreaterEqual(m[key], 0.0, (policy, scenario, key))
                    self.assertLessEqual(m[key], 1.0, (policy, scenario, key))
                self.assertLessEqual(m["fidelity_min"], m["fidelity_mean"])
                self.assertAlmostEqual(
                    m["cost"], sum(m["cost_breakdown"].values()), places=5
                )

    def test_exact_policy_and_scenario_names(self):
        self.assertEqual(
            set(POLICIES),
            {"disc", "cylinder", "digital", "digital_replicated"},
        )
        self.assertEqual(
            set(SCENARIOS),
            {"repeated_access", "archival", "dusty", "copy_chain",
             "heavy_rotation"},
        )

    def test_cylinder_capacity_cost_tradeoff(self):
        disc = run_simulation("disc", "repeated_access", seed=1)
        cyl = run_simulation("cylinder", "repeated_access", seed=1)
        self.assertLess(cyl["capacity_segments"], disc["capacity_segments"])
        self.assertGreater(cyl["media_count"], disc["media_count"])
        self.assertGreater(cyl["cost"], disc["cost"])
        self.assertGreater(cyl["fidelity_final"], disc["fidelity_final"])

    def test_heavy_rotation_punishes_analog(self):
        disc = run_simulation("disc", "heavy_rotation", seed=1)
        digital = run_simulation("digital", "heavy_rotation", seed=1)
        self.assertLess(disc["fidelity_final"], 0.5)
        self.assertEqual(digital["fidelity_final"], 1.0)

    def test_unknown_policy_or_scenario_raises(self):
        with self.assertRaises(ValueError):
            run_simulation("wax", "archival")
        with self.assertRaises(ValueError):
            run_simulation("disc", "flood")
        with self.assertRaises(ValueError):
            run_trace("disc", [{"type": "explode"}])


if __name__ == "__main__":
    unittest.main()
