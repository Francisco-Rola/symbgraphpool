#!/usr/bin/env bash
# Initial or repeated Middleware evaluation campaign. No historical Ethereum traces.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
SELF="$ROOT/evaluation/middleware/run_remaining.sh"
SAMPLES="${SAMPLES_OVERRIDE:-1}"
WORKERS="${MW_FEATURE_WORKERS:-4}"
TAG="${MW_RUN_TAG:-initial}"
SCOPE="${MW_GRID_SCOPE:-initial}"
BASE="$ROOT/benchmark-results"
PREP="${PREPARE_ONLY:-0}"
[[ "$SAMPLES" =~ ^[1-5]$ && "$WORKERS" =~ ^[1-9][0-9]*$ && "$TAG" =~ ^[A-Za-z0-9_-]+$ ]] || { echo 'Invalid samples/workers/tag' >&2; exit 2; }
[[ "$SCOPE" == initial || "$SCOPE" == full ]] || { echo 'MW_GRID_SCOPE must be initial or full' >&2; exit 2; }
if [[ "$PREP" == 1 ]]; then TAG="${TAG}-prepare"; fi
mkdir -p "$BASE"
usage() { echo 'Usage: bash evaluation/middleware/run_remaining.sh [all|verify|controls|scalability|granularity|recovery|adaptation|divergence|semantics|compaction|block-size|primary|complexity|nft|mix]'; }
stage="${1:-all}"
[[ $# -le 1 ]] || { usage; exit 2; }
if [[ "$stage" == --help || "$stage" == -h ]]; then usage; exit 0; fi
if [[ "$stage" == all ]]; then
  # Separate shells preserve fail-fast semantics inside each stage. Verification
  # failures stop the campaign; later failed stages retain logs and do not hide
  # other successful datasets. Re-run a failed stage with a fresh MW_RUN_TAG.
  for item in verify controls scalability granularity recovery adaptation divergence semantics compaction; do
    if bash "$SELF" "$item"; then printf '%s\tOK\n' "$item"; else
      printf '%s\tFAILED\n' "$item" >&2
      if [[ "$item" == verify ]]; then exit 1; fi
      failed=1
    fi
  done
  exit "${failed:-0}"
fi
case "$stage" in verify|controls|scalability|granularity|recovery|adaptation|divergence|semantics|compaction|block-size|primary|complexity|nft|mix) ;; *) usage; exit 2;; esac
OUT="$BASE/mw-remaining-$TAG-$stage"
[[ ! -e "$OUT" ]] || { echo "Already exists: $OUT. Use a fresh MW_RUN_TAG." >&2; exit 2; }
if [[ "$PREP" != 1 && -n "$(git status --porcelain)" ]]; then
  echo 'Commit the evaluation patch and ignore generated mw-*-compact.tar.gz archives first.' >&2; exit 2
fi
# Reset every experimental knob inherited from earlier debug commands.
export BEACON_VERIFY_INDEXED_PREDICATES=0 BEACON_DISABLE_INDEXED_PREDICATES=0
export BEACON_VERIFY_SPARSE_FEEDBACK=0 BEACON_LEGACY_PROFILE_FEEDBACK=0
export BEACON_HINDSIGHT_ORACLE=0 BEACON_REPLAY_DIAGNOSTICS=0 BEACON_HISTORY_DIAGNOSTICS=0
export BEACON_SCHEDULE_PAIR_DIAGNOSTICS=0 VEGETA_S3_RUST_ACG_DEPENDENCY_DIAGNOSTICS=0
export MW_NATIVE_MIX_ONLY=0 MW_NATIVE_MIX_GRID=0 MW_CONFLICTLAB_ONLY=0 MW_NATIVE_MIX_PROFILE_VARIANT=original
export MW_CL_LANES='1 6 24 96 384' MW_CL_WORK_ITERATIONS=131072 MW_CL_STORAGE_ROUNDS=3
export EVAL_WASMD_IAVL_CACHE_SIZE=0 EVAL_WASMD_IAVL_SYNC_PRUNING=1
export MW_HISTORY_DIAGNOSTICS=0 MW_PAIR_MODES='contract-reuse symbolic'
export PAPER_EVAL_PROFILE=paper TX_OVERRIDE=384 BLOCKS_OVERRIDE=20 SAMPLES_OVERRIDE="$SAMPLES" WORKERS_OVERRIDE="$WORKERS"
export DIAG_WORKERS="$WORKERS" RUN_PAIR_DIAGNOSTICS=0
export MODES='contract-reuse symbolic no-feedback'
# Do not inherit a previously pinned calibration, artificial compute scale, or
# planning-policy override. Each native campaign calibrates once.
unset ITER_PER_NS
for variable in $(compgen -v | grep '^VEGETA_S3_RUST_ACG_' || true); do
  case "$variable" in VEGETA_S3_RUST_ACG_DEPENDENCY_DIAGNOSTICS) ;; *) unset "$variable";; esac
done
native() {
  local dest="$1"
  OUT="$dest" bash evaluation/middleware/run_native_specpool.sh 2>&1 | tee "$dest.log"
  if [[ "$PREP" != 1 ]]; then python3 evaluation/middleware/collect_compact.py "$dest"; fi
}
provenance() {
  local dest="$1"
  { git rev-parse HEAD; git status --porcelain; uname -a; lscpu || true; rustc --version || true; cargo --version || true; } > "$dest/environment.txt" 2>&1
}
pack_grid() {
  local dest="$1"
  # These nested Rust records contain the timing, consensus and correctness
  # fields needed by the original postprocessor. Preserve them in full.
  local files=() f
  for f in design.json grid.json manifest.json records.jsonl acceptance.json aggregate environment.txt binary.sha256 run.log exit-code.txt; do
    [[ ! -e "$dest/$f" ]] || files+=("$f")
  done
  tar -czf "$ROOT/$(basename "$dest")-compact.tar.gz" -C "$dest" "${files[@]}"
}
case "$stage" in
  verify)
    if [[ "$PREP" == 1 ]]; then echo 'Verification requires local Go/Rust builds; skipped in preparation mode.'; exit 0; fi
    mkdir -p "$OUT"
    (
      cargo test -p acg-predicate -p acg-candidate-graph
      cargo test --manifest-path runtime/Cargo.toml -p acg-wasmd-scheduler-ffi middleware_feedback
      cargo build --manifest-path runtime/Cargo.toml -p acg-wasmd-scheduler-ffi --release
      cargo test --manifest-path runtime/Cargo.toml -p acg-cosmwasm-engine --test parallel_execution middleware_reader_replays_when_visible_writer_is_omitted_or_moved_later
      (cd benchmarks/cosmos-wasmd-blockstm-s3 && CGO_ENABLED=1 go test -tags acg_rust -run 'TestMiddleware|TestRustIndexedValidation|TestRustCGOBridge' -count=1 -v ./...)
      python3 -m unittest discover -s evaluation/middleware -p 'test_*.py'
    ) 2>&1 | tee "$OUT/tests.log"
    # Same-trace verification, not publication timings.
    export PAPER_EVAL_PROFILE=debug BEACON_VERIFY_INDEXED_PREDICATES=1 BEACON_VERIFY_SPARSE_FEEDBACK=1
    export BLOCKS_OVERRIDE=3 SAMPLES_OVERRIDE=1
    OUT="$OUT/differential" bash evaluation/middleware/run_native_specpool.sh 2>&1 | tee "$OUT/differential.log"
    (cd "$OUT" && python3 "$ROOT/evaluation/middleware/collect_compact.py" "$OUT/differential")
    provenance "$OUT"
    tar -czf "$ROOT/$(basename "$OUT")-compact.tar.gz" -C "$OUT" tests.log environment.txt differential.log differential/design.txt differential/timing-summary.csv differential/records-compact.jsonl differential/inputs.sha256 differential/binary.sha256 differential/profiles.sha256
    ;;
  controls)
    # Compare acquisition, caching, blind speculation and feedback in one matched campaign.
    export MODES='contract-reuse symbolic no-feedback no-prediction serial-reuse concrete-discovery'
    export RUN_PAIR_DIAGNOSTICS=1 MW_HISTORY_DIAGNOSTICS=1 MW_PAIR_MODES='contract-reuse symbolic no-feedback'
    native "$OUT"
    ;;
  primary)
    export MODES='contract-reuse symbolic no-feedback adaptive-reuse' WORKERS_OVERRIDE=1,2,4,8
    export RUN_PAIR_DIAGNOSTICS=1 DIAG_WORKERS=8
    native "$OUT"
    ;;
  complexity)
    export MW_CONFLICTLAB_ONLY=1 MW_CL_LANES='1 24 384' MW_CL_WORK_ITERATIONS='1 32768 131072 524288 786432'
    native "$OUT"
    ;;
  mix)
    # Prespecified independent composition sensitivity; not included in all.
    export MW_NATIVE_MIX_ONLY=1 MW_NATIVE_MIX_GRID=1 WORKERS_OVERRIDE=4,8
    export MODES='contract-reuse symbolic no-feedback adaptive-reuse'
    export RUN_PAIR_DIAGNOSTICS=1 DIAG_WORKERS=8 MW_PAIR_MODES='contract-reuse symbolic no-feedback'
    native "$OUT"
    ;;
  nft)
    export MW_NATIVE_MIX_ONLY=1 PAPER_EVAL_PROFILE=debug BLOCKS_OVERRIDE=12 WORKERS_OVERRIDE=8
    export BEACON_REPLAY_DIAGNOSTICS=1 VEGETA_S3_RUST_ACG_DEPENDENCY_DIAGNOSTICS=1
    mkdir -p "$OUT"
    for variant in original audited; do
      export MW_NATIVE_MIX_PROFILE_VARIANT="$variant"
      native "$OUT/mw-$TAG-nft-$variant"
    done
    ;;
  block-size)
    export MW_CONFLICTLAB_ONLY=1 BLOCKS_OVERRIDE=10 MW_CL_STORAGE_ROUNDS=0
    mkdir -p "$OUT"
    for n in 8 16 32 64 128 256 384 512 1024; do
      export TX_OVERRIDE="$n" MW_CL_LANES="$n"
      native "$OUT/mw-$TAG-block-size-$n"
    done
    ;;
  scalability)
    if [[ "$PREP" == 1 ]]; then python3 evaluation/middleware/run_planning_scalability.py --out "$OUT" --samples "$SAMPLES" --prepare-only; exit 0; fi
    BUILD="$BASE/.mw-remaining-$TAG-build"; mkdir -p "$BUILD"
    cargo build --manifest-path runtime/Cargo.toml -p acg-wasmd-scheduler-ffi --release
    BIN="$BUILD/wasmd-scheduler-eval"
    (cd benchmarks/cosmos-wasmd-blockstm-s3 && CGO_ENABLED=1 GOTOOLCHAIN="${PAPER_EVAL_GO_TOOLCHAIN:-auto}" GOFLAGS=-mod=mod go build -tags acg_rust -o "$BIN" .)
    python3 evaluation/middleware/run_planning_scalability.py --out "$OUT" --binary "$BIN" --samples "$SAMPLES" --full-max "${MW_SCALE_FULL_MAX:-1024}" --timeout "${MW_PROBE_TIMEOUT:-180}"
    ;;
  granularity|recovery|adaptation|divergence|semantics|compaction)
    case "$stage" in granularity) grid=prediction-granularity;; recovery) grid=prediction-recovery;; divergence) grid=consensus-divergence;; *) grid="$stage";; esac
    python3 evaluation/middleware/prepare_remaining_grid.py "$grid" "$OUT" --samples "$SAMPLES" --workers "$WORKERS" --scope "$SCOPE"
    if [[ "$PREP" == 1 ]]; then exit 0; fi
    provenance "$OUT"
    export ACG_BUILD_PROFILE=release
    export ACG_CONFLICTLAB_WASM="$ROOT/benchmarks/target/wasm32-unknown-unknown/release/acg_benchmark_conflictlab.wasm"
    cargo build --manifest-path benchmarks/Cargo.toml -p acg-benchmark-conflictlab --release --target wasm32-unknown-unknown
    cargo build --release --manifest-path runtime/Cargo.toml -p acg-benchmark-harness --bin acg-benchmark
    BIN="$ROOT/runtime/target/release/acg-benchmark"
    # Cargo's target directory can be overridden by the user; resolve it if needed.
    if [[ ! -x "$BIN" ]]; then BIN="$(cargo metadata --manifest-path runtime/Cargo.toml --no-deps --format-version 1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["target_directory"])')/release/acg-benchmark"; fi
    sha256sum "$BIN" "$ACG_CONFLICTLAB_WASM" > "$OUT/binary.sha256"
    rc=0
    "$BIN" "$OUT/manifest.json" "$OUT/records.jsonl" "$OUT/acceptance.json" "$ROOT" > "$OUT/run.log" 2>&1 || rc=$?
    printf '%s\n' "$rc" > "$OUT/exit-code.txt"
    if [[ -s "$OUT/records.jsonl" ]]; then
      python3 tools/internal/aggregate-experiment.py "$OUT/records.jsonl" --out-dir "$OUT/aggregate" || { pack_grid "$OUT"; exit 1; }
    fi
    pack_grid "$OUT"
    if [[ "$rc" != 0 ]]; then echo "Grid not accepted (exit $rc); inspect $OUT/acceptance.json and run.log. Archive preserved." >&2; exit "$rc"; fi
    ;;
esac
