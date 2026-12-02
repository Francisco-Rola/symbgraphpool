# Local figures for the Middleware 2027 paper

These scripts consume recorded benchmark results. They do not generate or estimate measurements. The manuscript is a separate Overleaf project. Apply this plotting-only patch to the implementation checkout; all prior Middleware benchmark patches are still required for new runs.

From the implementation repository root:

```bash
python3 -m pip install -r evaluation/middleware/plots/requirements.txt
python3 evaluation/middleware/plots/plot_middleware.py \
  mw-final5-all-compact.tar.gz --samples 5 \
  --out benchmark-results/paper-plots | tee benchmark-results/paper-table-values.txt
```

This produces compact-lanes, compact-complexity, compact-scaling and compact-divergence (PDF and PNG), timing-statistics.csv and planning-all-sizes.csv. Copy the four vector PDFs into the Overleaf project's `figures/condensed/` directory. The scaling plot stops at 1024, but the complete planning data are retained. The script prints table values and app accuracy; manually update the LaTeX tables, text, hardware and revision provenance when measurements change. No measurements are omitted from the underlying archive. Main plot error bars represent observed ranges, not confidence intervals. Speedups are medians of matched per-sample ratios. Precision/recall use pooled counts.

For supplemental plots (keep these separate from the manuscript):

```bash
python3 evaluation/middleware/plots/plot_supplement.py \
  mw-final5-all-compact.tar.gz --out benchmark-results/paper-supplement
python3 evaluation/middleware/plots/plot_mix.py \
  mw-final5-all-compact.tar.gz mw-remaining-mix-final-mix-compact.tar.gz \
  --out benchmark-results/paper-supplement
```

Optional fresh complete five-sample campaign (requires a clean checkout and a fresh tag):

```bash
MW_RUN_TAG=paper5 SAMPLES_OVERRIDE=5 \
  bash evaluation/middleware/plots/run_paper.sh
python3 evaluation/middleware/plots/plot_middleware.py \
  mw-paper5-all-compact.tar.gz --samples 5 \
  --out benchmark-results/paper-plots | tee benchmark-results/paper-table-values.txt
```

The original trace datasets are not included. By default the main plotter leaves the existing headline figure alone. To reproduce the archival crop explicitly, pass `--headline-pdf /path/to/fig01-real-workload-headline.pdf`. If the S1/S4 execution bundles are recovered, the optional `run_trace_headline.sh` runs their original headline scripts; `plot_trace_headline.py benchmark-results/trace-paper5 --out benchmark-results/paper-plots --workers 4 --samples 5` generates a fresh compact-headline PDF. The optional trace run requires original data and has not been tested end-to-end. Check its configuration and measured revision before replacing the headline. The original S3 oracle is not rerun by these scripts.

Before sharing any artifact with reviewers, remove personal identifiers, absolute paths and nonanonymous Git history or repository links. The original traces and local raw benchmark archives are not included in this patch.
