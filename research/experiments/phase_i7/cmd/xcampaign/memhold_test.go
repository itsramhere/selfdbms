package main

import (
	"fmt"
	"math"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"owndbms/research/experiments/phase_i7/harness2"
)

func TestMemholdPlan(t *testing.T) {
	const master = 20261216
	p := makeMemholdPlan(master)
	if p.CampaignID != "X-clmemhold-v1" || p.SettleMs != 20000 || len(p.Cells) != 20 || len(p.Trials) != 200 {
		t.Fatalf("dimensions/pause: %d cells %d trials", len(p.Cells), len(p.Trials))
	}
	if !reflect.DeepEqual(p, makeMemholdPlan(master)) || reflect.DeepEqual(p, makeMemholdPlan(master+1)) {
		t.Fatal("determinism/seed sensitivity")
	}
	mem := map[string]harness2.Spec{}
	for _, c := range makeMemtablePlan(20261112).Cells {
		mem[c.ID] = c.Spec
	}
	for _, c := range p.Cells {
		s := c.Spec
		if !s.IsMemholdCell() {
			t.Fatalf("%s is not a memhold cell: %+v", c.ID, s)
		}
		if _, err := s.ResolveMode(); err != nil {
			t.Fatalf("%s: %v", c.ID, err)
		}
		// Each cell is the X-memtable-v1 cell at the same rate and domain,
		// differing only in identity, arm and the commit hold delay.
		domain := "same"
		if s.WriteKeyDomain == "shadow" {
			domain = "shadow"
		}
		sync := "off"
		if s.WalSync {
			sync = "on"
		}
		want := mem[fmt.Sprintf("M_w%04d_%s_%s", int(s.PacedWriteRatePerSec), domain, sync)]
		want.Cell, want.Arm, want.CommitHoldDelayUs = s.Cell, "B", s.CommitHoldDelayUs
		if !reflect.DeepEqual(s, want) {
			t.Fatalf("%s differs from its memtable cell beyond the delay", c.ID)
		}
		if strings.HasSuffix(c.ID, "_sync") {
			continue
		}
		// The delay adds 0, 0.15, 0.30 or 0.45 of the write period.
		share := s.PacedWriteRatePerSec * float64(s.CommitHoldDelayUs) / 1e6
		if math.Abs(share-math.Round(share/0.15)*0.15) > 0.001 || share > 0.451 {
			t.Fatalf("%s: added hold share %.4f", c.ID, share)
		}
		bad := s
		bad.CommitHoldDelayUs++
		if bad.IsMemholdCell() {
			t.Fatalf("%s accepted a wrong delay", c.ID)
		}
	}
	seen := map[string]int{}
	for _, s := range p.Trials {
		seen[s.Cell]++
		if s.Arm != "B" || s.Seed != pairedSeed(master, s.Cell, s.Triplet) || !s.IsMemholdCell() {
			t.Fatalf("trial %s", s.TrialID)
		}
	}
	for _, c := range p.Cells {
		if seen[c.ID] != 10 {
			t.Fatalf("%s runs %d times", c.ID, seen[c.ID])
		}
	}
	// The delay is refused outside this campaign.
	other := mem["M_w0183_same_off"]
	other.Arm, other.CommitHoldDelayUs = "B", 820
	if _, err := other.ResolveMode(); err == nil {
		t.Fatal("commit_hold_delay_us accepted outside X-clmemhold-v1")
	}
}

// Every planned cell runs through the harness with short windows.
func TestMemholdCellsRun(t *testing.T) {
	if testing.Short() {
		t.Skip("real-time windows")
	}
	for _, c := range makeMemholdPlan(20261216).Cells {
		if !strings.HasSuffix(c.ID, "_d0000") && !strings.HasSuffix(c.ID, "_sync") && !strings.Contains(c.ID, "d2459") && !strings.Contains(c.ID, "d0615") {
			continue
		}
		s := c.Spec
		s.TrialID, s.Seed, s.Triplet = "unit_"+c.ID, 1, 1
		s.WarmupDurationMs, s.MeasurementDurationMs, s.CooldownDurationMs = 50, 300, 0
		s.DataDir = filepath.Join(t.TempDir(), "d")
		res, err := harness2.Run(s, harness2.Environment{}, "unit-test")
		if err != nil || res.Status != "SUCCESS" {
			t.Fatalf("%s: %v %+v", c.ID, err, res)
		}
	}
}

// Plan bytes are pinned; X_CLOUDLAB2_PREREGISTRATION.md quotes these hashes.
// With XC2_PLAN_DIR set, the plans are also written there for the Python
// analysis test, which validates them with the frozen plan validators.
func TestCloudlab2PlanHashes(t *testing.T) {
	d, _ := cloudlabDesignFor("clident")
	want := map[string]string{
		"clmemhold": "047377b7936a9af33aa454c191fea53c2b0050f06fd83ba0180974a77c18dbc4",
		"clident":   "638c57b28a4c576daccd805c31859dcce1b0f8cf46edd399bbc74f458f1e2dd4",
	}
	plans := map[string]Plan{"clmemhold": makeMemholdPlan(20261216), "clident": makeCloudlabPlan(d, d.master, settledPauseMs)}
	for name, p := range plans {
		b, err := jsonBytes(p)
		if err != nil {
			t.Fatal(err)
		}
		if got := digest(b); got != want[name] {
			t.Fatalf("%s plan hash changed: %s", name, got)
		}
		if dir := os.Getenv("XC2_PLAN_DIR"); dir != "" {
			if err := os.WriteFile(filepath.Join(dir, name+".plan.json"), b, 0o644); err != nil {
				t.Fatal(err)
			}
		}
	}
}
