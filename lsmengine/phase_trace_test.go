package lsmengine

import (
	"errors"
	"fmt"
	"math"
	"testing"
	"time"
)

func ordered(t *testing.T, what string, ns ...int64) {
	t.Helper()
	for i, v := range ns {
		if v <= 0 || (i > 0 && v < ns[i-1]) {
			t.Fatalf("%s: boundary %d out of order in %v", what, i, ns)
		}
	}
}

func TestReadPhases(t *testing.T) {
	const delay = 2 * time.Millisecond
	for _, mode := range []SyncMode{SyncModeApproachA, SyncModeApproachAMin, SyncModeApproachB} {
		t.Run(fmt.Sprint(mode), func(t *testing.T) {
			m := newReadPathManager(t, Config{Mode: mode, ReadIODelay: delay, DisableWALSync: true})
			var tr ReadTrace
			if _, err := m.GetTraced("disk", math.MaxUint64, &tr); !errors.Is(err, ErrNoPhaseClock) {
				t.Fatalf("missing clock: %v", err)
			}
			if err := m.SetSyncObserver(nil, hrNowNanos); err != nil {
				t.Fatal(err)
			}
			put := func(key string) {
				tx := m.Begin()
				tx.Put(key, "value")
				if err := tx.Commit(); err != nil {
					t.Fatal(err)
				}
			}
			put("disk")
			flushReadPathManager(t, m)
			put("memory")

			if v, err := m.GetTraced("disk", math.MaxUint64, &tr); v != "value" || err != nil {
				t.Fatalf("%q %v", v, err)
			}
			if tr.IOBlocks != 1 || tr.IOBusyNs < int64(delay) {
				t.Fatalf("I/O not recorded: %+v", tr.ReadPhases)
			}
			if mode == SyncModeApproachA {
				ordered(t, "lock held across the read", tr.LockEnterNs, tr.LockAcquiredNs, tr.IOStartNs, tr.IOEndNs, tr.LockReleasedNs)
			} else {
				ordered(t, "I/O after release", tr.LockEnterNs, tr.LockAcquiredNs, tr.LockReleasedNs, tr.IOStartNs, tr.IOEndNs)
			}

			// The record from the previous read must not leak into this one.
			if v, err := m.GetTraced("memory", math.MaxUint64, &tr); v != "value" || err != nil {
				t.Fatalf("%q %v", v, err)
			}
			ordered(t, "memory read", tr.LockEnterNs, tr.LockAcquiredNs, tr.LockReleasedNs)
			if tr.IOBlocks != 0 || tr.IOStartNs != 0 || tr.IOBusyNs != 0 {
				t.Fatalf("memory read reported I/O: %+v", tr.ReadPhases)
			}
		})
	}
}

func TestWritePhases(t *testing.T) {
	for _, inline := range []bool{false, true} {
		t.Run(fmt.Sprintf("inline=%v", inline), func(t *testing.T) {
			m := newReadPathManager(t, Config{Mode: SyncModeApproachA, InlineFlushCheck: inline, DisableWALSync: true})
			var p WritePhases
			commit := func(key string) error {
				tx := m.Begin()
				tx.Put(key, "value")
				tx.Phases = &p
				return tx.Commit()
			}
			if err := commit("a"); !errors.Is(err, ErrNoPhaseClock) {
				t.Fatalf("missing clock: %v", err)
			}
			if err := m.SetSyncObserver(nil, hrNowNanos); err != nil {
				t.Fatal(err)
			}
			check := func(second bool) {
				t.Helper()
				ordered(t, "commit", p.ArrivalNs, p.AcquiredNs, p.ValidatedNs, p.WalWriteDoneNs, p.WalSyncDoneNs, p.AppliedNs, p.ReleasedNs, p.FlushCheckDoneNs)
				if second {
					ordered(t, "flush check", p.ReleasedNs, p.FlushLockEnterNs, p.FlushLockAcquiredNs, p.FlushLockReleasedNs, p.FlushCheckDoneNs)
				} else if p.FlushLockEnterNs != 0 || p.FlushLockAcquiredNs != 0 || p.FlushLockReleasedNs != 0 {
					t.Fatalf("no second acquisition, yet recorded: %+v", p)
				}
			}
			if err := commit("a"); err != nil {
				t.Fatal(err)
			}
			check(!inline)
			m.SetMemtableThresholdBytes(1)
			if err := commit("b"); err != nil {
				t.Fatal(err)
			}
			check(true) // The threshold commit takes the second lock on both paths.

			stale, fresh := m.Begin(), m.Begin()
			fresh.Put("c", "1")
			if err := fresh.Commit(); err != nil {
				t.Fatal(err)
			}
			stale.Put("c", "2")
			stale.Phases = &p
			if err := stale.Commit(); !errors.Is(err, ErrWriteConflict) {
				t.Fatalf("want conflict, got %v", err)
			}
			if p.AcquiredNs == 0 || p.ReleasedNs != 0 {
				t.Fatalf("aborted commit phases: %+v", p)
			}
		})
	}
}

// A trace must not change how much the engine allocates. The fake clock keeps
// the Windows counter call, which allocates by itself, out of the count.
func TestPhaseRecordsDoNotAllocate(t *testing.T) {
	m := newReadPathManager(t, Config{Mode: SyncModeApproachAMin, DisableWALSync: true})
	now := int64(0)
	if err := m.SetSyncObserver(nil, func() int64 { now++; return now }); err != nil {
		t.Fatal(err)
	}
	tx := m.Begin()
	tx.Put("key", "value")
	if err := tx.Commit(); err != nil {
		t.Fatal(err)
	}
	flushReadPathManager(t, m)
	var tr ReadTrace
	plain := testing.AllocsPerRun(200, func() { _, _ = m.Get("key", math.MaxUint64) })
	traced := testing.AllocsPerRun(200, func() { _, _ = m.GetTraced("key", math.MaxUint64, &tr) })
	if traced > plain {
		t.Fatalf("traced read allocates %v, plain %v", traced, plain)
	}
}
