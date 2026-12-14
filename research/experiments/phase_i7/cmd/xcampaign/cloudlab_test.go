package main

import (
	"io"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"owndbms/research/experiments/phase_i7/harness2"
)

func TestCloudlabPlans(t *testing.T) {
	want := map[string]int{"X-clcoupling-v1": 320, "X-cltrace-v1": 360, "X-clwriters-v1": 160, "X-clnvme-v1": 80, "X-clident-v1": 360}
	for _, d := range cloudlabDesigns {
		t.Run(d.design, func(t *testing.T) {
			p := makeCloudlabPlan(d, d.master, settledPauseMs)
			if p.CampaignID != d.campaign || len(p.Trials) != want[d.campaign] || len(p.Cells) != len(d.entries)*len(d.treatments) {
				t.Fatalf("%s: %d trials, %d cells", d.campaign, len(p.Trials), len(p.Cells))
			}
			if !reflect.DeepEqual(p, makeCloudlabPlan(d, d.master, settledPauseMs)) || reflect.DeepEqual(p, makeCloudlabPlan(d, d.master+1, settledPauseMs)) {
				t.Fatal("determinism/seed sensitivity")
			}
			if q := makeCloudlabPlan(d, d.master, 5000); q.SettleMs != 5000 || !reflect.DeepEqual(q.Trials, p.Trials) {
				t.Fatal("pause must change only settle_ms")
			}
			checkEntryPlan(t, p, d.entries, d.rounds, len(d.treatments))
			for _, s := range p.Trials {
				if !s.IsCloudlabCell() || s.Block != "X1" || !s.WalSync || !s.InstrumentSync {
					t.Fatalf("not a planned CloudLab cell: %+v", s)
				}
			}
		})
	}
}

func TestCloudlabSettleFlagIsScoped(t *testing.T) {
	runner := filepath.Join(t.TempDir(), "runner")
	if err := os.WriteFile(runner, []byte("x"), 0o755); err != nil {
		t.Fatal(err)
	}
	o := options{runner: runner, out: t.TempDir(), design: "lowdose", settleMs: 5000, timeout: 1}
	if err := run(t.Context(), o, io.Discard); err == nil || !strings.Contains(err.Error(), "settle-ms applies to CloudLab designs only") {
		t.Fatalf("frozen design accepted -settle-ms: %v", err)
	}
}

// Every planned cell runs through the harness. Unit fixture only: 200 ms
// windows, and only success and the presence of outputs are checked.
func TestCloudlabCellsRun(t *testing.T) {
	if testing.Short() {
		t.Skip("real-time windows")
	}
	for _, d := range cloudlabDesigns {
		for _, c := range makeCloudlabPlan(d, d.master, 0).Cells {
			s := c.Spec
			s.TrialID, s.Arm, s.Seed, s.Triplet = "unit_"+c.ID, "AMIN", 1, 1
			s.WarmupDurationMs, s.MeasurementDurationMs, s.CooldownDurationMs = 50, 200, 0
			s.DataDir = filepath.Join(t.TempDir(), "d")
			res, err := harness2.Run(s, harness2.Environment{}, "unit-test")
			if err != nil || res.Status != "SUCCESS" {
				t.Fatalf("%s: %v %+v", c.ID, err, res)
			}
			if res.LatencyWrite == nil || (s.PhaseStats && res.PhaseStats == nil) || (s.TracePhases && res.PhaseTrace == nil) {
				t.Fatalf("%s: missing outputs", c.ID)
			}
			if s.PhaseStats && (len(res.PerWriter) != s.WriterConcurrency || res.PerWriter[0].LatencyWrite == nil || res.Coupling == nil) {
				t.Fatalf("%s: per-writer report %+v", c.ID, res.PerWriter)
			}
		}
	}
}
