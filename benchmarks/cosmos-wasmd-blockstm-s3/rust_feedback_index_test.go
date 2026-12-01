package main

import (
	"math/rand"
	"reflect"
	"testing"
)

func TestMiddlewareIndexedConflictKindsDifferential(t *testing.T) {
	rng := rand.New(rand.NewSource(42))
	for iteration := 0; iteration < 100; iteration++ {
		trackers := make([]*accessTracker, 30)
		for i := range trackers {
			if rng.Intn(10) == 0 {
				continue
			}
			tr := newAccessTracker(nil)
			trackers[i] = tr
			for k := 0; k < 10; k++ {
				store := storeID(rng.Intn(3))
				key := []byte{byte(rng.Intn(25))}
				switch rng.Intn(4) {
				case 0:
					tr.read(store, key)
				case 1:
					tr.write(store, key)
				case 2:
					tr.readRange(store, key, []byte{key[0] + 3})
				case 3:
					tr.readID(accessID(123))
					tr.writes.addLocation(accessID(123), writeLocation{store: store, key: key})
				}
			}
		}
		// Explicit fingerprint collision and a range that matches only the colliding raw key.
		trackers[0] = newAccessTracker(nil)
		trackers[1] = newAccessTracker(nil)
		trackers[0].writes.addLocation(777, writeLocation{store: 3, key: []byte("a")})
		trackers[0].writes.addLocation(777, writeLocation{store: 4, key: []byte("z")})
		trackers[1].readRange(4, []byte("z"), nil)
		trackers[1].readID(777)
		bits := rustIndexedConflictKinds(trackers)
		for i, a := range trackers {
			if a == nil {
				continue
			}
			for j := i + 1; j < len(trackers); j++ {
				b := trackers[j]
				if b == nil {
					continue
				}
				if got, want := bits[i*len(trackers)+j], rustConflictKinds(a, b); got != want {
					t.Fatalf("iteration %d pair %d,%d: got %d want %d", iteration, i, j, got, want)
				}
			}
		}
	}
}

func TestMiddlewareSparseFeedbackRetainsMissesAndCandidateNegatives(t *testing.T) {
	t.Setenv("BEACON_LEGACY_PROFILE_FEEDBACK", "0")
	t.Setenv("BEACON_VERIFY_SPARSE_FEEDBACK", "1")
	trackers := make([]*accessTracker, 5)
	for i := range trackers {
		trackers[i] = newAccessTracker(nil)
	}
	trackers[0].write(1, []byte("x"))
	trackers[4].read(1, []byte("x")) // missed candidate, must retain
	plan := rustPlanResponse{TransactionCount: 5, StaticCandidatePairRuns: [][]int{{0, 1, 2}}, StaticCandidateGroups: [][]int{{1, 2, 3}}}
	for i := 0; i < 5; i++ {
		for j := i + 1; j < 5; j++ {
			plan.FeedbackPairs = append(plan.FeedbackPairs, rustPlanPair{Left: i, Right: j})
		}
	}
	include := func(i, j int) bool { return true }
	got := rustProfileFeedbackObservations(trackers, plan, "pre_execution", include)
	want := []rustPairObservation{{Left: 0, Right: 1, Source: "pre_execution"}, {Left: 0, Right: 4, ConflictKinds: conflictWriteRead, Conflict: true, Source: "pre_execution"}, {Left: 1, Right: 2, Source: "pre_execution"}, {Left: 1, Right: 3, Source: "pre_execution"}, {Left: 2, Right: 3, Source: "pre_execution"}}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("got %#v want %#v", got, want)
	}
	got = rustProfileFeedbackObservations(trackers, plan, "replay", func(i, j int) bool { return i == 4 || j == 4 })
	if len(got) != 1 || !got[0].Conflict || got[0].Right != 4 {
		t.Fatalf("replay filter: %#v", got)
	}
	// Legacy protocol or bad mask must retain all original observations.
	t.Setenv("BEACON_VERIFY_SPARSE_FEEDBACK", "0")
	plan.StaticCandidatePairRuns = nil
	if got := rustProfileFeedbackObservations(trackers, plan, "pre_execution", include); len(got) != 10 {
		t.Fatalf("legacy fallback returned %d observations", len(got))
	}
	plan.StaticCandidatePairRuns = [][]int{{0, 0, 6}}
	if got := rustProfileFeedbackObservations(trackers, plan, "pre_execution", include); len(got) != 10 {
		t.Fatalf("invalid mask fallback returned %d observations", len(got))
	}
}
