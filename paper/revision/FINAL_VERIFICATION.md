# Final minor revision: edits and verification report

Baseline: `6a4ec18`. Deliverables: `paper.pdf` (8 pages), `paper_extended.pdf` (30 pages),
`paper/revision/paper_diff_final.pdf` (latexdiff against `6a4ec18`) and `paper_tex_final.diff`.
These were preserved unchanged: the central contribution, every experimental result, the frozen
hypotheses and their verdicts, and the 94-word Scope and Validity section (checked byte-identical to
`6a4ec18`). There were no new experiments, models, thresholds or contributions.

## Edits by section

| Where | Change | Evidence |
|---|---|---|
| Abstract | 240 to 209 words (source count, each macro one word; `pdftotext` gives 214 because it splits math tokens). It keeps the 2.66x and 69% Windows costs, 27/28 Linux bands, the 2.138 exception, the CoarseLock scope, the renewal failure for leases, Count of about one under both locks, Distinct 0.721--0.825 against 0.997--0.999, and the free-time result. The key-overlap clause was dropped because it is a supporting result. | unchanged macros |
| I | Contribution 2: "halved them. (Section VI)." became "halved them (Section VI)." Contribution 1 gained a comma after "below writer capacity". | punctuation |
| IV Workload | "A, B, D, E and H inject the reader's delay only ... E instead ..." was self-contradictory. It now reads: A, B, D and H inject reader delay only, with zero validation delay; C, E and F inject none; E reads data blocks through `O_DIRECT`. Also "sleeps then spins" became "sleeps and then spins". | claim map L40 |
| V | The Lease vs Snapshot sentence overstated equivalence ("matched ... except at 256 tables and sixteen readers"). It now says the following. With a free writer, all 16 table-count read and write tests were equivalent, as were paced writes (12/12). Read-only reads declined with table count (H-T1) and were below the margin at 64 tables with 16 readers (0.851) and at 256 tables with both reader counts (0.712, 0.663). Paced closed-reader reads were equivalent in 5/6 cells, and read equivalence was not established at the higher follow-up rates. Publication waits were not shown equivalent. One Oxford comma was removed for consistency. | L37--L39 |
| VI-B | The Lease/Snapshot trial-q ranges sentence was tightened (same numbers). | unchanged macros |
| VI-C | The renewal error now has a typeset minus (−6.4%, formerly a hyphen). The reference reads "(extended report, Section VIII-B)". | `ClModelStepErrAtFail` |
| VII Trace evidence | The H-CB1 report is now exact: 29/32 equivalent, and all three exceptions are traced Lease at r=16. Writes at 20 µs were 1.153 (90% CI [1.137, 1.168]), not equivalent. Reads at 20 µs (1.104) and writes at 200 µs (1.120) were inconclusive. The old "Lease by up to 15.3% ... beyond the margin" implied a single failure type. | L41 |
| Table III | The H-CB1 outcome reads "Failed (29/32; exceptions traced Lease, r = 16)". | L41 |
| VII Results | The H-I3 CI order is stated compactly. The duplicated Go Distinct list was replaced by "Go's lock replicated B's Distinct" (the values are in the preceding paragraph and Table V). | unchanged macros |
| VII Repetition | The phase-fair repeat share is now qualified: 0.006--0.010 at 20/200 µs, and 0.019 and 0.059 with no injected delay. Phase-fair reduced repeats without removing them. The throughput sentences were merged without changing any value. | L42 |
| VIII | "WAL sync, and apply" became "WAL sync and apply". "the observed 1.254" became "1.254". | punctuation |
| II | "LevelDB, RocksDB, or Pebble" became "LevelDB, RocksDB or Pebble" (serial-comma consistency). | punctuation |
| Extended report (`paper/extended_linux.tex`) | It carries the same H-CB1 exception wording. | L41 |

The trims in VI-B, VII and VIII are wording only. They keep Section IX whole in the left column of
page 7, with the conclusion starting the right column. No spacing, font or template change was used.

## Recovered artifact: Windows follow-up results

- `X_READCOST/analysis_followup/x_followup_results.json` was absent because the whole `X_READCOST/`
  tree is git-ignored and the file (54 MB) was never force-added.
- It was regenerated with the frozen analyzer, unchanged:
  `python research/experiments/analysis/x_followup_analyze.py --data-dir .../followup --output-dir <dir>`.
  The inputs were the committed raw records (150 trial JSONs, ledger, plan, platform).
- Determinism: two runs gave the same SHA-256,
  `bc0ad3bd3b6ca5d294591125232123a35c7fd35c8abf616243ae70f041d8f8da`.
- Fidelity to the original Windows run: the regenerated `x_followup_tables.md` differs from the
  committed one in 2 of its lines. In each, a `t_ci_log` endpoint differs in the 17th significant
  digit (for example `-0.021141215099598515` against `-0.02114121509959852`), from floating-point
  differences across platforms. Every ratio, CI, p-value and classification is identical.
- It is committed as `x_followup_results.json.gz` (`gzip -n -9`, deterministic, 3.4 MB).
  `paper/check_revision_numbers.py` now reads the `.gz` when the plain file is absent.
- Downstream outputs:
  - `x_followup_paper_outputs.py` regenerates `paper/generated/followup.tex` with identical macros.
    Only two TeX comment lines differ, in the last digit of a CI.
  - `x_main_paper_outputs.py` regenerates `paper/generated/mainpaper.tex` byte-identically.

## Verification suite (all run after the edits unless noted)

| Check | Result |
|---|---|
| `python paper/check_revision_numbers.py --verify` | **PASS in full**, for the first time on this branch: follow-up macro provenance (106 definitions), main-paper macro provenance (39), main-document checks, math mode, TeX hazards, table column counts (34 tables, 336 rows), static verification (1,420 commands, 89 labels, 131 references, 76 cited entries). No numeric token in either manuscript is unsupported, and there are no undefined macros, references or citations, uncited entries, or duplicate labels. |
| `python -m unittest discover -s research/experiments/analysis -p "test_*.py"` | 249 tests, OK (run before the generator edit). `test_x_cloudlab_paper_outputs.py` was re-run after it: OK. |
| `go test -race ./...` | 12 packages ok, exit 0. No Go code changed. |
| `x_cloudlab_paper_outputs.py` | It regenerates `paper/generated/cloudlab.tex`. The only diffs are the six new macros and the minus sign, and the figures are byte-identical. It asserts the H-CB1 exception set and classes, and that the renewal error is negative. |
| Direct recomputation of changed claims | The values were checked against the JSON artifacts: table count `H_T1`/`H_T2`, paced `H_P4`, follow-up `H_F3`, `cltrace.json` `H_CB1`, `clident.json` repeat shares, and the protocol delay settings for C/E/F. Every value matches (claim map L37--L42). |
| Unchanged claims | The claim-to-evidence check in `HANDOFF.md` still holds. No other macro value changed (diff of `paper/generated/` against `6a4ec18`: `cloudlab.tex` additions only). |
| Bibliography | All 36 entries are cited. The 28 scholarly entries were checked against Crossref: authors, venue, volume, issue, pages and year agree wherever Crossref returned the work. For Hsieh-Weihl, Liu et al. and Dice-Kogan, Crossref returned no matching record (it found a tech report for Hsieh-Weihl), so the entries were left as cited. The Go source citations were verified at tag `go1.26.3` via go.googlesource.com: `rwmutex.go` line 152 `readerCount.Add(-rwmutexMaxReaders)` and line 216 `runtime_Semrelease(&rw.readerSem, false, 0)`; `sema.go` line 291 `cansemacquire`. |
| Artifact accessibility | The repository, the branch `research/x-cloudlab-4p3vrk`, and commits `b2be586` and `11fdceb` all returned HTTP 200. The GitHub API reports `visibility: public`. |
| PDF layout | `paper.pdf`: 8 pages, 0 overfull boxes. The underfull boxes are pre-existing (Table I cell, artifact URL paragraph, one reference). All fonts are embedded (Type 1 and TrueType), and `pdftotext` gives no warnings. Section IX is whole in the left column of page 7. The blind build is 8 pages with 0 identifying strings. `paper_extended.pdf`: 30 pages. Its one 1.9 pt overfull box (line 144) is pre-existing and identical at `6a4ec18`. |

## Verification that remains impossible or incomplete

1. **`paper/generated/reanalysis.tex` cannot be regenerated byte-identically.**
   - `x_paper_reanalysis.py` reproduces every macro except `ReDiscardSmokeTotal`,
     `ReDiscardTotalStarted` and `ReDiscardTotalFinished`: 57/146/144 here against 69/158/156
     committed.
   - The cause is that the `paced_smoke` and `settled_smoke` directories (12 excluded smoke trials)
     were never committed.
   - These three macros are used in neither manuscript. The committed file was kept unchanged.
2. **Regenerated follow-up figures are not byte-identical.** The cause is the matplotlib version
   and PDF metadata on this host. The committed figures were kept; their macros are identical.
3. **Unauthenticated link check.**
   - This session's proxy may add GitHub credentials, so a check as an anonymous reader was not
     possible.
   - The proxy also refuses github.com pages outside this repository (HTTP 403). So the LevelDB,
     RocksDB, Pebble and `golang/go` GitHub URLs were not fetched. The Go files were verified through
     the official mirror at the same tag instead.
4. **Windows follow-up fidelity is to the last floating-point digit, not bytes.** The original
   Windows-generated JSON is not available to compare. The comparison was made through the
   committed `x_followup_tables.md`, which serializes every estimate.
5. **Target venue unknown.** The page limit, anonymity and AI-disclosure rules have not been checked
   against a call for papers.
