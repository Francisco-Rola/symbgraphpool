package main

// Implements SpecPool Algorithm 1's Union-Find grouping over supplied involved
// resources. An empty resource list or empty name means unknown: all groups merge.
// A chain encodes each component's canonical candidate order without a clique.
// This helper intentionally has no external dependencies and can be unit-tested
// without the SDK or Rust bridge.
func middlewareContractGroups(resources [][]string) (groups []int, edges [][2]int, components, pairs int) {
	n := len(resources)
	parent, size := make([]int, n), make([]int, n)
	groups = make([]int, n)
	for i := range parent {
		parent[i] = i
		size[i] = 1
	}
	var find func(int) int
	find = func(i int) int {
		if parent[i] != i {
			parent[i] = find(parent[i])
		}
		return parent[i]
	}
	union := func(a, b int) {
		a, b = find(a), find(b)
		if a == b {
			return
		}
		if size[a] < size[b] {
			a, b = b, a
		}
		parent[b] = a
		size[a] += size[b]
	}
	last := map[string]int{}
	unknown := false
	for i, keys := range resources {
		if len(keys) == 0 {
			unknown = true
		}
		for _, k := range keys {
			if k == "" {
				unknown = true
				continue
			}
			if j, ok := last[k]; ok {
				union(j, i)
			}
			last[k] = i
		}
	}
	if unknown {
		for i := 1; i < n; i++ {
			union(0, i)
		}
	}
	tails, counts := map[int]int{}, map[int]int{}
	for i := range resources {
		g := find(i)
		groups[i] = g
		pairs += counts[g]
		counts[g]++
		if prev, ok := tails[g]; ok {
			edges = append(edges, [2]int{prev, i})
		}
		tails[g] = i
	}
	return groups, edges, len(tails), pairs
}
