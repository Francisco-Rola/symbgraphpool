# Native matched scheduling experiment

This experiment reconstructs **SpecPool's published Algorithm 1** (union-find connected components over involved contract instances; sequential candidate-order execution inside each component; independent group-local views). The comparator is `contract-reuse`, not the original SpecPool binary. Direct target sets are supplied from the synthetic plans; the input guard restricts the experiment to inspected native operations. The original bytecode/history predictor, fee/nonce ordering and parallel reconciliation are not reproduced. All modes share the Wasmd execution engine and reconciliation. The worker pool may migrate a group chain between workers. Do not label results end-to-end SpecPool throughput.

## Run from the repository root

Requires the repository's Go 1.26.5 toolchain, Rust/Cargo with wasm32-unknown-unknown, CGO, standard build dependencies, Python 3 and GNU coreutils. No Ethereum data or RPC. Start with a clean branch and commit the applied patch before paper runs.

```bash
# Pure grouping tests (also runnable with older Go)
(cd benchmarks/cosmos-wasmd-blockstm-s3 && GO111MODULE=off go test -v middleware_grouping.go middleware_grouping_test.go)
(cd evaluation/middleware && python3 -m unittest -v test_summarize_native_specpool.py)
cargo build --manifest-path runtime/Cargo.toml -p acg-wasmd-scheduler-ffi --release
(cd benchmarks/cosmos-wasmd-blockstm-s3 && CGO_ENABLED=1 go test -tags acg_rust -run 'TestMiddleware|TestRustIndexedValidation' ./...)
cargo test --manifest-path runtime/Cargo.toml -p acg-cosmwasm-engine --test parallel_execution middleware_reader_replays_when_visible_writer_is_omitted_or_moved_later
# Generate inputs only, useful to check that no historical traces are needed:
PREPARE_ONLY=1 PAPER_EVAL_PROFILE=smoke OUT="$PWD/benchmark-results/mw-input-check" bash evaluation/middleware/run_native_specpool.sh
# Execute matched primary smoke comparison:
PAPER_EVAL_PROFILE=smoke MODES='contract-reuse symbolic' OUT="$PWD/benchmark-results/mw-smoke" bash evaluation/middleware/run_native_specpool.sh
# Primary paper run, after smoke passes:
PAPER_EVAL_PROFILE=paper MODES='contract-reuse symbolic' OUT="$PWD/benchmark-results/mw-primary" bash evaluation/middleware/run_native_specpool.sh
# Full ablations (same machine/settings; fresh output directory):
PAPER_EVAL_PROFILE=paper OUT="$PWD/benchmark-results/mw-controls" bash evaluation/middleware/run_native_specpool.sh
```

Defaults for paper: 20 blocks, 384 transactions/block, five samples, workers 1,2,4,8; smoke: 2 blocks, 24 transactions, one sample, workers 1,2. Override BLOCKS_OVERRIDE, TX_OVERRIDE, SAMPLES_OVERRIDE, WORKERS_OVERRIDE if necessary, consistently for all variants; do not pool mismatched configurations. `RUN_PAIR_DIAGNOSTICS=0` skips the separate diagnostics pass. `ITER_PER_NS` can be set to the machine-specific calibrated value; otherwise calibrated once. Keep clean environment and identical machine/load; save hardware and toolchain details and the git commit. The runner alternates relative variant order between workloads, not within each sample; repeat reversed order if drift is suspected. No live consensus is exercised.

## Outputs and interpretation

The runner stores manifests/hashes, binary hash, raw per-block JSONL, process resource logs, sample summaries and mean/SD summaries (`timing-samples.csv`, `timing-summary.csv`, `pairs-samples.csv`, `pairs-summary.csv`). It rejects missing/duplicate/mismatched samples, inconsistent replay accounting and non-serial-equivalent final states. This gate establishes state equivalence, not proof of every transaction output. Separate pair diagnostic runs compare transitive schedule constraints against concrete canonical conflicts; they are NOT the raw prediction precision/recall values of the original paper. Tail(C) is modeled overlap, post + max(0, pre-C), at absolute and serial-normalized windows; feedback-inclusive sensitivity is also reported. Use absolute timing, reuse/replay and resource costs alongside Tail, and report variation across samples. Use the existing original prediction plot to motivate the mechanism; do not imply it measured SpecPool directly. Fully contended single-lane ConflictLab is a negative control; report losses as well as wins. Large-window post-only results may be similar; the hypothesis concerns exposed concurrency and pre-execution time under finite windows. No measured performance numbers are included in this patch.

## Indexed feedback and oracle separation

The sparse profile-feedback path uses an inverted index of the concrete read and write fingerprints (including the existing conservative fingerprint collision semantics) and exact range checks. It retains all positive observations over the original profile-pair scope, plus negatives for any static candidate provenance, including compact clique membership. The original Rust attribution and weighting logic remains authoritative. Replay attribution and serialization observations are unchanged. The optimization does not yet index symbolic candidate inference or reduce the cost of processing genuinely dense positive observations. Dense scratch arrays are bounded to 2048 transactions; larger blocks fall back to the existing pairwise method. The legacy protocol also falls back. No adaptation policy or thresholds are changed.

The native runner now excludes the benchmark hindsight oracle from the main wall-clock measurements by default; separate pair diagnostics enable it. Older experiment scripts keep their prior oracle behavior. A missing oracle result is not zero conflicts: check `symb_oracle_measured`, and blank `mean_oracle_edges`/`oracle_ms` in timing CSVs. `symb_feedback_observations` counts observations actually sent (before Rust attribution), whereas `symb_feedback_pairs` counts eligible profile pairs.

For differential verification (not performance measurement):

```bash
cargo test --manifest-path runtime/Cargo.toml -p acg-wasmd-scheduler-ffi middleware_feedback
cargo build --manifest-path runtime/Cargo.toml -p acg-wasmd-scheduler-ffi --release
(cd benchmarks/cosmos-wasmd-blockstm-s3 && CGO_ENABLED=1 go test -tags acg_rust -run 'TestMiddleware|TestRustIndexedValidation' -count=1 -v ./...)
BEACON_VERIFY_SPARSE_FEEDBACK=1 PAPER_EVAL_PROFILE=smoke TX_OVERRIDE=384 BLOCKS_OVERRIDE=3 SAMPLES_OVERRIDE=1 WORKERS_OVERRIDE=8 RUN_PAIR_DIAGNOSTICS=0 MODES='contract-reuse symbolic no-feedback' OUT="$PWD/benchmark-results/mw-sparse-verify" bash evaluation/middleware/run_native_specpool.sh
```

The verification flag compares both observation paths on the same concrete traces before learning and fails on a missing candidate mask for supported block sizes. Leave it off for timing. `BEACON_LEGACY_PROFILE_FEEDBACK=1` restores the old observation builder for troubleshooting; `BEACON_HINDSIGHT_ORACLE=1` restores the oracle for matched diagnostic comparisons. Do not mix timed results with different settings or binary revisions. Use `python3 evaluation/middleware/collect_compact.py benchmark-results/mw-sparse-verify` for a small archive of scalar block records, summaries, and provenance files. Keep the unabridged results locally.
