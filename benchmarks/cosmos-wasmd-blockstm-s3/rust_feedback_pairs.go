package main

import "fmt"

type rustPlanPair struct {
	Left  int `json:"left"`
	Right int `json:"right"`
}

// Expand sorted disjoint runs, preserving the legacy pair order exactly.
func expandRustFeedbackPairRuns(n int, runs [][]int) ([]rustPlanPair, error) {
	if n < 0 {
		return nil, fmt.Errorf("negative transaction count")
	}
	total := 0
	prevLeft, prevEnd := -1, -1
	for _, run := range runs {
		if len(run) != 3 {
			return nil, fmt.Errorf("invalid feedback run length")
		}
		left, start, end := run[0], run[1], run[2]
		if left < 0 || left >= n || start <= left || start >= end || end > n || left < prevLeft || (left == prevLeft && start < prevEnd) {
			return nil, fmt.Errorf("invalid or overlapping feedback run %v", run)
		}
		if end-start > int(^uint(0)>>1)-total {
			return nil, fmt.Errorf("feedback pair count overflow")
		}
		total += end - start
		prevLeft, prevEnd = left, end
	}
	pairs := make([]rustPlanPair, 0, total)
	for _, run := range runs {
		for right := run[1]; right < run[2]; right++ {
			pairs = append(pairs, rustPlanPair{Left: run[0], Right: right})
		}
	}
	return pairs, nil
}
