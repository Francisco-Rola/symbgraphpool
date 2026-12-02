# NativeMix composition sensitivity

Separate from `run_remaining.sh all`: do not alter a campaign already running.
Use `SAMPLES_OVERRIDE=1 MW_PAIR_SAMPLES=1 MW_RUN_TAG=mix-initial bash evaluation/middleware/run_remaining.sh mix` after the active campaign completes and the evaluation patch is committed. Repeat with `SAMPLES_OVERRIDE=5 MW_PAIR_SAMPLES=5 MW_RUN_TAG=mix-final` for publication if retained. Each invocation generates a fresh, tagged archive automatically. All five compositions are prespecified and should be retained, including any unfavorable results.

| Variant | CW20 transfer | CW721 transfer | AMM swap |
| --- | ---: | ---: | ---: |
| original | 50% | 25% | 25% |
| token-heavy | 80% | 10% | 10% |
| defi-heavy | 30% | 10% | 60% |
| low-nft | 65% | 5% | 30% |
| nft-heavy | 25% | 50% | 25% |

384 transactions per block, 20 blocks, 4 and 8 workers. Timing modes: contract-reuse, symbolic, no-feedback, adaptive-reuse. Separate 8-worker pair diagnostics for contract-reuse, symbolic and no-feedback. Original profile set; oracle and diagnostic overhead excluded from primary timings. One evaluator binary and calibration per campaign, identical input per composition across strategies. Timing samples repeat the same deterministic plan, not independent workload draws.

The original workload remains byte-for-byte unchanged. New mixtures use cumulative integer quotas and smooth deterministic interleaving, with the original operation-specific virtual-position formulas, unchanged users, initial contract instances, priming calls, amounts, and access distributions conditional on those formulas. As in the original workload, the stride selects four of the sixteen initialized AMM pools (3, 7, 11, 15 at block size 384), and swaps use the same offer direction. Minor pool-count imbalance arises from integer operation counts and is logged. More CW20 calls can revisit accounts more often; changing the NFT proportion changes ownership history; more swaps can increase contention at the same pools. These are consequences of composition, not a pure one-factor NFT treatment. The experiment is synthetic and is not an estimate of actual chain traffic proportions.

`audit_native_mix.py` validates input identities, initial state, realized composition, operation-specific parameters, NFT sender sequence, and pool routing before any timing. `mix-composition.csv` and `mix-composition-summary.csv` are included automatically by the compact exporter along with input/profile hashes, per-block scalar records, timing and pair summaries. These enable matched speedup (median/range), replay, precision/recall, phase cost and tail analysis. All modes still undergo the original serial-equivalence checks.
