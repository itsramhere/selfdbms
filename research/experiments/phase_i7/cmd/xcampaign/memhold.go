package main

import (
	"fmt"
	"math/rand"
	"strings"
	"time"

	"owndbms/research/experiments/phase_i7/harness2"
)

// makeMemholdPlan builds X-clmemhold-v1 (CloudLab campaign F): X-memtable-v1's
// cell at paced rates 183 and 732 writes/s, same and shadow key domains, with
// WAL sync off and a commit hold delay of 0 to 0.45 of the write period, plus
// WAL-sync-on cells with no delay. Ten rounds; each round shuffles all cells
// with rand.NewSource(master+k), as X-memtable-v1 does.
func makeMemholdPlan(master uint64) Plan {
	p := Plan{CampaignID: "X-clmemhold-v1", MasterSeed: master, SettleMs: settledPauseMs,
		SeedEncoding: "SHA256(decimal master|cell_id|decimal triplet), first 8 bytes big-endian int64"}
	base := sourceCell(makeFollowupPlan(0).Cells, "F1_w0183_m16")
	for _, id := range harness2.MemholdCellIDs() {
		var rate, delay int
		var domain, tail string
		if _, err := fmt.Sscanf(id, "MH_w%04d_%s", &rate, &tail); err != nil {
			panic(id)
		}
		cut := strings.LastIndexByte(tail, '_')
		domain, tail = tail[:cut], tail[cut+1:]
		if domain != "same" && domain != "shadow" {
			panic(id)
		}
		s := base
		s.Cell, s.Arm = id, "B"
		s.PacedWriteRatePerSec, s.WriteKeyDomain = float64(rate), ""
		if domain == "shadow" {
			s.WriteKeyDomain = "shadow"
		}
		if tail == "sync" {
			s.WalSync = true
		} else if _, err := fmt.Sscanf(tail, "d%04d", &delay); err == nil {
			s.WalSync, s.CommitHoldDelayUs = false, delay
		} else {
			panic(id)
		}
		p.Cells = append(p.Cells, Cell{id, s})
	}
	for k := 1; k <= 10; k++ {
		for _, i := range rand.New(rand.NewSource(int64(master + uint64(k)))).Perm(len(p.Cells)) {
			s := p.Cells[i].Spec
			s.Triplet, s.Seed = k, pairedSeed(master, s.Cell, k)
			s.OrderPosition, s.RunlistPosition = 1, len(p.Trials)+1
			s.TrialID = fmt.Sprintf("%s_t%02d_B", s.Cell, k)
			p.Trials = append(p.Trials, s)
		}
	}
	return p
}

// memholdETA is the planned wall time at the pause plus window+warmup+cooldown
// and a 2 s fixture allowance per trial.
func memholdETA(p Plan) time.Duration {
	var total time.Duration
	for _, t := range p.Trials {
		total += time.Duration(p.SettleMs+int64(t.WarmupDurationMs+t.MeasurementDurationMs+t.CooldownDurationMs+2000)) * time.Millisecond
	}
	return total
}
