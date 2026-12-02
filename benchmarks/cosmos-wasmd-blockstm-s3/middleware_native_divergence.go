package main

import (
	"fmt"
	"time"

	storetypes "github.com/cosmos/cosmos-sdk/store/v2/types"
	sdk "github.com/cosmos/cosmos-sdk/types"
)

// Native divergence is an isolated diagnostic, not another executor mode.
// Each alternative reconciles the SAME receipts on a disposable branch rooted
// at the same pre-block state. Only the original candidate order is committed
// by the regular runner, and only that order updates the feedback model.
type middlewareDivergenceRow struct {
	Change              string `json:"change"`
	Percent             int    `json:"percent"`
	Changed             int    `json:"changed"`
	CutoffMS            int    `json:"cutoff_ms"`
	Transactions        int    `json:"transactions"`
	Ready               int    `json:"ready"`
	Reused              int    `json:"reused"`
	Invalidated         int    `json:"invalidated"`
	Unready             int    `json:"unready"`
	Missing             int    `json:"missing"`
	WastedReady         int    `json:"wasted_ready"`
	PlanningNanos       uint64 `json:"planning_nanos"`
	PreparationNanos    uint64 `json:"preparation_nanos"`
	PriorFeedbackNanos  uint64 `json:"prior_feedback_nanos"`
	ReconciliationNanos uint64 `json:"reconciliation_nanos"`
	SerialEquivalent    bool   `json:"serial_equivalent"`
}

type middlewareDivergenceCase struct {
	change  string
	percent int
}

func middlewareDivergenceCases() []middlewareDivergenceCase {
	return []middlewareDivergenceCase{{"same", 0}, {"reverse", 5}, {"reverse", 10}, {"reverse", 20}, {"replace", 5}, {"replace", 10}, {"replace", 20}}
}

// Indices >= n designate disjoint replacement transactions, not receipts.
func middlewareDivergenceOrder(n int, c middlewareDivergenceCase) ([]int, int) {
	order := historicalOrder(n)
	k := (n*c.percent + 99) / 100
	if c.change == "reverse" {
		for i, j := n-k, n-1; i < j; i, j = i+1, j-1 {
			order[i], order[j] = order[j], order[i]
		}
	} else if c.change == "replace" {
		for i := 0; i < k; i++ {
			order[n-k+i] = n + i
		}
	}
	return order, k
}

func middlewareDivergenceVisibility(receipt rustReadyReceipt, order []int, idx int, n int) rustVisibilityMask {
	words := make([]uint64, (idx+63)/64)
	for i := 0; i < idx; i++ {
		if order[i] < n && receipt.visible.contains(order[i]) {
			markRustCompleted(words, i)
		}
	}
	return rustVisibilityMask{words: words}
}

// The ordinary validator assumes candidate and canonical order agree. For a
// changed suffix, additionally reject a receipt if an originally visible writer
// relevant to its reads has been removed/moved later, or if relevant visible
// writers have changed their relative order. This conservative guard preserves
// correctness even when two visible writes to one key exchange order. It is
// deliberately charged to diagnostic reconciliation, not hidden in preparation.
func middlewareDivergenceVisibleOrderOK(receipt rustReadyReceipt, receipts []rustReadyReceipt, positions []int, idx int) bool {
	last := -1
	for old := 0; old < receipt.index; old++ {
		if !receipt.visible.contains(old) || !readsConflictWithWrites(receipt.store.tracker, &receipts[old].store.tracker.writes) {
			continue
		}
		pos := positions[old]
		if pos < 0 || pos >= idx || pos <= last {
			return false
		}
		last = pos
	}
	return true
}

func middlewareNativeDivergence(b *benchApp, ctx sdk.Context, block ExecutionBlock, cal Calibration, receipts []rustReadyReceipt, planNanos, preNanos, priorFeedback uint64) ([]middlewareDivergenceRow, error) {
	n := len(block.Transactions)
	if n == 0 || len(receipts) != n || len(block.ReplacementTransactions) < (n*20+99)/100 {
		return nil, fmt.Errorf("invalid native divergence input")
	}
	all := append(append([]ExecutionTx(nil), block.Transactions...), block.ReplacementTransactions...)
	seen := make(map[string]bool, len(all))
	for _, tx := range all {
		if seen[tx.TxHash] {
			return nil, fmt.Errorf("duplicate divergence tx hash")
		}
		seen[tx.TxHash] = true
	}
	// Receipt completion timestamps are relative to the speculative phase.
	// Charge planning and previous post-commit feedback against the budget.
	// Conservatively assign unaccounted phase completion overhead to each receipt.
	maxCompleted := uint64(0)
	for _, r := range receipts {
		if r.completedNanos > maxCompleted {
			maxCompleted = r.completedNanos
		}
	}
	overhead := uint64(0)
	if preNanos > maxCompleted {
		overhead = preNanos - maxCompleted
	}
	const cutoff = 300
	ready := make([]bool, n)
	readyCount := 0
	for i, r := range receipts {
		ready[i] = r.result != nil && r.result.Code == 0 && priorFeedback+planNanos+overhead+r.completedNanos <= cutoff*1_000_000
		if ready[i] {
			readyCount++
		}
	}
	rows := make([]middlewareDivergenceRow, 0, 7)
	for _, c := range middlewareDivergenceCases() {
		order, k := middlewareDivergenceOrder(n, c)
		final := block
		final.Transactions = make([]ExecutionTx, n)
		final.ReplacementTransactions = nil
		positions := make([]int, n)
		for i := range positions {
			positions[i] = -1
		}
		for i, old := range order {
			final.Transactions[i] = all[old]
			if old < n {
				positions[old] = i
			}
		}
		row := middlewareDivergenceRow{Change: c.change, Percent: c.percent, Changed: k, CutoffMS: cutoff, Transactions: n, Ready: readyCount, PlanningNanos: planNanos, PreparationNanos: planNanos + preNanos, PriorFeedbackNanos: priorFeedback}
		staged := newTrackingMultiStore(ctx.MultiStore())
		index := newRustCanonicalWriteIndex()
		replayed := make([]bool, n)
		prefix := true
		started := time.Now()
		for idx, old := range order {
			prefix = prefix && old == idx
			reuse := false
			if old >= n {
				row.Missing++
			} else if !ready[old] {
				row.Unready++
			} else {
				receipt := receipts[old]
				visible := middlewareDivergenceVisibility(receipt, order, idx, n)
				reuse = len(index.invalidating(idx, receipt.store.tracker, visible, replayed)) == 0
				if reuse && !prefix {
					reuse = middlewareDivergenceVisibleOrderOK(receipt, receipts, positions, idx)
				}
				if !reuse {
					row.Invalidated++
				}
			}
			if reuse {
				r := receipts[old]
				if err := applyRustDelta(staged, r.delta); err != nil {
					return nil, err
				}
				index.add(idx, r.store.tracker.writes)
				row.Reused++
				continue
			}
			replayed[idx] = true
			child := newTrackingMultiStore(staged)
			tx := all[old]
			txCtx := ctx.WithMultiStore(child).WithEventManager(sdk.NewEventManager()).WithGasMeter(storetypes.NewInfiniteGasMeter())
			if err := b.executeTxIsolated(txCtx, block, tx, cal.iterations(block.BlockNumber, tx.TxIndex, tx.TxHash)); err != nil {
				return nil, err
			}
			delta, err := captureRustDelta(child)
			if err != nil {
				return nil, err
			}
			if err := applyRustDelta(staged, delta); err != nil {
				return nil, err
			}
			writes := child.tracker.writes
			if old < n {
				writes = rustReplayInvalidationWrites(writes, receipts[old].store.tracker.writes)
			}
			index.add(idx, writes)
		}
		row.ReconciliationNanos = uint64(time.Since(started).Nanoseconds())
		row.WastedReady = row.Ready - row.Reused
		// The serial reference is independent and outside the reconciliation timer.
		reference, _, err := executeHistoricalBlockBranch(b, ctx, final, cal)
		if err != nil {
			return nil, err
		}
		row.SerialEquivalent = trackingBranchesFinalStateEqual(staged, reference)
		if !row.SerialEquivalent || row.Reused+row.Invalidated+row.Unready+row.Missing != n {
			return nil, fmt.Errorf("native divergence mismatch block=%d case=%s %d", block.BlockNumber, c.change, c.percent)
		}
		rows = append(rows, row)
	}
	return rows, nil
}
