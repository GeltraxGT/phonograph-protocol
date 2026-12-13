"""Deterministic demand/access traces.

A trace is generated from ``(scenario, seed)`` only -- never from the policy
-- so every policy faces the *identical* sequence of plays, copies, aging,
dust exposure, and random rolls.  Each event carries the rolls a policy might
need (needle pressure, skip roll, which segment a skip would hit, bit-rot
candidate hits); a policy consumes the rolls relevant to it and ignores the
rest.  Comparing policies on one trace is therefore a paired comparison, not
four independent dice throws.  ``trace_digest`` in the metrics lets a reader
verify that two runs really shared a trace.

Event schema (plain dicts, JSON-serialisable):

- ``{"type": "play", "pressure": float, "skip_roll": float,
  "skip_segment": int}``
- ``{"type": "copy", "mode": "archive" | "chain"}`` -- ``archive`` makes a
  side copy and leaves the working signal untouched; ``chain`` replaces the
  working signal with the copy (copy-of-a-copy generations).
- ``{"type": "age", "days": float, "rot_candidates": [[segment, replica,
  roll], ...]}`` -- candidate bit-rot hits during the interval.  Analog
  policies read this as groove aging; digital policies test each candidate
  roll against their rot probability for the interval.
- ``{"type": "dust", "amount": float}`` -- dust settles on the medium.
"""

import hashlib
import json
import random

SIGNAL_SEGMENTS = 64

# Scenario parameters.  Exact names from CONTRACT.md.  ``age_chunks`` splits
# the total duration into interleaved aging intervals so rot/aging accrues
# throughout the run instead of all at the end.
SCENARIOS = {
    # A favourite record / hot file: played often over a month.
    "repeated_access": dict(
        plays=500, days=30.0, age_chunks=6, archive_copies=2,
        chain_copies=0, dust_events=3, dust_amount=0.05,
    ),
    # Put away for a decade, played rarely: wear is trivial, time is not.
    "archival": dict(
        plays=10, days=3650.0, age_chunks=120, archive_copies=1,
        chain_copies=0, dust_events=10, dust_amount=0.02,
    ),
    # Played in a dusty room: dust keeps settling, skips and scratches mount.
    "dusty": dict(
        plays=200, days=60.0, age_chunks=6, archive_copies=0,
        chain_copies=0, dust_events=100, dust_amount=0.05,
    ),
    # Copy of a copy of a copy...: generation loss is the whole story.
    "copy_chain": dict(
        plays=50, days=14.0, age_chunks=2, archive_copies=0,
        chain_copies=20, dust_events=0, dust_amount=0.0,
    ),
    # Radio rotation: thousands of plays in a quarter.
    "heavy_rotation": dict(
        plays=5000, days=90.0, age_chunks=9, archive_copies=1,
        chain_copies=0, dust_events=20, dust_amount=0.03,
    ),
}


def _rng(scenario, seed):
    # hashlib, not hash(): Python string hashing is randomised per process,
    # which would break cross-process determinism.
    digest = hashlib.sha256(("%s:%s" % (scenario, seed)).encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def generate_trace(scenario, seed=0):
    """Return the deterministic event list for ``scenario`` under ``seed``."""
    if scenario not in SCENARIOS:
        raise ValueError(
            "unknown scenario %r; expected one of %s"
            % (scenario, sorted(SCENARIOS))
        )
    params = SCENARIOS[scenario]
    rng = _rng(scenario, seed)

    events = []
    for _ in range(params["plays"]):
        events.append({
            "type": "play",
            "pressure": round(rng.uniform(0.8, 1.2), 6),
            "skip_roll": round(rng.random(), 6),
            "skip_segment": rng.randrange(SIGNAL_SEGMENTS),
        })
    chunk_days = params["days"] / params["age_chunks"]
    for _ in range(params["age_chunks"]):
        # Two candidate rot hits per month of elapsed time, minimum one.
        n_candidates = max(1, round(chunk_days / 30.0) * 2)
        candidates = [
            [rng.randrange(SIGNAL_SEGMENTS), rng.randrange(3),
             round(rng.random(), 6)]
            for _ in range(n_candidates)
        ]
        events.append({
            "type": "age",
            "days": round(chunk_days, 6),
            "rot_candidates": candidates,
        })
    for _ in range(params["dust_events"]):
        events.append({
            "type": "dust",
            "amount": round(params["dust_amount"] * rng.uniform(0.5, 1.5), 6),
        })
    for _ in range(params["archive_copies"]):
        events.append({"type": "copy", "mode": "archive"})
    for _ in range(params["chain_copies"]):
        events.append({"type": "copy", "mode": "chain"})

    # Interleave deterministically, but keep chain copies in generation
    # order relative to each other (they are identical events, so any order
    # among themselves is the same trace).
    rng.shuffle(events)
    return events


def trace_digest(trace):
    canonical = json.dumps(trace, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]
