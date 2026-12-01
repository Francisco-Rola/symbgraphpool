package main

import "testing"

func TestMiddlewareHistoryOnlyUsesPriorInvocations(t *testing.T) {
	f, instance := "token", "a"
	tx := func(arg string) ExecutionTx {
		return ExecutionTx{Calls: []CallSpec{{Kind: "execute", Family: &f, InstanceID: &instance, Msg: map[string]any{"transfer": arg}}}}
	}
	b := ExecutionBlock{Transactions: []ExecutionTx{tx("a"), tx("b"), tx("c")}}
	h := middlewareHistoryPredictor{}
	p, hits, err := h.predict(b)
	if err != nil || hits != 0 || len(p.Dependencies) != 3 {
		t.Fatalf("cold grouping: %+v %d %v", p, hits, err)
	}
	store := storeIDFromName("wasm")
	a, bb, c := newAccessTracker(nil), newAccessTracker(nil), newAccessTracker(nil)
	a.write(store, []byte("x"))
	bb.read(store, []byte("x"))
	c.write(store, []byte("y"))
	if err := h.observe(b, []*accessTracker{a, bb, c}); err != nil {
		t.Fatal(err)
	}
	p, hits, err = h.predict(b)
	if err != nil || hits != 3 || len(p.Dependencies) != 1 || p.Dependencies[0].Predecessor != 0 || p.Dependencies[0].Successor != 1 {
		t.Fatalf("warm: %+v %d %v", p, hits, err)
	}
	b.Transactions[2] = tx("unseen")
	p, hits, err = h.predict(b)
	if err != nil || hits != 2 || len(p.Dependencies) != 3 {
		t.Fatalf("unseen fallback: %+v %d %v", p, hits, err)
	}
	b.Transactions[2] = tx("a")
	if err := h.observe(b, []*accessTracker{a, bb, c}); err != nil {
		t.Fatal(err)
	}
	_, hits, err = h.predict(b)
	if err != nil || hits != 1 {
		t.Fatalf("duplicate signatures must be ambiguous: %d %v", hits, err)
	}
}
