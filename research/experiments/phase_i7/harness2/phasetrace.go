package harness2

import (
	"bufio"
	"compress/gzip"
	"io"
	"math"
	"strconv"

	"owndbms/lsmengine"
)

// Phase recording. Each worker owns one phaseRecorder: running sums for
// PhaseStats and, with trace_phases, a ring allocated before the window. Nothing
// is shared or formatted until the workers have stopped.

// defaultTraceRing is the number of operations one worker keeps. A full ring
// overwrites its oldest record and the trace reports how many were lost.
const defaultTraceRing = 1 << 16

// maxTraceRing bounds one worker's ring at a few hundred MiB.
const maxTraceRing = 1 << 21

// DurationMoments summarises one phase in nanoseconds.
type DurationMoments struct {
	Count  int64   `json:"count"`
	MeanNs float64 `json:"mean_ns"`
	SdNs   float64 `json:"sd_ns"`
}

type moments struct {
	n         int64
	mean, dev float64
}

func (m *moments) add(v int64) {
	m.n++
	d := float64(v) - m.mean
	m.mean += d / float64(m.n)
	m.dev += d * (float64(v) - m.mean)
}

func (m *moments) merge(o moments) {
	if o.n == 0 {
		return
	}
	n := m.n + o.n
	d := o.mean - m.mean
	m.dev += o.dev + d*d*float64(m.n)*float64(o.n)/float64(n)
	m.mean += d * float64(o.n) / float64(n)
	m.n = n
}

func (m moments) summary() DurationMoments {
	out := DurationMoments{Count: m.n, MeanNs: m.mean}
	if m.n > 1 {
		out.SdNs = math.Sqrt(m.dev / float64(m.n-1))
	}
	return out
}

const (
	phaseReadWait    = iota // RLock call to acquisition
	phaseReadHold           // read lock held
	phaseReadOutside        // release to the same worker's next RLock call
	phaseReadIO             // SSTable block reads, injected delay included
	phaseCommitWait
	phaseCommitHold
	phaseCommitToFlush // commit release to the flush check's Lock call
	phaseFlushWait
	phaseFlushHold
	phaseWriterThink // last release to the same worker's next commit Lock call
	phaseCount
)

// PhaseStats covers successful operations completed inside the window. They are
// service times and waits; no count here is a throughput.
type PhaseStats struct {
	ReadLockWait        DurationMoments `json:"read_lock_wait"`
	ReadLockHold        DurationMoments `json:"read_lock_hold"`
	ReaderOutsideLock   DurationMoments `json:"reader_outside_lock"`
	ReadIO              DurationMoments `json:"read_io"`
	CommitLockWait      DurationMoments `json:"commit_lock_wait"`
	CommitLockHold      DurationMoments `json:"commit_lock_hold"`
	CommitToFlushCheck  DurationMoments `json:"commit_to_flush_check"`
	FlushCheckLockWait  DurationMoments `json:"flush_check_lock_wait"`
	FlushCheckLockHold  DurationMoments `json:"flush_check_lock_hold"`
	WriterOutsideCommit DurationMoments `json:"writer_outside_commit"`
	// AcquisitionsPerCommit is the measured k. It exceeds the configured value
	// only through threshold crossings.
	AcquisitionsPerCommit float64 `json:"acquisitions_per_commit"`
}

type readTraceRow struct {
	seq, start, done int64
	lsmengine.ReadPhases
}

type writeTraceRow struct {
	seq, start, done int64
	lsmengine.WritePhases
}

type phaseRecorder struct {
	worker      int
	writer      bool
	read        lsmengine.ReadTrace
	write       lsmengine.WritePhases
	lastRelease int64
	seq         int64 // operations recorded, including overwritten ones
	stats       [phaseCount]moments
	reads       []readTraceRow
	writes      []writeTraceRow
}

func newPhaseRecorder(worker, ring int, writer bool) *phaseRecorder {
	r := &phaseRecorder{worker: worker, writer: writer}
	if writer {
		r.writes = make([]writeTraceRow, ring)
		clear(r.writes)
	} else {
		r.reads = make([]readTraceRow, ring)
		clear(r.reads)
	}
	return r
}

// get reads through the worker's trace record when it has one.
func (s *Shard) get(man *lsmengine.Manager, key string) (string, error) {
	if s.Phases == nil {
		return man.Get(key, math.MaxUint64)
	}
	return man.GetTraced(key, math.MaxUint64, &s.Phases.read)
}

// doneRead records one in-window read. start and done are window-relative.
func (r *phaseRecorder) doneRead(start, done int64) {
	p := &r.read.ReadPhases
	r.stats[phaseReadWait].add(p.LockAcquiredNs - p.LockEnterNs)
	r.stats[phaseReadHold].add(p.LockReleasedNs - p.LockAcquiredNs)
	if r.lastRelease != 0 {
		r.stats[phaseReadOutside].add(p.LockEnterNs - r.lastRelease)
	}
	r.lastRelease = p.LockReleasedNs
	if p.IOBlocks > 0 {
		r.stats[phaseReadIO].add(p.IOBusyNs)
	}
	if n := int64(len(r.reads)); n > 0 {
		r.reads[r.seq%n] = readTraceRow{seq: r.seq, start: start, done: done, ReadPhases: *p}
	}
	r.seq++
}

func (r *phaseRecorder) doneWrite(start, done int64) {
	p := &r.write
	r.stats[phaseCommitWait].add(p.AcquiredNs - p.ArrivalNs)
	r.stats[phaseCommitHold].add(p.ReleasedNs - p.AcquiredNs)
	if r.lastRelease != 0 {
		r.stats[phaseWriterThink].add(p.ArrivalNs - r.lastRelease)
	}
	r.lastRelease = p.ReleasedNs
	if p.FlushLockEnterNs != 0 {
		r.stats[phaseCommitToFlush].add(p.FlushLockEnterNs - p.ReleasedNs)
		r.stats[phaseFlushWait].add(p.FlushLockAcquiredNs - p.FlushLockEnterNs)
		r.stats[phaseFlushHold].add(p.FlushLockReleasedNs - p.FlushLockAcquiredNs)
		r.lastRelease = p.FlushLockReleasedNs
	}
	if n := int64(len(r.writes)); n > 0 {
		r.writes[r.seq%n] = writeTraceRow{seq: r.seq, start: start, done: done, WritePhases: *p}
	}
	r.seq++
}

func phaseStats(shards []*Shard) *PhaseStats {
	var total [phaseCount]moments
	for _, sh := range shards {
		if sh.Phases == nil {
			continue
		}
		for i := range total {
			total[i].merge(sh.Phases.stats[i])
		}
	}
	out := &PhaseStats{
		ReadLockWait: total[phaseReadWait].summary(), ReadLockHold: total[phaseReadHold].summary(),
		ReaderOutsideLock: total[phaseReadOutside].summary(), ReadIO: total[phaseReadIO].summary(),
		CommitLockWait: total[phaseCommitWait].summary(), CommitLockHold: total[phaseCommitHold].summary(),
		CommitToFlushCheck: total[phaseCommitToFlush].summary(),
		FlushCheckLockWait: total[phaseFlushWait].summary(), FlushCheckLockHold: total[phaseFlushHold].summary(),
		WriterOutsideCommit: total[phaseWriterThink].summary(),
	}
	if commits := total[phaseCommitHold].n; commits > 0 {
		out.AcquisitionsPerCommit = float64(commits+total[phaseFlushHold].n) / float64(commits)
	}
	return out
}

// PhaseTrace describes the CSV written next to the trial envelope. The rows stay
// in memory until the caller writes them.
type PhaseTrace struct {
	File         string `json:"file"`
	SHA256       string `json:"sha256"`
	RingCapacity int    `json:"ring_capacity"`
	Reads        int64  `json:"reads"`
	Writes       int64  `json:"writes"`
	// Overwritten counts records lost to full rings. When it is non-zero the
	// workers' records start at different times and only the overlap is usable.
	Overwritten int64 `json:"overwritten"`

	baseNs  int64
	workers []*phaseRecorder
}

// newPhaseTrace takes the window start on the instrumentation clock.
func newPhaseTrace(shards []*Shard, ring int, baseNs int64) *PhaseTrace {
	t := &PhaseTrace{RingCapacity: ring, baseNs: baseNs}
	for _, sh := range shards {
		if sh.Phases == nil {
			continue
		}
		kept := min(sh.Phases.seq, int64(ring))
		if sh.Phases.writer {
			t.Writes += kept
		} else {
			t.Reads += kept
		}
		t.Overwritten += sh.Phases.seq - kept
		t.workers = append(t.workers, sh.Phases)
	}
	return t
}

// phaseTraceHeader names window-relative nanosecond boundaries. An empty field
// means the operation did not reach that boundary.
const phaseTraceHeader = "op,worker,seq,start,lock_enter,lock_acquired,lock_released," +
	"io_start,io_end,io_busy,io_blocks," +
	"validated,wal_write_done,wal_sync_done,applied,flush_enter,flush_acquired,flush_released,done\n"

// WriteCSV writes a gzip-compressed CSV, one worker after another in time order.
func (t *PhaseTrace) WriteCSV(w io.Writer) error {
	zip := gzip.NewWriter(w)
	out := bufio.NewWriterSize(zip, 1<<16)
	if _, err := out.WriteString(phaseTraceHeader); err != nil {
		return err
	}
	line := make([]byte, 0, 512)
	field := func(v int64) { line = append(strconv.AppendInt(line, v, 10), ',') }
	stamp := func(v int64) {
		if v == 0 {
			line = append(line, ',')
			return
		}
		field(v - t.baseNs)
	}
	for _, r := range t.workers {
		ring := int64(max(len(r.reads), len(r.writes)))
		for seq := max(0, r.seq-ring); seq < r.seq; seq++ {
			line = line[:0]
			var done int64
			if r.writer {
				row := &r.writes[seq%ring]
				line, done = append(line, "w,"...), row.done
				field(int64(r.worker))
				field(row.seq)
				field(row.start)
				stamp(row.ArrivalNs)
				stamp(row.AcquiredNs)
				stamp(row.ReleasedNs)
				line = append(line, ",,,,"...)
				stamp(row.ValidatedNs)
				stamp(row.WalWriteDoneNs)
				stamp(row.WalSyncDoneNs)
				stamp(row.AppliedNs)
				stamp(row.FlushLockEnterNs)
				stamp(row.FlushLockAcquiredNs)
				stamp(row.FlushLockReleasedNs)
			} else {
				row := &r.reads[seq%ring]
				line, done = append(line, "r,"...), row.done
				field(int64(r.worker))
				field(row.seq)
				field(row.start)
				stamp(row.LockEnterNs)
				stamp(row.LockAcquiredNs)
				stamp(row.LockReleasedNs)
				stamp(row.IOStartNs)
				stamp(row.IOEndNs)
				field(row.IOBusyNs)
				field(row.IOBlocks)
				line = append(line, ",,,,,,,"...)
			}
			line = append(strconv.AppendInt(line, done, 10), '\n')
			if _, err := out.Write(line); err != nil {
				return err
			}
		}
	}
	if err := out.Flush(); err != nil {
		return err
	}
	return zip.Close()
}
