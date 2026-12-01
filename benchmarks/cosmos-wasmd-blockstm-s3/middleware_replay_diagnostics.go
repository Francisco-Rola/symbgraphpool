package main

import (
	"encoding/json"
	"fmt"
	"sort"
	"strings"
)

// Report call signatures rather than raw keys, addresses or transaction hashes.
// A transaction can have several calls; attribution is to the transaction's
// entire signature, not proof that any particular call caused the conflict.
func middlewareCallSignature(tx ExecutionTx) string {
	var calls []string
	for _, c := range tx.Calls {
		family := c.Kind
		if c.Family != nil {
			family = *c.Family
		}
		var entrypoints []string
		if msg, ok := c.Msg.(map[string]any); ok {
			for k := range msg {
				entrypoints = append(entrypoints, k)
			}
			sort.Strings(entrypoints)
		}
		if len(entrypoints) > 0 {
			family += ":" + strings.Join(entrypoints, "+")
		}
		calls = append(calls, family)
	}
	return strings.Join(calls, ";")
}

// Diagnostic-only attribution using actual invalidating canonical predecessors.
// "not_visible" need not be a profile miss: a soft edge may be relaxed or a
// predecessor may be scheduled but not yet completed. Keep replay cascades apart.
func middlewareReplaySummary(block ExecutionBlock, receipts []rustReadyReceipt, replayed []bool, causes [][]int) string {
	counts := map[string]uint64{}
	for j, replay := range replayed {
		if !replay {
			continue
		}
		target := middlewareCallSignature(block.Transactions[j])
		if len(causes[j]) == 0 {
			counts["speculative_failure|"+target]++
			continue
		}
		for _, i := range causes[j] {
			label := "not_visible"
			if receipts[j].visible.contains(i) {
				label = "visible_predecessor"
			}
			if replayed[i] {
				label += "_replayed"
			}
			counts[fmt.Sprintf("%s|%s -> %s", label, middlewareCallSignature(block.Transactions[i]), target)]++
		}
	}
	b, err := json.Marshal(counts)
	if err != nil {
		panic(err)
	}
	return string(b)
}
