package harness2

import "fmt"

// X-clmemhold-v1 separates write rate from free share. Each paced rate runs
// with WAL sync off and a commit hold delay chosen to add 0, 0.15, 0.30 and
// 0.45 to the writer's hold share (delay = added share / rate), on read keys
// (same) and on never-read keys (shadow), plus WAL-sync-on cells with no delay.
var memholdDelays = map[int][]int{183: {0, 820, 1640, 2459}, 732: {0, 205, 410, 615}}

// MemholdCellIDs lists the campaign's cells in a fixed order.
func MemholdCellIDs() []string {
	var ids []string
	for _, rate := range []int{183, 732} {
		for _, domain := range []string{"same", "shadow"} {
			for _, d := range memholdDelays[rate] {
				ids = append(ids, fmt.Sprintf("MH_w%04d_%s_d%04d", rate, domain, d))
			}
			ids = append(ids, fmt.Sprintf("MH_w%04d_%s_sync", rate, domain))
		}
	}
	return ids
}

// IsMemholdCell reports whether s is exactly one planned X-clmemhold-v1 cell:
// the cell ID fixes rate, key domain, WAL sync and commit hold delay.
func (s Spec) IsMemholdCell() bool {
	if s.Block != string(BlockX4) || s.Arm != "B" || s.WriterConcurrency != 1 {
		return false
	}
	for _, rate := range []int{183, 732} {
		for _, domain := range []string{"same", "shadow"} {
			wantDomain := ""
			if domain == "shadow" {
				wantDomain = "shadow"
			}
			if s.PacedWriteRatePerSec != float64(rate) || s.WriteKeyDomain != wantDomain {
				continue
			}
			if s.Cell == fmt.Sprintf("MH_w%04d_%s_sync", rate, domain) {
				return s.WalSync && s.CommitHoldDelayUs == 0
			}
			for _, d := range memholdDelays[rate] {
				if s.Cell == fmt.Sprintf("MH_w%04d_%s_d%04d", rate, domain, d) {
					return !s.WalSync && s.CommitHoldDelayUs == d
				}
			}
		}
	}
	return false
}
