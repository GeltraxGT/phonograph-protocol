#!/usr/bin/env python3
"""Benchmark harness for the Phonograph Protocol (Slice B).

Runs the Slice A core across policies x scenarios x seeds through the
contracted API ``run_simulation(policy, scenario, seed=...)`` and writes
``bench/results.json`` (full run list + summary aggregates).

Refusal rule (CONTRACT.md / SPEC.md section 11): if the core is absent
or does not expose ``run_simulation``, this harness exits 2 and writes
nothing. It never fabricates numbers. Runtime failures with a present
core exit 1; success exits 0.

Stdlib only. Importable: ``load_core``, ``run_benchmark``,
``validate_results`` are used by ``bin/phonograph`` and the tests.
"""

import argparse
import importlib
import json
import os
import sys

POLICIES = ("disc", "cylinder", "digital", "digital_replicated")
SCENARIOS = (
    "repeated_access",
    "archival",
    "dusty",
    "copy_chain",
    "heavy_rotation",
)
DEFAULT_SEEDS = (1, 2, 3, 4, 5)

# Canonical metric names (CONTRACT.md) mapped to plausible aliases the
# core might use. Raw metrics are always preserved verbatim in the run
# list; canonical names are added alongside so summaries/README have a
# stable vocabulary even if the core picks a synonym.
ALIASES = {
    "fidelity_mean": ("fidelity_mean", "mean_fidelity", "fidelity_avg",
                      "average_fidelity"),
    "fidelity_final": ("fidelity_final", "final_fidelity"),
    "fidelity_min": ("fidelity_min", "min_fidelity", "minimum_fidelity"),
    "plays_completed": ("plays_completed", "completed_plays", "plays"),
    "skips": ("skips", "skip_count", "needle_skips"),
    "segments_lost": ("segments_lost", "lost_segments"),
    "copies_made": ("copies_made", "copies", "copy_count"),
    "generation_fidelity": ("generation_fidelity", "copy_fidelity",
                            "final_generation_fidelity"),
    "silent_corruptions": ("silent_corruptions", "silent_corruption"),
    "detected_corruptions": ("detected_corruptions",
                             "detected_corruption"),
    "cost": ("cost", "total_cost"),
}

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CoreAbsent(Exception):
    """Core simulation missing or incompatible: refusal, exit 2."""


def load_core():
    """Return the core's run_simulation callable or raise CoreAbsent.

    Defensive adapter: the contract places the core in the
    ``phonograph`` package exposing ``run_simulation(policy, scenario,
    seed=...)``. Accept it at package level or in a conventional
    submodule; anything else is a refusal, not a guess.
    """
    # Append (not prepend) so an explicit PYTHONPATH core wins; this
    # keeps tests deterministic both before and after Slice A lands.
    if REPO_ROOT not in sys.path:
        sys.path.append(REPO_ROOT)
    errors = []
    for module_name in ("phonograph", "phonograph.core",
                        "phonograph.simulation", "phonograph.sim"):
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            errors.append("%s: %s" % (module_name, exc))
            continue
        func = getattr(module, "run_simulation", None)
        if callable(func):
            return func
        errors.append("%s: no callable run_simulation" % module_name)
    raise CoreAbsent(
        "phonograph core absent or incompatible "
        "(need phonograph.run_simulation(policy, scenario, seed=...)); "
        + "; ".join(errors))


def canonical_metrics(metrics):
    """Validate raw metrics and add canonical aliases alongside."""
    if not isinstance(metrics, dict) or not metrics:
        raise ValueError("core returned non-dict/empty metrics: %r"
                         % (metrics,))
    # Must be JSON-serialisable exactly as returned; fail loudly rather
    # than coercing values into something the core did not say.
    json.dumps(metrics)
    out = dict(metrics)
    for canonical, aliases in ALIASES.items():
        if canonical in out:
            continue
        for alias in aliases:
            if alias in metrics:
                out[canonical] = metrics[alias]
                break
    return out


def _numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def summarize(runs):
    """Per (policy, scenario) mean/min/max over numeric metrics."""
    groups = {}
    for run in runs:
        groups.setdefault((run["policy"], run["scenario"]), []).append(run)
    summary = []
    for policy in POLICIES:
        for scenario in SCENARIOS:
            group = groups.get((policy, scenario))
            if not group:
                continue
            keys = sorted({k for run in group for k, v
                           in run["metrics"].items() if _numeric(v)})
            metrics = {}
            for key in keys:
                values = [run["metrics"][key] for run in group
                          if _numeric(run["metrics"].get(key))]
                metrics[key] = {
                    "mean": sum(values) / len(values),
                    "min": min(values),
                    "max": max(values),
                    "n": len(values),
                }
            summary.append({
                "policy": policy,
                "scenario": scenario,
                "n": len(group),
                "metrics": metrics,
            })
    return summary


def run_benchmark(run_simulation, policies=POLICIES, scenarios=SCENARIOS,
                  seeds=DEFAULT_SEEDS):
    runs = []
    for policy in policies:
        for scenario in scenarios:
            for seed in seeds:
                metrics = run_simulation(policy, scenario, seed=seed)
                runs.append({
                    "policy": policy,
                    "scenario": scenario,
                    "seed": seed,
                    "metrics": canonical_metrics(metrics),
                })
    return {
        "schema_version": 1,
        "generated_by": "bench/bench.py",
        "policies": list(policies),
        "scenarios": list(scenarios),
        "seeds": list(seeds),
        "runs": runs,
        "summary": summarize(runs),
    }


def validate_results(data):
    """Raise ValueError unless data matches the results.json shape."""
    if not isinstance(data, dict):
        raise ValueError("results must be a JSON object")
    for key in ("schema_version", "policies", "scenarios", "seeds",
                "runs", "summary"):
        if key not in data:
            raise ValueError("results missing %r" % key)
    if data["schema_version"] != 1:
        raise ValueError("unsupported schema_version %r"
                         % (data["schema_version"],))
    expected = {(p, s, seed) for p in data["policies"]
                for s in data["scenarios"] for seed in data["seeds"]}
    seen = set()
    for run in data["runs"]:
        for key in ("policy", "scenario", "seed", "metrics"):
            if key not in run:
                raise ValueError("run missing %r: %r" % (key, run))
        if not isinstance(run["metrics"], dict) or not run["metrics"]:
            raise ValueError("run metrics must be a non-empty object")
        seen.add((run["policy"], run["scenario"], run["seed"]))
    if seen != expected:
        raise ValueError(
            "runs do not cover policies x scenarios x seeds exactly "
            "(missing %r, extra %r)"
            % (sorted(expected - seen)[:5], sorted(seen - expected)[:5]))
    summary_keys = {(row.get("policy"), row.get("scenario"))
                    for row in data["summary"]}
    expected_summary = {(p, s) for p in data["policies"]
                        for s in data["scenarios"]}
    if summary_keys != expected_summary:
        raise ValueError("summary does not cover policies x scenarios")
    for row in data["summary"]:
        if row.get("n") != len(data["seeds"]):
            raise ValueError("summary n != number of seeds: %r" % (row,))
        if not isinstance(row.get("metrics"), dict):
            raise ValueError("summary metrics must be an object")
    return True


def parse_seeds(text):
    seeds = [int(part) for part in text.split(",") if part.strip()]
    if not seeds:
        raise ValueError("no seeds given")
    return seeds


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the Phonograph Protocol benchmark "
                    "(policies x scenarios x seeds). Refuses (exit 2) "
                    "if the phonograph core is absent.")
    parser.add_argument("--seeds", default=",".join(
        str(s) for s in DEFAULT_SEEDS),
        help="comma-separated seeds (default: %(default)s)")
    parser.add_argument("--output", default=os.path.join(
        REPO_ROOT, "bench", "results.json"),
        help="where to write results JSON")
    args = parser.parse_args(argv)

    try:
        seeds = parse_seeds(args.seeds)
    except ValueError as exc:
        print("refusing: invalid --seeds: %s" % exc, file=sys.stderr)
        return 2

    try:
        run_simulation = load_core()
    except CoreAbsent as exc:
        print("refusing to fabricate benchmark results: %s" % exc,
              file=sys.stderr)
        return 2

    try:
        results = run_benchmark(run_simulation, seeds=seeds)
        validate_results(results)
    except Exception as exc:  # core present but failed: runtime error
        print("benchmark failed: %s: %s" % (type(exc).__name__, exc),
              file=sys.stderr)
        return 1

    # Write only after every run succeeded, atomically via rename, so a
    # failed/refused run never clobbers previously generated results.
    tmp_path = args.output + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp_path, args.output)
    print("wrote %s (%d runs: %d policies x %d scenarios x %d seeds)"
          % (args.output, len(results["runs"]), len(POLICIES),
             len(SCENARIOS), len(seeds)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
