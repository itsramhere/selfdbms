# X-cyclerule-v1 preregistration

Status: DRAFT until the fitted constants in section 3 are filled from X-locks-v1. FROZEN once committed with those
constants, before any real X-realism-v1 trial. This is a prediction scored on X-realism-v1's data. It adds no trial
and does not change X-realism-v1's plan, predictions or analysis. If X-realism-v1 has started before this is
committed, this prediction is void and any scoring is exploratory.

## 1. Purpose

The paper's conclusion says a reader-side fix helps when shortening the read hold relieves writer waiting, which gives
no number. This protocol tests a rule that does: how much write throughput a saturated writer loses for a given
lock-held lookup time.

The rule's form and its constants' behaviour came from X-readcost-v1 data. On those eight Mixed cells, a constant per
reader count reproduced the write ratio to within about 5%. That is an in-sample fit and is not evidence for the rule.
This protocol fits on one campaign and tests on another with fresh seeds and real device reads.

## 2. The rule

With a saturated writer and k exclusive acquisitions per commit,

    T_A = T_L + k c_r h

- T_A and T_L are CoarseLock's and Lease's commit cycles, 1 / W.
- h is CoarseLock's mean read-lock hold in the trial, `read_critical_section_nanos` `mean_nanos`.
- c_r is one constant per reader count r.
- k = 2 on the default commit path.

Equivalently, the predicted write ratio is S_pred = T_L / (T_L + 2 c_r h). The rule does not claim why c_r takes its
value; c_r is an empirical constant.

## 3. Fitted constants

Fit only on the `go` policy cells of X-locks-v1, `L1_r{04,16}_d{0000,0020,0200,2000}_go`, all ten rounds:

    c_r = sum over d of (mean T_A,d - mean T_L,d) / sum over d of (2 mean h_A,d)

Means are arithmetic over rounds within a cell. The script writes the values to `x_cycle_rule_fit.json`.

- c_4 = `PENDING_FIT`
- c_16 = `PENDING_FIT`
- Fit file SHA-256: `PENDING_FIT`

## 4. Confirmatory prediction

Scored on the one-writer X-realism-v1 cells: `D1_r04_w1_direct`, `D1_r16_w1_direct`, `D2_r04_w1_buffered`,
`D2_r16_w1_buffered`. Per round, take W_A, W_AMIN and h_A from the same cell and round, then

    S_k = W_A / W_AMIN
    S_pred,k = T_L / (T_L + 2 c_r h_A), with T_L = 1 / W_AMIN
    Q_k = S_k / S_pred,k

**H-CR (primary).** Q is `equivalent` to 1 in all four cells, on the 90% paired log-t CI with Holm-adjusted TOST at
margin +/- ln(1/0.90), one Holm family of four, with the classes of X-paced-v1 section 3. Supported only if all four
are `equivalent`.

## 5. Use in the paper

- If H-CR holds, the paper states the rule as tested for one writer on the default path, at the reader counts and the
  range of measured hold tested, and gives c_4 and c_16. It may give the hold at which the rule predicts a stated
  write loss.
- If H-CR holds in some cells only, the paper names those cells and makes no general claim.
- If H-CR fails, the paper reports the failed prediction and keeps the cycle check as descriptive.
- No cause is claimed for the value of c_r.

Descriptive, no prediction: S, S_pred and Q per cell; c_r refitted on X-realism-v1 alone beside the frozen values; the
measured hold per cell. Multi-writer cells are outside the rule and are not scored.

## 6. Limits

One host, one writer, one Go lock. c_r is fitted at two reader counts and does not extrapolate to others. A cell whose
measured hold falls outside the fitted range is still scored, and the paper says so. Failure and exclusion rules are
those of X-realism-v1: a round missing a needed trial is dropped from that cell and listed.

## 7. Analysis

`research/experiments/analysis/x_cycle_rule.py`: subcommand `fit` writes `x_cycle_rule_fit.json`, and subcommand `score`
reads that file and the X-realism-v1 data and writes `x_cycle_rule_results.json` and `x_cycle_rule_tables.md`.
Bootstrap sensitivity uses 10000 paired resamples, seed 20261115.
