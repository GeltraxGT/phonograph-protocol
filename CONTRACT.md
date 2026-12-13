# Phonograph Protocol — CONTRACT

Crazy slate 10. GeltraxGT only. Research toy / simulation: groove storage
borrowed as a protocol shape. Not an audio product, not archival advice.

Owner confirmation (2026-12-13), relay verbatim to workers:
"I confirm you may go ahead in all ten crazy-slate-10 clones despite the
execution-risk check: write and run code, PRs, merge, benchmarks, deploy Pages"

## Idea

Data is cut into a groove. Reading is physical: every play wears the groove,
the needle can skip (dust, scratches, vibration), cylinders and discs trade
capacity against durability, and every analog copy degrades the signal.
Digital storage is the incumbent: reads are free and copies are exact, but
bits rot silently and formats die. The benchmark asks where analog groove
storage's graceful, visible degradation beats digital's cliff — and where
it loses, published either way.

## Slice A — core simulation (`phonograph/`, clone `-a`)

Python stdlib only. Deterministic, seeded. Identical seeded demand/access
trace across policies.

- Signal: a sequence of samples (or an abstract fidelity scalar with a
  defensible model — state which). Fidelity metric defined exactly
  (e.g. correlation / SNR dB vs original, in [0,1] or dB).
- Policies (exact names): `disc`, `cylinder`, `digital`,
  `digital_replicated` (ablation/incumbent variants allowed if named here
  in code and README).
- Wear: each analog play reduces fidelity (rate depends on format/needle);
  digital reads do not wear but bit-rot events accumulate silently until a
  scrub/checksum catches them.
- Needle skipping: per-play skip probability from dust/scratch state;
  skips lose a segment (counted, never silent), scratches persist.
- Cylinder vs disc: capacity, wear rate, skip resistance, cost differ.
- Copy degradation: analog copy = fidelity multiplied by a factor < 1 per
  generation; digital copy exact (if source intact).
- Scenarios (exact names): `repeated_access`, `archival`, `dusty`,
  `copy_chain`, `heavy_rotation`.
- API: `run_simulation(policy, scenario, seed=...)` and/or
  `run_trace(...)` returning JSON-serialisable metrics: fidelity
  mean/final/min, plays completed, skips, segments lost, copies made,
  generation fidelity, silent corruptions, detected corruptions, cost.
  Conservation/accounting explicit: nothing lost silently.
- Tests in `tests/` covering wear monotonicity, copy degradation,
  determinism, digital exactness, skip accounting, scenario sanity.

## Slice B — SPEC / benchmark / CLI (clone `-b`)

- `SPEC.md`: RFC-style, explicitly not IETF. Groove format, wear model,
  skip semantics, cylinder/disc parameters, copy rules, measurement
  rules, abuse (groove flooding, needle sabotage, copy laundering —
  passing a copy off as an original), honest limits.
- `bench/bench.py`: runs core across policies x scenarios x seeds,
  writes `bench/results.json`. Refuses (exit 2) rather than fabricates
  if core is absent. No committed results until integration generates
  real ones (a test may validate shape if present).
- `bin/phonograph` CLI: `demo|bench|sim`, exit 0/2/1, executable bit.
- Tests for CLI refusal paths and bench shape.

## Slice C — web demo (`web/`, clone `-c`)

- Zero external resources, labelled in-browser simulation, loading state,
  keyboard + reduced-motion support.
- Visual: disc/cylinder groove spiral, needle tracking, wear visible as
  groove fading, skip events, format + scenario toggles, counters in
  words (not colour alone). Fidelity curve analog vs digital.
- Demo mirrors core rules qualitatively; benchmark numbers authoritative.

## Integration (coordinator)

Real benchmark into `bench/results.json`, README with honest losses,
screenshots/GIF from headless Chromium, exec-bit verification (API push
drops it — mode-fix to 100755), fresh-clone tests, CI green on final
main, Pages 200. PRs merged only after green CI (Python 3.10 + 3.12).
Real PRs/issues, no backdating, never credentials.
