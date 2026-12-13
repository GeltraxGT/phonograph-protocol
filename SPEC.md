# Phonograph Protocol Specification

```
Crazy Slate 10                                            December 2026
Category: Research Toy / Simulation
Status: Unofficial draft — NOT an IETF document

                  Phonograph Protocol (Groove Storage)
```

## Abstract

The Phonograph Protocol is a research toy that borrows the shape of
analog groove storage — a signal cut into a spiral groove, read by a
tracking needle — and treats it as a storage protocol. Reading is
physical: every play wears the groove, the needle can skip, cylinders
and discs trade capacity against durability and cost, and every analog
copy degrades the signal. Digital storage is the incumbent comparator:
reads do not wear and copies are exact, but bit rot can accumulate
silently and formats can die.

This specification defines the groove format, wear model, skip
semantics, format parameters, copy rules, measurement rules, and abuse
considerations for the simulation in this repository. It defines no
wire format, no audio encoding, and no archival practice.

## Status of This Memo

This document is written in the style of an RFC for readability only.

**It is not an IETF document.** It has no RFC number, was not reviewed
by the IETF, the IESG, or any standards body, requests no allocation
from IANA, and creates no interoperability obligation for anyone. The
key words **MUST**, **MUST NOT**, **SHOULD**, **SHOULD NOT**, and
**MAY** below are used in their ordinary RFC 2119 sense, but only as
conventions inside this repository: they describe what this simulation
and its benchmark must do to be comparable, not what any external
system must do.

Where this specification and the core simulation code (`phonograph/`,
Slice A) disagree on a numeric constant, the code is authoritative for
what was actually measured, and this document MUST be corrected at
integration time rather than the numbers silently reinterpreted.

## 1. Terminology

- **Signal**: the stored content, represented either as a sequence of
  samples or as an abstract fidelity scalar. An implementation MUST
  state which representation it uses.
- **Groove**: the spiral track holding the signal, divided into
  ordered **segments**. A segment is the smallest unit that can be
  lost to a skip.
- **Play**: one complete attempted read of the groove by the needle.
- **Needle**: the reader. Needle type/condition MAY affect wear rate
  and skip probability.
- **Wear**: irreversible fidelity loss caused by playing.
- **Skip**: the needle leaving its intended segment during a play,
  losing one or more segments for that play.
- **Scratch**: persistent groove damage that raises future skip
  probability at a location.
- **Dust**: transient contamination that raises skip probability until
  cleaned or played through, as the implementation documents.
- **Copy / generation**: a re-cutting of a groove from a played
  source. The original is generation 0; a copy of it is generation 1.
- **Fidelity**: similarity of the currently readable signal to the
  original, defined exactly by the implementation (Section 3).
- **Policy**: a storage strategy under test (Section 6).
- **Scenario**: a demand/access pattern applied identically to every
  policy (Section 9).
- **Silent corruption**: digital damage that has occurred but has not
  yet been detected by a scrub or checksum.
- **Detected corruption**: digital damage found by a scrub or
  checksum, whether or not it is then repaired.

## 2. Groove Format

A groove is an ordered sequence of segments cut into a medium:

1. The groove MUST have a defined start (lead-in), an ordered body of
   segments, and a defined end (lead-out / run-out). Reading proceeds
   in segment order; random access, if modelled, MUST be charged as
   needle movement with its own wear/skip risk, not assumed free.
2. Each segment carries a portion of the signal and a local condition
   state (at minimum: intact, worn, scratched, or lost). Implementations
   MAY track finer state but MUST be able to account for every segment
   in exactly one condition at any time (Section 10).
3. The groove has a finite **capacity** (segments or playing time).
   Content exceeding capacity MUST be rejected or split across media
   explicitly; it MUST NOT be silently truncated.
4. The medium is one of two formats, **disc** or **cylinder**
   (Section 7). Format is fixed at cutting time; converting formats is
   a copy (Section 8) and degrades accordingly.
5. There is no error-correcting code in the groove itself unless an
   implementation explicitly adds one as a named variant. The default
   groove degrades gracefully and visibly rather than failing at a
   checksum cliff — that contrast with digital storage is the point of
   the benchmark, and MUST NOT be modelled away.

## 3. Signal and Fidelity

- Fidelity MUST be defined by an exact formula, stated in code and
  README: for example correlation or SNR in dB against the original
  samples, or a scalar in `[0, 1]` with a stated update rule.
- Fidelity of a pristine original is the maximum of the scale
  (1.0, or the stated dB ceiling).
- Fidelity MUST NOT increase as a result of playing, copying, dust, or
  scratching. Cleaning MAY reduce future skip probability; it MUST NOT
  restore fidelity already lost to wear.
- Reported fidelity aggregates are mean, final, and minimum over the
  run, so a policy cannot hide a late collapse behind a good average.

## 4. Wear Model

1. Every analog play MUST reduce fidelity by a wear increment that
   depends on format and, if modelled, needle condition. Wear is
   monotonic: cumulative wear never decreases.
2. Wear applies whether or not the play skips; a skipping needle is
   still in contact with the groove.
3. Digital reads MUST NOT wear. This asymmetry is intentional and is
   the incumbent's main advantage; the digital policies instead carry
   bit-rot risk (Section 6).
4. An implementation MAY make wear nonlinear (for example accelerating
   as the groove thins), but the shape and constants MUST be documented
   and identical across scenarios for a given policy. Tuning wear per
   scenario to flatter a policy is prohibited by Section 11.
5. When fidelity reaches the floor of the scale, further plays MUST
   still be counted, and segments that become unreadable MUST be
   accounted as lost, not dropped from the denominator.

## 5. Skip Semantics

1. Each play has a skip probability derived from current dust and
   scratch state (and format skip resistance, Section 7). The
   probability model and constants MUST be documented.
2. A skip loses the segment(s) jumped over **for that play**. Lost
   segments MUST be counted (`segments_lost`) and skips counted
   (`skips`); a skip MUST NEVER be silent.
3. A skip MAY create or worsen a scratch, raising future skip
   probability at that location. Scratches persist for the life of the
   medium; they are not healed by later successful plays.
4. Dust is transient state: a scenario MAY add dust over time and a
   cleaning action MAY remove it, at a stated cost if cleaning is
   modelled. Dust MUST NOT directly reduce fidelity — it acts through
   skips and scratches only, unless the implementation documents
   otherwise.
5. A play that skips still counts as a play attempted; plays completed
   counts plays that reached the lead-out. Both numbers MUST be
   reportable so completion rate cannot be inflated by redefinition.

## 6. Policies

The benchmark compares exactly these policy names:

| Policy | Meaning |
|---|---|
| `disc` | Analog groove on disc medium. |
| `cylinder` | Analog groove on cylinder medium. |
| `digital` | Single digital copy: free reads, exact copies, silent bit rot until scrubbed. |
| `digital_replicated` | Digital with replication: higher cost, corruption in one replica detectable/repairable from another. |

Additional ablation or incumbent variants MAY be added only if named in
code and README before results are published. Renaming a policy after
seeing results is prohibited.

Digital rules:

- Reads do not wear and copies of an intact source are exact.
- Bit-rot events accumulate as **silent corruptions** until a scrub or
  checksum runs, at which point they become **detected corruptions**.
  A read that returns silently corrupted data MUST be accounted as
  such; digital MUST NOT be modelled as either perfect or as failing
  instantly on first rot.
- `digital_replicated` pays extra cost for replicas; repair from a
  replica is allowed only for detected corruption, and the repair
  itself SHOULD be counted in cost.

## 7. Cylinder and Disc Parameters

The two analog formats MUST differ, in the implementation's documented
constants, on at least these dimensions:

| Dimension | Disc (reference profile) | Cylinder (reference profile) |
|---|---|---|
| Capacity | Higher | Lower |
| Unit cost | Lower | Higher |
| Wear rate per play | Documented constant | Documented constant, different from disc |
| Skip resistance | Documented constant | Documented constant, different from disc |
| Handling | Flat, stackable, scratch-prone surface | Bulky, fragile, protected groove geometry |

The reference profile intends a real trade-off, not a dominant format:
disc wins on capacity and cost; cylinder is intended to be the
durability-leaning format (lower wear and/or better skip resistance at
higher cost and lower capacity). If the core's constants produce a
different ordering, that ordering is what the benchmark measures, the
README MUST report it as measured, and this table MUST be updated to
match — the table MUST NOT be used to claim a trade-off the code does
not implement.

All constants MUST live in one documented place in the core, apply
uniformly across scenarios, and be printed or linked from the README
so a reader can reproduce the trade-off.

## 8. Copy Rules

1. An **analog copy** is made by playing the source and cutting a new
   groove. Its starting fidelity is the source's current fidelity
   multiplied by a copy factor strictly less than 1 (plus any
   documented noise). Copying a worn original therefore cannot produce
   a pristine copy.
2. Generation fidelity MUST be tracked per generation, so a copy chain
   shows compounding loss rather than a single end number.
3. A **digital copy** of an intact source is exact (fidelity
   unchanged). A digital copy of a silently corrupted source copies
   the corruption exactly; exactness is not correctness.
4. Copying counts toward cost, and the source play that feeds an
   analog copy causes wear on the source like any other play.
5. A copy MUST be labelled with its generation. Presenting a copy as
   generation 0 is copy laundering (Section 12) and MUST be detectable
   in accounting even if a scenario attempts it.

## 9. Scenarios

The benchmark applies exactly these scenario names, with an identical
seeded demand/access trace across policies:

| Scenario | Stresses |
|---|---|
| `repeated_access` | Many plays of the same groove: wear accumulation. |
| `archival` | Long storage, rare plays: bit rot and format survival vs shelf-stable groove. |
| `dusty` | Elevated dust: skip probability and scratch formation. |
| `copy_chain` | Successive generations of copies: compounding analog loss vs exact digital copies. |
| `heavy_rotation` | Sustained high play rate: wear, skips, and cost under load. |

A scenario defines demand (plays, copies, elapsed time, dust/scratch
pressure, scrub schedule) and nothing else. It MUST NOT change policy
constants. The same seed MUST produce the same demand trace for every
policy, so differences in outcomes are attributable to the policy, not
to luck of the draw.

## 10. Accounting and Conservation

Nothing is lost silently. Every run MUST return JSON-serialisable
metrics including, at minimum:

- fidelity mean / final / minimum,
- plays completed (and attempts, if different),
- skips and segments lost,
- copies made and generation fidelity,
- silent corruptions and detected corruptions,
- total cost.

Segment accounting MUST conserve: segments are intact, worn,
scratched, or lost, and the counts sum to capacity. Corruption
accounting MUST conserve: every corruption is silent, detected, or
repaired, and transitions are counted. If a metric is not applicable
to a policy (for example skips for digital), it MUST be reported as
zero or explicitly null with a documented meaning — not omitted in a
way that breaks comparison.

## 11. Measurement Rules

1. The benchmark (`bench/bench.py`) runs every policy × every scenario
   × a declared seed set, through the core API
   `run_simulation(policy, scenario, seed=...)`.
2. Results are written to `bench/results.json` with the full run list
   (policy, scenario, seed, raw metrics) plus per-policy/scenario
   summary aggregates (mean/min/max per numeric metric). Summaries
   MUST NOT replace the raw runs.
3. Seeds MUST be declared in the results file. Cherry-picking seeds,
   scenarios, or policies after seeing outcomes is prohibited; if a
   subset is ever published, the omitted runs MUST be named.
4. Losses MUST be published with the same prominence as wins. The
   expected honest result is that digital wins most access-heavy
   comparisons; analog's claim is graceful, visible degradation and
   shelf stability, and the benchmark exists to measure where that
   does and does not compensate.
5. The benchmark MUST refuse to run (exit code 2) rather than
   fabricate numbers if the core simulation is absent or does not
   expose the contracted API. No committed `results.json` may contain
   numbers that were not produced by running the core.
6. Determinism: the same policy, scenario, and seed MUST produce the
   same metrics on re-run. Any nondeterminism is a bug, not noise to
   be averaged over.

## 12. Abuse Considerations

This is a simulation, but the protocol shape has obvious abuses, and
scenarios or variants that model them MUST account for them openly:

- **Groove flooding**: cutting or playing grooves at a rate intended
  to exhaust media, needles, or budget rather than to store or read
  data. Mitigation in-model: cost accounting per play/copy and rate
  limits in scenario demand; flooding MUST show up as cost, not as
  free throughput.
- **Needle sabotage**: deliberately damaging the needle or groove
  (added scratches, dust injection, excessive tracking force) to
  destroy fidelity or induce skips. Mitigation in-model: scratch/dust
  state is explicit and counted, so sabotage is visible in metrics
  rather than indistinguishable from ordinary wear.
- **Copy laundering**: passing a degraded copy off as an original
  (generation 0) to claim pristine fidelity or provenance. Mitigation
  in-model: generation labelling (Section 8) and generation-fidelity
  tracking; a laundered copy's measured fidelity will not match a true
  original, and accounting MUST NOT reset its generation.
- **Wear denial**: claiming plays did not happen to hide wear.
  Mitigation: plays attempted/completed and cumulative wear are
  first-class metrics; fidelity loss without counted plays indicates
  a bug or tampering.
- **Scrub gaming** (digital side): scrubbing immediately before
  measurement to convert silent corruptions to detected ones and
  claim a clean record. Mitigation: silent and detected corruptions
  are both reported, with the scrub schedule part of the scenario.
- **Benchmark gaming**: seed/scenario/policy selection after seeing
  results. Prohibited by Section 11; the full run list is published.

No abuse above is a security boundary in the real world; they are
modelled so the accounting cannot quietly absorb them.

## 13. Honest Limits

- This is a research toy. The wear, skip, dust, scratch, and bit-rot
  constants are chosen to expose trade-offs, **not** calibrated against
  measured phonograph or storage hardware. No number here is archival
  advice, audio engineering guidance, or a storage recommendation.
- Fidelity is an abstraction. Real groove degradation is
  frequency-dependent, content-dependent, and partly perceptual; a
  scalar (or a simple correlation) flattens all of that.
- Real digital storage has error correction, checksums, replication,
  and format migration that this model only gestures at; real analog
  media have mould, warping, and playback-equipment obsolescence that
  this model omits. Both sides are caricatures, deliberately, and the
  comparison is only as fair as the documented constants.
- Cost is a single abstract unit. It does not model labour, shelf
  space, energy, or the price of a working turntable in fifty years.
- The web demo mirrors these rules qualitatively; benchmark numbers
  from the core are authoritative where they differ.

## 14. IANA Considerations

None. This document requests no allocation and, being unofficial,
could not receive one.

## 15. References

Conceptual background only; no normative references. Historical
cylinder/disc recording practice, digital preservation practice
(checksumming, scrubbing, replication, format migration), and RFC 2119
for the key-word convention borrowed in the Status section.

## Appendix A. Command-Line Interface

`bin/phonograph` exposes three subcommands:

- `demo` — a small side-by-side run (analog vs digital) using the core.
- `bench` — the full policy × scenario × seed benchmark, writing
  `bench/results.json`.
- `sim` — one `run_simulation(policy, scenario, seed=...)` call,
  printed as JSON.

Exit codes: `0` success; `2` refusal (core absent/incompatible, or
invalid usage) with no fabricated output and no results file written
or overwritten; `1` runtime failure while the core was present.
