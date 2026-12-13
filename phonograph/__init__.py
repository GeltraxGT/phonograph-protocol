"""Phonograph Protocol core simulation (Slice A).

Groove storage as a protocol shape, benchmarked against digital storage.
Research toy / simulation -- not an audio product, not archival advice.

    from phonograph import run_simulation
    metrics = run_simulation("disc", "repeated_access", seed=1)

Policies: ``disc``, ``cylinder``, ``digital``, ``digital_replicated``.
Scenarios: ``repeated_access``, ``archival``, ``dusty``, ``copy_chain``,
``heavy_rotation``.  The demand/access trace is generated from
``(scenario, seed)`` only, so all policies face an identical trace.
See ``phonograph.simulation`` for the fidelity model and metric definitions.
"""

from .policies import POLICIES, Policy, get_policy
from .simulation import run_simulation, run_trace
from .trace import SCENARIOS, SIGNAL_SEGMENTS, generate_trace, trace_digest

__all__ = [
    "POLICIES",
    "Policy",
    "SCENARIOS",
    "SIGNAL_SEGMENTS",
    "generate_trace",
    "get_policy",
    "run_simulation",
    "run_trace",
    "trace_digest",
]
