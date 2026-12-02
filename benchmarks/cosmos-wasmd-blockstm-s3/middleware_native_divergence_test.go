package main

import "testing"

func TestMiddlewareNativeDivergenceOrder(t *testing.T) {
	for _, c := range middlewareDivergenceCases() {
		order, k := middlewareDivergenceOrder(384, c)
		if len(order) != 384 || k != (384*c.percent+99)/100 {
			t.Fatal(c, order, k)
		}
		seen := map[int]bool{}
		for i, old := range order {
			if seen[old] || old < 0 || old >= 384+k {
				t.Fatal(c, old)
			}
			seen[old] = true
			if i < 384-k && i != old {
				t.Fatal("changed prefix")
			}
		}
		if c.change == "replace" {
			for i := 0; i < k; i++ {
				if order[384-k+i] != 384+i {
					t.Fatal("wrong replacement")
				}
			}
		}
	}
}

func TestMiddlewareNativeDivergenceVisibility(t *testing.T) {
	r := rustReadyReceipt{index: 3, visible: rustVisibilityMask{words: []uint64{3}}}
	m := middlewareDivergenceVisibility(r, []int{1, 4, 0, 3}, 3, 4)
	if !m.contains(0) || m.contains(1) || !m.contains(2) {
		t.Fatal("visibility must follow transaction identity, not position")
	}
}
