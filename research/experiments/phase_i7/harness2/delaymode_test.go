package harness2

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestReadDelayMode(t *testing.T) {
	s := Spec{Block: "X1", Cell: "DM_r04_d2000_spin", Arm: "A", ReaderConcurrency: 4,
		WriterConcurrency: 1, ReadIODelayUs: 2000, ReadDelayMode: "spin", WalSync: true}
	if mode, err := s.ResolveMode(); err != nil || mode != ModeClosedLoop || !s.IsDelaymodeCell() {
		t.Fatalf("spin: mode=%v err=%v", mode, err)
	}
	for _, edit := range []func(*Spec){
		func(s *Spec) { s.ReadDelayMode = "sleep" },
		func(s *Spec) { s.ReadDelayMode = "SPIN" },
		func(s *Spec) { s.Block = "X4" },
		func(s *Spec) { s.Block = "X2" },
		func(s *Spec) { s.Block = "E1" },
		func(s *Spec) { s.ReadIODelayUs = 999 },
		func(s *Spec) { s.ReadIODelayUs = 200 },
		func(s *Spec) { s.Cell = "X1_r04_d2000" },
		func(s *Spec) { s.ReadPath = "legacy_scan" },
		func(s *Spec) { s.ReadPath = "direct" },
	} {
		bad := s
		edit(&bad)
		if _, err := bad.ResolveMode(); err == nil {
			t.Fatalf("accepted %+v", bad)
		}
	}
	s.ReadIODelayUs = 1000
	if _, err := s.ResolveMode(); err != nil {
		t.Fatal(err)
	}
	s.ReadDelayMode = ""
	b, err := json.Marshal(s)
	if err != nil || strings.Contains(string(b), "read_delay_mode") {
		t.Fatalf("empty mode must be omitted: %s %v", b, err)
	}
}

func TestNewCampaignOutcomeScope(t *testing.T) {
	for _, s := range []Spec{
		{Block: "X1", Cell: "LD_r04_d0020_inline", Arm: "A", ReaderConcurrency: 4, WriterConcurrency: 1, ReadIODelayUs: 20, InlineFlushCheck: true},
		{Block: "X1", Cell: "DM_r16_d2000_sleep", Arm: "AMIN", ReaderConcurrency: 16, WriterConcurrency: 1, ReadIODelayUs: 2000},
	} {
		matches := func(s Spec) bool { return s.IsLowdoseCell() || s.IsDelaymodeCell() }
		if !matches(s) {
			t.Fatal("unrecognized cell")
		}
		for _, edit := range []func(*Spec){
			func(s *Spec) { s.Block = "X3" }, func(s *Spec) { s.Cell = "X1_r04_d0020" },
			func(s *Spec) { s.Arm = "B" }, func(s *Spec) { s.ReaderConcurrency = 8 },
			func(s *Spec) { s.WriterConcurrency = 2 }, func(s *Spec) { s.ReadDelayMode = "spin" },
			func(s *Spec) { s.InlineFlushCheck = !s.InlineFlushCheck },
		} {
			bad := s
			edit(&bad)
			if matches(bad) {
				t.Fatalf("scope too broad: %+v", bad)
			}
		}
	}
}

// Miniature fixtures exercise Run's option wiring and result recording without
// invoking the campaign driver or using campaign measurement durations.
func TestNewCampaignRunWriteLatencyRecording(t *testing.T) {
	for _, tc := range []struct {
		cell, arm, delayMode string
		delayUs              int
		inline               bool
	}{
		{"LD_r04_d0020_inline", "A", "", 20, true},
		{"DM_r04_d2000_spin", "A", "spin", 2000, false},
		{"DM_r04_d2000_sleep", "AMIN", "", 2000, false},
	} {
		t.Run(tc.cell+"/"+tc.arm, func(t *testing.T) {
			s := miniSpec(t, "X1", tc.cell, tc.arm)
			s.ReaderConcurrency = 4
			s.ReadPath, s.ReadIODelayUs, s.ReadDelayMode = "block", tc.delayUs, tc.delayMode
			s.InlineFlushCheck, s.WalSync, s.InstrumentSync = tc.inline, true, true
			res, err := Run(s, testEnv(), "test")
			if err != nil {
				t.Fatal(err)
			}
			if res.Status != "SUCCESS" {
				t.Fatalf("status=%s: %s", res.Status, res.Error)
			}
			if res.Config.ReadDelayMode != tc.delayMode || res.Config.InlineFlushCheck != tc.inline || res.Config.ReadIODelayUs != tc.delayUs {
				t.Fatalf("treatment lost in result config: %+v", res.Config)
			}
			if res.Operations.WriteOpsCompleted == 0 || res.Operations.WriteOpsCompletedInWindow == 0 {
				t.Fatalf("no in-window write completed: %+v", res.Operations)
			}
			if res.LatencyWrite == nil || res.LatencyWriteLate == nil {
				t.Fatal("write latency stats missing")
			}
			if res.LatencyWrite.Count != res.Operations.WriteOpsCompletedInWindow || res.LatencyWriteLate.Count != res.Operations.WriteOpsCompletedLate {
				t.Fatalf("write samples do not match completions: in-window=%+v late=%+v", res.LatencyWrite, res.LatencyWriteLate)
			}
			encoded, err := json.Marshal(res)
			if err != nil {
				t.Fatal(err)
			}
			var fields map[string]json.RawMessage
			if err := json.Unmarshal(encoded, &fields); err != nil {
				t.Fatal(err)
			}
			if fields["latency_write_nanos"] == nil {
				t.Fatal("write latency stats absent from result JSON")
			}
		})
	}
}
