package harness2

import (
	"strconv"
)

// Writer scaling and disjoint write keys.
//
// write_key_domain "disjoint" gives every writer its own keys, outside the read
// key domain: writer w writes the read stream's key with the suffix "x<w>". No
// read ever hits a written key, and no two writers write the same key, so a
// commit cannot fail with a write conflict. Commit validation still looks each
// key up in every SSTable whose key range covers it, so the validation read and
// its injected delay remain part of the commit. The older "shadow" domain, used
// by frozen X4 protocols, is unchanged.

// WriteKeyDisjoint names the per-writer shadow key domain.
const WriteKeyDisjoint = "disjoint"

// maxScalingWriters bounds X1 writer_concurrency outside the realism cells.
const maxScalingWriters = 8

// IsAdhoc identifies a flag-configured exploratory trial. Its envelope schema
// differs from a campaign trial's, so ledgers and analyses reject it.
func (s Spec) IsAdhoc() bool {
	return s.Cell == "ADHOC" && s.WorkloadID == "X-adhoc"
}

// allowsWriterScaling reports whether X1 may run more than one writer outside
// the X-realism-v1 cells: with disjoint keys, or in an adhoc trial.
func (s Spec) allowsWriterScaling() bool {
	return s.Block == string(BlockX1) && (s.WriteKeyDomain == WriteKeyDisjoint || s.IsAdhoc())
}

// countsConflicts reports whether a write conflict is an expected outcome that
// is counted rather than treated as an engine fault.
func (s Spec) countsConflicts() bool {
	return s.IsRealismCell() || (s.IsAdhoc() && s.WriteKeyDomain != WriteKeyDisjoint)
}

// reportsPerWriter scopes the per_writer and coupling result blocks to trials
// that ask for them, so earlier campaigns' results keep their exact shape.
func (s Spec) reportsPerWriter() bool {
	return s.IsAdhoc() || s.WriteKeyDomain == WriteKeyDisjoint || s.PhaseStats || s.TracePhases
}

// writeKeySuffix is appended to a writer's keys; empty keeps the read domain.
func writeKeySuffix(spec Spec, worker int) string {
	switch spec.WriteKeyDomain {
	case "shadow":
		return "x"
	case WriteKeyDisjoint:
		return "x" + strconv.Itoa(worker)
	}
	return ""
}

// WriterStats is one writer's share of the window. Commit phases are present
// when phase_stats or trace_phases is set.
type WriterStats struct {
	Worker                int              `json:"worker"`
	Attempted             int64            `json:"attempted"`
	CompletedInWindow     int64            `json:"completed_in_window"`
	CompletedLate         int64            `json:"completed_late"`
	Errors                int64            `json:"errors"`
	ConflictAborts        int64            `json:"conflict_aborts"`
	WriteOpsPerSec        float64          `json:"write_ops_per_sec"`
	CommitLockWait        *DurationMoments `json:"commit_lock_wait,omitempty"`
	CommitLockHold        *DurationMoments `json:"commit_lock_hold,omitempty"`
	FlushCheckLockWait    *DurationMoments `json:"flush_check_lock_wait,omitempty"`
	AcquisitionsPerCommit float64          `json:"acquisitions_per_commit,omitempty"`
	// LatencyWrite covers this writer's successful in-window commits, in cells
	// that record write histograms.
	LatencyWrite *LatencyStats `json:"latency_write_nanos,omitempty"`
}

// Coupling holds the reads-per-reader-per-commit ratio q = R/(rW), where R and
// W are in-window read and commit throughput summed over all workers and r is
// the reader count. With phase stats, K is the measured exclusive acquisitions
// per commit and QPerAcquisition = q/K is the share of exclusive releases each
// reader was admitted after.
type Coupling struct {
	Readers         int     `json:"readers"`
	Writers         int     `json:"writers"`
	ReadOpsPerSec   float64 `json:"read_ops_per_sec"`
	WriteOpsPerSec  float64 `json:"write_ops_per_sec"`
	Q               float64 `json:"q"`
	K               float64 `json:"k,omitempty"`
	QPerAcquisition float64 `json:"q_per_acquisition,omitempty"`
	// WriterShareCV is the coefficient of variation of in-window commits across
	// writers; zero means every writer committed equally often.
	WriterShareCV float64 `json:"writer_share_cv"`
}

func perWriterStats(writers []*Shard, secs float64) []WriterStats {
	out := make([]WriterStats, len(writers))
	for w, sh := range writers {
		ws := WriterStats{
			Worker: w, Attempted: sh.WritesAttempted, CompletedInWindow: sh.WritesCompletedInWindow,
			CompletedLate: sh.WritesCompletedLate, Errors: sh.WritesError, ConflictAborts: sh.WriteConflictAborts,
			WriteOpsPerSec: float64(sh.WritesCompletedInWindow) / secs,
		}
		if sh.WriteHistogram != nil {
			st := sh.WriteHistogram.Stats()
			ws.LatencyWrite = &st
		}
		if p := sh.Phases; p != nil {
			wait, hold, flush := p.stats[phaseCommitWait].summary(), p.stats[phaseCommitHold].summary(), p.stats[phaseFlushWait].summary()
			ws.CommitLockWait, ws.CommitLockHold, ws.FlushCheckLockWait = &wait, &hold, &flush
			if hold.Count > 0 {
				ws.AcquisitionsPerCommit = float64(hold.Count+p.stats[phaseFlushHold].n) / float64(hold.Count)
			}
		}
		out[w] = ws
	}
	return out
}

func coupling(readers int, perWriter []WriterStats, readOps, writeOps float64, ps *PhaseStats) *Coupling {
	c := &Coupling{Readers: readers, Writers: len(perWriter), ReadOpsPerSec: readOps, WriteOpsPerSec: writeOps}
	if readers > 0 && writeOps > 0 {
		c.Q = readOps / (float64(readers) * writeOps)
	}
	if ps != nil && ps.AcquisitionsPerCommit > 0 {
		c.K = ps.AcquisitionsPerCommit
		c.QPerAcquisition = c.Q / c.K
	}
	var m moments
	for _, w := range perWriter {
		m.add(w.CompletedInWindow)
	}
	if s := m.summary(); s.MeanNs > 0 {
		c.WriterShareCV = s.SdNs / s.MeanNs
	}
	return c
}
