package main

import "testing"

func TestMiddlewareContractReuseTransitiveGroups(t *testing.T) {
	f, a, b, c := "token", "a", "b", "c"
	call := func(i *string) CallSpec { return CallSpec{Kind: "execute", Family: &f, InstanceID: i} }
	block := ExecutionBlock{Transactions: []ExecutionTx{{Calls: []CallSpec{call(&a)}}, {Calls: []CallSpec{call(&b)}}, {Calls: []CallSpec{call(&a), call(&b)}}, {Calls: []CallSpec{call(&c)}}}}
	p, e := rustControlPlan(block, "contract-reuse")
	if e != nil {
		t.Fatal(e)
	}
	if len(p.Dependencies) != 2 || p.Dependencies[0].Predecessor != 0 || p.Dependencies[0].Successor != 1 || p.Dependencies[1].Predecessor != 1 || p.Dependencies[1].Successor != 2 {
		t.Fatalf("unexpected grouped chain: %+v", p.Dependencies)
	}
	p, e = rustControlPlan(block, "no-prediction")
	if e != nil || len(p.Dependencies) != 0 {
		t.Fatalf("no-prediction: %+v %v", p, e)
	}
	p, e = rustControlPlan(block, "serial-reuse")
	if e != nil || len(p.Dependencies) != 3 {
		t.Fatalf("serial: %+v %v", p, e)
	}
}

func TestMiddlewareDiscardedSpeculativeWriteInvalidatesReader(t *testing.T) {
	store := storeIDFromName("wasm")
	old := newWriteSet(1)
	old.add(store, []byte("x"))
	canonical := newWriteSet(1)
	canonical.add(store, []byte("y"))
	footprint := rustReplayInvalidationWrites(canonical, old)
	index := newRustCanonicalWriteIndex()
	index.add(0, footprint)
	visible := rustVisibilityFromCompleted([]uint64{1}, 1)
	reader := newAccessTracker(nil)
	reader.read(store, []byte("x"))
	causes := index.invalidating(1, reader, visible, []bool{true, false})
	if len(causes) != 1 || causes[0] != 0 {
		t.Fatalf("discarded speculative point write not invalidated: %v", causes)
	}
	rangeReader := newAccessTracker(nil)
	rangeReader.readRange(store, []byte("w"), []byte("y"))
	causes = index.invalidating(1, rangeReader, visible, []bool{true, false})
	if len(causes) != 1 || causes[0] != 0 {
		t.Fatalf("discarded speculative range write not invalidated: %v", causes)
	}
	if len(canonical.exact) != 1 || len(old.exact) != 1 {
		t.Fatal("invalidation footprint mutated original write set")
	}
}

func TestMiddlewareGroupVisibility(t *testing.T) {
	masks := rustControlGroupMasks([]int{0, 1, 0, 1, 0})
	visible := rustRestrictGroupVisibility(rustVisibilityFromCompleted([]uint64{15}, 4), masks[0])
	if !visible.contains(0) || !visible.contains(2) || visible.contains(1) || visible.contains(3) || visible.contains(4) {
		t.Fatal("group sandbox leaked")
	}
}
func TestMiddlewareGroupCountsAndUnknown(t *testing.T) {
	f, a := "token", "a"
	call := CallSpec{Kind: "execute", Family: &f, InstanceID: &a}
	block := ExecutionBlock{Transactions: []ExecutionTx{{Calls: []CallSpec{call}}, {Calls: []CallSpec{call}}, {Calls: []CallSpec{call}}}}
	plan, err := rustControlPlan(block, "contract-reuse")
	if err != nil || plan.ComponentCount != 1 || plan.LogicalCandidateEdges != 3 || len(plan.Dependencies) != 2 {
		t.Fatalf("unexpected plan: %+v %v", plan, err)
	}
	block.Transactions[1].Calls = nil
	plan, err = rustControlPlan(block, "contract-reuse")
	if err != nil || plan.ComponentCount != 1 || len(plan.Dependencies) != 2 {
		t.Fatalf("unknown not conservative: %+v %v", plan, err)
	}
}
func TestMiddlewareSchedulePairCounts(t *testing.T) {
	store := storeIDFromName("wasm")
	a, b, c := newAccessTracker(nil), newAccessTracker(nil), newAccessTracker(nil)
	a.writes.add(store, []byte("x"))
	c.read(store, []byte("x"))
	plan := rustPlanResponse{Dependencies: []rustPlanDependency{{Predecessor: 0, Successor: 1}, {Predecessor: 1, Successor: 2}}}
	tp, fp, fn := rustSchedulePairCounts(plan, []*accessTracker{a, b, c})
	if tp != 1 || fp != 2 || fn != 0 {
		t.Fatalf("unexpected closure counts %d %d %d", tp, fp, fn)
	}
}
