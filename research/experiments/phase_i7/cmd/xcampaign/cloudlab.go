package main

import (
	"fmt"
	"math/rand"

	"owndbms/research/experiments/phase_i7/harness2"
)

// CloudLab campaigns A, B, D and E. Each is an entry design like X-lowdose-v1:
// every round k shuffles the entries with rand.NewSource(master+k), and each
// entry's runs (treatments x arms A, AMIN) are shuffled with
// rand.NewSource(master*1000 + k*100 + entryIndex). All runs of an entry-round
// share pairedSeed(master, entry, k). Campaign C is X-memtable-v1, unchanged.
// X-clident-v1 (H) follows the same design; X-clmemhold-v1 (F) is in memhold.go.

type cloudlabDesign struct {
	campaign, design string
	master           uint64
	rounds           int
	entries          []string
	treatments       []string
	// window and warmup in milliseconds; zero keeps the X1 source cell's.
	windowMs, warmupMs int
}

var cloudlabDesigns = []cloudlabDesign{
	{campaign: "X-clcoupling-v1", design: "clcoupling", master: 20261212, rounds: 10,
		entries: entryNames("CA_r%02d_d%04d", []int{4, 16}, []int{0, 20, 200, 2000}), treatments: []string{"second", "inline"}},
	{campaign: "X-cltrace-v1", design: "cltrace", master: 20261213, rounds: 15, windowMs: 5000, warmupMs: 1000,
		entries: entryNames("CB_r%02d_d%04d", []int{4, 16}, []int{20, 200}), treatments: []string{"plain", "stats", "traced"}},
	{campaign: "X-clwriters-v1", design: "clwriters", master: 20261214, rounds: 10,
		entries: []string{"CD_w1", "CD_w2", "CD_w4", "CD_w8"}, treatments: []string{"second", "inline"}},
	{campaign: "X-clnvme-v1", design: "clnvme", master: 20261215, rounds: 10,
		entries: []string{"CE_r04", "CE_r16"}, treatments: []string{"second", "inline"}},
	// Second CloudLab session: H, traced reader identity under two lock policies.
	{campaign: "X-clident-v1", design: "clident", master: 20261217, rounds: 15, windowMs: 5000, warmupMs: 1000,
		entries: entryNames("CI_r%02d_d%04d", []int{4, 16}, []int{0, 20, 200}), treatments: []string{"go", "phasefair"}},
}

func entryNames(format string, readers, delays []int) []string {
	var out []string
	for _, r := range readers {
		for _, d := range delays {
			out = append(out, fmt.Sprintf(format, r, d))
		}
	}
	return out
}

func cloudlabDesignFor(design string) (cloudlabDesign, bool) {
	for _, d := range cloudlabDesigns {
		if d.design == design {
			return d, true
		}
	}
	return cloudlabDesign{}, false
}

func isCloudlabCampaign(id string) bool {
	for _, d := range cloudlabDesigns {
		if d.campaign == id {
			return true
		}
	}
	return false
}

// cloudlabSpec builds a cell from the X1 r=4 or r=16, d=0 source cell, then
// applies exactly the treatment harness2 associates with the cell ID.
func cloudlabSpec(d cloudlabDesign, id string) harness2.Spec {
	c, ok := harness2.LookupCloudlabCell(id)
	if !ok {
		panic("unknown CloudLab cell " + id)
	}
	source := 4
	if c.Readers == 16 {
		source = 16
	}
	s := sourceCell(cells(), fmt.Sprintf("X1_r%02d_d0000", source))
	s.Cell, s.WorkloadID = id, "X-cloudlab"
	s.ReaderConcurrency, s.WriterConcurrency = c.Readers, c.Writers
	s.ReaderDelayUs, s.WriterValidationDelayUs = c.ReaderDelayUs, c.ValidationDelayUs
	s.InlineFlushCheck, s.ReadPath, s.WriteKeyDomain = c.Inline, c.ReadPath, c.WriteKeyDomain
	s.PhaseStats, s.TracePhases, s.TraceRing = c.PhaseStats, c.Traced, c.TraceRing
	s.LockPolicy = c.LockPolicy
	if d.windowMs > 0 {
		s.MeasurementDurationMs, s.WarmupDurationMs = d.windowMs, d.warmupMs
	}
	return s
}

func makeCloudlabPlan(d cloudlabDesign, master uint64, settleMs int64) Plan {
	p := Plan{CampaignID: d.campaign, MasterSeed: master, SettleMs: settleMs,
		SeedEncoding: "SHA256(decimal master|entry_id|decimal triplet), first 8 bytes big-endian int64"}
	for _, e := range d.entries {
		for _, t := range d.treatments {
			p.Cells = append(p.Cells, Cell{e + "_" + t, cloudlabSpec(d, e+"_"+t)})
		}
	}
	width := 2 * len(d.treatments)
	for k := 1; k <= d.rounds; k++ {
		for _, i := range rand.New(rand.NewSource(int64(master + uint64(k)))).Perm(len(d.entries)) {
			for pos, run := range rand.New(rand.NewSource(int64(master)*1000 + int64(k)*100 + int64(i))).Perm(width) {
				s := p.Cells[i*len(d.treatments)+run/2].Spec
				s.Triplet, s.Seed, s.Arm = k, pairedSeed(master, d.entries[i], k), []string{"A", "AMIN"}[run%2]
				s.OrderPosition, s.RunlistPosition = pos+1, len(p.Trials)+1
				s.TrialID = fmt.Sprintf("%s_t%02d_%s", s.Cell, k, s.Arm)
				p.Trials = append(p.Trials, s)
			}
		}
	}
	return p
}
