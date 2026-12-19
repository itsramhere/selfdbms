# Revision handoff: Section IX, caveat placement, definitions (eight-page paper)

Branch verified: `research/x-cloudlab-4p3vrk`, clean and level with `origin` before editing (tip
`2cddcd3`); Campaign H and F evidence read from the outputs committed at `11fdceb`
(`research/experiments/phase_i7/X_CLOUDLAB2/analysis/`), session one from `b2be586`
(`X_CLOUDLAB/analysis/`). No campaign was launched, no model refitted, no threshold changed, no
verdict rescored. Nothing was submitted anywhere.

Deliverables: `paper.pdf` (8 pages), `paper.tex`, `paper/revision/paper_diff.pdf` and
`paper_diff.tex` (latexdiff against `2cddcd3`), `paper/revision/paper_tex.diff` (plain diff).

## Edits by section

- **Abstract.** Leads with the measured result (27/28 Linux settings within 5% of k, k in {1,2};
  the 2.138 exception at k=2, r=16, d=0; count ~1 under both locks; Distinct 0.721-0.825 vs
  0.997-0.999). Windows scope on 2.66x and 69%; D (writers) and E (direct NVMe) separated; model
  scope stated positively with the Lease renewal failure; "memory hits explain the rest" removed.
- **I.** "approximately"; contribution bullets rewritten to the same claims; signpost to IX deleted.
- **II.** Go `rwmutex.go` and `runtime/sema.go` (Go 1.26.3) cited; two sentences condensed.
- **III.** Both experiment-only settings (k=1 flag, F's commit-hold wait) stated with the design.
- **IV.** Host sentence reconciled with the file copy; saturated vs paced writer, service and
  response time, the 0.95 overload flag, open/closed readers, trial durations and pauses defined;
  Table II gains a Pause column and separates Paced from Settled; statistics paragraph keeps the
  author-selected margin and Holm-within-family scope, CI levels, rounds as replication unit,
  retries; protocol paragraph holds freezing before confirmatory trials, pilot exclusion, earlier-
  trace motivation for H and F, sole experimenter, the three deviations, "no verdict changed", and
  the pointer to extended report Appendix D-C.
- **Table III.** Band test described as "95% CI within 5% of k"; H-CA2/H-CE2/H-CA3 split with
  counts; renewal row labels CoarseLock 28/28 and failing Lease cells A 2/16, D 4/8, E 4/4; H-X
  listed separately as the manipulation check.
- **V.** Censored-tail explanation now sits with the failed p99 test; CI levels added; Lease vs
  Snapshot paragraph moved here and shortened.
- **VI-A.** Identity R = qrW separated from the prediction q ~ k; decomposition q = (A/J)(N/(rA));
  measured k (2 in every k=2 trial, at most 1.0011 at k=1; configured on Windows); background flush
  publications not counted; in H, q/k from counters and the traced Count differ by at most 0.0003
  per cell; aggregate conditions for the second factor.
- **VI-B.** Lease/Snapshot range sentence completed; "ratio of read ratios" defined with numerator
  and denominator; +/-5% band explained; 16 + 8 + 4 = 28 settings; 95% CIs given.
- **Table IV.** Trial ranges vs setting means labelled; failing row has its 95% CI; the k=1 setting
  at r=16, d=0 (1.024, passing) is counted once, in the passing row.
- **VI-C.** Zero-delay exception given once (2.138, 95% CI, 6.9% above k=2, r=16, d=0), persisted
  under phase-fair, cause open; renewal predictor defined, why 27/28 and 28/28 coexist (-6.4% error
  passes the 15% point criterion); Lease counts pointed to Table III; the phase-fair Lease result
  summarized, details left to extended report VIII-D.
- **VII.** Metric definitions (window, assignment, Count, Distinct, repeats per slot, repeat share,
  missing readers, pooling and round averaging, no ring overwrite); block-free defined from
  `io_blocks`; tracing caveat and H-CB1 placed before trace results; H-CB2 kept separate from H;
  mechanism cites both Go sources and distinguishes the stamped Lock call from Go's internal
  announcement; H-I1 described as a per-lock band test, not equivalence; H-I3 paired 95% CIs for
  all four contrasts; H-I4 described as the predicted timing signature against the two named
  rivals; observed vs inferred paragraph; reads per window vs reads per second (1.006/1.004 vs
  0.955); "complete participation" and "not stealing" replaced.
- **Fig. 3.** Arrow marks reader 0's 0.5 us block-free read; legend says ">=1 SSTable block" and
  "no SSTable block"; caption says the trace records lock events only; time axis unchanged.
- **Table V.** Caption defines Count, Distinct, repeat share, pooling and averaging; PF/Go ratios
  labelled exploratory.
- **VIII.** Retitled "The Writer's Hold and Key Overlap"; Snapshot, sixteen closed readers, zero
  delay, fixed paced rates, WAL sync off and the artificial hold named before results; H-F2 as
  2.8% lower within the margin (90% CI); 1.254 within read keys vs 1.29 relative to shadow; the
  1.31 bound compared with 1.254 and kept descriptive; H-F4 and the rival in the requested wording,
  rival labelled unadjusted TOST without a Holm family; H-X as the manipulation check. Fig. 4 moved
  into Section VIII and its caption corrected ("2.8% lower ... within the equivalence margin").
- **IX.** Replaced by "Scope and Validity", one paragraph, 94 words (was about 340 words, two
  internal headings and a four-item list). The supplied text matched the protocols; the only change
  joins "page cache" and "Campaign E" with a semicolon. It sits in one column (page 7, left) with no
  float inside it, and the conclusion begins the next column.
- **X.** Ends with the engineering implication that a correct count can conceal uneven
  participation; no caveat inventory.
- **Artifact Availability.** Immutable evidence commits `b2be586` and `11fdceb`, with paths to the
  extended report, evidence map and reproduction commands.
- **Extended report** (consistency only): "did not change", "the same aggregate rate", "memory hits
  explain the rest" and "is not stealing" replaced with the scoped wording.
- **Figures.** New figures now embed DejaVu Sans (TrueType), like the earlier figures; the Inter
  (CFF) fonts behind Poppler's two "font type mismatch" warnings are gone, and `pdftotext` on the
  compiled paper reports no warning.

Body word count (abstract to acknowledgment, source tokens): 4,558 before, 4,350 after.

## Claim-to-evidence check

Recomputed independently from the frozen outputs (script output; every line passed):

```
OK   27/28 bands; only CA_r16_d0000_second fails
OK   passing means within 5% of k
OK   exception q 2.138 [2.136, 2.139], 6.9% above 2
OK   Lease renewal failures 2/16, 4/8, 4/4; CoarseLock 28/28
OK   r16 d0 CoarseLock model error -6.4% passes
OK   H-CA2 4/6, H-CE2 2/2, H-CA3 4/4
OK   H-CB1 29/32, H-CB2 0/4
OK   traced Lease max 1.153 (15.3%)
OK   H-I1 8/8 count 1.001-1.009
OK   Go distinct 0.721-0.825
OK   PF distinct 0.997-0.999 (H-I2 4/4)
OK   H-I3 4/4, H-I4 4/4
OK   r16 d20: count 1.006/1.004, PF/Go R 0.955
OK   r16 d0 Go: count-distinct 0.744/slot, repeat share 0.717/read
OK   d0 PF q 2.037, 2.114 (excess persists)
OK   F: H-F1..F4, H-X supported
OK   F2 0.972, 90% CI [0.960, 0.984], 2.8% lower
OK   same-key 1.254 [1.241, 1.267] 90%; interaction 1.29 [1.266, 1.314]
OK   bound 1.31 > 1.254
```

| Claim (location) | Evidence |
|---|---|
| 2,499 Windows trials (abstract, Table II) | `\FollowTotalTrials` in `paper/generated/followup.tex`, unchanged from the previous revision |
| 1,640 Linux trials (abstract) | `counts` in the seven Linux outputs; `x_cloudlab_paper_outputs.trial_counts` |
| 2.66x median response; 69% fewer writes (abstract, I, V, X; Windows) | `\SettledMedianClosed` (settled results); Mixed S at 2 ms (`x_readcost_results.json`), unchanged |
| 27/28 within 5% of k; 2.138 exception (abstract, I, VI, Tables III-IV) | S1 `H_CA1`, `H_CD1`, `H_CE1` settings |
| Renewal: CoarseLock 28/28; Lease 2/16, 4/8, 4/4 (abstract, Table III, VI-C) | S1 `H_CA4`, `H_CD2`, `H_CE3` |
| H-CA2 4/6, H-CE2 2/2, H-CA3 4/4 (Table III, VI-B) | S1 `clcoupling.json`, `clnvme.json` |
| H-CB1 29/32, H-CB2 0/4 (Table III, VII) | S1 `cltrace.json` |
| Count 1.001-1.009, Distinct Go 0.721-0.825, PF 0.997-0.999, H-I1..I4 (abstract, Table III, VII, X) | S2 `clident.json` `H_I1`-`H_I4`, `cells_descriptive` |
| Table V, every cell | S2 `cells_descriptive[*].{q,a_count,a_distinct,repeat_share}.mean`, `phasefair_over_go` (macro `TblLockRows`) |
| F results, H-X, rival (abstract, Table III, VIII) | S2 `clmemhold.json.gz` `H_F1`-`H_F4`, `H_X`, `rate_effect_context`, `sync_rival` |
| Conclusion | restates the claims above; no new number |

## Unresolved discrepancies and limits of this check

1. (Resolved in the final revision; see `paper/revision/FINAL_VERIFICATION.md`.)
   `research/experiments/phase_i7/X_READCOST/analysis_followup/x_followup_results.json` was
   git-ignored and absent from every branch, so `paper/check_revision_numbers.py --verify` cannot run
   its follow-up and main-paper provenance checks here (all other checks pass). The Windows macros
   are unchanged from the previous revision; re-run `--verify` where that file exists.
2. H-CB2: the protocol text described the count form; the frozen code measured Distinct. The paper
   reports the code's verdict (failed) and does not reclassify it.
3. H-I4's pending share is measured against the stamped writer `Lock` call, which precedes Go's
   internal pending-writer announcement; repeats between the two are counted as pending. The paper
   says so; the size of that window is not measured.
4. H-I1 tests each lock against a band; no equivalence test between locks was pre-specified, and the
   PF/Go throughput ratios are exploratory.
5. The F rival ("no synchronization penalty") was pre-specified as reported only: unadjusted TOST,
   no Holm family. It is labelled that way.
6. Windows k is the configured count; only the Linux campaigns measured it.
7. Count - Distinct at r=16, d=0 under Go is 0.744 from unrounded means; the rounded table values
   give 0.743.
8. Artifact link: the repository is public (GitHub API `visibility: public`) and the repository page,
   a file at `11fdceb` and the extended report at `2cddcd3` returned HTTP 200, but this session's
   proxy may add credentials, so a truly unauthenticated check was not possible from here. The paper
   cites immutable evidence commits; the paper source itself is on the branch, and no tag was pushed.
9. Target venue unknown: page limit, anonymity and AI-disclosure rules have not been checked. The
   paper is 8 pages including references, with the last page mostly references.
