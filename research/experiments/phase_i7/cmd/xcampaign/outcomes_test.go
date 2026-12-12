package main

import (
	"path/filepath"
	"testing"

	"owndbms/research/experiments/phase_i7/harness2"
)

func TestNewCampaignZerosAreOutcomes(t *testing.T) {
	for _, s := range []harness2.Spec{makeLowdosePlan(20261113).Trials[0], makeDelaymodePlan(20261114).Trials[0]} {
		r := harness2.TrialResult{TrialID: s.TrialID, Status: "SUCCESS",
			Operations: harness2.OperationCounts{ReadOpsCompleted: 10},
			Timestamps: harness2.TimestampInfo{MeasuredWindowNs: 1}}
		path := filepath.Join(t.TempDir(), "trial.json")
		write := func() {
			t.Helper()
			if err := writeJSON(path, map[string]any{"schema": "i7.trial.v1", "trial_id": s.TrialID, "status": "SUCCESS", "result": r}); err != nil {
				t.Fatal(err)
			}
		}
		write()
		if resultStatus(path, s) != "SUCCESS" {
			t.Fatal("zero commits rejected")
		}
		r.Operations.ValidationErrorCount = 1
		write()
		if resultStatus(path, s) != "FAILED" {
			t.Fatal("engine fault accepted")
		}
		r.Operations.ValidationErrorCount = 0
		r.Operations.ErrorOpsCount = 1
		write()
		if resultStatus(path, s) != "FAILED" {
			t.Fatal("engine error accepted")
		}
		r.Operations.ErrorOpsCount = 0
		r.Operations.ReadOpsCompleted = 0
		write()
		if resultStatus(path, s) != "SUCCESS" {
			t.Fatal("zero reads rejected")
		}
	}
}
