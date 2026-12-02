package main

import (
	"context"
	"fmt"
	"testing"
)

// The benchmark owns the bridge on one goroutine. Planning must not replace
// LastPlan while the previous update still refers to it.
type middlewareDeferredFakeFFI struct{ plans int }

func (f *middlewareDeferredFakeFFI) plan(rustPlanRequest) (rustPlanResponse, error) {
	f.plans++
	return rustPlanResponse{}, nil
}
func (f *middlewareDeferredFakeFFI) feedback(rustFeedbackRequest) (rustFeedbackResponse, error) {
	return rustFeedbackResponse{}, nil
}
func (f *middlewareDeferredFakeFFI) close() {}

func TestMiddlewareDeferredFeedbackLifecycle(t *testing.T) {
	ffi := &middlewareDeferredFakeFFI{}
	bridge := &RustSymbGraphBridge{ffi: ffi, feedbackPending: true}
	calls := 0
	runner := &RustSymbGraphRunner{bridge: bridge, pendingFeedback: func(d *RustSymbGraphDiagnostics) error { calls++; d.FeedbackObservations = 7; return nil }}
	if _, err := bridge.Plan(ExecutionBlock{}, nil); err == nil || ffi.plans != 0 {
		t.Fatal("plan replaced pending feedback epoch")
	}
	if _, err := runner.Run(context.Background(), nil, nil, nil); err == nil {
		t.Fatal("runner accepted another block before update")
	}
	if calls != 0 {
		t.Fatal("feedback executed before completion hook")
	}
	if _, err := runner.CompleteDeferredFeedback(); err != nil {
		t.Fatal(err)
	}
	if calls != 1 || bridge.feedbackPending || runner.LastDiagnostics().FeedbackObservations != 7 {
		t.Fatal("feedback did not complete exactly once")
	}
	if _, err := runner.CompleteDeferredFeedback(); err == nil || calls != 1 {
		t.Fatal("double feedback accepted")
	}
}

func TestMiddlewareDeferredFeedbackFailure(t *testing.T) {
	bridge := &RustSymbGraphBridge{ffi: &middlewareDeferredFakeFFI{}, feedbackPending: true}
	runner := &RustSymbGraphRunner{bridge: bridge, pendingFeedback: func(*RustSymbGraphDiagnostics) error { return fmt.Errorf("injected feedback failure") }}
	if _, err := runner.CompleteDeferredFeedback(); err == nil || !bridge.feedbackPending {
		t.Fatal("failed update must block subsequent planning")
	}
	if _, err := bridge.Plan(ExecutionBlock{}, nil); err == nil {
		t.Fatal("plan after failed update")
	}
	if _, err := runner.CompleteDeferredFeedback(); err == nil {
		t.Fatal("failed update must not be replayed blindly")
	}
}
