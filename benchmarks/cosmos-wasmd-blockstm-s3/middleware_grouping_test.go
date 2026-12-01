package main

import (
	"reflect"
	"testing"
)

func TestMiddlewareGrouping(t *testing.T) {
	cases := []struct {
		name              string
		input             [][]string
		components, pairs int
		edges             [][2]int
	}{
		{"empty", nil, 0, 0, nil},
		{"independent", [][]string{{"a"}, {"b"}, {"c"}}, 3, 0, nil},
		{"same contract", [][]string{{"a"}, {"a"}, {"a"}}, 1, 3, [][2]int{{0, 1}, {1, 2}}},
		{"late transitive bridge", [][]string{{"a"}, {"b"}, {"a", "b"}, {"c"}}, 2, 3, [][2]int{{0, 1}, {1, 2}}},
		{"unknown", [][]string{{"a"}, nil, {"c"}}, 1, 3, [][2]int{{0, 1}, {1, 2}}},
		{"repeated target", [][]string{{"a", "a"}, {"b"}, {"a"}}, 2, 1, [][2]int{{0, 2}}},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			g, e, n, p := middlewareContractGroups(c.input)
			if len(g) != len(c.input) || n != c.components || p != c.pairs || !reflect.DeepEqual(e, c.edges) {
				t.Fatalf("got groups %v edges %v components %d pairs %d", g, e, n, p)
			}
		})
	}
}
