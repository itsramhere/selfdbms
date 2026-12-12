package harness2

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestSplitDelaySpec(t *testing.T) {
	zero, some, negative := 0, 20, -1
	base := miniSpec(t, "X1", "split", "A")
	base.WalSync = true
	b, err := json.Marshal(base)
	if err != nil || strings.Contains(string(b), "reader_delay_us") || strings.Contains(string(b), "writer_validation_delay_us") {
		t.Fatalf("absent split delays changed the spec bytes: %s %v", b, err)
	}
	for _, tc := range []struct {
		name string
		edit func(*Spec)
		ok   bool
	}{
		{"reader", func(s *Spec) { s.ReaderDelayUs = &some }, true},
		{"explicit zero", func(s *Spec) { s.WriterValidationDelayUs = &zero }, true},
		{"negative", func(s *Spec) { s.ReaderDelayUs = &negative }, false},
		{"non-X block", func(s *Spec) { s.Block, s.ReaderDelayUs = "E1", &some }, false},
		{"direct reads", func(s *Spec) { s.ReadPath, s.ReaderDelayUs = "direct", &some }, false},
		{"direct reads, zero", func(s *Spec) { s.ReadPath, s.ReaderDelayUs = "direct", &zero }, true},
	} {
		s := base
		tc.edit(&s)
		if _, err := s.ResolveMode(); (err == nil) != tc.ok {
			t.Errorf("%s: err=%v, want ok=%v", tc.name, err, tc.ok)
		}
		if tc.ok {
			b, _ := json.Marshal(s)
			var back Spec
			if err := json.Unmarshal(b, &back); err != nil {
				t.Fatal(err)
			}
			if (back.ReaderDelayUs == nil) != (s.ReaderDelayUs == nil) || (back.WriterValidationDelayUs == nil) != (s.WriterValidationDelayUs == nil) {
				t.Errorf("%s: split delay lost in JSON: %s", tc.name, b)
			}
		}
	}
}

// End to end: a validation delay must slow the writer's lock hold, not reads.
func TestSplitDelayReachesEngine(t *testing.T) {
	if testing.Short() {
		t.Skip("real-time window")
	}
	slow, zero := 5000, 0
	for _, readerSlow := range []bool{true, false} {
		s := miniSpec(t, "X1", "split", "AMIN")
		s.WalSync, s.TargetReadHitRatio, s.ReaderConcurrency = true, 1, 1
		s.ReaderDelayUs, s.WriterValidationDelayUs = &zero, &slow
		if readerSlow {
			s.ReaderDelayUs, s.WriterValidationDelayUs = &slow, &zero
			s.WriterConcurrency = 0 // Keep every read on the SSTables.
		}
		res, err := Run(s, testEnv(), "test")
		if err != nil || res.Status != "SUCCESS" {
			t.Fatalf("%v %+v", err, res)
		}
		fastest := res.LatencyRead.MinNanos
		if readerSlow != (fastest >= 5_000_000) {
			t.Fatalf("reader delayed=%v but fastest read took %d ns", readerSlow, fastest)
		}
	}
}
