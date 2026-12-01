# Experimental adapter strategy selector

`adaptive-reuse` is an additional mode; `symbolic` (full fixed BEACON) and
`contract-reuse` remain unchanged controls. The selector resets for every
sample, tries grouping first and symbolic second (unless only one worker is
available), maintains an EMA of past observed wall-clock ns/transaction for
each arm (alpha 0.25), and prefers grouping unless symbolic has >5% estimated
advantage. It probes any stale arm after 8 blocks. No workload names, reference
serial times or same-block execution outcomes enter the selection decision.
All exploration blocks and the decision overhead are charged to the measured
sample. Contract-mode blocks use the existing group-reuse implementation and
suspend symbolic feedback; the bridge is not recreated when switching back.
This is a simple pilot policy, not the existing Rust runtime serial-bypass
controller and not a guarantee of performance dominance. The stationary
synthetic workloads do not establish robustness to workload changes. Do not
retune the constants on the same samples used to report final results.

`BEACON_REPLAY_DIAGNOSTICS=1` optionally emits a JSON-encoded scalar
`middleware_replay_summary` with counts of actual canonical invalidations,
classified by transaction call signatures, predecessor visibility, and
whether the predecessor replayed. A non-visible predecessor is not by itself
evidence of a missing profile edge. A transaction can have multiple calls and
multiple invalidating predecessors. The counts are causal-pair counts, not
unique replay counts. Run separately from timing experiments.

Use the existing compact exporter; it preserves the scalar selection fields
and replay summary. Keep all raw logs locally. Pilot parameters must be fixed
before collecting results. Compare fixed BEACON even if adaptive-reuse wins.
