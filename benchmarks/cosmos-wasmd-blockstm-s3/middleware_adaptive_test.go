package main

import "testing"

func TestMiddlewareAdaptiveColdStart(t *testing.T) {
	var s middlewareStrategySelector
	m, _ := s.choose(8, 384)
	if m != middlewareGroupArm {
		t.Fatal(m)
	}
	s.observe(m, 384, 120000)
	m, _ = s.choose(8, 384)
	if m != middlewareSymbolicArm {
		t.Fatal(m)
	}
	s.observe(m, 384, 60000)
	m, _ = s.choose(8, 384)
	if m != middlewareSymbolicArm {
		t.Fatal(m)
	}
}
func TestMiddlewareAdaptiveGroupFallbackAndProbe(t *testing.T) {
	var s middlewareStrategySelector
	for i := 1; i <= 18; i++ {
		m, reason := s.choose(8, 384)
		if i == 2 || i == 10 || i == 18 {
			if m != middlewareSymbolicArm {
				t.Fatalf("block %d: %s (%s)", i, m, reason)
			}
			s.observe(m, 384, 200000)
		} else {
			if m != middlewareGroupArm {
				t.Fatalf("block %d: %s (%s)", i, m, reason)
			}
			s.observe(m, 384, 100000)
		}
	}
}
func TestMiddlewareAdaptiveSymbolicWinnerAndGroupProbe(t *testing.T) {
	var s middlewareStrategySelector
	for i := 1; i <= 17; i++ {
		m, reason := s.choose(8, 384)
		if i == 1 || i == 9 || i == 17 {
			if m != middlewareGroupArm {
				t.Fatalf("block %d: %s (%s)", i, m, reason)
			}
			s.observe(m, 384, 200000)
		} else {
			if m != middlewareSymbolicArm {
				t.Fatalf("block %d: %s (%s)", i, m, reason)
			}
			s.observe(m, 384, 100000)
		}
	}
}
func TestMiddlewareAdaptiveNormalizationAndMargin(t *testing.T) {
	var s middlewareStrategySelector
	s.observe(middlewareGroupArm, 100, 100000)
	s.observe(middlewareSymbolicArm, 200, 194000)
	m, _ := s.choose(8, 384)
	if m != middlewareGroupArm {
		t.Fatal("prefer groups unless predicted gain exceeds margin", m)
	}
	s.observe(middlewareSymbolicArm, 100, 50000)
	m, _ = s.choose(8, 384)
	if m != middlewareSymbolicArm {
		t.Fatal(m)
	}
}
func TestMiddlewareAdaptiveNoParallelCapacity(t *testing.T) {
	var s middlewareStrategySelector
	for _, v := range [][2]int{{1, 384}, {8, 1}, {8, 0}} {
		m, _ := s.choose(v[0], v[1])
		if m != middlewareGroupArm {
			t.Fatal(m)
		}
	}
}
