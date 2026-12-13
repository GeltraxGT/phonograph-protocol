# Phonograph Protocol

Groove storage as a protocol shape: data cut into an analog groove,
wear per play, needle skipping, cylinder vs disc, degradation copies —
benchmarked against digital storage under repeated access.

**Live demo:** https://geltraxgt.github.io/phonograph-protocol/
**Spec:** [SPEC.md](SPEC.md) · **Contract:** [CONTRACT.md](CONTRACT.md)

> Research toy / simulation. Constants are invented, not measured from
> real shellac, wax, or disks. Not archival advice.

![Demo](docs/screenshots/demo.png)
![Groove wearing](docs/screenshots/groove.gif)

## Design

- **Signal:** 64 segments, each a fidelity scalar in [0,1]; overall
  fidelity is the segment mean (also reported as SNR dB).
- **Policies:** `disc` (capacity 100 segments, wear 0.00030/play, copy
  ×0.92, cheap), `cylinder` (capacity 40, wear 0.00012/play, 2.5× skip
  resistance, copy ×0.96, dearer), `digital`, `digital_replicated`
  (3 replicas, same scrub schedule — a clean ablation).
- **Wear and skips:** every analog play wears the groove; dust and
  persistent scratches drive needle skips, each losing one segment for
  that play and damaging it. Skips are counted, never silent.
- **Copies:** analog copies degrade by a factor < 1 per generation;
  digital copies are exact — including pre-existing corruption.
- **Bit-rot:** digital corruption is silent until a 180-day checksum
  scrub detects it; single-copy detection is unrecoverable, replicated
  storage repairs unless every replica of a segment rotted.
- Identical seeded trace across policies (`trace_digest` proves it);
  accounting invariants hold: attempted = completed + skips,
  silent = detected + undetected, detected = repaired + unrecoverable.

## Benchmark (real run, `bench/results.json`, seeds 1–5, means)

Final fidelity / skips / cost:

| scenario | disc | cylinder | digital | digital replicated |
|---|---:|---:|---:|---:|
| repeated_access | 0.839 / 2.0 / 31.0 | 0.904 / 0.0 / 69.0 | **1.000** / 0 / **6.5** | 1.000 / 0 / 18.5 |
| archival | 0.884 / 0.2 / 18.1 | 0.921 / 0.0 / 50.1 | 0.822 / 0 / 45.5 | **1.000** / 0 / 56.5 |
| dusty | 0.904 / 8.2 / 12.0 | 0.934 / 1.0 / 38.0 | **0.997** / 0 / **5.2** | 1.000 / 0 / 15.2 |
| copy_chain | 0.182 / 0 / 170.5 | 0.422 / 0 / 316.5 | **0.997** / 0 / **15.1** | 1.000 / 0 / 45.1 |
| heavy_rotation | 0.173 / 98.2 / 68.0 | 0.513 / 10.8 / 100.0 | **0.988** / 0 / **10.5** | 1.000 / 0 / 21.5 |

## Honest reading

- **Digital wins almost everywhere, and it is not close.** Free reads
  and exact copies beat graceful degradation whenever the data is
  actually used: heavy rotation leaves a disc at 0.173 fidelity with
  98 skips while digital sits at 0.988 for a sixth of the cost.
- **Copy chains are catastrophic for analog:** 20 generations take a
  disc to 0.182 and a cylinder to 0.422. Every analog copy is a little
  worse than its parent, forever.
- **The one analog win is archival against single-copy digital:**
  over 10 years of rare plays, disc (0.884) and cylinder (0.921) beat
  unreplicated digital (0.822), whose bit-rot accumulated silently
  between scrubs. But replicated digital is 1.000 — replication, not
  analog, is the real answer to rot, at higher cost (56.5).
- Cylinder's durability is real in-model (heavy rotation 0.513 vs
  disc 0.173, a tenth the skips) and expensive: roughly 1.5–2.5× disc
  cost, and its small capacity means multiple media.
- Analog degradation is visible and gradual; digital failure is a
  cliff discovered at scrub time. That legibility is the groove's
  genuine offer — you can hear it dying. The numbers say pay for
  replication instead.

## Run it

```sh
./bin/phonograph demo
./bin/phonograph sim --policy disc --scenario dusty --seed 1
./bin/phonograph bench
python3 -m unittest discover -s tests
```

## Honest limits

Toy simulation with invented constants (wear, skip, rot rates, costs);
abstract fidelity scalars, no audio, no real media measured; digital
model omits format obsolescence, controller failure, and migration —
the things that actually kill archives; demo mirrors rules
qualitatively, benchmark numbers authoritative.

Future work: format-obsolescence modelling for digital, stylus quality
tiers, restoration (de-clicking) as a repair policy, second
implementation against SPEC.

MIT. Crazy slate 10.
