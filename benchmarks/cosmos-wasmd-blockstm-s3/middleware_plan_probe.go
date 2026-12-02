package main

import (
	"encoding/json"
	"fmt"
	"os"
	"time"
)

// A fresh bridge per process, one candidate batch, fixed equal cost hints.
// This measures planning, not live admission, execution, or feedback learning.
func runMiddlewarePlanProbe(repoRoot, symbolicDir, planPath, dataset string, diagnostics, feedbackPairs bool) error {
	if planPath == "" {
		return fmt.Errorf("--middleware-plan-only requires --plan")
	}
	started := time.Now()
	block, err := firstPlanBlock(planPath)
	if err != nil {
		return err
	}
	loadNanos := time.Since(started).Nanoseconds()
	started = time.Now()
	bridge, err := NewRustSymbGraphBridgeWithPlanningAndDiagnostics(repoRoot, symbolicDir, nil, diagnostics)
	if err != nil {
		return err
	}
	defer bridge.Close()
	initNanos := time.Since(started).Nanoseconds()
	costs := make([]uint32, len(block.Transactions))
	for i := range costs {
		costs[i] = 1
	}
	started = time.Now()
	plan, err := bridge.planWithFeedbackPairs(block, costs, feedbackPairs)
	wall := time.Since(started).Nanoseconds()
	if err != nil {
		return err
	}
	if plan.TransactionCount != len(block.Transactions) {
		return fmt.Errorf("planner transaction count mismatch")
	}
	row := map[string]any{
		"dataset": dataset, "candidate_transactions": len(block.Transactions), "components": plan.ComponentCount,
		"diagnostics": diagnostics, "feedback_pairs_enabled": feedbackPairs,
		"plan_wall_nanos": wall, "input_load_nanos": loadNanos, "bridge_init_nanos": initNanos,
		"logical_candidate_edges": plan.LogicalCandidateEdges, "physical_candidate_edges": plan.CandidateEdges,
		"compact_candidate_groups": plan.CompactCandidateGroups, "dependencies": len(plan.Dependencies),
		"pre_reduction_dependencies": plan.PreReductionDependencies, "feedback_pairs": len(plan.FeedbackPairs),
		"request_build_nanos":      plan.BridgeTimings.RequestBuildNanos,
		"request_marshal_nanos":    plan.BridgeTimings.RequestMarshalNanos,
		"cgo_roundtrip_nanos":      plan.BridgeTimings.CGORoundTripNanos,
		"response_unmarshal_nanos": plan.BridgeTimings.ResponseUnmarshalNanos,
		"response_bytes":           plan.BridgeTimings.ResponseBytes,
	}
	if t := plan.PlanningTimings; t != nil {
		row["rust_decode_nanos"] = t.RustDecodeNanos
		row["resolve_components_nanos"] = t.ResolveComponentsNanos
		row["candidate_graph_nanos"] = t.CandidateGraphNanos
		row["indexed_relationships"] = t.IndexedRelationships
		row["indexed_large_relationships"] = t.IndexedLargeRelationships
		row["scalar_small_or_invalid"] = t.ScalarSmallOrInvalid
		row["scalar_history_or_disabled"] = t.ScalarHistoryOrDisabled
		row["scheduler_nanos"] = t.SchedulerNanos
		row["projection_nanos"] = t.ProjectionNanos
		row["feedback_pairs_nanos"] = t.FeedbackPairsNanos
		row["finalize_nanos"] = t.FinalizeNanos
	}
	if g := plan.ProfileGraphStats; g != nil {
		row["profile_vertices"] = g.Vertices
		row["profile_edges"] = g.Edges
		row["profile_artifact_json_bytes"] = g.ArtifactJSONBytes
	}
	return json.NewEncoder(os.Stdout).Encode(row)
}
