package lsmengine

import (
	"fmt"
	"testing"
	"time"
)

// Only the delayed side may pay the delay. The undelayed side is judged on its
// fastest of five attempts so scheduler noise cannot fail the test.
func TestSplitReadDelays(t *testing.T) {
	const delay = 40 * time.Millisecond
	zero, d := time.Duration(0), delay
	for _, mode := range []SyncMode{SyncModeApproachA, SyncModeApproachAMin, SyncModeApproachB} {
		for _, tc := range []struct {
			name               string
			legacy             time.Duration
			reader, validation *time.Duration
			slowRead, slowVal  bool
		}{
			{name: "none"},
			{name: "legacy_delays_both", legacy: delay, slowRead: true, slowVal: true},
			{name: "reader_only", reader: &d, slowRead: true},
			{name: "validation_only", validation: &d, slowVal: true},
			{name: "reader_overrides_legacy", legacy: delay, reader: &zero, slowVal: true},
			{name: "validation_overrides_legacy", legacy: delay, validation: &zero, slowRead: true},
		} {
			t.Run(fmt.Sprintf("%s/%s", mode, tc.name), func(t *testing.T) {
				m := newReadPathManager(t, Config{Mode: mode, ReadIODelay: tc.legacy, ReaderDelay: tc.reader, WriterValidationDelay: tc.validation})
				m.SetWALSync(false)
				tx := m.Begin()
				for i := 0; i < 5; i++ {
					tx.Put(fmt.Sprintf("key%d", i), "value")
				}
				if err := tx.Commit(); err != nil {
					t.Fatal(err)
				}
				flushReadPathManager(t, m)
				check := func(what string, slow bool, op func(i int) error) {
					t.Helper()
					fastest := time.Hour
					for i := 0; i < 5; i++ {
						start := hrNowNanos()
						if err := op(i); err != nil {
							t.Fatal(err)
						}
						fastest = min(fastest, time.Duration(hrNowNanos()-start))
					}
					if slow != (fastest >= delay) {
						t.Fatalf("%s: fastest %v, delayed=%v, want delayed=%v", what, fastest, !slow, slow)
					}
				}
				check("read", tc.slowRead, func(i int) error {
					_, err := m.Get(fmt.Sprintf("key%d", i), ^uint64(0))
					return err
				})
				// Each commit validates a key that is only in the SSTable.
				check("validation", tc.slowVal, func(i int) error {
					tx := m.Begin()
					tx.Put(fmt.Sprintf("key%d", i), "new")
					return tx.Commit()
				})
			})
		}
	}
}

func TestSplitReadDelaySurvivesCompaction(t *testing.T) {
	reader, validation := 3*time.Microsecond, 5*time.Microsecond
	m := newReadPathManager(t, Config{Mode: SyncModeApproachAMin, ReadIODelay: time.Microsecond, ReaderDelay: &reader, WriterValidationDelay: &validation})
	for i := 0; i < 2; i++ {
		tx := m.Begin()
		tx.Put(fmt.Sprintf("key%d", i), "value")
		if err := tx.Commit(); err != nil {
			t.Fatal(err)
		}
		flushReadPathManager(t, m)
	}
	if err := m.CompactAll(); err != nil {
		t.Fatal(err)
	}
	for _, r := range m.ActiveSSreaders {
		if r.ReadIODelay != reader || r.ValidationDelay == nil || *r.ValidationDelay != validation {
			t.Fatalf("compacted reader lost its delays: read=%v validation=%v", r.ReadIODelay, r.ValidationDelay)
		}
	}
}
