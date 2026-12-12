package main

import (
	"encoding/json"
	"fmt"
	"reflect"
	"testing"
)

func TestDelaymodePlan(t *testing.T) {
	const master = 20261114
	p := makeDelaymodePlan(master)
	var wantCells []Cell
	var entries []string
	for _, r := range []int{4, 16} {
		entry := fmt.Sprintf("DM_r%02d", r)
		entries = append(entries, entry)
		for j, treatment := range []string{"d0200_spin", "d2000_spin", "d2000_sleep"} {
			s := sourceCell(cells(), fmt.Sprintf("X1_r%02d_d%04d", r, []int{200, 2000, 2000}[j]))
			s.Cell = entry + "_" + treatment
			if j == 1 {
				s.ReadDelayMode = "spin"
			}
			wantCells = append(wantCells, Cell{s.Cell, s})
		}
	}
	if p.CampaignID != "X-delaymode-v1" || p.SettleMs != 20000 || !reflect.DeepEqual(p.Cells, wantCells) || len(p.Trials) != 120 {
		t.Fatal("dimensions, cells or pause")
	}
	if !reflect.DeepEqual(p, makeDelaymodePlan(master)) || reflect.DeepEqual(p, makeDelaymodePlan(master+1)) {
		t.Fatal("determinism/seed sensitivity")
	}
	checkEntryPlan(t, p, entries, 10, 3)
	for _, s := range p.Trials {
		b, _ := json.Marshal(s)
		var fields map[string]any
		_ = json.Unmarshal(b, &fields)
		if (fields["read_delay_mode"] != nil) != (s.ReadDelayMode == "spin") || fields["inline_flush_check"] != nil || !s.IsDelaymodeCell() {
			t.Fatalf("treatment/JSON: %s", b)
		}
	}
}
