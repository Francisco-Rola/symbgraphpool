# Acquisition: balanced shuffled ConflictLab

Run `SAMPLES_OVERRIDE=3 MW_RUN_TAG=ablation3 bash evaluation/middleware/run_shuffled_ablation.sh` after committing the patch. This is separate from the publication3 campaign and changes no scheduler code. 384 transactions/block, 20 blocks, four workers, 786432 computation iterations, three storage rounds, full BEACON with between-block feedback. The five workloads are CL-1, CL-2-shuffled, CL-4-shuffled, CL-8-shuffled, and CL-384. Only the intermediate lane counts use the fixed seed 20271202, with a different deterministic permutation per block. The repeated timing samples reuse identical inputs; they are not independent workload draws. The permutation changes which credit key is assigned to each canonical position while preserving the number of accesses per key and all other transaction fields, including sender and transaction IDs. CL-1 and CL-384 retain the original input generation. All modes receive identical inputs and are checked against serial state. The old round-robin publication campaign is preserved. No pairwise diagnostic timings are needed for this acquisition-only experiment. All six modes (including the no-feedback supplementary ablation) plus the serial reference are retained. The campaign yields 90 strategy samples and 15 serial reference samples.

To compare *exactly the same* intermediate lane counts with regular ordering, optionally run `MW_ABLATION_ORDER=round-robin SAMPLES_OVERRIDE=3 MW_RUN_TAG=ablation-rr3 bash evaluation/middleware/run_shuffled_ablation.sh`. The previous publication data do not contain round-robin CL-2/4/8 and must not be presented as a paired shuffle control.

Merge the new results with the existing MW-U/H acquisition records (15 lines per order), normalizing each sample to its own matched SpecPool or Serial reference:

```
python3 evaluation/middleware/plots/summarize_shuffled_ablation.py mw-ablation3-compact.tar.gz mw-publication3-all-compact.tar.gz --samples 3 --out benchmark-results/ablation3-table
```

Optional `--round-robin mw-ablation-rr3-compact.tar.gz` exports the matched regular-order diagnostics separately. The table retains all prespecified cases and the summary includes median/mean/min/max, replay and binary provenance. Different binary hashes are flagged, not pooled. Results are not assumed to favor any mode. No need to rerun MiniWarehouse or the full publication campaign.
