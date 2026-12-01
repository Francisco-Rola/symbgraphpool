package main

import "os"

// Bound the dense scratch matrices to 4 MiB each. Larger candidate sets use
// the existing exact pairwise implementation rather than risking O(n^2) memory.
const maxIndexedFeedbackTransactions = 2048

// Concrete conflict bits are computed from inverted point-key indexes, plus
// exact half-open range checks. Fingerprint collisions are treated conservatively
// exactly as rustConflictKinds does. No access history is inferred from the DAG.
func rustIndexedConflictKinds(trackers []*accessTracker) []uint8 {
	n := len(trackers)
	bits := make([]uint8, n*n)
	readers := make(map[accessID][]int)
	writers := make(map[accessID][]int)
	type indexedWrite struct {
		tx  int
		key []byte
	}
	locations := make(map[storeID][]indexedWrite)
	hasRanges := false
	for _, t := range trackers {
		if t != nil && len(t.ranges) != 0 {
			hasRanges = true
			break
		}
	}
	for j, t := range trackers {
		if t == nil {
			continue
		}
		for id := range t.reads {
			for _, i := range writers[id] {
				bits[i*n+j] |= conflictWriteRead
			}
		}
		writeID := func(id accessID) {
			for _, i := range readers[id] {
				bits[i*n+j] |= conflictReadWrite
			}
			for _, i := range writers[id] {
				bits[i*n+j] |= conflictWriteWrite
			}
			writers[id] = append(writers[id], j)
		}
		for id, loc := range t.writes.exact {
			writeID(id)
			if hasRanges {
				locations[loc.store] = append(locations[loc.store], indexedWrite{j, loc.key})
			}
		}
		for id, collisions := range t.writes.collisions {
			if _, exists := t.writes.exact[id]; !exists {
				writeID(id)
			}
			if hasRanges {
				for _, loc := range collisions {
					locations[loc.store] = append(locations[loc.store], indexedWrite{j, loc.key})
				}
			}
		}
		for id := range t.reads {
			readers[id] = append(readers[id], j)
		}
	}
	for i, t := range trackers {
		if t == nil {
			continue
		}
		for _, r := range t.ranges {
			for _, w := range locations[r.store] {
				if i == w.tx || !keyInRange(w.key, r.start, r.end) {
					continue
				}
				if i < w.tx {
					bits[i*n+w.tx] |= conflictReadWrite
				} else {
					bits[w.tx*n+i] |= conflictWriteRead
				}
			}
		}
	}
	return bits
}

// An absent or invalid static-candidate mask falls back to the original path.
// Empty-but-present is a valid mask (no static candidates).
func rustStaticFeedbackMask(n int, runs, groups [][]int) ([]bool, bool) {
	if runs == nil || n < 0 || n > maxIndexedFeedbackTransactions {
		return nil, false
	}
	mask := make([]bool, n*n)
	for _, run := range runs {
		if len(run) != 3 || run[0] < 0 || run[0] >= n || run[1] <= run[0] || run[1] >= run[2] || run[2] > n {
			return nil, false
		}
		for j := run[1]; j < run[2]; j++ {
			mask[run[0]*n+j] = true
		}
	}
	for _, group := range groups {
		for k, i := range group {
			if i < 0 || i >= n || (k > 0 && i <= group[k-1]) {
				return nil, false
			}
			for _, j := range group[:k] {
				mask[j*n+i] = true
			}
		}
	}
	return mask, true
}

func rustProfileFeedbackObservations(trackers []*accessTracker, plan rustPlanResponse, source string, include func(i, j int) bool) []rustPairObservation {
	n := len(trackers)
	if os.Getenv("BEACON_LEGACY_PROFILE_FEEDBACK") == "1" || n != plan.TransactionCount {
		return rustPairObservationsForPlanPairs(trackers, plan.FeedbackPairs, source, include)
	}
	mask, ok := rustStaticFeedbackMask(n, plan.StaticCandidatePairRuns, plan.StaticCandidateGroups)
	if !ok {
		if os.Getenv("BEACON_VERIFY_SPARSE_FEEDBACK") == "1" && n <= maxIndexedFeedbackTransactions {
			panic("sparse feedback candidate mask absent or invalid; rebuild Rust FFI")
		}
		return rustPairObservationsForPlanPairs(trackers, plan.FeedbackPairs, source, include)
	}
	// An empty replay filter should not rebuild a concrete access index.
	hasPair := false
	for _, pair := range plan.FeedbackPairs {
		i, j := pair.Left, pair.Right
		if i >= 0 && i < j && j < n && trackers[i] != nil && trackers[j] != nil && include(i, j) {
			hasPair = true
			break
		}
	}
	if !hasPair {
		return nil
	}
	bits := rustIndexedConflictKinds(trackers)
	// Preserve the original pair order, scope, and conflict bits. Keep every
	// positive (including candidate misses) and every potentially useful negative.
	// Rust still applies its original per-profile-edge attribution and weighting.
	var out []rustPairObservation
	for _, pair := range plan.FeedbackPairs {
		i, j := pair.Left, pair.Right
		if i < 0 || i >= j || j >= n || trackers[i] == nil || trackers[j] == nil || !include(i, j) {
			continue
		}
		k := bits[i*n+j]
		if k == 0 && !mask[i*n+j] {
			continue
		}
		out = append(out, rustPairObservation{Left: i, Right: j, ConflictKinds: k, Conflict: k != 0, Source: source})
	}
	// Optional diagnostic: compare the full original pairwise observations
	// against the indexed path on the very same traces, before learning.
	if os.Getenv("BEACON_VERIFY_SPARSE_FEEDBACK") == "1" {
		legacy := rustPairObservationsForPlanPairs(trackers, plan.FeedbackPairs, source, include)
		k := 0
		for _, obs := range legacy {
			if !obs.Conflict && !mask[obs.Left*n+obs.Right] {
				continue
			}
			if k >= len(out) || out[k] != obs {
				panic("sparse feedback differs from pairwise reference")
			}
			k++
		}
		if k != len(out) {
			panic("sparse feedback emitted extra observations")
		}
	}
	return out
}
