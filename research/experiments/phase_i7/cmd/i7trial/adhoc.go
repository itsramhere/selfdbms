package main

import (
	"errors"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"time"

	"owndbms/research/experiments/phase_i7/harness2"
)

// adhocFlags configures one exploratory X trial from the command line, for
// calibration and smoke checks. Its envelope schema differs from a campaign
// trial's, so the ledger and the analyses reject it.
type adhocFlags struct {
	enabled                                 bool
	names                                   map[string]bool
	dataDir                                 string
	readers, writers, memtableMiB           int
	durationMs, warmupMs                    int
	seed                                    int64
	readDelay, readerDelay, validationDelay time.Duration
	pacedRate                               float64
	inlineFlushCheck, phaseStats, trace     bool
	disjointWriteKeys, directIO             bool
	traceRing                               int
}

func registerAdhocFlags(fs *flag.FlagSet) *adhocFlags {
	a := &adhocFlags{names: map[string]bool{}}
	before := map[string]bool{}
	fs.VisitAll(func(f *flag.Flag) { before[f.Name] = true })
	fs.IntVar(&a.readers, "readers", 4, "adhoc: closed-loop reader goroutines")
	fs.IntVar(&a.writers, "writers", 1, "adhoc: writer goroutines")
	fs.IntVar(&a.memtableMiB, "memtable-mib", 1, "adhoc: memtable flush threshold in MiB")
	fs.IntVar(&a.durationMs, "duration-ms", 10000, "adhoc: measurement window")
	fs.IntVar(&a.warmupMs, "warmup-ms", 2000, "adhoc: read-only warmup")
	fs.Int64Var(&a.seed, "seed", 1, "adhoc: request stream seed")
	fs.StringVar(&a.dataDir, "data-dir", "", "adhoc: empty or absent trial directory (default under the OS temp directory)")
	fs.DurationVar(&a.readDelay, "read-delay", 0, "adhoc: delay for reader lookups and writer validation together")
	fs.DurationVar(&a.readerDelay, "reader-delay", 0, "adhoc: delay for reader lookups only (default: -read-delay)")
	fs.DurationVar(&a.validationDelay, "writer-validation-delay", 0, "adhoc: delay for commit validation reads only (default: -read-delay)")
	fs.Float64Var(&a.pacedRate, "paced-write-rate", 0, "adhoc: writes/s offered by one paced writer (0 = free-running)")
	fs.BoolVar(&a.inlineFlushCheck, "inline-flush-check", false, "adhoc: check the flush threshold inside the commit's first lock hold (k=1)")
	fs.BoolVar(&a.phaseStats, "phase-stats", false, "adhoc: report means of lock waits, holds and the work between them")
	fs.BoolVar(&a.trace, "trace-phases", false, "adhoc: also write every operation's phase boundaries to <out>_phases.csv.gz")
	fs.IntVar(&a.traceRing, "trace-ring", 0, "adhoc: operations kept per worker (0 = default)")
	fs.BoolVar(&a.disjointWriteKeys, "disjoint-write-keys", false, "adhoc: each writer writes its own keys, never read and never written by another writer")
	fs.BoolVar(&a.directIO, "direct-io", false, "adhoc: SSTable point reads bypass the page cache (O_DIRECT on Linux); requires zero injected delay")
	fs.VisitAll(func(f *flag.Flag) {
		if !before[f.Name] {
			a.names[f.Name] = true
		}
	})
	fs.BoolVar(&a.enabled, "adhoc", false, "run one exploratory X trial configured by flags")
	return a
}

// set lists the adhoc flags present on the command line.
func (a *adhocFlags) set(fs *flag.FlagSet) []string {
	var used []string
	fs.Visit(func(f *flag.Flag) {
		if a.names[f.Name] {
			used = append(used, f.Name)
		}
	})
	sort.Strings(used)
	return used
}

func wholeMicroseconds(name string, d time.Duration) (int, error) {
	if d < 0 || d%time.Microsecond != 0 {
		return 0, fmt.Errorf("-%s must be a non-negative whole number of microseconds, got %v", name, d)
	}
	return int(d / time.Microsecond), nil
}

func (a *adhocFlags) spec(fs *flag.FlagSet, arm string) (harness2.Spec, error) {
	s := harness2.Spec{
		Schema: "i7.trial-spec.v1", TrialID: "adhoc_" + sanitize(arm), Block: "X1", Cell: "ADHOC", WorkloadID: "X-adhoc",
		Arm: arm, Seed: a.seed, ReaderConcurrency: a.readers, WriterConcurrency: a.writers,
		KeyspaceCardinality: 10000, InitialSSTableCount: 4, InitialKeysPerSSTable: 2500,
		ExpectedReaderSetSize: 4, TargetReadHitRatio: .95, ReadDistribution: "uniform",
		WarmupDurationMs: a.warmupMs, MeasurementDurationMs: a.durationMs, CooldownDurationMs: 200,
		WalSync: true, InstrumentSync: true, ReadPath: "block",
		MemtableThresholdBytes: int64(a.memtableMiB) << 20, InlineFlushCheck: a.inlineFlushCheck,
		DataDir: a.dataDir, PhaseStats: a.phaseStats, TracePhases: a.trace, TraceRing: a.traceRing,
	}
	if a.readers < 0 || a.writers < 0 || a.memtableMiB < 1 || a.durationMs < 1 || a.warmupMs < 0 {
		return s, errors.New("readers, writers and warmup must be >= 0; memtable and duration must be >= 1")
	}
	if a.pacedRate != 0 {
		s.Block, s.PacedWriteRatePerSec = "X4", a.pacedRate
	}
	if a.disjointWriteKeys {
		s.WriteKeyDomain = harness2.WriteKeyDisjoint
	}
	if a.directIO {
		s.ReadPath = "direct"
	}
	var err error
	if s.ReadIODelayUs, err = wholeMicroseconds("read-delay", a.readDelay); err != nil {
		return s, err
	}
	for _, name := range a.set(fs) {
		var d time.Duration
		var target **int
		switch name {
		case "reader-delay":
			d, target = a.readerDelay, &s.ReaderDelayUs
		case "writer-validation-delay":
			d, target = a.validationDelay, &s.WriterValidationDelayUs
		default:
			continue
		}
		us, err := wholeMicroseconds(name, d)
		if err != nil {
			return s, err
		}
		*target = &us
	}
	if s.DataDir == "" {
		s.DataDir = filepath.Join(os.TempDir(), fmt.Sprintf("i7adhoc_%s_%d", sanitize(arm), time.Now().UnixNano()))
	}
	_, err = s.ResolveMode()
	return s, err
}

func runAdhoc(rt RuntimeInfo, a *adhocFlags, arm, outPath, platformPath, gitRev string) int {
	if arm == "" || outPath == "" {
		fmt.Fprintln(os.Stderr, "usage: i7trial -adhoc -mode A|AMIN|B -out F.json [adhoc flags]")
		return exitUsage
	}
	spec, err := a.spec(flag.CommandLine, arm)
	if err != nil {
		fmt.Fprintln(os.Stderr, "[i7trial] adhoc:", err)
		return exitUsage
	}
	start := time.Now()
	env := &Envelope{Schema: "i7.adhoc.v1", TrialID: spec.TrialID, Block: spec.Block, Cell: spec.Cell, Arm: arm, Spec: &spec, Runtime: rt, Platform: readPlatformManifest(platformPath)}
	env.Timing.StartedUTC = start.UTC().Format(time.RFC3339Nano)
	res, err := harness2.Run(spec, toEnvironment(env.Platform), gitRev)
	env.Status, env.Result = "FAILED", res
	if res != nil {
		env.Status, env.Error, env.DataDirRemoved = res.Status, res.Error, res.LSMDiagnostics.DataDirRemoved
	}
	if err != nil {
		env.Status, env.Error = "FAILED", err.Error()
	}
	if err == nil && res.PhaseTrace != nil {
		if err := writePhaseTrace(outPath, res.PhaseTrace); err != nil {
			env.Status, env.Error = "FAILED", "phase trace: "+err.Error()
		}
	}
	env.Timing.FinishedUTC = time.Now().UTC().Format(time.RFC3339Nano)
	env.Timing.WallMs = time.Since(start).Milliseconds()
	if err := writeJSONAtomic(outPath, env); err != nil {
		fmt.Fprintln(os.Stderr, "[i7trial] write output:", err)
		return exitTrialFailed
	}
	if env.Status != "SUCCESS" {
		fmt.Fprintf(os.Stderr, "[i7trial] adhoc %s failed: %s\n", arm, env.Error)
		return exitTrialFailed
	}
	fmt.Printf("[i7trial] adhoc %s OK: reads/s=%.1f writes/s=%.1f read_p50=%.1fus\n", arm,
		res.Throughput.ReadOpsPerSec, res.Throughput.WriteOpsPerSec, float64(res.LatencyRead.P50Nanos)/1000)
	return exitOK
}
