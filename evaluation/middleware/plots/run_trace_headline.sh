#!/usr/bin/env bash
# Optional: needs the original S1/S4 execution bundles. No replacement data.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
for d in s1 s4; do
  for f in execution-manifest.json execution-plan.jsonl; do
    [[ -s "benchmarks/corpora/vegeta-ethereum/$d/native-execution/$f" ]] || { echo "Missing original $d/$f; cannot rerun the headline." >&2; exit 2; }
  done
done
[[ -z "$(git status --porcelain)" ]] || { echo 'Use a clean frozen checkout.' >&2; exit 2; }
export PAPER_EVAL_PROFILE=paper PAPER_EVAL_SAMPLES="${PAPER_EVAL_SAMPLES:-5}"
export PAPER_EVAL_RESULT_ROOT="${PAPER_EVAL_RESULT_ROOT:-$PWD/benchmark-results/trace-paper5}"
export PAPER_EVAL_S1_BLOCKS=5000 PAPER_EVAL_S4_BLOCKS=5000
export PAPER_EVAL_S1_COMPUTE_SCALE=4 PAPER_EVAL_S4_COMPUTE_SCALE=4
export PAPER_EVAL_CONSENSUS_WINDOW_MS=300 PAPER_EVAL_CONSENSUS_WINDOWS_MS=0,25,50,75,100,125,150,175,200,225,250,275,300,500,750,1000 PAPER_EVAL_REQUIRE_S4=1
export BEACON_HINDSIGHT_ORACLE=0 BEACON_VERIFY_INDEXED_PREDICATES=0 BEACON_VERIFY_SPARSE_FEEDBACK=0
export VEGETA_S3_RUST_ACG_DEPENDENCY_DIAGNOSTICS=0 BEACON_REPLAY_DIAGNOSTICS=0
export VEGETA_S3_RUST_ACG_PLANNER=symbolic BEACON_CANDIDATE_PAIR_DIAGNOSTICS=0
unset EVAL_WASMD_ONLY_STRATEGY VEGETA_S3_RUST_ACG_ONLY
[[ ! -e "$PAPER_EVAL_RESULT_ROOT/01-s1" && ! -e "$PAPER_EVAL_RESULT_ROOT/02-s4" ]] || { echo 'Use a fresh trace result directory.' >&2; exit 2; }
bash evaluation/experiments/01_s1_headline.sh
bash evaluation/experiments/02_s4_headline.sh
for d in 01-s1 02-s4; do
  [[ -s "$PAPER_EVAL_RESULT_ROOT/$d/summary/per-sample.csv" ]] || { echo "Missing $d/summary/per-sample.csv" >&2; exit 1; }
done
printf 'Trace output: %s\n' "$PAPER_EVAL_RESULT_ROOT"
