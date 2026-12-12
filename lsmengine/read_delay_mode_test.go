package lsmengine

import (
	"fmt"
	"testing"
	"time"
)

func TestInjectReadDelayModeDeadline(t *testing.T) {
	for _, spin := range []bool{false, true} {
		for _, delay := range []time.Duration{0, 200 * time.Microsecond, 2 * time.Millisecond} {
			var now int64
			var sleeps []time.Duration
			yields := 0
			readDelayUntil(delay, spin, func() int64 { return now }, func(d time.Duration) {
				sleeps = append(sleeps, d)
				now += d.Nanoseconds()
			}, func() { yields++; now += int64(100 * time.Microsecond) })
			wantSleep := !spin && delay >= time.Millisecond
			if (len(sleeps) != 0) != wantSleep || (wantSleep && (len(sleeps) != 1 || sleeps[0] != delay-500*time.Microsecond)) {
				t.Fatalf("spin=%v delay=%v sleeps=%v", spin, delay, sleeps)
			}
			if now != delay.Nanoseconds() || (delay > 0 && yields == 0) {
				t.Fatalf("spin=%v delay=%v deadline=%d yields=%d", spin, delay, now, yields)
			}
		}
	}
}

func TestReadDelaySpinDeadline(t *testing.T) {
	start := hrNowNanos()
	injectReadDelay(2*time.Millisecond, true)
	if hrNowNanos()-start < int64(2*time.Millisecond) {
		t.Fatal("spin returned before deadline")
	}
}

func TestReadDelaySpinReaders(t *testing.T) {
	for _, mode := range []SyncMode{SyncModeApproachA, SyncModeApproachAMin, SyncModeApproachB} {
		for _, spin := range []bool{false, true} {
			t.Run(fmt.Sprintf("%s/spin=%v", mode, spin), func(t *testing.T) {
				m := newReadPathManager(t, Config{Mode: mode, ReadIODelay: 2 * time.Millisecond, ReadDelaySpin: spin})
				check := func(want int) {
					t.Helper()
					readers := m.ActiveSSreaders
					if mode == SyncModeApproachB {
						snap, err := m.AcquireSnapshot()
						if err != nil {
							t.Fatal(err)
						}
						defer m.ReleaseSnapshot(snap)
						for _, shared := range snap.Readers() {
							readers = append(readers, shared.Reader)
						}
					}
					if len(readers) != want {
						t.Fatalf("readers=%d want %d", len(readers), want)
					}
					for _, r := range readers {
						if r.ReadDelaySpin != spin || r.ReadIODelay != 2*time.Millisecond {
							t.Fatal("reader lost delay option")
						}
					}
				}
				for k := 0; k < 2; k++ {
					tx := m.Begin()
					tx.Put(fmt.Sprintf("key%d", k), "value")
					if err := tx.Commit(); err != nil {
						t.Fatal(err)
					}
					flushReadPathManager(t, m)
					check(k + 1)
				}
				if err := m.CompactAll(); err != nil {
					t.Fatal(err)
				}
				check(1)
			})
		}
	}
}
