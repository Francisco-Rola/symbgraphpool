package main

import "fmt"

func rustValidPlannerMode(mode string) bool {
	switch mode {
	case "symbolic", "no-feedback", "serial-reuse", "no-prediction", "contract-reuse", "concrete-discovery", "adaptive-reuse":
		return true
	}
	return false
}

func rustControlPlan(block ExecutionBlock, mode string) (rustPlanResponse, error) {
	n := len(block.Transactions)
	plan := rustPlanResponse{TransactionCount: n, ComponentCount: n}
	add := func(p, s int) {
		plan.Dependencies = append(plan.Dependencies, rustPlanDependency{Predecessor: p, Successor: s, Class: "hard"})
	}
	switch mode {
	case "no-prediction": // no planned dependencies; existing launch visibility and validation still apply
	case "serial-reuse":
		for i := 1; i < n; i++ {
			add(i-1, i)
		}
	case "contract-reuse":
		// SpecPool-inspired *proxy*, not the original system: group direct
		// contract-instance targets from the translated invocation plans. Native
		// bank/funds effects share a conservative bank resource; unknown calls
		// force a global serial chain. Dynamic nested calls are not predicted.
		resources := make([][]string, n)
		for i, tx := range block.Transactions {
			for _, call := range tx.Calls {
				switch call.Kind {
				case "execute":
					if call.Family == nil || call.InstanceID == nil {
						resources[i] = append(resources[i], "")
						continue
					}
					resources[i] = append(resources[i], "contract:"+*call.Family+":"+*call.InstanceID)
					if len(call.Funds) > 0 {
						resources[i] = append(resources[i], "native-bank")
					}
				case "bank_send":
					resources[i] = append(resources[i], "native-bank")
				default:
					resources[i] = append(resources[i], "")
				}
			}
		}
		groups, edges, components, pairs := middlewareContractGroups(resources)
		plan.ControlGroups, plan.ComponentCount, plan.LogicalCandidateEdges = groups, components, pairs
		for _, e := range edges {
			add(e[0], e[1])
		}

	default:
		return plan, fmt.Errorf("unsupported control planner: %s", mode)
	}
	plan.CandidateEdges = len(plan.Dependencies)
	if plan.ControlGroups == nil {
		plan.LogicalCandidateEdges = len(plan.Dependencies)
	}
	return plan, nil
}

// Concrete dependency acquisition from an isolated common-snapshot prepass.
// This is an observed-access predictor, not an exact oracle: accesses can
// change when the second (reusable) execution sees predecessor versions.
func rustConcreteDiscoveryPlan(receipts []rustReadyReceipt) rustPlanResponse {
	plan := rustPlanResponse{TransactionCount: len(receipts), ComponentCount: len(receipts)}
	for i := 0; i < len(receipts); i++ {
		for j := i + 1; j < len(receipts); j++ {
			// Conservatively constrain pairs involving a failed discovery receipt.
			failed := (receipts[i].result != nil && receipts[i].result.Code != 0) || (receipts[j].result != nil && receipts[j].result.Code != 0)
			if failed || rustConflictKinds(receipts[i].store.tracker, receipts[j].store.tracker) != 0 {
				plan.Dependencies = append(plan.Dependencies, rustPlanDependency{Predecessor: i, Successor: j, Class: "hard"})
			}
		}
	}
	plan.CandidateEdges = len(plan.Dependencies)
	plan.LogicalCandidateEdges = len(plan.Dependencies)
	return plan
}

// Restrict speculative visibility to the group sandbox of Algorithm 1.
func rustControlGroupMasks(groups []int) map[int][]uint64 {
	masks := make(map[int][]uint64)
	for i, group := range groups {
		if masks[group] == nil {
			masks[group] = make([]uint64, (len(groups)+63)/64)
		}
		markRustCompleted(masks[group], i)
	}
	return masks
}
func rustRestrictGroupVisibility(visible rustVisibilityMask, group []uint64) rustVisibilityMask {
	for i := range visible.words {
		visible.words[i] &= group[i]
	}
	return visible
}

// Diagnostic only: pairwise ordering constraints (transitive closure), not
// raw candidate-edge precision. Compare to the same concrete conflict test.
func rustSchedulePairCounts(plan rustPlanResponse, trackers []*accessTracker) (tp, fp, fn uint64) {
	n := len(trackers)
	ancestors := make([][]uint64, n)
	predecessors := make([][]int, n)
	for _, edge := range plan.Dependencies {
		predecessors[edge.Successor] = append(predecessors[edge.Successor], edge.Predecessor)
	}
	for j := 0; j < n; j++ {
		ancestors[j] = make([]uint64, (n+63)/64)
		for _, i := range predecessors[j] {
			markRustCompleted(ancestors[j], i)
			for k, word := range ancestors[i] {
				ancestors[j][k] |= word
			}
		}
		for i := 0; i < j; i++ {
			ordered := (rustVisibilityMask{words: ancestors[j]}).contains(i)
			actual := rustConflictKinds(trackers[i], trackers[j]) != 0
			switch {
			case ordered && actual:
				tp++
			case ordered:
				fp++
			case actual:
				fn++
			}
		}
	}
	return
}
