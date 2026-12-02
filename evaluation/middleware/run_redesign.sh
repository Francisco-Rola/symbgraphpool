#!/usr/bin/env bash
# Review-driven matched campaign. Existing archives and trace data are never overwritten.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
export SAMPLES_OVERRIDE="${SAMPLES_OVERRIDE:-3}" MW_RUN_TAG="${MW_RUN_TAG:-redesign1}"
export MW_PAIR_SAMPLES="$SAMPLES_OVERRIDE" MW_GRID_SCOPE=initial MW_FEATURE_WORKERS=4
export MW_SCALE_FULL_MAX="${MW_SCALE_FULL_MAX:-1024}" MW_PROBE_TIMEOUT="${MW_PROBE_TIMEOUT:-300}" MW_SCALE_HOT_MAX="${MW_SCALE_HOT_MAX:-6144}"
export MW_SKIP_NATIVE_MIX=1 MW_NATIVE_MIX_ONLY=0 MW_NATIVE_MIX_GRID=0 MW_NATIVE_MIX_PROFILE_VARIANT=original
export MW_NATIVE_GRANULARITY=fine MW_DIAGNOSTICS_ONLY=0 MW_FULL_BASELINES=0
export MW_HOT_GRID='0 9000' MW_CL_LANES='1 6 24 96 384' MW_CL_WORK_ITERATIONS=786432 MW_CL_STORAGE_ROUNDS=3
export MW_ORDER_LINES=15 MW_CL_CANONICAL_NAME=1 MW_CL_MULTI_RESOURCE=0 MW_NATIVE_DIVERGENCE=0
export BEACON_CANDIDATE_PAIR_DIAGNOSTICS=0 BEACON_VERIFY_INDEXED_PREDICATES=0 BEACON_DISABLE_INDEXED_PREDICATES=0
export BEACON_VERIFY_SPARSE_FEEDBACK=0 BEACON_LEGACY_PROFILE_FEEDBACK=0 BEACON_HINDSIGHT_ORACLE=0
export BEACON_REPLAY_DIAGNOSTICS=0 BEACON_HISTORY_DIAGNOSTICS=0 BEACON_SCHEDULE_PAIR_DIAGNOSTICS=0
export VEGETA_S3_RUST_ACG_DEPENDENCY_DIAGNOSTICS=0
export BEACON_FEEDBACK_AFTER_COMMIT="${BEACON_FEEDBACK_AFTER_COMMIT:-1}"
export MW_PAIRED_DIVERGENCE=1 MW_PERSISTENT_FAULT=1
export PAPER_EVAL_PROFILE=paper TX_OVERRIDE=384 BLOCKS_OVERRIDE=20 WORKERS_OVERRIDE=4
export RUN_PAIR_DIAGNOSTICS=0 DIAG_WORKERS=4 MODES='contract-reuse symbolic' MW_PAIR_MODES='contract-reuse symbolic'
export PAPER_EVAL_CONSENSUS_WINDOW_MS=300 PAPER_EVAL_CONSENSUS_WINDOWS_MS='0,25,50,75,100,125,150,175,200,225,250,275,300,500,750,1000'
export EVAL_WASMD_IAVL_CACHE_SIZE=0 EVAL_WASMD_IAVL_SYNC_PRUNING=1
unset ITER_PER_NS EVAL_WASMD_ONLY_STRATEGY
# Do not inherit tuning from a debug session.
for variable in $(compgen -v | grep '^VEGETA_S3_RUST_ACG_' || true); do
 case "$variable" in VEGETA_S3_RUST_ACG_DEPENDENCY_DIAGNOSTICS) ;; *) unset "$variable";; esac
done
[[ "$SAMPLES_OVERRIDE" =~ ^[1-5]$ && "$MW_RUN_TAG" =~ ^[A-Za-z0-9_-]+$ ]] || exit 2
PREP="${PREPARE_ONLY:-0}"
stages=(verify verify-divergence verify-large contention ceiling controls complexity scalability native-profile native-resource native-fine granularity divergence recovery compaction)
# Ceiling respects physical cores; the Xeon uses all six requested worker counts.
cores=$(lscpu -p=CORE,SOCKET | awk -F, '!/^#/ {print $1 "," $2}' | sort -u | wc -l)
ceiling="${MW_CEILING_WORKERS:-$(python3 - "$cores" <<'PY'
import sys
n=int(sys.argv[1]); print(','.join(str(v) for v in [1,2,4,8,16,20] if v<=n))
PY
)}"
if [[ "$PREP" != 1 && -n "$(git status --porcelain)" ]]; then echo 'Commit changes and ignore results first.' >&2; git status --short; exit 2; fi
mkdir -p benchmark-results
native() {
 local name="$1"; export OUT="$ROOT/benchmark-results/mw-remaining-$MW_RUN_TAG-$name"
 [[ "$PREP" != 1 ]] || OUT="$OUT-prepare"
 bash evaluation/middleware/run_native_specpool.sh
 [[ "$PREP" == 1 ]] || python3 evaluation/middleware/collect_compact.py "$OUT"
}
case "${1:-all}" in
 all)
  for stage in "${stages[@]}"; do
   f="mw-remaining-$MW_RUN_TAG-$stage-compact.tar.gz"
   if [[ "$PREP" != 1 && -e "$f" ]]; then echo "Already exists: $f; use a fresh tag or individual stage." >&2; exit 2; fi
  done
  for stage in "${stages[@]}"; do echo "=== $stage ($SAMPLES_OVERRIDE samples) ==="; bash "$ROOT/evaluation/middleware/run_redesign.sh" "$stage"; done
  [[ "$PREP" == 1 ]] || bash "$ROOT/evaluation/middleware/run_redesign.sh" pack
  ;;
 pack)
  files=(); for stage in "${stages[@]}"; do
   f="mw-remaining-$MW_RUN_TAG-$stage-compact.tar.gz"; [[ -s "$f" ]] || { echo "Missing $f" >&2; exit 2; }; files+=("$f")
  done
  tar -czf "mw-$MW_RUN_TAG-all-compact.tar.gz" "${files[@]}"; ls -lh "mw-$MW_RUN_TAG-all-compact.tar.gz"
  ;;
 contention)
  export MW_FULL_BASELINES=1 MW_HOT_GRID='0 2500 5000 7500 9000 9900' RUN_PAIR_DIAGNOSTICS=1 MW_PAIR_MODES='contract-reuse symbolic no-feedback' MW_HISTORY_DIAGNOSTICS=1
  native contention
  ;;
 ceiling)
  export MW_FULL_BASELINES=1 MW_CONFLICTLAB_ONLY=1 MW_CL_LANES=384 MW_CL_WORK_ITERATIONS=786432 MW_CL_STORAGE_ROUNDS=3 WORKERS_OVERRIDE="$ceiling"
  native ceiling
  ;;
 native-profile|native-resource|native-fine)
  export MW_NATIVE_GRANULARITY="${1#native-}" MW_DIAGNOSTICS_ONLY=1 BEACON_CANDIDATE_PAIR_DIAGNOSTICS=1
  export RUN_PAIR_DIAGNOSTICS=1 MW_PAIR_MODES=no-feedback MW_HISTORY_DIAGNOSTICS=0
  export MW_CL_LANES='1 24 384' MW_CL_MULTI_RESOURCE=1
  native "$1"
  ;;
 verify-large|scalability)
  dest="$ROOT/benchmark-results/mw-remaining-$MW_RUN_TAG-$1"
  args=(--samples "$SAMPLES_OVERRIDE" --full-max "$MW_SCALE_FULL_MAX" --hot-max "$MW_SCALE_HOT_MAX" --allow-dense-resource-limits --timeout "$MW_PROBE_TIMEOUT" --workloads cl-serial cl-24 cl-independent mw-uniform mw-hot)
  if [[ "$1" == verify-large ]]; then
   export BEACON_VERIFY_INDEXED_PREDICATES=1
   args=(--samples 1 --sizes 2048 4096 --full-max 0 --timeout "$MW_PROBE_TIMEOUT" --workloads mw-uniform)
  fi
  if [[ "$PREP" == 1 ]]; then python3 evaluation/middleware/run_planning_scalability.py --out "$dest-prepare" "${args[@]}" --prepare-only; exit 0; fi
  build="$ROOT/benchmark-results/.mw-redesign-$MW_RUN_TAG-build"; mkdir -p "$build"
  cargo build --manifest-path runtime/Cargo.toml -p acg-wasmd-scheduler-ffi --release
  (cd benchmarks/cosmos-wasmd-blockstm-s3 && CGO_ENABLED=1 GOTOOLCHAIN="${PAPER_EVAL_GO_TOOLCHAIN:-auto}" GOFLAGS=-mod=mod go build -tags acg_rust -o "$build/wasmd-scheduler-eval" .)
  python3 evaluation/middleware/run_planning_scalability.py --out "$dest" --binary "$build/wasmd-scheduler-eval" "${args[@]}"
  if [[ "$1" == verify-large ]]; then
   python3 - "$dest/planning-samples.csv" <<'PYVERIFY'
import csv,sys
rows=list(csv.DictReader(open(sys.argv[1])))
if not any(r["probe"]=="graph-diagnostic" and int(r.get("indexed_large_relationships") or 0)>0 for r in rows):
    raise SystemExit("Large differential check did not exercise the intended indexed path")
print("Large indexed differential check exercised the former size-triggered fallback")
PYVERIFY
  fi
  ;;
 verify-divergence|divergence)
  export MW_NATIVE_DIVERGENCE=1 MW_CL_LANES=24 MW_HOT_GRID=0 MODES='contract-reuse symbolic'
  if [[ "$1" == verify-divergence ]]; then export BLOCKS_OVERRIDE=1 SAMPLES_OVERRIDE=1; fi
  native "$1"
  if [[ "$PREP" != 1 ]]; then
   python3 evaluation/middleware/check_native_divergence.py "$OUT/records-compact.jsonl" --samples "$SAMPLES_OVERRIDE" --blocks "$BLOCKS_OVERRIDE"
  fi
  ;;
 verify|controls|complexity|granularity|recovery|compaction)
  bash evaluation/middleware/run_remaining.sh "$1"
  ;;
 *) echo "Usage: $0 [all|pack|${stages[*]}]" >&2; exit 2;;
esac
