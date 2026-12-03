#!/usr/bin/env bash
# Independent acquisition campaign; never overwrites publication3.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT"
TAG="${MW_RUN_TAG:-ablation3}"
[[ "$TAG" =~ ^[A-Za-z0-9_-]+$ ]] || exit 2
export SAMPLES_OVERRIDE="${SAMPLES_OVERRIDE:-3}" MW_PAIR_SAMPLES="${SAMPLES_OVERRIDE:-3}"
export PAPER_EVAL_PROFILE=paper TX_OVERRIDE=384 BLOCKS_OVERRIDE=20 WORKERS_OVERRIDE=4
export MW_CL_WORK_ITERATIONS=786432 MW_CL_STORAGE_ROUNDS=3 MW_ORDER_LINES=15
export MW_CONFLICTLAB_ONLY=1 MW_NATIVE_MIX_ONLY=0 MW_NATIVE_MIX_GRID=0 MW_SKIP_NATIVE_MIX=1
export MW_NATIVE_MIX_PROFILE_VARIANT=original MW_NATIVE_GRANULARITY=fine MW_DIAGNOSTICS_ONLY=0
export MW_CL_MULTI_RESOURCE=0 MW_NATIVE_DIVERGENCE=0 MW_FULL_BASELINES=0 MW_CL_CANONICAL_NAME=1
export BEACON_FEEDBACK_AFTER_COMMIT=1 BEACON_VERIFY_INDEXED_PREDICATES=0 BEACON_DISABLE_INDEXED_PREDICATES=0
export BEACON_VERIFY_SPARSE_FEEDBACK=0 BEACON_LEGACY_PROFILE_FEEDBACK=0 BEACON_HINDSIGHT_ORACLE=0
export BEACON_REPLAY_DIAGNOSTICS=0 BEACON_HISTORY_DIAGNOSTICS=0 BEACON_SCHEDULE_PAIR_DIAGNOSTICS=0
export MW_HISTORY_DIAGNOSTICS=0 RUN_PAIR_DIAGNOSTICS=0
export MODES='contract-reuse symbolic no-feedback no-prediction serial-reuse concrete-discovery'
unset ITER_PER_NS
for variable in $(compgen -v | grep '^VEGETA_S3_RUST_ACG_' || true); do unset "$variable"; done
export VEGETA_S3_RUST_ACG_DEPENDENCY_DIAGNOSTICS=0
export EVAL_WASMD_IAVL_CACHE_SIZE=0 EVAL_WASMD_IAVL_SYNC_PRUNING=1
case "${MW_ABLATION_ORDER:-shuffled}" in
 shuffled) export MW_CL_LANES='1 2 4 8 384' MW_CL_SHUFFLE_SEED=20271202;;
 round-robin) export MW_CL_LANES='2 4 8'; unset MW_CL_SHUFFLE_SEED;;
 *) echo 'Use shuffled or round-robin' >&2; exit 2;;
esac
OUT="$ROOT/benchmark-results/mw-$TAG"; export OUT
if [[ "${PREPARE_ONLY:-0}" != 1 && -n "$(git status --porcelain)" ]]; then echo 'Commit changes before timing' >&2; exit 2; fi
bash evaluation/middleware/run_native_specpool.sh 2>&1 | tee "$OUT.log"
if [[ "${PREPARE_ONLY:-0}" != 1 ]]; then python3 evaluation/middleware/collect_compact.py "$OUT"; fi
