package main

import (
	"encoding/json"
	"testing"
)

func TestMiddlewareReplaySummary(t *testing.T) {
	a, b := "token", "amm"
	block := ExecutionBlock{Transactions: []ExecutionTx{
		{Calls: []CallSpec{{Family: &a, Msg: map[string]any{"transfer": nil}}}},
		{Calls: []CallSpec{{Family: &b, Msg: map[string]any{"swap": nil}}}},
		{Calls: []CallSpec{{Family: &a, Msg: map[string]any{"burn": nil}}}},
	}}
	receipts := make([]rustReadyReceipt, 3)
	receipts[1].visible.words = []uint64{1}
	receipts[2].visible.words = []uint64{0}
	raw := middlewareReplaySummary(block, receipts, []bool{true, true, true}, [][]int{nil, {0}, {0, 1}})
	var counts map[string]uint64
	if err := json.Unmarshal([]byte(raw), &counts); err != nil {
		t.Fatal(err)
	}
	for _, key := range []string{"speculative_failure|token:transfer", "visible_predecessor_replayed|token:transfer -> amm:swap", "not_visible_replayed|token:transfer -> token:burn", "not_visible_replayed|amm:swap -> token:burn"} {
		if counts[key] != 1 {
			t.Fatalf("missing %s: %s", key, raw)
		}
	}
}
