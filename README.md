# Phonograph Protocol

Groove storage as a protocol shape: analog recording, wear per play,
needle skipping, cylinder vs disc, degradation copies — benchmarked
against digital storage under repeated access.

Crazy slate 10, GeltraxGT. Research toy / simulation.

Live demo: https://geltraxgt.github.io/phonograph-protocol/

See `CONTRACT.md` for the binding slice contract. Full README with real
benchmark numbers lands at integration.

## Core simulation (Slice A)

Python stdlib only, in `phonograph/`:

```python
from phonograph import run_simulation
metrics = run_simulation("disc", "repeated_access", seed=1)
```

Policies (exact names): `disc`, `cylinder`, `digital`,
`digital_replicated`. No other variants are defined. Scenarios (exact
names): `repeated_access`, `archival`, `dusty`, `copy_chain`,
`heavy_rotation`.

The signal is 64 segments, each with a fidelity scalar in [0, 1]
(1.0 = pristine/exact, 0.0 = segment lost); overall fidelity is the segment
mean, also reported as SNR dB. The demand/access trace is generated from
`(scenario, seed)` only, so every policy faces the identical trace
(`trace_digest` in the metrics proves it). Analog plays wear the groove,
dust and persistent scratches cause counted needle skips, and analog copies
multiply fidelity by a factor < 1 per generation (cylinder gentler than
disc, at lower capacity and higher cost). Digital reads are free and copies
exact, but bit-rot is silent until a periodic checksum scrub detects it;
`digital_replicated` (three replicas, same scrub schedule) can repair from
a surviving replica. Metrics are JSON-serialisable and account for every
play, skip, lost segment, copy, and corruption
(`silent == detected + undetected_at_end`).
