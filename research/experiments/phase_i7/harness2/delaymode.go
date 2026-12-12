package harness2

import "fmt"

// These identities scope new outcome recording without changing earlier cells.
func (s Spec) IsLowdoseCell() bool {
	if s.Block != "X1" || s.WriterConcurrency != 1 || (s.Arm != "A" && s.Arm != "AMIN") || s.ReadDelayMode != "" || s.LockPolicy != "" {
		return false
	}
	for _, r := range []int{4, 16} {
		for _, d := range []int{0, 20} {
			for _, path := range []string{"second", "inline"} {
				if s.Cell == fmt.Sprintf("LD_r%02d_d%04d_%s", r, d, path) && s.ReaderConcurrency == r && s.ReadIODelayUs == d && s.InlineFlushCheck == (path == "inline") {
					return true
				}
			}
		}
	}
	return false
}

func (s Spec) IsDelaymodeCell() bool {
	if s.Block != "X1" || s.WriterConcurrency != 1 || (s.Arm != "A" && s.Arm != "AMIN") || s.InlineFlushCheck || s.LockPolicy != "" {
		return false
	}
	for _, r := range []int{4, 16} {
		for j, treatment := range []string{"d0200_spin", "d2000_spin", "d2000_sleep"} {
			mode := ""
			if j == 1 {
				mode = "spin"
			}
			if s.Cell == fmt.Sprintf("DM_r%02d_%s", r, treatment) && s.ReaderConcurrency == r && s.ReadIODelayUs == []int{200, 2000, 2000}[j] && s.ReadDelayMode == mode {
				return true
			}
		}
	}
	return false
}
