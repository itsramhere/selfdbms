package main

import (
	"encoding/json"
	"fmt"
	"math/rand"
	"reflect"
	"testing"
)

func TestLowdosePlan(t *testing.T) {
	const master = 20261113
	p := makeLowdosePlan(master)
	var wantCells []Cell
	var entries []string
	for _, r := range []int{4, 16} {
		for _, d := range []int{0, 20} {
			entry := fmt.Sprintf("LD_r%02d_d%04d", r, d)
			entries = append(entries, entry)
			for _, path := range []string{"second", "inline"} {
				s := sourceCell(cells(), fmt.Sprintf("X1_r%02d_d%04d", r, d))
				s.Cell, s.InlineFlushCheck = entry+"_"+path, path == "inline"
				wantCells = append(wantCells, Cell{s.Cell, s})
			}
		}
	}
	if p.CampaignID != "X-lowdose-v1" || p.SettleMs != 20000 || !reflect.DeepEqual(p.Cells, wantCells) || len(p.Trials) != 240 {
		t.Fatal("dimensions, cells or pause")
	}
	if !reflect.DeepEqual(p, makeLowdosePlan(master)) || reflect.DeepEqual(p, makeLowdosePlan(master+1)) {
		t.Fatal("determinism/seed sensitivity")
	}
	checkEntryPlan(t, p, entries, 15, 2)
	for _, s := range p.Trials {
		b, _ := json.Marshal(s)
		var fields map[string]any
		_ = json.Unmarshal(b, &fields)
		if (fields["inline_flush_check"] != nil) != s.InlineFlushCheck || fields["read_delay_mode"] != nil || !s.IsLowdoseCell() {
			t.Fatalf("treatment/JSON: %s", b)
		}
	}
}

func checkEntryPlan(t *testing.T, p Plan, entries []string, rounds, treatments int) {
	t.Helper()
	row, seen := 0, map[string]bool{}
	for k := 1; k <= rounds; k++ {
		for _, i := range rand.New(rand.NewSource(int64(p.MasterSeed + uint64(k)))).Perm(len(entries)) {
			for pos, run := range rand.New(rand.NewSource(int64(p.MasterSeed)*1000 + int64(k)*100 + int64(i))).Perm(treatments * 2) {
				want := p.Cells[i*treatments+run/2].Spec
				want.Triplet, want.Seed, want.Arm = k, pairedSeed(p.MasterSeed, entries[i], k), []string{"A", "AMIN"}[run%2]
				want.OrderPosition, want.RunlistPosition = pos+1, row+1
				want.TrialID = fmt.Sprintf("%s_t%02d_%s", want.Cell, k, want.Arm)
				if seen[want.TrialID] || !reflect.DeepEqual(want, p.Trials[row]) {
					t.Fatalf("schedule row %d", row)
				}
				if _, err := want.ResolveMode(); err != nil {
					t.Fatal(err)
				}
				seen[want.TrialID] = true
				row++
			}
		}
	}
}
