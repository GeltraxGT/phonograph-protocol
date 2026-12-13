"""Core simulation: one signal, one policy, one trace.

Signal model
------------
The signal is ``SIGNAL_SEGMENTS`` (64) segments.  Each segment carries a
fidelity scalar in [0, 1]: 1.0 is a bit-exact / pristine reproduction of the
original segment, 0.0 is total loss of that segment.  Overall fidelity is the
mean over segments.  This is an abstract fidelity model (not sampled audio):
every mechanism below is a stated multiplier or a segment loss, so the
arithmetic is auditable end to end.  ``fidelity_snr_db_final`` reports the
same final fidelity as ``10*log10(f / (1 - f))`` dB (capped at +/-60 dB) for
readers who think in SNR.

Mechanisms
----------
Analog (``disc`` / ``cylinder``):
  * Wear: every attempted play multiplies every segment's fidelity by
    ``1 - wear_rate * pressure``.  Wear is monotone; nothing restores it.
  * Aging: an ``age`` event multiplies fidelity by
    ``exp(-aging_rate_per_day * days)``.
  * Dust: ``dust`` events raise the dust level.  Per-play skip probability is
    ``base_skip * (1 + 8 * dust) / skip_resistance
    + scratches * scratch_skip_increment``, capped at 0.5.
  * Skip: if the trace's ``skip_roll`` falls below that probability the
    needle skips: the play does not complete, one segment is lost for that
    play (counted in ``segments_lost_skip``), the hit segment's fidelity is
    multiplied by 0.85 (scratch damage), and the scratch count rises --
    scratches persist and raise every future skip probability.
  * Copy: an analog copy's per-segment fidelity is the source's multiplied
    by ``copy_factor < 1``.  A ``chain`` copy becomes the new working signal
    (generation +1); an ``archive`` copy is recorded in
    ``generation_fidelity`` and leaves the working signal untouched.

Digital (``digital`` / ``digital_replicated``):
  * Reads do not wear and never skip; copies are exact copies of the source
    state, including any corruption already in it.
  * Bit-rot: each candidate hit in an ``age`` event rots its segment (in the
    named replica) when its roll falls below
    ``1 - exp(-rot_probability_per_day * days)``.  A segment's fidelity is
    1.0 while at least one replica is intact and 0.0 once every replica has
    rotted -- digital loss is a cliff per segment, not a fade.
  * Silence vs detection: rot is *silent* when it happens.  Reads do not
    verify.  A checksum scrub runs every ``scrub_interval_days`` of elapsed
    trace time and detects every pending corruption.  With one replica,
    detection cannot repair: the segment stays lost but is now known.  With
    three replicas, the scrub repairs any segment that still has an intact
    replica; a segment whose replicas all rotted is detected but
    unrecoverable.
  * Accounting: ``silent_corruptions`` counts every corruption event (each
    was silent at occurrence); each is later either detected by a scrub or
    still pending, so ``silent == detected + undetected_at_end`` always.
    ``repaired_corruptions`` and ``unrecoverable_corruptions`` split the
    detected ones by outcome.  Nothing is lost silently in the accounting,
    even when it is silent in the medium.

Costs are abstract cost units: media (``media_count`` from capacity vs the
64-segment signal), per-play, per-copy, and per-scrub charges, itemised in
``cost_breakdown``.
"""

import math

from .policies import get_policy
from .trace import SIGNAL_SEGMENTS, generate_trace, trace_digest

SKIP_SEGMENT_DAMAGE = 0.85
MAX_SKIP_PROBABILITY = 0.5
DUST_SKIP_GAIN = 8.0


def _snr_db(fidelity):
    f = min(max(fidelity, 1e-6), 1.0 - 1e-6)
    return max(-60.0, min(60.0, 10.0 * math.log10(f / (1.0 - f))))


def run_trace(policy_name, trace, scenario="custom", seed=0):
    """Run ``policy_name`` over an explicit ``trace``; return metrics dict."""
    policy = get_policy(policy_name)
    analog = policy.kind == "analog"

    # Analog state: a global fidelity scale (wear, aging, and copy loss all
    # multiply every segment equally) times per-segment factors that only a
    # skip scratch changes -- so a play is O(1), not O(segments).
    # Digital state: per-replica intact flags.
    scale = policy.initial_fidelity
    segment_factors = [1.0] * SIGNAL_SEGMENTS
    segment_factor_sum = float(SIGNAL_SEGMENTS)
    intact = [[True] * policy.replicas for _ in range(SIGNAL_SEGMENTS)]
    pending_corruptions = 0  # rotted, not yet detected by a scrub
    known_dead = set()  # segments already counted unrecoverable at a scrub

    def current_fidelity():
        if analog:
            return scale * segment_factor_sum / SIGNAL_SEGMENTS
        alive = sum(1 for reps in intact if any(reps))
        return alive / SIGNAL_SEGMENTS

    media_count = -(-SIGNAL_SEGMENTS // policy.capacity_segments)
    cost = {"media": media_count * policy.media_cost,
            "plays": 0.0, "copies": 0.0, "scrubs": 0.0}

    plays_attempted = plays_completed = skips = 0
    segments_lost_skip = 0
    copies_made = 0
    generation = 0
    generation_fidelity = []
    silent_corruptions = detected_corruptions = 0
    repaired_corruptions = unrecoverable_corruptions = 0
    scratches = 0
    dust_level = 0.0
    days_elapsed = 0.0
    days_since_scrub = 0.0
    scrubs = 0

    fidelity_initial = current_fidelity()
    observations = []  # fidelity after each attempted play

    def scrub():
        nonlocal pending_corruptions, detected_corruptions
        nonlocal repaired_corruptions, unrecoverable_corruptions, scrubs
        scrubs += 1
        cost["scrubs"] += policy.scrub_cost
        for index, reps in enumerate(intact):
            if index in known_dead:
                continue  # already detected and counted; do not recount
            rotted = reps.count(False)
            if not rotted:
                continue
            if any(reps):
                # A surviving replica repairs the rotted ones.
                repaired_corruptions += rotted
                for i in range(len(reps)):
                    reps[i] = True
            else:
                unrecoverable_corruptions += rotted
                known_dead.add(index)
        detected_corruptions += pending_corruptions
        pending_corruptions = 0

    for event in trace:
        kind = event["type"]
        if kind == "play":
            plays_attempted += 1
            cost["plays"] += policy.play_cost
            skipped = False
            if analog:
                scale *= 1.0 - policy.wear_rate * event.get("pressure", 1.0)
                p_skip = min(
                    MAX_SKIP_PROBABILITY,
                    policy.base_skip_probability
                    * (1.0 + DUST_SKIP_GAIN * dust_level)
                    / policy.skip_resistance
                    + scratches * policy.scratch_skip_increment,
                )
                if event.get("skip_roll", 1.0) < p_skip:
                    skipped = True
                    skips += 1
                    segments_lost_skip += 1
                    hit = event.get("skip_segment", 0) % SIGNAL_SEGMENTS
                    segment_factor_sum += segment_factors[hit] * (
                        SKIP_SEGMENT_DAMAGE - 1.0
                    )
                    segment_factors[hit] *= SKIP_SEGMENT_DAMAGE
                    scratches += 1
            if not skipped:
                plays_completed += 1
            observations.append(current_fidelity())
        elif kind == "copy":
            copies_made += 1
            cost["copies"] += policy.copy_cost
            if analog:
                copy_fidelity = current_fidelity() * policy.copy_factor
                if event.get("mode") == "chain":
                    generation += 1
                    scale *= policy.copy_factor
            else:
                # Exact copy of the source state, corruption included.
                copy_fidelity = current_fidelity()
                if event.get("mode") == "chain":
                    generation += 1
            generation_fidelity.append(round(copy_fidelity, 6))
        elif kind == "age":
            days = float(event["days"])
            days_elapsed += days
            if analog:
                scale *= math.exp(-policy.aging_rate_per_day * days)
            else:
                p_rot = 1.0 - math.exp(-policy.rot_probability_per_day * days)
                for segment, replica, roll in event.get("rot_candidates", []):
                    if roll >= p_rot:
                        continue
                    reps = intact[segment % SIGNAL_SEGMENTS]
                    slot = replica % policy.replicas
                    if reps[slot]:
                        reps[slot] = False
                        silent_corruptions += 1
                        pending_corruptions += 1
                days_since_scrub += days
                if (policy.scrub_interval_days > 0
                        and days_since_scrub >= policy.scrub_interval_days):
                    days_since_scrub %= policy.scrub_interval_days
                    scrub()
        elif kind == "dust":
            dust_level += float(event["amount"])
        else:
            raise ValueError("unknown trace event type %r" % (kind,))

    fidelity_final = current_fidelity()
    segments_lost_corruption = (
        0 if analog else sum(1 for reps in intact if not any(reps))
    )
    if observations:
        fidelity_mean = sum(observations) / len(observations)
        fidelity_min = min(min(observations), fidelity_final)
    else:
        fidelity_mean = fidelity_min = fidelity_final

    return {
        "policy": policy.name,
        "scenario": scenario,
        "seed": seed,
        "trace_events": len(trace),
        "trace_digest": trace_digest(trace),
        "signal_segments": SIGNAL_SEGMENTS,
        "capacity_segments": policy.capacity_segments,
        "media_count": media_count,
        "replicas": policy.replicas,
        "fidelity_initial": round(fidelity_initial, 6),
        "fidelity_mean": round(fidelity_mean, 6),
        "fidelity_final": round(fidelity_final, 6),
        "fidelity_min": round(fidelity_min, 6),
        "fidelity_snr_db_final": round(_snr_db(fidelity_final), 3),
        "plays_attempted": plays_attempted,
        "plays_completed": plays_completed,
        "skips": skips,
        "segments_lost": segments_lost_skip + segments_lost_corruption,
        "segments_lost_skip": segments_lost_skip,
        "segments_lost_corruption": segments_lost_corruption,
        "copies_made": copies_made,
        "generation": generation,
        "generation_fidelity": generation_fidelity,
        "silent_corruptions": silent_corruptions,
        "detected_corruptions": detected_corruptions,
        "undetected_corruptions_at_end": pending_corruptions,
        "repaired_corruptions": repaired_corruptions,
        "unrecoverable_corruptions": unrecoverable_corruptions,
        "scrubs": scrubs,
        "scratches": scratches,
        "dust_level_final": round(dust_level, 6),
        "days_elapsed": round(days_elapsed, 3),
        "cost": round(sum(cost.values()), 6),
        "cost_breakdown": {k: round(v, 6) for k, v in cost.items()},
    }


def run_simulation(policy, scenario, seed=0):
    """Run ``policy`` on ``scenario`` under ``seed``; return metrics dict.

    The trace depends only on ``(scenario, seed)``, so calls with the same
    scenario and seed across policies are paired on an identical trace
    (check ``trace_digest``).
    """
    get_policy(policy)  # validate before generating anything
    trace = generate_trace(scenario, seed=seed)
    return run_trace(policy, trace, scenario=scenario, seed=seed)
