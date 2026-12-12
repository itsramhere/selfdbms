package lsmengine

import "errors"

// Opt-in per-operation phase records. A caller that wants the boundaries of one
// operation passes the record in, so each worker can write into memory it owns
// and the engine shares nothing between workers. Every instrumented site costs
// one nil check when no record is passed.
//
// Boundaries use the clock given to SetSyncObserver. A nil observer with a clock
// is valid there and enables these records alone.

// ErrNoPhaseClock reports a phase record requested without an instrumentation clock.
var ErrNoPhaseClock = errors.New("phase records require a clock set through SetSyncObserver")

// ReadPhases are one point read's boundaries. LockReleasedNs is taken after
// RUnlock returns. The I/O interval runs from the first SSTable data-block
// request to the end of the last one and includes injected delay; IOBusyNs sums
// the blocks alone. A read served from memory has IOBlocks zero.
type ReadPhases struct {
	LockEnterNs, LockAcquiredNs, LockReleasedNs int64
	IOStartNs, IOEndNs, IOBusyNs, IOBlocks      int64
}

// ReadTrace receives one read's phases. It is overwritten by every GetTraced call
// and must not be shared between goroutines.
type ReadTrace struct {
	ReadPhases
	clock func() int64
}

func (t *ReadTrace) ioStart() int64 {
	if t == nil {
		return 0
	}
	return t.clock()
}

func (t *ReadTrace) ioEnd(startNs int64) {
	if t == nil {
		return
	}
	if t.IOBlocks == 0 {
		t.IOStartNs = startNs
	}
	t.IOEndNs = t.clock()
	t.IOBusyNs += t.IOEndNs - startNs
	t.IOBlocks++
}

// WritePhases are one commit's boundaries. The flush-check lock fields stay zero
// when the commit made no second acquisition. A failed commit leaves the
// boundaries after its failure point zero.
type WritePhases struct {
	CommitPhases
	FlushLockEnterNs, FlushLockAcquiredNs, FlushLockReleasedNs int64
}

// GetTraced is Get with the read's phases recorded in tr. Legacy scans record no
// I/O interval because they have no block boundary.
func (m *Manager) GetTraced(key string, readTs uint64, tr *ReadTrace) (string, error) {
	if m.instrumentClock == nil {
		return "", ErrNoPhaseClock
	}
	*tr = ReadTrace{clock: m.instrumentClock}
	return m.get(key, readTs, tr)
}

func (m *Manager) rLockTraced(tr *ReadTrace) {
	if tr == nil {
		m.rLock()
		return
	}
	tr.LockEnterNs = tr.clock()
	m.rLock()
	tr.LockAcquiredNs = tr.clock()
}

func (m *Manager) rUnlockTraced(mode SyncMode, startNs int64, tr *ReadTrace) {
	m.rUnlockObserved(mode, startNs)
	if tr != nil {
		tr.LockReleasedNs = tr.clock()
	}
}
