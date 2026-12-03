#!/usr/bin/env bash
# Matched reconstruction of SpecPool Algorithm 1; no Ethereum RPC or trace inputs.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
export PAPER_EVAL_PROFILE="${PAPER_EVAL_PROFILE:-paper}"
case "$PAPER_EVAL_PROFILE" in
 smoke) DEF_BLOCKS=2; DEF_TX=24; DEF_SAMPLES=1; DEF_WORKERS=1,2;;
 debug) DEF_BLOCKS=5; DEF_TX=96; DEF_SAMPLES=2; DEF_WORKERS=1,2,4;;
 paper) DEF_BLOCKS=20; DEF_TX=384; DEF_SAMPLES=5; DEF_WORKERS=1,2,4,8;;
 *) echo 'Use smoke, debug or paper' >&2; exit 2;;
esac
BLOCKS="${BLOCKS_OVERRIDE:-$DEF_BLOCKS}"; TX="${TX_OVERRIDE:-$DEF_TX}"; SAMPLES="${SAMPLES_OVERRIDE:-$DEF_SAMPLES}"; WORKERS="${WORKERS_OVERRIDE:-$DEF_WORKERS}"
PAIR_SAMPLES="${MW_PAIR_SAMPLES:-1}"
[[ "$PAIR_SAMPLES" =~ ^[1-5]$ ]] || { echo "Invalid MW_PAIR_SAMPLES (expected 1-5)" >&2; exit 2; }
OUT="${OUT:-$ROOT/benchmark-results/middleware-native-$(date -u +%Y%m%dT%H%M%SZ)}"
OUT="$(realpath -m "$OUT")"; [[ ! -e "$OUT" ]] || { echo "Choose a fresh OUT: $OUT" >&2; exit 2; }
mkdir -p "$OUT/inputs"
# Record provenance even for preparation-only runs. Resource logs stay outside timings.
{
 git rev-parse HEAD
 git status --porcelain
 uname -a
 command -v lscpu >/dev/null && lscpu || true
} > "$OUT/environment.txt"

MODES="${MODES:-contract-reuse symbolic no-feedback no-prediction serial-reuse concrete-discovery}"
for m in $MODES; do case "$m" in contract-reuse|symbolic|no-feedback|no-prediction|serial-reuse|concrete-discovery|adaptive-reuse) ;; *) echo "Unknown mode $m" >&2; exit 2;; esac; done
[[ " $MODES " == *" contract-reuse "* && " $MODES " == *" symbolic "* ]] || { echo 'Both primary variants required' >&2; exit 2; }
export PAPER_EVAL_OVERWRITE=0 EVAL_WASMD_REUSE_ISOLATED_PARTS=0 PAPER_EVAL_RESOURCE_ACCOUNTING=1
export BEACON_SCHEDULE_PAIR_DIAGNOSTICS=0 BEACON_HISTORY_DIAGNOSTICS=0
export BEACON_HINDSIGHT_ORACLE="${BEACON_HINDSIGHT_ORACLE:-0}"
unset EVAL_WASMD_SOURCE_CORPUS EVAL_WASMD_VEGETA_DATASET_TAG
# Generate each input once, shared byte-for-byte by all variants.
DATASETS=()
NATIVE_MIX_ONLY="${MW_NATIVE_MIX_ONLY:-0}"
MIX_GRID="${MW_NATIVE_MIX_GRID:-0}"
[[ "$MIX_GRID" =~ ^[01]$ ]] || { echo "Invalid MW_NATIVE_MIX_GRID" >&2; exit 2; }
[[ "$MIX_GRID" != 1 || "$NATIVE_MIX_ONLY" == 1 ]] || { echo "Mix grid requires NativeMix-only mode" >&2; exit 2; }
PROFILE_VARIANT="${MW_NATIVE_MIX_PROFILE_VARIANT:-original}"
case "$PROFILE_VARIANT" in original|audited) ;; *) echo 'Unknown NativeMix profile variant' >&2; exit 2;; esac
[[ "$MIX_GRID" != 1 || "$PROFILE_VARIANT" == original ]] || { echo "Mix grid requires original profiles" >&2; exit 2; }
# Explicit study settings; defaults preserve the earlier pilot configurations.
CONFLICTLAB_ONLY="${MW_CONFLICTLAB_ONLY:-0}"
SKIP_MIX="${MW_SKIP_NATIVE_MIX:-0}"
HOT_GRID="${MW_HOT_GRID:-0 9000}"
FULL_BASELINES="${MW_FULL_BASELINES:-0}"
GRANULARITY="${MW_NATIVE_GRANULARITY:-fine}"
DIAG_ONLY="${MW_DIAGNOSTICS_ONLY:-0}"
for flag in "$SKIP_MIX" "$FULL_BASELINES" "$DIAG_ONLY"; do [[ "$flag" =~ ^[01]$ ]] || exit 2; done
case "$GRANULARITY" in fine|resource|profile) ;; *) exit 2;; esac
for hot in $HOT_GRID; do [[ "$hot" =~ ^[0-9]+$ && "$hot" -le 10000 ]] || exit 2; done
CL_LANES="${MW_CL_LANES:-1 4 16 64 $TX}"
CL_WORK="${MW_CL_WORK_ITERATIONS:-786432}"
MW_ORDER_LINES="${MW_ORDER_LINES:-15}"
MULTI_RESOURCE="${MW_CL_MULTI_RESOURCE:-0}"
NATIVE_DIVERGENCE="${MW_NATIVE_DIVERGENCE:-0}"
if [[ "$MULTI_RESOURCE" == 1 && "$DIAG_ONLY" != 1 ]]; then echo "Multi-resource is accuracy-only" >&2; exit 2; fi
if [[ "$NATIVE_DIVERGENCE" == 1 && ( "$MULTI_RESOURCE" != 0 || "$DIAG_ONLY" != 0 ) ]]; then echo "Invalid divergence configuration" >&2; exit 2; fi
CL_SHUFFLE_SEED="${MW_CL_SHUFFLE_SEED:-}"
if [[ -n "$CL_SHUFFLE_SEED" && ( ! "$CL_SHUFFLE_SEED" =~ ^[0-9]+$ || "$MULTI_RESOURCE" != 0 || "$NATIVE_DIVERGENCE" != 0 ) ]]; then echo "Invalid shuffled ConflictLab configuration" >&2; exit 2; fi
CL_STORAGE_ROUNDS="${MW_CL_STORAGE_ROUNDS:-3}"
[[ "$CL_STORAGE_ROUNDS" =~ ^[0-9]+$ ]] || { echo "Invalid storage rounds" >&2; exit 2; }
[[ "$CONFLICTLAB_ONLY" =~ ^[01]$ && "$NATIVE_MIX_ONLY" =~ ^[01]$ ]] || { echo 'Workload selectors must be 0 or 1' >&2; exit 2; }
[[ "$CONFLICTLAB_ONLY" != 1 || "$NATIVE_MIX_ONLY" != 1 ]] || { echo 'Conflicting workload selectors' >&2; exit 2; }
read -r -a cl_lanes <<< "$CL_LANES"
read -r -a cl_work <<< "$CL_WORK"
[[ ${#cl_lanes[@]} -gt 0 && ${#cl_work[@]} -gt 0 ]] || { echo 'Empty ConflictLab grid' >&2; exit 2; }
for lanes in "${cl_lanes[@]}"; do
 [[ "$lanes" =~ ^[1-9][0-9]*$ ]] || { echo "Invalid lane count: $lanes" >&2; exit 2; }
done
for work in "${cl_work[@]}"; do
 [[ "$work" =~ ^[1-9][0-9]*$ ]] || { echo "Invalid work iterations: $work" >&2; exit 2; }
done
if [[ "$NATIVE_MIX_ONLY" != 1 ]]; then
for lanes in $(printf '%s\n' "${cl_lanes[@]}" | awk -v n="$TX" '$1<=n&&!seen[$1]++'); do
 for work in $(printf '%s\n' "${cl_work[@]}" | awk '!seen[$1]++'); do
  tag="conflictlab-lanes-$lanes"
  shuffle_args=()
  if [[ -n "$CL_SHUFFLE_SEED" && "$lanes" -gt 1 && "$lanes" -lt "$TX" ]]; then
   shuffle_args=(--shuffle-seed "$CL_SHUFFLE_SEED")
  fi
  name="$tag"
  if [[ ${#shuffle_args[@]} -gt 0 ]]; then name="$name-shuffled"; fi
  if [[ ${#cl_work[@]} -gt 1 || ( "$work" != 131072 && "${MW_CL_CANONICAL_NAME:-1}" != 1 ) ]]; then name="$name-work-$work"; fi
  DATASETS+=("$name")
  # Keep the generator tag constant across compute intensities so tx hashes,
  # accounts, senders, storage operations and profiles do not change.
  python3 evaluation/workloads/generate_conflictlab.py --output-dir "$OUT/inputs/$name" --blocks "$BLOCKS" --transactions "$TX" --lanes "$lanes" --work-iterations "$work" --storage-rounds "$CL_STORAGE_ROUNDS" --tag "$tag" "${shuffle_args[@]}"
 done
done
if [[ "$MULTI_RESOURCE" == 1 ]]; then
 name=conflictlab-multi-resource; DATASETS+=("$name")
 python3 evaluation/workloads/generate_conflictlab.py --output-dir "$OUT/inputs/$name" --blocks "$BLOCKS" --transactions "$TX" --lanes 24 --work-iterations 786432 --storage-rounds 3 --tag "$name" --multi-resource
fi
if [[ "$CONFLICTLAB_ONLY" != 1 ]]; then
for hot in $HOT_GRID; do
 name="miniwarehouse-hot-$hot"; DATASETS+=("$name")
 python3 evaluation/workloads/generate_native_apps.py miniwarehouse --output-dir "$OUT/inputs/$name" --blocks "$BLOCKS" --transactions "$TX" --hot-warehouse-bps "$hot" --order-lines "$MW_ORDER_LINES"
done
fi
fi
if [[ "$CONFLICTLAB_ONLY" != 1 && "$SKIP_MIX" != 1 ]]; then
 DATASETS+=(native-mix)
 python3 evaluation/workloads/generate_native_apps.py native-mix --output-dir "$OUT/inputs/native-mix" --blocks "$BLOCKS" --transactions "$TX"
 if [[ "$MIX_GRID" == 1 ]]; then
  for mix in token-heavy defi-heavy low-nft nft-heavy; do
   name="native-mix-$mix"; DATASETS+=("$name")
   python3 evaluation/workloads/generate_native_apps.py native-mix --output-dir "$OUT/inputs/$name" --blocks "$BLOCKS" --transactions "$TX" --mix-variant "$mix"
  done
  python3 evaluation/middleware/audit_native_mix.py "$OUT"
 fi
fi
[[ ${#DATASETS[@]} -gt 0 ]] || { echo 'No selected workloads' >&2; exit 2; }
# Snapshot the complete profile set used for NativeMix, never edit the originals.
NATIVE_PROFILES="$OUT/native-profiles"
python3 evaluation/middleware/stage_nft_profile_audit.py "$ROOT/benchmarks/symbolic/native-s3" "$NATIVE_PROFILES" "$PROFILE_VARIANT"
(cd "$NATIVE_PROFILES" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$OUT/profiles.sha256"
if [[ "$NATIVE_DIVERGENCE" == 1 ]]; then
 python3 evaluation/middleware/prepare_native_divergence.py "$OUT/inputs"
fi
python3 evaluation/middleware/check_native_inputs.py "$OUT/inputs"
if [[ "$GRANULARITY" != fine ]]; then
 [[ "$SKIP_MIX" == 1 && "$DIAG_ONLY" == 1 ]] || { echo 'Coarsening requires native diagnostic-only campaign without NativeMix'; exit 2; }
 python3 evaluation/middleware/coarsen_native_profiles.py "$OUT/inputs" "$GRANULARITY"
fi
find "$OUT/inputs" -type f -print0 | sort -z | xargs -0 sha256sum > "$OUT/inputs.sha256"
printf '%s\n' "${DATASETS[@]}" > "$OUT/datasets.txt"
printf 'blocks=%s\ntransactions=%s\nsamples=%s\nworkers=%s\nmodes=%s\ntiming_oracle=%s\nlegacy_feedback=%s\nverify_sparse_feedback=%s\n' "$BLOCKS" "$TX" "$SAMPLES" "$WORKERS" "$MODES" "$BEACON_HINDSIGHT_ORACLE" "${BEACON_LEGACY_PROFILE_FEEDBACK:-0}" "${BEACON_VERIFY_SPARSE_FEEDBACK:-0}" > "$OUT/design.txt"
printf 'disable_indexed_predicates=%s\nverify_indexed_predicates=%s\n' "${BEACON_DISABLE_INDEXED_PREDICATES:-0}" "${BEACON_VERIFY_INDEXED_PREDICATES:-0}" >> "$OUT/design.txt"
printf 'native_mix_only=%s\nnative_mix_profile_variant=%s\nnative_mix_grid=%s\n' "$NATIVE_MIX_ONLY" "$PROFILE_VARIANT" "$MIX_GRID" >> "$OUT/design.txt"
printf 'conflictlab_only=%s\nconflictlab_lanes=%s\nconflictlab_work_iterations=%s\nconflictlab_storage_rounds=%s\n' "$CONFLICTLAB_ONLY" "$CL_LANES" "$CL_WORK" "$CL_STORAGE_ROUNDS" >> "$OUT/design.txt"
if [[ -n "$CL_SHUFFLE_SEED" ]]; then printf 'conflictlab_shuffle_seed=%s\n' "$CL_SHUFFLE_SEED" >> "$OUT/design.txt"; fi
printf 'replay_diagnostics=%s\nhistory_diagnostics=%s\npair_modes=%s\npair_samples=%s\n' "${BEACON_REPLAY_DIAGNOSTICS:-0}" "${MW_HISTORY_DIAGNOSTICS:-0}" "${MW_PAIR_MODES:-contract-reuse symbolic}" "$PAIR_SAMPLES" >> "$OUT/design.txt"
if [[ "$PAPER_EVAL_PROFILE" == paper && "${BEACON_REPLAY_DIAGNOSTICS:-0}" == 1 ]]; then echo 'Disable replay diagnostics for publication timing.' >&2; exit 2; fi
if [[ "$PAPER_EVAL_PROFILE" == paper && "${BEACON_VERIFY_INDEXED_PREDICATES:-0}" == 1 ]]; then echo 'Disable indexed differential checks for paper timing.' >&2; exit 2; fi
printf 'order_lines=%s\nmulti_resource=%s\nnative_divergence=%s\n' "$MW_ORDER_LINES" "$MULTI_RESOURCE" "$NATIVE_DIVERGENCE" >> "$OUT/design.txt"
printf 'feedback_after_commit=%s\n' "${BEACON_FEEDBACK_AFTER_COMMIT:-0}" >> "$OUT/design.txt"
printf 'full_baselines=%s\nwarehouse_hotness=%s\nskip_native_mix=%s\ngranularity=%s\ndiagnostics_only=%s\n' "$FULL_BASELINES" "$HOT_GRID" "$SKIP_MIX" "$GRANULARITY" "$DIAG_ONLY" >> "$OUT/design.txt"
if [[ "${PREPARE_ONLY:-0}" == 1 ]]; then echo "Prepared inputs: $OUT"; exit 0; fi
# Use one binary and one calibration, not separate builds per mode.
if [[ "$PAPER_EVAL_PROFILE" == paper && "${BEACON_VERIFY_SPARSE_FEEDBACK:-0}" == 1 ]]; then echo "Disable differential instrumentation for publication timing." >&2; exit 2; fi
if [[ "$PAPER_EVAL_PROFILE" == paper && -n "$(git status --porcelain)" ]]; then echo 'Commit the patch before publication runs.' >&2; exit 2; fi
cargo build --manifest-path benchmarks/Cargo.toml --workspace --release --target wasm32-unknown-unknown
cargo build --manifest-path runtime/Cargo.toml -p acg-wasmd-scheduler-ffi --release
BIN="$OUT/wasmd-scheduler-eval"
(cd benchmarks/cosmos-wasmd-blockstm-s3 && CGO_ENABLED=1 GOTOOLCHAIN="${PAPER_EVAL_GO_TOOLCHAIN:-auto}" GOFLAGS=-mod=mod go build -tags acg_rust -o "$BIN" .)
ITER_PER_NS="${ITER_PER_NS:-$($BIN --calibrate-only | tail -1)}"
export EVAL_WASMD_BUILD=0
sha256sum "$BIN" > "$OUT/binary.sha256"
{ rustc --version; (cd benchmarks/cosmos-wasmd-blockstm-s3 && GOTOOLCHAIN="${PAPER_EVAL_GO_TOOLCHAIN:-auto}" go version); } >> "$OUT/environment.txt"
run() {
 local name="$1" mode="$2" target="$3" workers="$4" samples="$5" input="$OUT/inputs/$1" sym
 sym="$input/symbolic"; [[ "$name" != native-mix && "$name" != native-mix-* ]] || sym="$NATIVE_PROFILES"
 mkdir -p "$target/bin"; cp "$BIN" "$target/bin/wasmd-scheduler-eval"
 bash evaluation/lib/run_wasmd_dataset.sh --name "$name" --execution-dir "$input" --symbolic-dir "$sym" --output "$target" --workers "$workers" --samples "$samples" --blocks "$BLOCKS" --compute-scale 0 --iter-per-ns "$ITER_PER_NS" --exact-oracle 0 --allowed-missing-source 0 --stream-plan 0
}
run_set() {
 local name="$1" base="$2" workers="$3" samples="$4" modes="$5" mode w
 export EVAL_WASMD_ONLY_STRATEGY=serial VEGETA_S3_RUST_ACG_PLANNER=symbolic
 run "$name" serial "$base/serial-reference" "$workers" "$samples"
 export EVAL_WASMD_ONLY_STRATEGY=symbgraph-rust
 IFS=, read -ra wa <<< "$workers"
 # Alternate the relative order of primary modes between datasets (reduce drift bias).
 for mode in $modes; do
  case "$mode" in
   blockstm|ariafb|vegeta) export EVAL_WASMD_ONLY_STRATEGY="$mode" VEGETA_S3_RUST_ACG_PLANNER=symbolic;;
   *) export EVAL_WASMD_ONLY_STRATEGY=symbgraph-rust VEGETA_S3_RUST_ACG_PLANNER="$mode";;
  esac
  mkdir -p "$base/$mode/raw"
  for w in "${wa[@]}"; do cp "$base/serial-reference/raw/records-w${w}-serial.jsonl" "$base/$mode/raw/"; done
  run "$name" "$mode" "$base/$mode" "$workers" "$samples"
 done
 local args=(); for mode in $modes; do args+=("$mode=$base/$mode/records.jsonl"); done
 if [[ "$FULL_BASELINES" == 1 && "$base" == "$OUT/timing/"* ]]; then
  for mode in serial-reference; do args+=("$mode=$base/$mode/records.jsonl"); done
 fi
 python3 evaluation/middleware/summarize_native_specpool.py --expected-blocks "$BLOCKS" --expected-tx "$TX" --expected-samples "$samples" --workers "$workers" --serial "$base/serial-reference/records.jsonl" --output "$base/summary.csv" "${args[@]}"
}
idx=0
if [[ "$DIAG_ONLY" != 1 ]]; then
for name in "${DATASETS[@]}"; do
 modes="$MODES"; if [[ "$FULL_BASELINES" == 1 ]]; then modes="$modes blockstm ariafb vegeta"; fi
 if (( idx % 2 )); then modes="$(echo "$modes" | awk '{for(i=NF;i>=1;i--)printf "%s%s",$i,(i==1?"\n":" ")}')"; fi
 run_set "$name" "$OUT/timing/$name" "$WORKERS" "$SAMPLES" "$modes"
 idx=$((idx+1))
done
fi
# Pairwise closure diagnostics are separate so they do not contaminate timing.
if [[ "${RUN_PAIR_DIAGNOSTICS:-1}" == 1 ]]; then
 export BEACON_SCHEDULE_PAIR_DIAGNOSTICS=1 BEACON_HINDSIGHT_ORACLE=1
 export BEACON_HISTORY_DIAGNOSTICS="${MW_HISTORY_DIAGNOSTICS:-0}"
 pair_modes="${MW_PAIR_MODES:-contract-reuse symbolic}"
 for mode in $pair_modes; do case "$mode" in contract-reuse|symbolic|no-feedback) ;; *) echo "Unsupported pair mode: $mode" >&2; exit 2;; esac; done
 if [[ "$BEACON_HISTORY_DIAGNOSTICS" == 1 && " $pair_modes " != *" no-feedback "* ]]; then echo 'History diagnostics require no-feedback in MW_PAIR_MODES' >&2; exit 2; fi
 for name in "${DATASETS[@]}"; do run_set "$name" "$OUT/pairs/$name" "${DIAG_WORKERS:-${WORKERS##*,}}" "$PAIR_SAMPLES" "$pair_modes"; done
fi
sha256sum -c "$OUT/inputs.sha256" >/dev/null
(cd "$NATIVE_PROFILES" && sha256sum -c "$OUT/profiles.sha256" >/dev/null)
python3 evaluation/middleware/merge_native_summaries.py "$OUT"
echo "Finished: $OUT (retain raw records and resource logs)"
