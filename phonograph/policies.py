"""Storage policies for the Phonograph Protocol simulation.

Four policies, exact names from CONTRACT.md:

- ``disc``               -- analog groove disc: cheap, capacious, wears fastest,
                            skips most easily, copies degrade most.
- ``cylinder``           -- analog groove cylinder: smaller capacity (so the
                            same signal needs more media), dearer, but wears
                            slower, resists skips, and copies degrade less.
- ``digital``            -- incumbent: reads are free and exact, copies are
                            exact, but bit-rot accumulates silently until a
                            periodic checksum scrub detects it (detection
                            without repair: the hole stays).
- ``digital_replicated`` -- ablation of ``digital``: three replicas, same
                            scrub schedule; the scrub can repair a segment
                            from a surviving replica.  Only unrecoverable
                            when every replica of a segment rots between
                            scrubs.  Costs roughly three times the media.

No other policy variants are defined; if one is added it must be named here
and in the README (CONTRACT.md).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    name: str
    kind: str  # "analog" or "digital"
    capacity_segments: int  # signal segments one medium holds
    initial_fidelity: float  # per-segment fidelity of a fresh recording, [0, 1]
    wear_rate: float  # analog: fidelity multiplier loss per play (before pressure)
    aging_rate_per_day: float  # analog: exponential groove aging
    base_skip_probability: float  # analog: per-play skip chance when clean
    skip_resistance: float  # analog: divisor on dust-driven skip probability
    scratch_skip_increment: float  # analog: extra skip chance per scratch
    copy_factor: float  # fidelity multiplier per analog copy generation (<1);
    #                     digital copies are exact, so this is 1.0 there
    replicas: int  # digital only
    rot_probability_per_day: float  # digital: per candidate-hit, per day scale
    scrub_interval_days: float  # digital: checksum scrub cadence (0 = never)
    media_cost: float  # cost units per medium
    play_cost: float  # cost units per attempted play
    copy_cost: float  # cost units per copy
    scrub_cost: float  # cost units per scrub


POLICIES = {
    "disc": Policy(
        name="disc",
        kind="analog",
        capacity_segments=100,
        initial_fidelity=0.98,
        wear_rate=0.00030,
        aging_rate_per_day=0.010 / 365.0,
        base_skip_probability=0.002,
        skip_resistance=1.0,
        scratch_skip_increment=0.0005,
        copy_factor=0.92,
        replicas=1,
        rot_probability_per_day=0.0,
        scrub_interval_days=0.0,
        media_cost=10.0,
        play_cost=0.01,
        copy_cost=8.0,
        scrub_cost=0.0,
    ),
    "cylinder": Policy(
        name="cylinder",
        kind="analog",
        capacity_segments=40,
        initial_fidelity=0.96,
        wear_rate=0.00012,
        aging_rate_per_day=0.004 / 365.0,
        base_skip_probability=0.0008,
        skip_resistance=2.5,
        scratch_skip_increment=0.0002,
        copy_factor=0.96,
        replicas=1,
        rot_probability_per_day=0.0,
        scrub_interval_days=0.0,
        media_cost=18.0,
        play_cost=0.01,
        copy_cost=14.0,
        scrub_cost=0.0,
    ),
    "digital": Policy(
        name="digital",
        kind="digital",
        capacity_segments=10000,
        initial_fidelity=1.0,
        wear_rate=0.0,
        aging_rate_per_day=0.0,
        base_skip_probability=0.0,
        skip_resistance=1.0,
        scratch_skip_increment=0.0,
        copy_factor=1.0,
        replicas=1,
        rot_probability_per_day=0.002,
        scrub_interval_days=180.0,
        media_cost=5.0,
        play_cost=0.001,
        copy_cost=0.5,
        scrub_cost=2.0,
    ),
    "digital_replicated": Policy(
        name="digital_replicated",
        kind="digital",
        capacity_segments=10000,
        initial_fidelity=1.0,
        wear_rate=0.0,
        aging_rate_per_day=0.0,
        base_skip_probability=0.0,
        skip_resistance=1.0,
        scratch_skip_increment=0.0,
        copy_factor=1.0,
        replicas=3,
        rot_probability_per_day=0.002,
        scrub_interval_days=180.0,
        media_cost=15.0,
        play_cost=0.001,
        copy_cost=1.5,
        scrub_cost=2.0,
    ),
}


def get_policy(name):
    try:
        return POLICIES[name]
    except KeyError:
        raise ValueError(
            "unknown policy %r; expected one of %s" % (name, sorted(POLICIES))
        ) from None
