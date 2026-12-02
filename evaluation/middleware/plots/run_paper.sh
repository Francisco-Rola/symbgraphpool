#!/usr/bin/env bash
# Run inside the already-patched BEACON source checkout, not the Overleaf project.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
export SAMPLES_OVERRIDE="${SAMPLES_OVERRIDE:-5}"
export MW_PAIR_SAMPLES="$SAMPLES_OVERRIDE"
export MW_RUN_TAG="${MW_RUN_TAG:-paper5}"
export MW_GRID_SCOPE=initial MW_FEATURE_WORKERS=4 MW_SCALE_FULL_MAX=1024 MW_PROBE_TIMEOUT=180 PREPARE_ONLY=0
[[ "$SAMPLES_OVERRIDE" =~ ^[1-5]$ && "$MW_RUN_TAG" =~ ^[A-Za-z0-9_-]+$ ]] || { echo 'Invalid sample count or tag' >&2; exit 2; }
[[ -f evaluation/middleware/run_remaining.sh ]] || { echo 'Use the patched BEACON source checkout.' >&2; exit 2; }
grep -Fq 'PAIR_SAMPLES="${MW_PAIR_SAMPLES:-1}"' evaluation/middleware/run_native_specpool.sh || { echo 'Apply the final diagnostic repetitions patch first.' >&2; exit 2; }
[[ -z "$(git status --porcelain)" ]] || { echo 'Commit changes and ignore generated archives/results first.' >&2; git status --short; exit 2; }
stages=(verify primary controls complexity scalability granularity divergence compaction recovery adaptation semantics)
# Optional supplementary mix experiment, not part of the main-paper plots.
if [[ "${INCLUDE_MIX:-0}" == 1 ]]; then
  grep -q '^  mix)' evaluation/middleware/run_remaining.sh || { echo 'The NativeMix sensitivity patch is required for INCLUDE_MIX=1.' >&2; exit 2; }
  stages+=(mix)
fi
archive="mw-${MW_RUN_TAG}-all-compact.tar.gz"
[[ ! -e "$archive" ]] || { echo "Archive already exists: $archive" >&2; exit 2; }
for stage in "${stages[@]}"; do
  [[ ! -e "benchmark-results/mw-remaining-$MW_RUN_TAG-$stage" ]] || { echo "Stage already exists ($stage); use a fresh tag or run only the missing stages." >&2; exit 2; }
done
archives=()
for stage in "${stages[@]}"; do
  echo "=== $stage ($SAMPLES_OVERRIDE samples; $(date -Is)) ==="
  bash evaluation/middleware/run_remaining.sh "$stage"
  f="mw-remaining-${MW_RUN_TAG}-${stage}-compact.tar.gz"
  [[ -s "$f" ]] || { echo "Missing archive: $f" >&2; exit 1; }
  archives+=("$f")
done
tar -czf "$archive" "${archives[@]}"
ls -lh "$archive"
