package harness2

import (
	"testing"
	"time"
)

// A saturated clock returns the same value forever, which turns every lock wait
// and hold into zero without any error.
func TestInstrumentationClockAdvances(t *testing.T) {
	base := Now()
	start, window := qpcElapsedNanos(), ElapsedNs(base)
	time.Sleep(20 * time.Millisecond)
	elapsed := qpcElapsedNanos() - start
	if elapsed < int64(10*time.Millisecond) {
		t.Fatalf("instrumentation clock advanced %d ns over a 20 ms sleep", elapsed)
	}
	if drift := elapsed - (ElapsedNs(base) - window); drift > int64(5*time.Millisecond) || drift < -int64(5*time.Millisecond) {
		t.Fatalf("instrumentation and window clocks disagree by %d ns", drift)
	}
}
