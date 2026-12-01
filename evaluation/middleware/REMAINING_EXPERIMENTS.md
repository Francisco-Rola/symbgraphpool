# Remaining Middleware evaluation

Use the incremental patch after the native SpecPool, predicate memoization,
compact feedback transport, sparse feedback/oracle, indexed inference,
adaptive reuse, NFT audit and evaluation-alignment patches. This is a new
revision: final repeated primary/complexity measurements should use this same
revision, not pool earlier pilot timings with it.

## Run

From the repository root, commit the patch and ignore `/mw-*-compact.tar.gz`
and `/benchmark-results/`. Requires the same Go/Cargo/Wasm toolchains as the
native comparison, Python 3, GNU time/timeout, and Linux. No historical Ethereum
trace files, RPC, or external LLM calls are needed.

```
SAMPLES_OVERRIDE=1 bash evaluation/middleware/run_remaining.sh all
```

All stages execute sequentially, not concurrently. Verification failure stops
`all`; other failed stages are reported and later stages still execute. Each
stage has a fresh `benchmark-results/mw-remaining-initial-<stage>` directory and
exports `mw-remaining-initial-<stage>-compact.tar.gz` in the repository root.
The nested optional block-size/NFT stages export a separate archive for each
size/variant. Never delete the raw output directories. A failed stage can be
retried with `MW_RUN_TAG=retry1` without overwriting existing results. The
verification archive contains diagnostics, **not publication timings**.

Individual stages (default samples = 1, feature workers = 4):

| Stage | Design | Data/interpretation |
|---|---|---|
| `verify` | Rust candidate/predicate/FFI and omitted/reordered-writer tests; Go middleware tests; same-trace sparse/indexed differential run (384 tx, 3 blocks, 1 sample) | Regression evidence only. |
| `controls` | All 8 original native workloads; 384 tx, 20 blocks, 4 workers, 6 modes (48 timing samples); separate 3-mode pair pass (24 diagnostic samples) | Direct matched dependency acquisition, serial caching, blind speculation, grouping, learning. Historical prediction diagnostic included. |
| `scalability` | Fresh-process plan-only batches of 32,128,384,512,1024,2048,4096,6144 candidate transactions; ConflictLab 1/24/independent lanes and uniform warehouse; hot warehouse bounded to 1024, NativeMix at 384 | Candidate graph and reduced DAG counts; full planning and candidate-graph time; response bytes; profile topology and artifact bytes; process peak RSS. |
| `granularity` | Original prediction-granularity grid (24 runs) | Fine/resource/profile accuracy; not a new static analyzer. |
| `recovery` | Original prediction-recovery grid (112 runs) | Hidden and spurious keys, recovery across warmup lengths. |
| `adaptation` | Original adaptation grid (96 runs) | Contention/cost shifts, probability/cost-aware policy, bypass. |
| `divergence` | Initial slice of original consensus-divergence grid (60 runs): cost-aware, bucketed prediction, original mixed-cost 25%/75% contention, all 5 cutoffs and 6 divergence levels | Candidate/final order and membership changes, reuse, replay, correctness and modeled timing. `MW_GRID_SCOPE=full` restores all original configurations. |
| `semantics` | Original semantics grid (42 runs) | Point/range/stateful/bank/instantiate operation mixes; correctness gates. |
| `compaction` | Original compaction grid (80 runs) | Compaction enabled vs disabled, logical/materialized edges and runtime. |
| `primary` (optional) | Previous 128-sample initial design: workers 1,2,4,8; 8 workloads, 4 modes, 384 tx, 20 blocks; separate pair diagnostics | Reproduce figures A/B/D/E on frozen revision. |
| `complexity` (optional) | Previous 45-sample initial design: 1/24/384 lanes × 5 computation settings; 384 tx, 20 blocks, 4 workers | Reproduce figure C on frozen revision. |
| `block-size` (optional) | 8,16,32,64,128,256,384,512,1024; conflict-free; 10 blocks; original block-size storage rounds = 0 | Separate end-to-end block-size sensitivity (not the planning-only sweep). |
| `nft` (optional) | Original and source-audited NativeMix; 12 blocks, 384 tx, 8 workers; diagnostics on | Profile completeness case study, not primary timings. |

The legacy grids run the existing **Rust/CosmWasm benchmark harness**, not the
Wasmd adapter. Keep their timings separate. Their original transaction sizes
(512 for granularity/recovery/adaptation/divergence, 256 for semantics, 32--512
for compaction) are intentionally unchanged. One seed is one independent
configuration repetition; internal warmup blocks are not independent samples.
Do not report error bars for the initial single-seed/single-sample campaigns.

`PREPARE_ONLY=1` generates inputs/manifests without building or running the
benchmarks (uses a `-prepare` suffix). `SAMPLES_OVERRIDE=5 MW_RUN_TAG=final`
can be used for repeated measurements once the design is frozen. Native pair
passes use one diagnostic repetition even when timing repetitions increase.

## Planning-only scope

Each probe loads one input batch, initializes a fresh immutable profile graph
and calls the same Rust planner through the Go bridge. Fixed cost hints of 1
isolate dependency topology. No Wasmd initialization, state execution,
reconciliation, actual feedback updates, or live mempool admission occurs.
`graph-plain` skips feedback-pair generation and uses normal diagnostics-off
planning; `graph-diagnostic` also emits Rust phase timings/profile topology;
`full-plan` includes feedback-pair construction/transport but no learning.
Full-plan probes are bounded by default to 1024 transactions. Extend explicitly
with `MW_SCALE_FULL_MAX` if machine resources permit. Hot warehouse is bounded
by design to 1024. Do not describe the 6144-candidate probe as end-to-end live
mempool maintenance. The artifact JSON bytes are a portable graph size, not
resident graph memory. GNU time peak RSS is full isolated process memory,
including Go/Rust, input parsing and graph initialization. A timed-out/killed
or malformed probe is retained as a failed row, never as a zero-time result.
`MW_PROBE_TIMEOUT` defaults to 180 seconds per probe.

## Historical control

The history-only control is intentionally simple: for an exact invocation
(including sender, instance and all arguments) reuse the canonical read/write
footprint from the preceding block; for unseen or ambiguous invocations,
fall back to the contract-group closure. Two known invocations are compared
using the existing concrete point/range conflict test. Cache entries are
replaced after scoring each block, so there is no lookahead. Cold-start and
warm hit rates/precision/recall are recorded, as are per-block counts. This
is diagnostic only, evaluated alongside no-feedback BEACON on the same
canonical traces. It does not execute the historical schedule or measure its
end-to-end timing, and it is not SpecPool's original predictor. Do not claim
that it rules out more sophisticated historical models or static analysis.

## Outputs and limits

Native archives include scalar block records, summaries, input/profile/binary
hashes, resource logs and environment. Legacy grid archives preserve complete
nested records, manifest, acceptance report, aggregation tables, binary hashes
and run log. Failed grid acceptance is retained and reported rather than silently
excluded. Inspect correctness failures and missing runs before plotting.
Scalability archives include every probe's JSON, process resource log, stderr,
status, inputs/profile hashes and native profile provenance inventory.

The original S1/S4 Ethereum-derived raw datasets are not reconstructed here.
This campaign does not measure live consensus resource competition, incremental
mempool maintenance, LLM invocation cost, or a full source/bytecode static
analyzer. The checked-in profile provenance inventory is evidence of how the
profiles were supplied, not a new generation-time benchmark. Retain the
original results with clear revision provenance or omit unsupported claims.
