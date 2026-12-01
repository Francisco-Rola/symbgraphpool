package main

import (
	"encoding/json"
	"reflect"
	"testing"
)

func TestMiddlewareFeedbackPairRuns(t *testing.T) {
	got, err := expandRustFeedbackPairRuns(5, [][]int{{0, 1, 3}, {0, 4, 5}, {1, 2, 4}})
	want := []rustPlanPair{{0, 1}, {0, 2}, {0, 4}, {1, 2}, {1, 3}}
	if err != nil || !reflect.DeepEqual(got, want) {
		t.Fatalf("got %v, %v; want %v", got, err, want)
	}
}
func TestMiddlewareFeedbackPairRunsDense(t *testing.T) {
	const n = 384
	var runs [][]int
	for left := 0; left < n-1; left++ {
		runs = append(runs, []int{left, left + 1, n})
	}
	got, err := expandRustFeedbackPairRuns(n, runs)
	if err != nil || len(got) != n*(n-1)/2 {
		t.Fatalf("len=%d err=%v", len(got), err)
	}
	k := 0
	for left := 0; left < n; left++ {
		for right := left + 1; right < n; right++ {
			if got[k] != (rustPlanPair{left, right}) {
				t.Fatal("wrong order")
			}
			k++
		}
	}
	legacy, _ := json.Marshal(got)
	packed, _ := json.Marshal(runs)
	t.Logf("legacy=%d bytes compact=%d bytes", len(legacy), len(packed))
}
func TestMiddlewareFeedbackPairRunsInvalid(t *testing.T) {
	for _, runs := range [][][]int{{{0, 1}}, {{0, 0, 2}}, {{0, 1, 6}}, {{0, 2, 4}, {0, 3, 5}}, {{1, 2, 3}, {0, 1, 2}}, {{0, 3, 3}}} {
		if _, err := expandRustFeedbackPairRuns(5, runs); err == nil {
			t.Fatalf("accepted %v", runs)
		}
	}
	if got, err := expandRustFeedbackPairRuns(0, nil); err != nil || len(got) != 0 {
		t.Fatalf("empty: %v %v", got, err)
	}
}
