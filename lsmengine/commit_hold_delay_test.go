package lsmengine

import (
	"fmt"
	"testing"
	"time"
)

// TestCommitHoldDelay checks that the experiment-only delay lands inside the
// commit's exclusive hold, between the WAL append and the memtable apply, and
// that zero leaves the hold unchanged.
func TestCommitHoldDelay(t *testing.T) {
	for _, mode := range []SyncMode{SyncModeApproachA, SyncModeApproachAMin, SyncModeApproachB} {
		for _, delay := range []time.Duration{0, 300 * time.Microsecond, 2 * time.Millisecond} {
			t.Run(fmt.Sprintf("%s/%v", mode, delay), func(t *testing.T) {
				m := newReadPathManager(t, Config{Mode: mode, DisableWALSync: true, CommitHoldDelay: delay})
				if err := m.SetSyncObserver(nil, hrNowNanos); err != nil {
					t.Fatal(err)
				}
				var p WritePhases
				for i := 0; i < 5; i++ {
					tx := m.Begin()
					tx.Put(fmt.Sprintf("k%d", i), "value")
					tx.Phases = &p
					if err := tx.Commit(); err != nil {
						t.Fatal(err)
					}
					ordered(t, "commit", p.ArrivalNs, p.AcquiredNs, p.ValidatedNs, p.WalWriteDoneNs, p.WalSyncDoneNs, p.AppliedNs, p.ReleasedNs)
					inside := time.Duration(p.AppliedNs - p.WalSyncDoneNs)
					hold := time.Duration(p.ReleasedNs - p.AcquiredNs)
					if inside < delay || hold < delay {
						t.Fatalf("delay %v: apply phase %v, hold %v", delay, inside, hold)
					}
					if delay == 0 && inside > time.Millisecond {
						t.Fatalf("zero delay, apply phase %v", inside)
					}
				}
				if v, err := m.Get("k4", ^uint64(0)); err != nil || v != "value" {
					t.Fatalf("read back %q %v", v, err)
				}
			})
		}
	}
}

func TestSetCommitHoldDelay(t *testing.T) {
	m := newReadPathManager(t, Config{Mode: SyncModeApproachAMin, DisableWALSync: true})
	if err := m.SetSyncObserver(nil, hrNowNanos); err != nil {
		t.Fatal(err)
	}
	commit := func(key string) WritePhases {
		var p WritePhases
		tx := m.Begin()
		tx.Put(key, "v")
		tx.Phases = &p
		if err := tx.Commit(); err != nil {
			t.Fatal(err)
		}
		return p
	}
	m.SetCommitHoldDelay(time.Millisecond)
	if p := commit("a"); p.AppliedNs-p.WalSyncDoneNs < int64(time.Millisecond) {
		t.Fatalf("set delay not applied: %d ns", p.AppliedNs-p.WalSyncDoneNs)
	}
	m.SetCommitHoldDelay(-5)
	if p := commit("b"); p.AppliedNs-p.WalSyncDoneNs > int64(time.Millisecond) {
		t.Fatalf("negative delay not cleared: %d ns", p.AppliedNs-p.WalSyncDoneNs)
	}
}
