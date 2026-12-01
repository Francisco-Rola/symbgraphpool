package main

// Experimental causal arm selector for the Wasmd adapter. All exploration
// blocks are executed normally and included in measured costs. No serial
// oracle, current-block execution result, or workload name is used to choose.
const (
	middlewareGroupArm      = "contract-reuse"
	middlewareSymbolicArm   = "symbolic"
	middlewareProbeInterval = 8
	middlewareCostAlpha     = 0.25
	middlewareMinGain       = 0.05
)

type middlewareArmHistory struct {
	costPerTx    float64
	lastBlock    int
	observations int
}

type middlewareStrategySelector struct {
	blocks          int
	group, symbolic middlewareArmHistory
}

func (s *middlewareStrategySelector) choose(workers, txCount int) (mode, reason string) {
	if workers <= 1 || txCount <= 1 {
		return middlewareGroupArm, "no_parallel_capacity"
	}
	if s.group.observations == 0 {
		return middlewareGroupArm, "initial_group_probe"
	}
	if s.symbolic.observations == 0 {
		return middlewareSymbolicArm, "initial_symbolic_probe"
	}
	// Periodically test a stale alternative, even after switching to groups.
	// The probe itself is not free: its entire elapsed cost is accounted for.
	next := s.blocks + 1
	if next-s.group.lastBlock >= middlewareProbeInterval {
		return middlewareGroupArm, "periodic_group_probe"
	}
	if next-s.symbolic.lastBlock >= middlewareProbeInterval {
		return middlewareSymbolicArm, "periodic_symbolic_probe"
	}
	if s.symbolic.costPerTx < s.group.costPerTx*(1-middlewareMinGain) {
		return middlewareSymbolicArm, "historical_symbolic_gain"
	}
	return middlewareGroupArm, "historical_group_preferred"
}

// Called only after successful execution of the selected arm. The wall time
// includes planning, speculation, reconciliation, and any adaptive feedback.
func (s *middlewareStrategySelector) observe(mode string, txCount int, elapsedNanos uint64) {
	if txCount <= 0 || elapsedNanos == 0 {
		return
	}
	var h *middlewareArmHistory
	switch mode {
	case middlewareGroupArm:
		h = &s.group
	case middlewareSymbolicArm:
		h = &s.symbolic
	default:
		return
	}
	s.blocks++
	cost := float64(elapsedNanos) / float64(txCount)
	if h.observations == 0 {
		h.costPerTx = cost
	} else {
		h.costPerTx = (1-middlewareCostAlpha)*h.costPerTx + middlewareCostAlpha*cost
	}
	h.observations++
	h.lastBlock = s.blocks
}
