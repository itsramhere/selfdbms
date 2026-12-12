package harness2

import (
	"encoding/json"
	"math"
	"strings"
	"testing"
)

func TestWriterScalingSpec(t *testing.T) {
	base := miniSpec(t, "X1", "scale", "A")
	base.WalSync = true
	for _, tc := range []struct {
		name string
		edit func(*Spec)
		ok   bool
	}{
		{"disjoint one writer", func(s *Spec) { s.WriteKeyDomain = WriteKeyDisjoint }, true},
		{"disjoint eight writers", func(s *Spec) { s.WriteKeyDomain, s.WriterConcurrency = WriteKeyDisjoint, 8 }, true},
		{"disjoint nine writers", func(s *Spec) { s.WriteKeyDomain, s.WriterConcurrency = WriteKeyDisjoint, 9 }, false},
		{"shared keys, two writers", func(s *Spec) { s.WriterConcurrency = 2 }, false},
		{"adhoc shared keys, two writers", func(s *Spec) { s.Cell, s.WorkloadID, s.WriterConcurrency = "ADHOC", "X-adhoc", 2 }, true},
		{"disjoint on X2", func(s *Spec) { s.Block, s.WriteKeyDomain, s.PublicationMode = "X2", WriteKeyDisjoint, "none" }, false},
		{"shadow on X1 stays rejected", func(s *Spec) { s.WriteKeyDomain = "shadow" }, false},
		{"disjoint paced X4", func(s *Spec) { s.Block, s.WriteKeyDomain, s.PacedWriteRatePerSec = "X4", WriteKeyDisjoint, 100 }, true},
	} {
		s := base
		tc.edit(&s)
		if _, err := s.ResolveMode(); (err == nil) != tc.ok {
			t.Errorf("%s: err=%v, want ok=%v", tc.name, err, tc.ok)
		}
	}
}

func TestDisjointKeySuffixes(t *testing.T) {
	s := Spec{WriteKeyDomain: WriteKeyDisjoint}
	seen := map[string]bool{}
	for w := 0; w < maxScalingWriters; w++ {
		suffix := writeKeySuffix(s, w)
		if suffix == "" || seen[suffix] {
			t.Fatalf("writer %d suffix %q not unique", w, suffix)
		}
		seen[suffix] = true
	}
	if writeKeySuffix(Spec{}, 3) != "" || writeKeySuffix(Spec{WriteKeyDomain: "shadow"}, 3) != "x" {
		t.Fatal("existing domains changed")
	}
}

// Four free-running writers on disjoint keys: no conflicts, no reads of written
// keys, and per-writer counts that add up to the trial totals.
func TestDisjointWritersEndToEnd(t *testing.T) {
	if testing.Short() {
		t.Skip("real-time window")
	}
	for _, arm := range []string{"A", "AMIN"} {
		t.Run(arm, func(t *testing.T) {
			s := miniSpec(t, "X1", "scale", arm)
			s.WalSync, s.InstrumentSync, s.PhaseStats = false, true, true
			s.DiagTrace = true // permits wal_sync=false in a unit fixture
			s.WriteKeyDomain, s.WriterConcurrency, s.TargetReadHitRatio = WriteKeyDisjoint, 4, 1
			res, err := Run(s, testEnv(), "unit-test")
			if err != nil || res.Status != "SUCCESS" {
				t.Fatalf("%v %+v", err, res)
			}
			if res.Operations.ErrorOpsCount != 0 || res.Operations.WriteConflictAborts != nil {
				t.Fatalf("errors with disjoint keys: %+v", res.Operations)
			}
			if res.LSMDiagnostics.MeasuredMemtableReads != 0 {
				t.Fatalf("a read hit a written key: %d memtable reads", res.LSMDiagnostics.MeasuredMemtableReads)
			}
			if len(res.PerWriter) != 4 || res.Coupling == nil || res.Coupling.Writers != 4 {
				t.Fatalf("per-writer report: %+v %+v", res.PerWriter, res.Coupling)
			}
			var sum int64
			for w, ws := range res.PerWriter {
				if ws.Worker != w || ws.CompletedInWindow == 0 || ws.CommitLockHold == nil || ws.AcquisitionsPerCommit < 1 {
					t.Fatalf("writer %d: %+v", w, ws)
				}
				sum += ws.CompletedInWindow
			}
			if sum != res.Operations.WriteOpsCompletedInWindow {
				t.Fatalf("per-writer commits %d, total %d", sum, res.Operations.WriteOpsCompletedInWindow)
			}
			c := res.Coupling
			want := res.Throughput.ReadOpsPerSec / (float64(s.ReaderConcurrency) * res.Throughput.WriteOpsPerSec)
			if math.Abs(c.Q-want) > 1e-9*want || c.K < 1 || math.Abs(c.QPerAcquisition*c.K-c.Q) > 1e-9*c.Q {
				t.Fatalf("coupling %+v, want q=%v", c, want)
			}
		})
	}
}

// Shared keys in an adhoc trial: conflicts are counted, not engine faults.
func TestAdhocSharedKeyWritersCountConflicts(t *testing.T) {
	if testing.Short() {
		t.Skip("real-time window")
	}
	s := miniSpec(t, "X1", "ADHOC", "AMIN")
	s.WorkloadID, s.WalSync, s.DiagTrace, s.InstrumentSync = "X-adhoc", false, true, true
	s.WriterConcurrency, s.KeyspaceCardinality, s.InitialKeysPerSSTable = 4, 8, 4
	res, err := Run(s, testEnv(), "unit-test")
	if err != nil || res.Status != "SUCCESS" {
		t.Fatalf("%v %+v", err, res)
	}
	if res.Operations.WriteConflictAborts == nil || *res.Operations.WriteConflictAborts != res.Operations.ErrorOpsCount {
		t.Fatalf("conflicts not accounted: %+v", res.Operations)
	}
	var aborts int64
	for _, ws := range res.PerWriter {
		aborts += ws.ConflictAborts
	}
	if aborts != *res.Operations.WriteConflictAborts {
		t.Fatalf("per-writer aborts %d, total %d", aborts, *res.Operations.WriteConflictAborts)
	}
}

// Trials that do not ask for the new blocks keep their earlier result shape.
func TestPerWriterReportIsOptIn(t *testing.T) {
	if testing.Short() {
		t.Skip("real-time window")
	}
	s := miniSpec(t, "X1", "plain", "A")
	s.WalSync, s.DiagTrace, s.InstrumentSync = false, true, true
	res, err := Run(s, testEnv(), "unit-test")
	if err != nil || res.Status != "SUCCESS" {
		t.Fatalf("%v %+v", err, res)
	}
	b, _ := json.Marshal(res)
	if strings.Contains(string(b), `"per_writer"`) || strings.Contains(string(b), `"coupling"`) {
		t.Fatalf("unrequested per-writer blocks in %s", b)
	}
}
