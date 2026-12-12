package main

import (
	"fmt"
	"math/rand"
)

func makeLowdosePlan(master uint64) Plan {
	p := Plan{CampaignID: "X-lowdose-v1", MasterSeed: master, SettleMs: settledPauseMs,
		SeedEncoding: "SHA256(decimal master|entry_id|decimal triplet), first 8 bytes big-endian int64"}
	var entries []string
	for _, r := range []int{4, 16} {
		for _, d := range []int{0, 20} {
			entry := fmt.Sprintf("LD_r%02d_d%04d", r, d)
			entries = append(entries, entry)
			for _, path := range []string{"second", "inline"} {
				s := sourceCell(cells(), fmt.Sprintf("X1_r%02d_d%04d", r, d))
				s.Cell, s.InlineFlushCheck = entry+"_"+path, path == "inline"
				p.Cells = append(p.Cells, Cell{s.Cell, s})
			}
		}
	}
	for k := 1; k <= 15; k++ {
		for _, i := range rand.New(rand.NewSource(int64(master + uint64(k)))).Perm(4) {
			for pos, run := range rand.New(rand.NewSource(int64(master)*1000 + int64(k)*100 + int64(i))).Perm(4) {
				s := p.Cells[i*2+run/2].Spec
				s.Triplet, s.Seed, s.Arm = k, pairedSeed(master, entries[i], k), []string{"A", "AMIN"}[run%2]
				s.OrderPosition, s.RunlistPosition = pos+1, len(p.Trials)+1
				s.TrialID = fmt.Sprintf("%s_t%02d_%s", s.Cell, k, s.Arm)
				p.Trials = append(p.Trials, s)
			}
		}
	}
	return p
}
