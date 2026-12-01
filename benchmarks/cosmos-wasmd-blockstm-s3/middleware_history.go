package main

import "encoding/json"

// A deliberately simple history-only control. Cache the last block's concrete
// footprints by exact invocation (including sender, instance, arguments).
// Unseen or ambiguous invocations fall back to conservative contract grouping.
// This is not SpecPool's original predictor or a static analyzer. Only prior
// canonical blocks can inform prediction; the current block is scored first.
type middlewareHistoryPredictor struct {
	previous map[string]*accessTracker
}

func middlewareHistoryKey(tx ExecutionTx) (string, error) {
	b, err := json.Marshal(tx.Calls)
	return string(b), err
}

func (h *middlewareHistoryPredictor) predict(block ExecutionBlock) (rustPlanResponse, int, error) {
	n := len(block.Transactions)
	fallback, err := rustControlPlan(block, "contract-reuse")
	if err != nil {
		return rustPlanResponse{}, 0, err
	}
	trackers := make([]*accessTracker, n)
	hits := 0
	for i, tx := range block.Transactions {
		key, err := middlewareHistoryKey(tx)
		if err != nil {
			return rustPlanResponse{}, 0, err
		}
		trackers[i] = h.previous[key]
		if trackers[i] != nil {
			hits++
		}
	}
	plan := rustPlanResponse{TransactionCount: n, ComponentCount: n}
	for i := 0; i < n; i++ {
		for j := i + 1; j < n; j++ {
			// If either footprint is absent, constrain all pairs in its
			// conservative group. For two known invocations, compare observed
			// concrete keys, including ranges, regardless of group membership.
			conflict := fallback.ControlGroups[i] == fallback.ControlGroups[j]
			if trackers[i] != nil && trackers[j] != nil {
				conflict = rustConflictKinds(trackers[i], trackers[j]) != 0
			}
			if conflict {
				plan.Dependencies = append(plan.Dependencies, rustPlanDependency{Predecessor: i, Successor: j, Class: "hard"})
			}
		}
	}
	return plan, hits, nil
}

func (h *middlewareHistoryPredictor) observe(block ExecutionBlock, trackers []*accessTracker) error {
	next := make(map[string]*accessTracker, len(trackers))
	for i, tx := range block.Transactions {
		key, err := middlewareHistoryKey(tx)
		if err != nil {
			return err
		}
		if _, exists := next[key]; exists || trackers[i] == nil {
			// Duplicate invocations can differ in observed state. Fall back
			// rather than arbitrarily selecting one of their footprints.
			next[key] = nil
		} else {
			snapshot := *trackers[i]
			snapshot.parent = nil
			next[key] = &snapshot
		}
	}
	h.previous = next
	return nil
}
