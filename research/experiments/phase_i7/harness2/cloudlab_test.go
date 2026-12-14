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
	if n := len(cloudlabCells); n != 16+12+8+4+12 {
		t.Fatalf("%d cells", n)
	}
}

// X-clident-v1: the lock policy is part of the cell identity, and the commit
// hold delay is never part of a CloudLab cell.
func TestCloudlabIdentCells(t *testing.T) {
	zero, twenty := 0, 20
	pf := Spec{Block: "X1", Cell: "CI_r04_d0020_phasefair", Arm: "A", ReaderConcurrency: 4, WriterConcurrency: 1,
		ReaderDelayUs: &twenty, WriterValidationDelayUs: &zero, ReadPath: "block", TracePhases: true,
		TraceRing: cloudlabTraceRing, LockPolicy: "phasefair"}
	if !pf.IsCloudlabCell() {
		t.Fatal("planned phase-fair cell rejected")
	}
	for name, edit := range map[string]func(*Spec){
		"go policy in phasefair cell": func(s *Spec) { s.LockPolicy = "" },
		"readerpref":                  func(s *Spec) { s.LockPolicy = "readerpref" },
		"go cell with phasefair":      func(s *Spec) { s.Cell = "CI_r04_d0020_go" },
		"untraced":                    func(s *Spec) { s.TracePhases = false },
		"commit hold delay":           func(s *Spec) { s.CommitHoldDelayUs = 100 },
	} {
		s := pf
		edit(&s)
		if s.IsCloudlabCell() {
			t.Errorf("%s accepted", name)
		}
	}
	g := pf
	g.Cell, g.LockPolicy = "CI_r04_d0020_go", ""
	if !g.IsCloudlabCell() {
		t.Fatal("planned go cell rejected")
	}
}

func TestMemholdCellIdentity(t *testing.T) {
	ids := MemholdCellIDs()
	if len(ids) != 20 || ids[0] != "MH_w0183_same_d0000" || ids[19] != "MH_w0732_shadow_sync" {
		t.Fatalf("ids %v", ids)
	}
	good := Spec{Block: "X4", Cell: "MH_w0183_shadow_d1640", Arm: "B", WriterConcurrency: 1,
		PacedWriteRatePerSec: 183, WriteKeyDomain: "shadow", CommitHoldDelayUs: 1640}
	if !good.IsMemholdCell() {
		t.Fatal("planned cell rejected")
	}
	for name, edit := range map[string]func(*Spec){
		"arm A":       func(s *Spec) { s.Arm = "A" },
		"wal sync":    func(s *Spec) { s.WalSync = true },
		"wrong delay": func(s *Spec) { s.CommitHoldDelayUs = 820 },
		"wrong rate":  func(s *Spec) { s.PacedWriteRatePerSec = 732 },
		"same domain": func(s *Spec) { s.WriteKeyDomain = "" },
		"block X1":    func(s *Spec) { s.Block = "X1" },
		"unknown id":  func(s *Spec) { s.Cell = "MH_w0183_shadow_d1641" },
	} {
		s := good
		edit(&s)
		if s.IsMemholdCell() {
			t.Errorf("%s accepted", name)
		}
	}
	sync := Spec{Block: "X4", Cell: "MH_w0732_same_sync", Arm: "B", WriterConcurrency: 1, PacedWriteRatePerSec: 732, WalSync: true}
	if !sync.IsMemholdCell() {
		t.Fatal("planned sync cell rejected")
	}
	sync.CommitHoldDelayUs = 205
	if sync.IsMemholdCell() {
		t.Fatal("sync cell accepted a delay")
	}
}
