package main

import (
	"flag"
	"io"
	"testing"
)

func parseAdhoc(t *testing.T, args ...string) (*adhocFlags, *flag.FlagSet) {
	t.Helper()
	fs := flag.NewFlagSet("t", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	a := registerAdhocFlags(fs)
	if err := fs.Parse(args); err != nil {
		t.Fatal(err)
	}
	return a, fs
}

func TestAdhocDelays(t *testing.T) {
	value := func(p *int) int {
		if p == nil {
			return -1
		}
		return *p
	}
	for _, tc := range []struct {
		args                       []string
		legacy, reader, validation int
	}{
		{nil, 0, -1, -1},
		{[]string{"--read-delay", "20us"}, 20, -1, -1},
		{[]string{"--reader-delay", "200us"}, 0, 200, -1},
		{[]string{"--writer-validation-delay", "2ms"}, 0, -1, 2000},
		{[]string{"--read-delay", "20us", "--writer-validation-delay", "0"}, 20, -1, 0},
	} {
		a, fs := parseAdhoc(t, tc.args...)
		s, err := a.spec(fs, "A")
		if err != nil {
			t.Fatal(err)
		}
		if s.ReadIODelayUs != tc.legacy || value(s.ReaderDelayUs) != tc.reader || value(s.WriterValidationDelayUs) != tc.validation {
			t.Fatalf("%v: legacy=%d reader=%d validation=%d", tc.args, s.ReadIODelayUs, value(s.ReaderDelayUs), value(s.WriterValidationDelayUs))
		}
	}
	for _, args := range [][]string{{"-read-delay", "1500ns"}, {"-reader-delay", "-1us"}, {"-memtable-mib", "0"}} {
		a, fs := parseAdhoc(t, args...)
		if _, err := a.spec(fs, "A"); err == nil {
			t.Fatalf("%v accepted", args)
		}
	}
}

func TestAdhocFlagsAreRejectedForSpecTrials(t *testing.T) {
	a, fs := parseAdhoc(t, "-reader-delay", "1us", "-writers", "2")
	if used := a.set(fs); len(used) != 2 || used[0] != "reader-delay" || used[1] != "writers" {
		t.Fatalf("detected %v", used)
	}
	if a, fs = parseAdhoc(t); len(a.set(fs)) != 0 {
		t.Fatal("defaults reported as set")
	}
}

func TestAdhocWriterAndReadPathFlags(t *testing.T) {
	a, fs := parseAdhoc(t, "--writers", "8", "--disjoint-write-keys", "--direct-io", "--inline-flush-check")
	s, err := a.spec(fs, "AMIN")
	if err != nil {
		t.Fatal(err)
	}
	if s.WriterConcurrency != 8 || s.WriteKeyDomain != "disjoint" || s.ReadPath != "direct" || !s.InlineFlushCheck {
		t.Fatalf("flags not applied: %+v", s)
	}
	for _, args := range [][]string{
		{"--writers", "9", "--disjoint-write-keys"},
		{"--direct-io", "--read-delay", "20us"},
		{"--direct-io", "--reader-delay", "20us"},
	} {
		a, fs := parseAdhoc(t, args...)
		if _, err := a.spec(fs, "A"); err == nil {
			t.Fatalf("%v accepted", args)
		}
	}
}
