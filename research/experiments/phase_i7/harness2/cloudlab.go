package harness2

import "fmt"

// CloudLab campaigns A, B, D and E (X-clcoupling-v1, X-cltrace-v1,
// X-clwriters-v1, X-clnvme-v1), and X-clident-v1 of the second CloudLab
// session. Campaign C reuses X-memtable-v1 unchanged; X-clmemhold-v1 cells are
// in memhold.go.
// A cell ID fixes its whole treatment; IsCloudlabCell accepts a spec only when
// every treatment field matches the ID, so a renamed or edited spec cannot pass
// as a planned cell.

// CloudlabCell is the treatment one cell ID stands for.
type CloudlabCell struct {
	Readers, Writers   int
	ReaderDelayUs      *int // nil: field absent
	ValidationDelayUs  *int
	Inline             bool
	ReadPath           string
	WriteKeyDomain     string
	PhaseStats, Traced bool
	TraceRing          int    // per-worker ring; 0 means the default
	LockPolicy         string // "" is Go's sync.RWMutex
}

func intp(v int) *int { return &v }

// cloudlabTraceRing is the per-worker ring of the traced B cells: 52,000
// operations/s over a 5 s window, about 20 MiB per reader. Container
// calibration measured at most 20,000 reads/s per reader in these cells. If a
// ring still wraps, the trace records it and the analysis uses only the span
// every ring covers.
const cloudlabTraceRing = 1 << 18

var cloudlabCells = func() map[string]CloudlabCell {
	out := map[string]CloudlabCell{}
	paths := []string{"second", "inline"}
	// A: upgraded intervention, reader-only delay.
	for _, r := range []int{4, 16} {
		for _, d := range []int{0, 20, 200, 2000} {
			for _, p := range paths {
				out[fmt.Sprintf("CA_r%02d_d%04d_%s", r, d, p)] = CloudlabCell{Readers: r, Writers: 1,
					ReaderDelayUs: intp(d), ValidationDelayUs: intp(0), Inline: p == "inline", ReadPath: "block", PhaseStats: true}
			}
		}
	}
	// B: short traced runs; plain and stats-only twins measure recording cost.
	for _, r := range []int{4, 16} {
		for _, d := range []int{20, 200} {
			for _, t := range []string{"plain", "stats", "traced"} {
				out[fmt.Sprintf("CB_r%02d_d%04d_%s", r, d, t)] = CloudlabCell{Readers: r, Writers: 1,
					ReaderDelayUs: intp(d), ValidationDelayUs: intp(0), ReadPath: "block",
					PhaseStats: t == "stats", Traced: t == "traced"}
				if t == "traced" {
					c := out[fmt.Sprintf("CB_r%02d_d%04d_%s", r, d, t)]
					c.TraceRing = cloudlabTraceRing
					out[fmt.Sprintf("CB_r%02d_d%04d_%s", r, d, t)] = c
				}
			}
		}
	}
	// D: writer count boundary on disjoint keys.
	for _, w := range []int{1, 2, 4, 8} {
		for _, p := range paths {
			out[fmt.Sprintf("CD_w%d_%s", w, p)] = CloudlabCell{Readers: 4, Writers: w,
				ReaderDelayUs: intp(20), ValidationDelayUs: intp(0), Inline: p == "inline", ReadPath: "block",
				WriteKeyDomain: WriteKeyDisjoint, PhaseStats: true}
		}
	}
	// E: real storage reads through O_DIRECT, no injected delay.
	for _, r := range []int{4, 16} {
		for _, p := range paths {
			out[fmt.Sprintf("CE_r%02d_%s", r, p)] = CloudlabCell{Readers: r, Writers: 1, Inline: p == "inline",
				ReadPath: "direct", PhaseStats: true}
		}
	}
	// X-clident-v1: traced CoarseLock under Go's lock and the phase-fair lock.
	for _, r := range []int{4, 16} {
		for _, d := range []int{0, 20, 200} {
			for _, pol := range []string{"go", "phasefair"} {
				c := CloudlabCell{Readers: r, Writers: 1, ReaderDelayUs: intp(d), ValidationDelayUs: intp(0),
					ReadPath: "block", Traced: true, TraceRing: cloudlabTraceRing}
				if pol != "go" {
					c.LockPolicy = pol
				}
				out[fmt.Sprintf("CI_r%02d_d%04d_%s", r, d, pol)] = c
			}
		}
	}
	return out
}()

// LookupCloudlabCell returns the treatment a CloudLab cell ID stands for.
func LookupCloudlabCell(id string) (CloudlabCell, bool) {
	c, ok := cloudlabCells[id]
	return c, ok
}

func samePtr(a, b *int) bool {
	return (a == nil) == (b == nil) && (a == nil || *a == *b)
}

// IsCloudlabCell reports whether s is exactly one planned CloudLab cell.
func (s Spec) IsCloudlabCell() bool {
	c, ok := cloudlabCells[s.Cell]
	if !ok || s.Block != string(BlockX1) || (s.Arm != "A" && s.Arm != "AMIN") {
		return false
	}
	return s.ReaderConcurrency == c.Readers && s.WriterConcurrency == c.Writers && s.ReadIODelayUs == 0 &&
		samePtr(s.ReaderDelayUs, c.ReaderDelayUs) && samePtr(s.WriterValidationDelayUs, c.ValidationDelayUs) &&
		s.InlineFlushCheck == c.Inline && s.ReadPath == c.ReadPath && s.WriteKeyDomain == c.WriteKeyDomain &&
		s.PhaseStats == c.PhaseStats && s.TracePhases == c.Traced && s.TraceRing == c.TraceRing &&
		s.ReadDelayMode == "" && s.LockPolicy == c.LockPolicy && s.CommitHoldDelayUs == 0 &&
		!s.CompactionOpenOutsideLock && s.CompactionTriggerMs == 0
}
