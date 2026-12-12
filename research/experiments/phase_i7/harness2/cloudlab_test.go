package harness2

import "testing"

func TestCloudlabCellIdentity(t *testing.T) {
	zero, twenty := 0, 20
	good := Spec{Block: "X1", Cell: "CA_r04_d0020_inline", Arm: "A", ReaderConcurrency: 4, WriterConcurrency: 1,
		ReaderDelayUs: &twenty, WriterValidationDelayUs: &zero, InlineFlushCheck: true, ReadPath: "block", PhaseStats: true}
	if !good.IsCloudlabCell() {
		t.Fatal("planned cell rejected")
	}
	for name, edit := range map[string]func(*Spec){
		"arm B":            func(s *Spec) { s.Arm = "B" },
		"shared delay":     func(s *Spec) { s.ReadIODelayUs = 20 },
		"validation delay": func(s *Spec) { s.WriterValidationDelayUs = &twenty },
		"absent split":     func(s *Spec) { s.WriterValidationDelayUs = nil },
		"wrong path":       func(s *Spec) { s.InlineFlushCheck = false },
		"no stats":         func(s *Spec) { s.PhaseStats = false },
		"readers":          func(s *Spec) { s.ReaderConcurrency = 16 },
		"unknown id":       func(s *Spec) { s.Cell = "CA_r04_d0021_inline" },
		"compaction":       func(s *Spec) { s.CompactionTriggerMs = 100 },
	} {
		s := good
		edit(&s)
		if s.IsCloudlabCell() {
			t.Errorf("%s accepted", name)
		}
	}
	if n := len(cloudlabCells); n != 16+12+8+4 {
		t.Fatalf("%d cells", n)
	}
}
